"""Single bounded native engineering worker using revisioned PEE results."""

from collections import deque
from contextlib import ExitStack
from copy import deepcopy
import json
from pathlib import Path
import threading
import time
import uuid

from . import (
    hdl_adapters,
    ide,
    ide_build,
    native_firmware_jobs,
    native_instruments,
    pee,
    project_core,
    storage,
    tool_process,
)
from .project import BOARDS, MODULES, reconnect, validate

FIRMWARE = {"build", "arduino-build", "clean", "clangd", "cppcheck", "clang-format"}
INSTRUMENTS = {"instrument-scan", "instrument-capture"}
DEBUG = {"debug-symbol", "debug-inspect"}
PROBES = {"tool-probe"}


class NativeJobs:
    def __init__(self, data):
        self.data = Path(data).resolve()
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.thread = None
        self.job = None
        self.path = self.data / "native-job.json"

    def _save(self):
        storage.atomic_write(
            self.path, json.dumps(self.job, ensure_ascii=True).encode()
        )

    def workspace_lease(self):
        return storage.file_lock(
            self.data / ".native-tool.lock",
            "Another native tool job owns this workspace.",
        )

    def _load(self):
        return (
            json.loads(self.path.read_text(encoding="utf-8"))
            if self.path.is_file()
            else None
        )

    def _recover(self, current):
        # The OS lock, rather than the persisted state or PID, attests that no worker owns the job.
        if current and current["state"] == "running":
            current.update(
                state="interrupted",
                finished_ms=time.time_ns() // 1_000_000,
                cache_epoch=uuid.uuid4().hex,
            )
            current["log"] = (
                current["log"]
                + ["The engine stopped before the operation could be verified."]
            )[-50:]
            self.job = current
            self._save()
        return current

    def status(self, project_id):
        with self.lock:
            if self.thread is not None:
                current = self.job
            else:
                current = self._load()
                if current and current["state"] == "running":
                    with ExitStack() as lease:
                        try:
                            lease.enter_context(self.workspace_lease())
                        except RuntimeError:
                            pass
                        else:
                            current = self._recover(self._load())
            return (
                deepcopy(current)
                if current and current["project_id"] == project_id
                else None
            )

    def start(self, engine, snapshot, operation, arguments):
        if (
            not isinstance(operation, str)
            or operation
            not in FIRMWARE | INSTRUMENTS | DEBUG | PROBES | hdl_adapters.OPERATIONS
        ):
            raise ValueError("Unsupported native job operation.")
        if not isinstance(arguments, dict):
            raise ValueError("Native jobs require typed arguments.")
        if operation in FIRMWARE:
            frozen = native_firmware_jobs.freeze(engine, snapshot, operation, arguments)
        elif operation in hdl_adapters.OPERATIONS:
            frozen = (
                deepcopy(arguments),
                hdl_adapters.prepare(snapshot.model, operation, arguments),
            )
        else:
            frozen = native_instruments.freeze(engine, snapshot, operation, arguments)
        with self.lock, ExitStack() as guard:
            if self.thread is not None:
                raise RuntimeError("Wait for the current native engineering job.")
            guard.enter_context(self.workspace_lease())
            previous = self._recover(self._load())
            self.cancel.clear()
            self.job = {
                "id": uuid.uuid4().hex,
                "operation": operation,
                "state": "running",
                "project_id": snapshot.id,
                "revision": snapshot.revision,
                "semantic_hash": snapshot.semantic_hash,
                "log": [],
                "diagnostics": [],
                "started_ms": time.time_ns() // 1_000_000,
                "cache_epoch": (
                    previous["cache_epoch"] if previous else uuid.uuid4().hex
                ),
            }
            if operation in FIRMWARE and frozen[2] is not None:
                self.job.update(
                    source_mode=frozen[1], source_revision=frozen[2]["revision"]
                )
            self._save()
            owns = guard.pop_all()
            self.thread = threading.Thread(
                target=self._execute, args=(frozen, owns), daemon=True
            )
            try:
                self.thread.start()
            except BaseException:
                self.thread = None
                owns.close()
                raise
            return deepcopy(self.job)

    def request_cancel(self, project_id, identifier):
        with self.lock:
            job = self.job
            if (
                self.thread is None
                or job["state"] != "running"
                or job["id"] != identifier
                or job["project_id"] != project_id
            ):
                raise ValueError("The selected native job is no longer running.")
            if job["operation"] == "debug-inspect":
                raise ValueError(
                    "Use the configured debug server to intervene in a connected target session."
                )
            self.cancel.set()
            return {"id": identifier, "cancellation_requested": True}

    def shutdown(self):
        with self.lock:
            thread = self.thread
            self.cancel.set()
        if thread:
            thread.join(timeout=8)

    def _execute(self, frozen, lease):
        lines = deque(maxlen=50)
        diagnostics = deque(maxlen=20)
        last_update = 0

        def log(line):
            nonlocal last_update
            if not line.strip():
                return
            with self.lock:
                lines.append(line[:400])
                diagnostics.extend(ide_build.diagnostics([line[:650]]))
                self.job.update(log=list(lines), diagnostics=list(diagnostics))
                now = time.monotonic()
                if now - last_update > 1:
                    self._save()
                    last_update = now

        job = self.job
        operation = job["operation"]
        with lease:
            try:
                if operation in FIRMWARE:
                    kind, evidence, artifact = native_firmware_jobs.execute(
                        self.data, job, frozen, log, self.cancel
                    )
                elif operation in DEBUG:
                    kind, artifact = "diagnostics", None
                    evidence = native_instruments.debug(
                        self.data, operation, frozen, log, self.cancel
                    )
                elif operation == "tool-probe":
                    kind, artifact = "diagnostics", None
                    evidence = native_instruments.probe(frozen, log, self.cancel)
                elif operation in hdl_adapters.OPERATIONS:
                    kind, artifact = "digital", None
                    arguments, prepared = frozen
                    evidence = hdl_adapters.execute(
                        operation, arguments, prepared, log, self.cancel
                    )
                else:
                    kind, artifact = "diagnostics", None
                    evidence = native_instruments.instrument(
                        self.data, job, frozen, log, self.cancel
                    )
                with self.lock:
                    tool_process.check_cancel(self.cancel)
                    with storage.database(self.data) as db:
                        db.execute("BEGIN IMMEDIATE")
                        engine = pee.EngineeringEngine(
                            db, validate, reconnect, BOARDS, MODULES
                        )
                        if operation in FIRMWARE and frozen[2] is not None:
                            if (
                                ide.snapshot(db, job["project_id"])["revision"]
                                != frozen[2]["revision"]
                            ):
                                raise project_core.Conflict(
                                    "The saved source changed while the tool was running."
                                )
                        if artifact:
                            if (
                                engine.projects.get(job["project_id"]).semantic_hash
                                != job["semantic_hash"]
                            ):
                                raise project_core.Conflict(
                                    "Engineering inputs changed while the build was running."
                                )
                            manifest = ide_build.store_build(
                                self.data, job["id"], *artifact
                            )
                            evidence.update(
                                artifact=manifest["id"],
                                images=manifest["images"],
                                symbols=manifest["symbols"],
                                tool_packages=manifest["toolPackages"],
                            )
                        result = engine.record_result(
                            job["project_id"],
                            job["revision"],
                            job["semantic_hash"],
                            kind,
                            evidence,
                        )
                    job.update(state="complete", result_id=result["id"])
            except tool_process.Cancelled as error:
                with self.lock:
                    job.update(state="cancelled", error=str(error))
            except Exception as error:
                with self.lock:
                    job.update(
                        state=(
                            "stale"
                            if isinstance(error, project_core.Conflict)
                            else "failed"
                        ),
                        error=str(error),
                    )
            finally:
                with self.lock:
                    job["finished_ms"] = time.time_ns() // 1_000_000
                    try:
                        self._save()
                    finally:
                        self.thread = None
