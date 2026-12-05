import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from hashlib import sha256
from io import BytesIO
from zipfile import ZipFile

from engine import project_core, storage, tool_process
from engine.native_ipc import NativeSession
from engine.native_instruments import logic_summary
from engine.project import new_project


class ToolProcessTests(unittest.TestCase):
    def test_silent_subprocess_cancels_and_cannot_publish(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "unexpected"
            cancel = threading.Event()
            timer = threading.Timer(0.3, cancel.set)
            timer.start()
            try:
                with self.assertRaises(tool_process.Cancelled):
                    tool_process.run(
                        [
                            sys.executable,
                            "-c",
                            "import time, pathlib, sys; time.sleep(3); pathlib.Path(sys.argv[1]).touch()",
                            str(output),
                        ],
                        lambda line: None,
                        cancel=cancel,
                        timeout=5,
                    )
            finally:
                timer.cancel()
                timer.join()
            self.assertFalse(output.exists())

    def test_timeout_remains_bounded_while_tool_is_silent(self):
        with self.assertRaisesRegex(RuntimeError, "timed out"):
            tool_process.run(
                [sys.executable, "-c", "import time; time.sleep(5)"],
                lambda line: None,
                timeout=0.2,
            )


class LogicCaptureTests(unittest.TestCase):
    def test_reads_bounded_sample_count_rate_and_transitions(self):
        target = BytesIO()
        with ZipFile(target, "w") as archive:
            archive.writestr("version", "2")
            archive.writestr(
                "metadata",
                "[device 1]\ncapturefile=logic-1\nunitsize=1\n"
                "total probes=8\nsamplerate=1 MHz\nprobe1=Clock\n",
            )
            archive.writestr("logic-1-2", bytes([3, 0]))
            archive.writestr("logic-1-1", bytes([0, 1]))
        info = logic_summary(target.getvalue(), 4)
        self.assertEqual(info["sample_rate_hz"], 1_000_000)
        self.assertEqual(info["preview"], [0, 1, 3, 0])
        self.assertEqual(info["channels"][0], "Clock")
        self.assertEqual(info["edges_per_channel"], [2, 2, 0, 0, 0, 0, 0, 0])
        with self.assertRaisesRegex(ValueError, "exceed"):
            logic_summary(target.getvalue(), 3)


class NativeJobTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.data = Path(self.temp.name)
        self.session = NativeSession(self.data)
        self.addCleanup(self.session.jobs.shutdown)
        with storage.database(self.data) as db:
            project_core.ProjectRepository(db).commit(
                "test-project",
                0,
                project_core.from_legacy(new_project()),
                {},
                "Build test",
            )

    def call(self, method, **params):
        return self.session.handle(
            {
                "id": 1,
                "method": method,
                "params": {"project_id": "test-project", **params},
            }
        )

    def test_recovers_interrupted_without_stealing_live_lease(self):
        previous = {
            "state": "running",
            "project_id": "test-project",
            "log": [],
            "cache_epoch": "before",
        }
        self.session.jobs.path.write_text(json.dumps(previous), encoding="utf-8")
        with self.session.jobs.workspace_lease():
            self.assertEqual(self.call("jobStatus")["result"]["state"], "running")
            backup = self.session.handle(
                {"id": 2, "method": "createWorkspaceBackup", "params": {}}
            )
            self.assertEqual(backup["error"]["code"], "engineering_failed")
            self.assertEqual(storage.list_backups(self.data), [])
        recovered = self.call("jobStatus")["result"]
        self.assertEqual(recovered["state"], "interrupted")
        self.assertNotEqual(recovered["cache_epoch"], "before")
        self.assertEqual(json.loads(self.session.jobs.path.read_text()), recovered)

    def test_capabilities_and_invalid_revision_or_hardware_arguments(self):
        capabilities = self.call("toolCapabilities")["result"]
        self.assertIn("platformio", capabilities["tools"])
        self.assertEqual(
            capabilities["hardware"]["acquisition"]["state"], "NOT_VERIFIED"
        )
        self.assertEqual(
            self.call("jobStart", expected_revision=0, operation="build", arguments={})[
                "error"
            ]["code"],
            "conflict",
        )
        for operation, arguments in (
            ("shell", {}),
            ("build", {"argv": ["make"]}),
            (
                "instrument-capture",
                {
                    "confirmed": False,
                    "connection": "1.1",
                    "sample_rate": 100000,
                    "samples": 1,
                    "decoder": None,
                    "channels": {},
                },
            ),
            ("debug-symbol", {"artifact": "a" * 32, "symbol": "hello\nshell pwd"}),
        ):
            response = self.call(
                "jobStart",
                expected_revision=1,
                operation=operation,
                arguments=arguments,
            )
            self.assertEqual(response["error"]["code"], "invalid_request", response)

    def run_job(self, operation, **arguments):
        start = self.call(
            "jobStart", expected_revision=1, operation=operation, arguments=arguments
        )["result"]
        for _ in range(2600):
            status = self.call("jobStatus")["result"]
            if status["state"] != "running":
                self.assertEqual(start["id"], status["id"])
                self.assertEqual(status["state"], "complete", status)
                return self.call("jobResult", id=status["result_id"])["result"], status
            time.sleep(0.1)
        self.fail("Native tool job exceeded the test deadline.")

    @unittest.skipUnless(
        os.environ.get("PAOS_BUILD_DIAGNOSTICS_EVIDENCE"),
        "explicit installed toolchain run",
    )
    def test_real_native_build_and_board_gdb(self):
        result, job = self.run_job("build")
        evidence = result["evidence"]
        artifact = evidence["artifact"]
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["semantic_hash"], job["semantic_hash"])
        self.assertGreater(evidence["memory"]["flash"]["used_bytes"], 0)
        manifest = json.loads(
            (self.data / "artifacts" / (artifact + ".json")).read_text(encoding="utf-8")
        )
        self.assertEqual(manifest["origin"]["semantic_hash"], result["semantic_hash"])
        for entry in manifest["images"].values():
            payload = (
                self.data / "artifacts" / (entry["sha256"] + ".bin")
            ).read_bytes()
            self.assertEqual(sha256(payload).hexdigest(), entry["sha256"])
        debug, debug_job = self.run_job(
            "debug-symbol", artifact=artifact, symbol="setup"
        )
        self.assertIn("Symbol", "\n".join(debug["evidence"]["output"]))
        self.assertEqual(debug["evidence"]["physical_acceptance"], "NOT_VERIFIED")
        results = {
            "build": result,
            "job": job,
            "manifest": manifest,
            "debug": debug,
            "debug_job": debug_job,
        }
        if os.environ.get("PAOS_FORMAT_DIAGNOSTICS") == "1":
            formatted, _ = self.run_job("clang-format")
            self.assertIn("void setup()", formatted["evidence"]["preview"])
            results["clang_format"] = {
                **formatted,
                "evidence": {
                    key: value
                    for key, value in formatted["evidence"].items()
                    if key != "preview"
                },
            }
        evidence_path = Path(os.environ["PAOS_BUILD_DIAGNOSTICS_EVIDENCE"])
        evidence_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
        destination = evidence_path.parent / "artifacts"
        destination.mkdir(exist_ok=True)
        for file in (self.data / "artifacts").iterdir():
            storage.atomic_write(destination / file.name, file.read_bytes())
