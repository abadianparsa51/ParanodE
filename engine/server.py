import base64
from . import gps, display
import json
import math
import mimetypes
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from collections import deque
from contextlib import contextmanager
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse, parse_qs

import serial
from serial.tools.list_ports import comports

from . import (
    commissioning,
    devices,
    ide,
    ide_build,
    ide_dependencies,
    scenario_packages,
    storage,
)
from . import tool_process
from .project import (
    MODULES,
    CATALOG,
    content_digest,
    firmware,
    new_project,
    reconnect,
    simulate_project,
    validate,
    write_firmware,
)
from .sbom import build_inventory
from . import system_status, system_settings, project_core, pee, ngspice_adapter, gateway_events
from . import kicad_display, native_app_sessions

BASE = Path(__file__).resolve().parent.parent
DATA = Path(os.environ.get("PAOS_DATA", BASE / ".work")).resolve()
SITE = BASE / "dist" / "pa-os" / "browser"
DATA.mkdir(parents=True, exist_ok=True)
DRAFT_ROUTE = r"/api/ide/draft/([a-f0-9]{32})"
DRAFT_REVISION_ROUTE = DRAFT_ROUTE + r"/(0|[1-9]\d{0,3})(/diff)?"

lock = threading.RLock()


def load_last_job():
    path = DATA / "last-job.json"
    try:
        previous = json.loads(path.read_text(encoding="utf-8-sig"))
        if previous["state"] == "running":
            previous["state"] = "failed"
            previous["cache_epoch"] = uuid.uuid4().hex
            previous["interrupted"] = True
            previous["log"].append(
                "The PA OS service stopped before the job could be verified."
            )
        return previous
    except (OSError, ValueError, KeyError, TypeError):
        return None


job = load_last_job()
job_cancel = threading.Event()
backup_running = False
host_action_running = False
monitor = None
line_id = 0
lines = deque(maxlen=150)
values = {}
sample_records = {}
gps_observation = None
image = None
frame_buffer = None
device = None


@contextmanager
def database():
    with storage.database(DATA) as connection:
        yield connection


def engineering_engine(db):
    from .project import BOARDS

    return pee.EngineeringEngine(db, validate, reconnect, BOARDS, MODULES)


def list_projects():
    with database() as db:
        repository = project_core.ProjectRepository(db)
        projects = []
        for row in db.execute("""SELECT p.id, r.created_ms AS updated
                                 FROM engineering_projects p JOIN engineering_revisions r
                                 ON r.project_id = p.id AND r.revision = p.revision
                                 ORDER BY updated DESC, p.id"""):
            snapshot = repository.get(row["id"])
            document = (
                snapshot.model["extensions"]["unconverted_legacy"]
                if "unconverted_legacy" in snapshot.model["extensions"]
                else project_core.to_legacy(snapshot.model, snapshot.workspace)
            )
            projects.append(
                {
                    **document,
                    "id": row["id"],
                    "updated": row["updated"],
                    "expected_revision": snapshot.revision,
                }
            )
        return projects


def save_project(project):
    checks = validate(project)
    identifier = project.get("id") or uuid.uuid4().hex
    if not isinstance(identifier, str) or not re.fullmatch(r"[0-9a-f]{32}", identifier):
        raise ValueError("Invalid project ID.")
    document = {
        key: value
        for key, value in project.items()
        if key not in ("id", "updated", "expected_revision")
    }
    if document.get("packageLock") is None and checks["packageLock"]:
        document["packageLock"] = checks["packageLock"]
    encoded = json.dumps(document, sort_keys=True, allow_nan=False)
    updated = time.time_ns() // 1_000_000
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            "SELECT document FROM projects WHERE id = ?", (identifier,)
        ).fetchone()
        repository = project_core.ProjectRepository(db)
        try:
            current = repository.get(identifier)
        except FileNotFoundError:
            current = None
        if current or "expected_revision" in project:
            expected = project.get("expected_revision")
            if type(expected) is not int or expected != (
                current.revision if current else 0
            ):
                raise project_core.Conflict(
                    "Project revision changed; reload before saving."
                )
        if not previous or json.loads(previous["document"]) != document:
            if current:
                current_board = current.model["hardware"]["board"]
                if document.get("board") != current_board:
                    raise ValueError(
                        "Board replacement requires the "
                        "ReplaceBoard engineering command."
                    )
                for marker in ("engineeringCircuit", "engineeringComponents"):
                    preserved = project_core.to_legacy(
                        current.model, current.workspace
                    ).get(marker)
                    if preserved is not None and document.get(marker) != preserved:
                        raise ValueError(
                            "Native circuit/component changes require Project Core commands; legacy saves must preserve their linked data."
                        )
            workspace = dict(current.workspace) if current else {}
            if "layout" in document:
                workspace["layout"] = document["layout"]
            snapshot = repository.commit(
                identifier,
                current.revision if current else 0,
                project_core.update_from_legacy(
                    current.model if current else None, document
                ),
                workspace,
                "SaveLegacyProject",
            )
            document = project_core.to_legacy(snapshot.model, snapshot.workspace)
            encoded = json.dumps(document, sort_keys=True, allow_nan=False)
        db.execute(
            """INSERT INTO projects VALUES (?, ?, ?)
                   ON CONFLICT(id) DO UPDATE SET document=excluded.document, updated=excluded.updated""",
            (identifier, encoded, updated),
        )
        if not previous or json.loads(previous["document"]) != document:
            if (
                previous
                and not db.execute(
                    "SELECT 1 FROM project_revisions WHERE project_id = ?",
                    (identifier,),
                ).fetchone()
            ):
                db.execute(
                    "INSERT INTO project_revisions(project_id, document, saved) VALUES (?, ?, ?)",
                    (identifier, previous["document"], updated),
                )
            db.execute(
                "INSERT INTO project_revisions(project_id, document, saved) VALUES (?, ?, ?)",
                (identifier, encoded, updated),
            )
        saved_revision = repository.get(identifier).revision
        revision_updated = db.execute(
            "SELECT created_ms FROM engineering_revisions WHERE project_id = ? AND revision = ?",
            (identifier, saved_revision),
        ).fetchone()[0]
    return {
        **document,
        "id": identifier,
        "updated": revision_updated,
        "expected_revision": saved_revision,
    }


def project_history(identifier):
    with database() as db:
        return [
            {
                "revision": row["revision"],
                "saved": row["saved"],
                "project": {**json.loads(row["document"]), "id": identifier},
            }
            for row in db.execute(
                """SELECT revision, saved, document FROM project_revisions
                                       WHERE project_id = ? ORDER BY revision DESC LIMIT 30""",
                (identifier,),
            )
        ]


def ports():
    if os.environ.get("PAOS_HOST_PROFILE") == "rpi3bplus":
        from .serial_ports import discover

        return discover(comports())
    return [
        {
            "path": entry.device,
            "description": entry.description,
            "serial": entry.serial_number,
        }
        for entry in sorted(comports())
        if entry.vid is not None
    ]


def selected_port(path):
    found = next((entry for entry in ports() if entry["path"] == path), None)
    if not found:
        raise ValueError("Select an available serial port in Board Manager.")
    return found


def open_port(path):
    # Keep DTR and RTS inactive on USB UART adapters with an auto-reset circuit.
    connection = serial.Serial(baudrate=115200, timeout=0.30, write_timeout=2)
    connection.dtr = False
    connection.rts = False
    connection.port = path
    connection.open()
    return connection


def log_line(line):
    global line_id, image, frame_buffer, device, gps_observation
    if not line:
        return
    parts = line.split()
    with lock:
        if line.startswith("GPS "):
            try:
                gps_observation = gps.parse(line, devices.now())
            except ValueError:
                gps_observation = {
                    "state": "invalid",
                    "at": devices.now(),
                    **dict.fromkeys(gps.FIELDS),
                }
            if monitor and device and device.get("topology") and device.get("revision"):
                try:
                    with database() as db:
                        gps.record(db, device, gps_observation)
                except sqlite3.Error:
                    lines.append({"id": line_id, "text": "GPS history storage failed."})
                    line_id += 1
            return
        if source := re.fullmatch(
            r"SOURCE (no-code|hybrid|expert) ([0-9a-f]{64})", line
        ):
            device = {
                **(device or {}),
                "source_mode": source[1],
                "source_identity": source[2],
            }
        if ready := devices.READY.fullmatch(line):
            device = {**(device or {}), "topology": ready[1], "revision": ready[2]}
        if identity := devices.IDENTITY.fullmatch(line):
            device = {**(device or {}), "id": identity[1]}
        if (
            (ready or identity)
            and monitor
            and device.get("id")
            and device.get("topology")
        ):
            try:
                with database() as db:
                    devices.observe(
                        db,
                        device["id"],
                        monitor["path"],
                        device["topology"],
                        device["revision"],
                    )
            except sqlite3.Error:
                pass
        if len(parts) == 3 and parts[0] == "VALUE":
            if parts[2] == "NA":
                values.pop(parts[1], None)
                sample_records[parts[1]] = {
                    "at": devices.now(),
                    "state": "unavailable",
                    "value": None,
                }
                return
            try:
                value = float(parts[2])
                if math.isfinite(value):
                    values[parts[1]] = value
                    sample_records[parts[1]] = {
                        "at": devices.now(),
                        "state": "reported",
                        "value": value,
                    }
                else:
                    raise ValueError("nonfinite reading")
            except ValueError:
                values.pop(parts[1], None)
                sample_records[parts[1]] = {
                    "at": devices.now(),
                    "state": "invalid",
                    "value": None,
                }
            return
        if len(parts) == 2 and parts[0] in ("BENCH-ACK", "BENCH-REJECT") and monitor:
            bench = monitor.get("bench")
            if bench and bench["nonce"] == parts[1]:
                bench["state"] = (
                    "acknowledged" if parts[0] == "BENCH-ACK" else "rejected"
                )
        if len(parts) == 2 and parts[0] == "JPEG":
            chunk = parts[1]
            if chunk == "BEGIN":
                frame_buffer = bytearray()
            elif chunk == "END":
                if (
                    frame_buffer
                    and frame_buffer.startswith(b"\xff\xd8")
                    and frame_buffer.endswith(b"\xff\xd9")
                ):
                    image = (
                        "data:image/jpeg;base64,"
                        + base64.b64encode(frame_buffer).decode()
                    )
                frame_buffer = None
            elif frame_buffer is not None:
                try:
                    decoded = bytes.fromhex(chunk)
                    if len(frame_buffer) + len(decoded) > 32768:
                        raise ValueError("Unexpected frame size")
                    frame_buffer.extend(decoded)
                except ValueError:
                    frame_buffer = None
            return
        line_id += 1
        lines.append({"id": line_id, "text": line[:400]})


def receive(connection, callback, stopped):
    buffer = bytearray()
    overlong = False
    while not stopped():
        chunk = connection.read(connection.in_waiting or 1)
        if not chunk:
            continue
        for byte in chunk:
            if byte == 10:
                if not overlong:
                    callback(buffer.decode(errors="replace").strip())
                buffer.clear()
                overlong = False
            elif len(buffer) < 65544:
                buffer.append(byte)
            else:
                overlong = True


def stop_monitor():
    global monitor
    with lock:
        current = monitor
        if not current:
            return
        current["stop"].set()
    current["thread"].join(timeout=4)
    if current["thread"].is_alive():
        raise RuntimeError("The serial monitor is still closing.")


def start_monitor(path):
    global monitor, image, frame_buffer, device, gps_observation
    selected_port(path)
    stop_monitor()
    with lock:
        if job and job["state"] == "running":
            raise RuntimeError("Wait for the deployment job to finish.")
        if monitor:
            raise RuntimeError("The serial monitor already has a connection.")
        stop = threading.Event()
        connection = open_port(path)

        def run():
            global monitor
            try:
                with connection:
                    connection.write(b"WHO\nHELLO\n")
                    receive(connection, log_line, stop.is_set)
            except (OSError, serial.SerialException) as error:
                log_line(f"Serial connection stopped: {error}")
            finally:
                with lock:
                    monitor = None

        thread = threading.Thread(target=run, daemon=True)
        monitor = {
            "path": path,
            "thread": thread,
            "stop": stop,
            "connection": connection,
        }
        image = frame_buffer = device = None
        values.clear()
        sample_records.clear()
        gps_observation = None
        lines.clear()
        thread.start()


def commissioning_status(project, path):
    checks = validate(project)
    available = [entry["path"] for entry in ports()]
    return commissioning.status(
        project,
        checks,
        monitor["path"] if monitor else None,
        path,
        device,
        sample_records,
        devices.now(),
        available,
        job,
        monitor.get("bench") if monitor else None,
    )


def test_led(project, path):
    with lock:
        view = commissioning_status(project, path)
        if not view["canTestLed"]:
            raise ValueError(
                "Confirm wiring and connect a runtime with the saved topology and scenario first."
            )
        now = devices.now()
        previous = monitor.get("bench")
        if previous and now - previous["at"] < 3000:
            raise ValueError("Wait at least three seconds before another LED test.")
        nonce = uuid.uuid4().hex[:8]
        monitor["connection"].write(
            f"BENCH {device['topology']} {device['revision']} {nonce}\n".encode()
        )
        monitor["bench"] = {"nonce": nonce, "at": now, "state": "sent"}
        return {"state": "sent"}


def exchange(entry, attempts, command, expected, device_id=None):
    latest = None
    current = entry["path"]
    for _ in range(attempts):
        if entry["serial"]:
            current = next(
                (port["path"] for port in ports() if port["serial"] == entry["serial"]),
                current,
            )
        try:
            with open_port(current) as connection:
                if (
                    device_id
                    and serial_reply(connection, "WHO", f"DEVICE {device_id}") is None
                ):
                    raise RuntimeError(
                        "The runtime identity changed or could not be verified."
                    )
                required_source = (
                    (entry.get("source_mode", "no-code"), entry.get("source_identity"))
                    if command == "HELLO"
                    else None
                )
                reply = serial_reply(connection, command, expected, required_source)
                if reply:
                    return reply, current
        except (OSError, serial.SerialException) as error:
            latest = error
        time.sleep(0.3)
    if latest:
        append_job(f"Last serial error: {latest}")
    return None, current


def serial_reply(connection, command, expected, required_source=None):
    connection.write((command + "\n").encode())
    deadline = time.monotonic() + 1.4
    replies = []
    reported_source = None

    def collect(line):
        nonlocal reported_source
        if line.startswith("SOURCE "):
            match = re.fullmatch(r"SOURCE (no-code|hybrid|expert) ([0-9a-f]{64})", line)
            reported_source = (match[1], match[2]) if match else ("invalid", "")
        if line.startswith(expected) if expected.endswith(" ") else line == expected:
            if required_source:
                mode, identity = required_source
                if reported_source is None and mode != "no-code":
                    return
                if reported_source and (
                    reported_source[0] != mode
                    or identity
                    and reported_source[1] != identity
                ):
                    return
            replies.append(line)

    receive(connection, collect, lambda: bool(replies) or time.monotonic() > deadline)
    return replies[0] if replies else None


def observe_runtime(entry, attempt, topology, revision):
    identity, path = exchange(entry, 1, "WHO", "DEVICE ")
    match = devices.IDENTITY.fullmatch(identity or "")
    if match:
        with database() as db:
            devices.observe(db, match[1], path, topology, revision)
            devices.attach(db, attempt, match[1])
        return match[1]
    return None


def append_job(message, stage=None):
    with lock:
        if stage is not None:
            job["stage"] = stage
        job["log"].append(message)
        found = ide_build.diagnostics([message])
        if found:
            job.setdefault("diagnostics", []).extend(found)
            del job["diagnostics"][:-100]
        del job["log"][:-350]


def publish_job_state():
    if target := os.environ.get("PAOS_JOB_STATE_FILE"):
        path = Path(target)
        status = {
            "state": job.get("state") if job else "idle",
            "action": job.get("action") if job else None,
        }
        storage.atomic_write(path, json.dumps(status).encode())
        path.chmod(0o644)


def persist_last_job():
    try:
        storage.atomic_write(DATA / "last-job.json", json.dumps(job).encode())
        publish_job_state()
    except OSError as error:
        append_job(f"Could not persist the job log: {error}")


def run_platformio(folder, *args):
    with lock:
        cancellation = job_cancel if job["action"] in ("compile", "clean") else None
    return ide_build.run_platformio(folder, *args, log=append_job, cancel=cancellation)


def store_build(identifier, project, generated, directory, packages=None):
    return ide_build.store_build(
        DATA, identifier, project, generated, directory, packages
    )


def run_job(action, project, entry, identifier, user_source=None):
    recorded = False
    failed = False
    outcome, detail = "failed", "Deployment ended before runtime verification."
    try:
        library_folder, library_lock = None, None
        if user_source:
            mode, snapshot = user_source["mode"], user_source["snapshot"]
            _, requested = ide_build.checked_snapshot(project, mode, snapshot)
            library_folder, library_lock = ide_dependencies.resolve(
                DATA,
                requested,
                append_job,
                existing_only=action in ("clean", "reset"),
                cancel=job_cancel if action in ("compile", "clean") else None,
            )
            generated = ide_build.prepare(project, mode, snapshot, library_lock)
            with lock:
                job.update(
                    source_mode=mode,
                    source_revision=snapshot["revision"],
                    source_identity=generated["source_identity"],
                )
            if entry:
                entry = {
                    **entry,
                    "source_mode": mode,
                    "source_identity": generated["source_identity"],
                }
        else:
            generated = firmware(project)
        topology, revision = generated["topology"], generated["revision"]
        append_job("Wiring and scenario validation passed.", "validate")
        path = entry["path"] if entry else None
        if entry:
            with database() as db:
                devices.begin(
                    db,
                    identifier,
                    (user_source["mode"] + "-" + action) if user_source else action,
                    project,
                    path,
                    topology,
                    revision,
                )
            recorded = True
        if entry and action != "flash":
            stop_monitor()
            append_job("Checking the installed PA-OS runtime.", "detect")
            greeting, path = exchange(entry, 3, "HELLO", "READY ")
            state = devices.READY.fullmatch(greeting or "")
            if not state or state[1] != topology:
                raise RuntimeError(
                    "No compatible runtime answered. Verify the selected board and use Flash firmware explicitly."
                )
            target_entry = {**entry, "path": path}
            device_id = observe_runtime(target_entry, identifier, topology, state[2])
            if action == "reset":
                if (
                    not device_id
                    or device_id != entry.get("expected_device")
                    or state[2] != revision
                ):
                    raise RuntimeError(
                        "Reset requires the confirmed device identity and matching runtime revision."
                    )
                before, path = exchange(target_entry, 1, "BOOT", "BOOT ", device_id)
                if not re.fullmatch(r"BOOT [0-9a-f]{8}", before or ""):
                    raise RuntimeError(
                        "This runtime cannot verify a reboot. Flash a reset-capable runtime explicitly."
                    )
                nonce = uuid.uuid4().hex[:8]
                response, path = exchange(
                    target_entry,
                    1,
                    f"RESET {topology} {revision} {nonce}",
                    f"RESET-ACK {nonce}",
                    device_id,
                )
                if not response:
                    raise RuntimeError(
                        "Reset was not acknowledged; no reboot is claimed."
                    )
                greeting, path = exchange(
                    {**target_entry, "path": path},
                    12,
                    "HELLO",
                    f"READY {topology} {revision}",
                    device_id,
                )
                after, path = exchange(
                    {**target_entry, "path": path}, 2, "BOOT", "BOOT ", device_id
                )
                if (
                    not greeting
                    or not re.fullmatch(r"BOOT [0-9a-f]{8}", after or "")
                    or after == before
                ):
                    raise RuntimeError(
                        "Reboot could not be verified by changed boot token, identity and runtime revisions."
                    )
                with database() as db:
                    devices.observe(db, device_id, path, topology, revision)
                outcome, detail = (
                    "verified",
                    "Reboot verified: identity and revisions match, boot token changed.",
                )
                append_job(detail, "verify")
                return
            if user_source:
                raise RuntimeError(
                    "User source configuration changes require an explicit source build and flash."
                )
            if action == "rollback":
                if not device_id or not project.get("id"):
                    raise RuntimeError(
                        "Rollback requires a saved project and an identified PA OS runtime."
                    )
                with database() as db:
                    previous = devices.previous(
                        db, device_id, topology, state[2], project["id"]
                    )
                    if previous is None or not validate(previous)["deployable"]:
                        raise RuntimeError(
                            "No previously verified, compatible configuration with valid wiring approvals was found."
                        )
                    generated = firmware(previous)
                    if generated["topology"] != topology:
                        raise RuntimeError(
                            "The earlier revision no longer matches the installed topology."
                        )
                    revision = generated["revision"]
                    db.execute(
                        "UPDATE deployment_attempts SET desired = ?, project = ? WHERE id = ?",
                        (revision, json.dumps(previous), identifier),
                    )
            append_job("Updating runtime configuration in NVS.", "configure")
            response, path = exchange(
                target_entry, 4, generated["command"], f"ACK {revision}", device_id
            )
            if not response:
                raise RuntimeError(
                    "The runtime did not confirm the configuration update. Reconnect and read its reported state."
                )
            with database() as db:
                devices.observe(db, device_id, path, topology, revision)
            detail = "Runtime confirmed the configuration revision."
            outcome = "verified"
            append_job(detail, "verify")
            return
        # A stable work folder lets SCons reuse target objects while it checks dependency changes.
        # System temp also keeps work paths away from Windows cmd.exe metacharacters in the source folder.
        cache_inputs = [str(DATA), project["board"], generated["topology"]]
        if user_source:
            cache_inputs.append(generated["source_identity"])
        if job.get("cache_epoch"):
            cache_inputs.append(job["cache_epoch"])
        build_key = content_digest(cache_inputs)
        folder = Path(tempfile.gettempdir()) / "paos-build-cache" / build_key
        folder.mkdir(parents=True, exist_ok=True)
        with build_workspace(folder):
            append_job(
                "Generating firmware from the installed module drivers.", "generate"
            )
            if user_source:
                ide_build.write_build(generated, folder)
                ide_dependencies.stage(library_folder, folder / "lib", library_lock)
                for ignored in generated["ignored_files"]:
                    append_job(
                        f"Draft file is excluded from the C/C++ build: {ignored}"
                    )
            else:
                write_firmware(project, folder, generated)
            if action == "clean":
                append_job("Cleaning generated firmware build objects.", "clean")
                run_platformio(folder, "--target", "clean")
                return
            append_job("Compiling ESP32 firmware.", "compile")
            packages = run_platformio(folder)
            with lock:
                if action == "compile":
                    tool_process.check_cancel(job_cancel)
                manifest = store_build(
                    identifier, project, generated, folder / ".pio/build/paos", packages
                )
                job["artifact"] = identifier
                job["manifest"] = True
                job["imageRevision"] = {
                    "topology": topology,
                    "scenario": revision,
                    "sha256": manifest["images"]["firmware.bin"]["sha256"],
                    "source_mode": generated.get("source_mode", "no-code"),
                    "source_identity": generated.get("source_identity"),
                }
            if not entry:
                return
            stop_monitor()
            append_job(f"Uploading on {path} with PlatformIO and esptool.", "flash")
            run_platformio(folder, "--target", "upload", "--upload-port", path)
        if project["board"] == "esp32-cam":
            append_job(
                "If using a manual UART adapter, disconnect GPIO 0 from GND and reset now.",
                "reset",
            )
        else:
            append_job("Waiting for the board to return after reset.", "reset")
        ready, live_path = exchange(
            {**entry, "path": path}, 24, "HELLO", f"READY {topology} "
        )
        state = devices.READY.fullmatch(ready or "")
        if not state or state[1] != topology:
            raise RuntimeError(
                "Upload finished, but the PA-OS runtime did not answer on serial."
            )
        device_id = observe_runtime(
            {**entry, "path": live_path}, identifier, topology, state[2]
        )
        if user_source and not device_id:
            raise RuntimeError(
                "The user runtime did not confirm its hardware identity after flashing."
            )
        if state[2] != revision:
            # NVS can retain a different configuration across a reflash of the same topology.
            applied, _ = exchange(
                {**entry, "path": live_path},
                4,
                generated["command"],
                f"ACK {revision}",
                device_id,
            )
            if not applied:
                raise RuntimeError(
                    "The running board could not confirm this configuration revision."
                )
        with database() as db:
            devices.observe(db, device_id, live_path, topology, revision)
        outcome, detail = (
            "verified",
            "Verified the firmware and scenario revision over serial.",
        )
        append_job(detail, "verify")
    except tool_process.Cancelled as error:
        outcome = "cancelled"
        append_job(str(error))
    except Exception as error:
        detail = str(error)
        failed = True
        append_job(str(error))
    finally:
        if recorded:
            try:
                with database() as db:
                    devices.finish(db, identifier, outcome, detail)
            except sqlite3.Error as error:
                append_job(f"Could not save deployment history: {error}")
        with lock:
            if job["id"] == identifier and job["state"] == "running":
                cancelled = outcome == "cancelled" or (
                    action in ("compile", "clean")
                    and job_cancel.is_set()
                    and not job.get("artifact")
                )
                job["state"] = (
                    "cancelled" if cancelled else "failed" if failed else "complete"
                )
            persist_last_job()


@contextmanager
def build_workspace(folder):
    with storage.file_lock(
        folder / ".paos-build.lock",
        "This build workspace is in use by another process.",
    ):
        yield


def inspected_user_source(payload):
    project, mode = payload.get("project"), payload.get("source_mode")
    if not isinstance(project, dict) or not isinstance(project.get("id"), str):
        raise ValueError("Save the project before inspecting user firmware.")
    with database() as db:
        ide.require_project(db, project["id"])
        snapshot = ide.snapshot(db, project["id"])
    if (
        type(payload.get("source_revision")) is not int
        or payload["source_revision"] != snapshot["revision"]
    ):
        raise ValueError(
            "Reload the current saved source revision before inspecting it."
        )
    _, requested = ide_build.checked_snapshot(project, mode, snapshot)
    folder, library_lock = ide_dependencies.resolve(
        DATA, requested, lambda message: None, existing_only=True
    )
    return ide_build.prepare(project, mode, snapshot, library_lock), folder


def cancel_job(identifier):
    with lock:
        if not job or job["id"] != identifier or job["state"] != "running":
            raise ValueError("The selected firmware job is no longer running.")
        if job["action"] not in ("compile", "clean") or job.get("artifact"):
            raise ValueError(
                "Only compilation and cleaning can be cancelled before artifact publication."
            )
        job_cancel.set()
        append_job("Cancellation requested.")
        return dict(job)


def start_job(payload):
    global job
    project, action = payload.get("project"), payload.get("action")
    if action not in ("compile", "clean", "apply", "flash", "rollback", "reset"):
        raise ValueError("Invalid deployment action.")
    mode = payload.get("source_mode", "no-code")
    if mode not in ide_build.MODES:
        raise ValueError("Choose No-Code, Hybrid or Expert source mode.")
    user_source = None
    if mode != "no-code":
        if action not in ("compile", "clean", "flash", "reset"):
            raise ValueError(
                "User source jobs support compile, clean, explicit flash and verified reset."
            )
        if not isinstance(project, dict) or not isinstance(project.get("id"), str):
            raise ValueError(
                "Save the project and source revision before building user firmware."
            )
        with database() as db:
            ide.require_project(db, project["id"])
            snapshot = ide.snapshot(db, project["id"])
        if (
            type(payload.get("source_revision")) is not int
            or payload["source_revision"] != snapshot["revision"]
        ):
            raise ValueError(
                "The saved source revision changed. Reload it before starting a firmware job."
            )
        ide_build.checked_snapshot(project, mode, snapshot)
        if action == "flash" and payload.get("confirmed") is not True:
            raise ValueError("Confirm the saved user source before flashing it.")
        user_source = {"mode": mode, "snapshot": snapshot}
    checks = validate(project)
    if checks["errors"]:
        raise ValueError(" ".join(checks["errors"]))
    entry = None
    if action not in ("compile", "clean"):
        if not checks["deployable"]:
            raise ValueError(
                "Confirm wiring requirements before deploying to hardware."
            )
        entry = selected_port(payload.get("port"))
        if action == "reset":
            if (
                payload.get("confirmed") is not True
                or not isinstance(payload.get("device_id"), str)
                or not re.fullmatch(r"[0-9a-f]{12}", payload["device_id"])
            ):
                raise ValueError(
                    "Confirm the device identity and that the circuit can safely restart."
                )
            entry = {**entry, "expected_device": payload["device_id"]}
    with lock:
        if backup_running or host_action_running:
            raise RuntimeError(
                "Wait for workspace backup and system operations before starting firmware work."
            )
        if job and job["state"] == "running":
            raise RuntimeError("A deployment job is already running.")
        identifier = uuid.uuid4().hex
        job_cancel.clear()
        cache_epoch = job.get("cache_epoch") if job else None
        job = {
            "id": identifier,
            "action": action,
            "state": "running",
            "stage": "validate",
            "log": [],
            "source_mode": mode,
            "source_revision": snapshot["revision"] if user_source else None,
            "diagnostics": [],
            "cache_epoch": cache_epoch,
        }
        persist_last_job()
        threading.Thread(
            target=run_job,
            args=(action, project, entry, identifier, user_source),
            daemon=True,
        ).start()
        return dict(job)


def workspace_preferences():
    with database() as db:
        existing = bool(db.execute("SELECT 1 FROM projects LIMIT 1").fetchone())
    return system_settings.preferences(DATA, existing)


def host_action(payload):
    global host_action_running
    if payload.get("action") in ("status", "network-detail", "wifi-scan"):
        return system_settings.control(payload)
    with lock:
        if host_action_running or backup_running or job and job["state"] == "running":
            raise RuntimeError(
                "Wait for firmware, backup and system operations to finish."
            )
        host_action_running = True
    try:
        if payload.get("action") == "power":
            if payload.get("confirmed") is not True:
                raise ValueError(
                    "Confirm that work is saved and the connected circuit can safely restart."
                )
            if not system_settings.control({"action": "status"}).get("available"):
                raise RuntimeError(
                    "Power controls require the available PA OS Linux system service."
                )
            stop_monitor()
        return system_settings.control(payload)
    finally:
        with lock:
            host_action_running = False


def create_workspace_backup():
    global backup_running
    with lock:
        if backup_running or host_action_running or job and job["state"] == "running":
            raise RuntimeError(
                "Wait for firmware, backup and system operations to finish."
            )
        backup_running = True
    try:
        return storage.create_backup(DATA)
    finally:
        with lock:
            backup_running = False


class Api(BaseHTTPRequestHandler):
    def send_bytes(self, status, payload, mime, filename=None, headers=()):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cache-Control", "no-store")
        if self.close_connection and self.protocol_version == "HTTP/1.1":
            self.send_header("Connection", "close")
        for name, value in headers:
            self.send_header(name, value)
        if filename:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
        self.end_headers()
        try:
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def json(self, payload, status=200):
        self.send_bytes(
            status, json.dumps(payload, allow_nan=False).encode(), "application/json"
        )

    def send_backup(self, path):
        with path.open("rb") as handle:
            self.send_response(200)
            self.send_header("Content-Type", "application/zip")
            self.send_header("Content-Length", str(os.fstat(handle.fileno()).st_size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Disposition", f'attachment; filename="{path.name}"'
            )
            self.end_headers()
            try:
                shutil.copyfileobj(handle, self.wfile, length=storage.BUFFER_SIZE)
            except (BrokenPipeError, ConnectionResetError):
                pass

    def local(self):
        host = self.headers.get("Host", "").split(":")[0]
        origin = self.headers.get("Origin")
        return host in ("localhost", "127.0.0.1") and (
            not origin or urlparse(origin).hostname in ("localhost", "127.0.0.1")
        )

    def source_draft(self, project_id, revision=None, kind=None):
        try:
            with database() as db:
                result = (
                    ide.diff(db, project_id, revision)
                    if kind == "diff"
                    else ide.draft(db, project_id, revision)
                )
            if kind == "export":
                return self.send_bytes(
                    200,
                    ide.archive_files(result["files"]),
                    "application/zip",
                    "pa-os-user-source.zip",
                )
            return self.json(result)
        except FileNotFoundError as error:
            return self.json({"error": str(error)}, 404)
        except (OSError, sqlite3.Error) as error:
            return self.json({"error": str(error)}, 503)

    def gateway_authorized(self):
        secret = gateway_events.operator_secret()
        if not secret or gateway_events.authorized(self.headers.get("Authorization", ""), secret):
            return True
        self.send_bytes(
            401, b'{"error":"Authenticate as the workspace operator."}', "application/json",
            headers=(("WWW-Authenticate", 'Basic realm="ParanodE"'),),
        )
        return False

    def project_events(self, project_id, mode):
        secret = gateway_events.operator_secret()
        if mode == "event-ticket":
            if not secret:
                return self.json({"ticket": None})
            with database() as db:
                project_core.ProjectRepository(db).get(project_id)
            return self.json({"ticket": gateway_events.issue_ticket(project_id, secret)})
        if mode == "event-stream":
            origin = self.headers.get("Origin")
            host = self.headers.get("Host")
            if (
                origin != f"http://{host}"
                or not gateway_events.valid_ticket(
                    project_id, secret, self.headers.get("Sec-WebSocket-Protocol", "")
                )
            ):
                return self.json({"error": "Invalid project event stream authorization."}, 403)
        parameters = parse_qs(urlparse(self.path).query, keep_blank_values=True)
        raw_after = parameters.get("after", ["0"])
        if (
            set(parameters) - {"after"}
            or len(raw_after) != 1
            or not re.fullmatch(r"[0-9]{1,18}", raw_after[0])
        ):
            return self.json({"error": "Choose a nonnegative event cursor."}, 400)
        batch = gateway_events.event_batch(database, project_id, int(raw_after[0]))
        if mode == "event-stream":
            return gateway_events.stream(self, database, project_id, batch)
        return self.json(batch)

    def kicad_viewer(self, project, identifier, mode):
        secret = gateway_events.operator_secret()
        scope = f"kicad-display:{project}:{identifier}"
        ticket = self.headers.get("Sec-WebSocket-Protocol", "")
        if not secret:
            return self.json({"error": "Configure workspace operator authentication."}, 403)
        if mode == "display-stream" and (
            self.headers.get("Origin") != f"http://{self.headers.get('Host')}"
            or not gateway_events.valid_ticket(scope, secret, ticket)
        ):
            return self.json({"error": "Invalid KiCad display authorization."}, 403)
        directory, info = native_app_sessions.session_record(
            DATA / "native-app-sessions", project, identifier
        )
        if mode == "display-status":
            return self.json({**info, "running": kicad_display.running(directory)})
        if mode == "display-ticket":
            if not kicad_display.running(directory):
                raise RuntimeError("The KiCad display is stopped.")
            return self.json({"ticket": gateway_events.issue_ticket(scope, secret)})
        with kicad_display.connect(directory) as transport:
            return kicad_display.relay(self, transport, ticket)

    def review_kicad_copy(self, project_id, identifier):
        if not gateway_events.operator_secret():
            return self.json({"error": "Configure workspace operator authentication."}, 403)
        with native_app_sessions.LOCK:
            directory, info = native_app_sessions.session_record(
                DATA / "native-app-sessions", project_id, identifier
            )
            if info["application"] != "kicad":
                raise ValueError("Choose a KiCad working copy.")
            if kicad_display.running(directory):
                raise project_core.Conflict("Save in KiCad and stop the editor before reviewing.")
            with database() as db:
                db.execute("BEGIN")
                projects = project_core.ProjectRepository(db)
                current = projects.get(project_id)
                compatible = info["source_semantic_hash"] == current.semantic_hash and (
                    info["source_revision"] == current.revision
                    or projects.workspace_only_since(current, info["source_revision"])
                )
            return self.json({
                "source_revision": info["source_revision"],
                "current_revision": current.revision,
                "source_compatible": compatible,
                "files": native_app_sessions.review_kicad_files(directory, info),
            })

    def do_GET(self):
        path = urlparse(self.path).path
        event_route = re.fullmatch(
            r"/api/engineering/projects/([a-f0-9]{32})/(events|event-ticket|event-stream)", path
        )
        viewer_route = re.fullmatch(
            r"/api/engineering/projects/([a-f0-9]{32})/native-working-copies/([a-f0-9]{32})/display-(status|ticket|stream)",
            path,
        )
        viewer_stream = bool(viewer_route and viewer_route[3] == "stream")
        streaming = viewer_stream or bool(event_route and event_route[2] == "event-stream")
        if streaming:
            self.protocol_version = "HTTP/1.1"
            self.close_connection = True
        if not self.local():
            return self.json({"error": "PA-OS runs on localhost."}, 403)
        if not streaming and not self.gateway_authorized():
            return
        if viewer_route:
            try:
                return self.kicad_viewer(viewer_route[1], viewer_route[2], "display-" + viewer_route[3])
            except FileNotFoundError as error:
                return self.json({"error": str(error)}, 404)
            except (RuntimeError, OSError) as error:
                return self.json({"error": str(error)}, 409)
        if match := re.fullmatch(
            r"/api/engineering/projects/([a-f0-9]{32})/native-working-copies/([a-f0-9]{32})/review",
            path,
        ):
            try:
                return self.review_kicad_copy(*match.groups())
            except FileNotFoundError as error:
                return self.json({"error": str(error)}, 404)
            except project_core.Conflict as error:
                return self.json({"error": str(error)}, 409)
            except (ValueError, OSError) as error:
                return self.json({"error": str(error)}, 400)
        if path.startswith("/native-viewer/"):
            try:
                root = kicad_display.viewer_root()
                candidate = (root / unquote(path.removeprefix("/native-viewer/"))).resolve()
                if (
                    candidate.suffix == ".js"
                    and any(candidate.is_relative_to(root / directory) for directory in ("core", "vendor"))
                    and candidate.is_file()
                ):
                    return self.send_bytes(200, candidate.read_bytes(), "text/javascript")
            except FileNotFoundError:
                pass
            return self.json({"error": "noVNC module not found."}, 404)
        if event_route:
            try:
                return self.project_events(*event_route.groups())
            except FileNotFoundError as error:
                return self.json({"error": str(error)}, 404)
        if match := re.fullmatch(DRAFT_ROUTE, path):
            return self.source_draft(match[1])
        if match := re.fullmatch(DRAFT_REVISION_ROUTE, path):
            return self.source_draft(
                match[1], int(match[2]), "diff" if match[3] else None
            )
        if match := re.fullmatch(DRAFT_ROUTE + "/export", path):
            return self.source_draft(match[1], kind="export")
        if path == "/api/system/status":
            return self.json(system_status.status(DATA))
        if path == "/api/storage":
            try:
                return self.json(storage.status(DATA))
            except OSError as error:
                return self.json({"error": str(error)}, 503)
        if match := re.fullmatch(r"/api/storage/backup/([^/]+)", path):
            try:
                return self.send_backup(storage.snapshot_path(DATA, match[1]))
            except (ValueError, FileNotFoundError):
                return self.json({"error": "Backup not found."}, 404)
        if path == "/api/engineering/tools":
            try:
                observed = ngspice_adapter.identify()
                return self.json(
                    {
                        "ngspice": {
                            "state": "available",
                            **observed,
                            "supported_analyses": ["op", "dc", "ac", "tran"],
                            "coverage": "ideal-RCL-independent-voltage-sources",
                        }
                    }
                )
            except (
                OSError,
                ValueError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                return self.json(
                    {"ngspice": {"state": "blocked", "reason": str(error)}}
                )
        if path == "/api/engineering/registry":
            with database() as db:
                return self.json(
                    {
                        "profiles": engineering_engine(db).registry,
                        "scope": "bundled-declared-contracts",
                        "physical_verified": False,
                    }
                )
        if path == "/api/catalog":
            with database() as db:
                return self.json(
                    {
                        **CATALOG,
                        "templates": [
                            *CATALOG["templates"],
                            *scenario_packages.catalog(db),
                        ],
                    }
                )
        if path == "/api/projects":
            return self.json(list_projects())
        if match := re.fullmatch(
            r"/api/engineering/projects/([a-f0-9]{32})", path
        ):
            try:
                with database() as db:
                    db.execute("BEGIN")
                    repository = project_core.ProjectRepository(db)
                    snapshot = repository.get(match[1])
                    return self.json(
                        {
                            "id": snapshot.id,
                            "revision": snapshot.revision,
                            "semantic_hash": snapshot.semantic_hash,
                            "model": snapshot.model,
                            "workspace": snapshot.workspace,
                        }
                    )
            except FileNotFoundError as error:
                return self.json({"error": str(error)}, 404)
        if match := re.fullmatch(r"/api/projects/([a-f0-9]{32})/history", path):
            return self.json(project_history(match[1]))
        if match := re.fullmatch(
            r"/api/engineering/projects/([a-f0-9]{32})/results/([a-f0-9]{32})", path
        ):
            try:
                with database() as db:
                    return self.json(engineering_engine(db).result(match[1], match[2]))
            except FileNotFoundError as error:
                return self.json({"error": str(error)}, 404)
        if path == "/api/ports":
            return self.json(ports())
        if path == "/api/devices":
            with database() as db:
                return self.json(devices.inventory(db))
        if path in ("/api/system/preferences", "/api/system/control"):
            try:
                return self.json(
                    workspace_preferences()
                    if path.endswith("preferences")
                    else system_settings.control({"action": "status"})
                )
            except (OSError, ValueError, RuntimeError) as error:
                return self.json({"error": str(error)}, 503)
        if path == "/api/job":
            with lock:
                return self.json(job)
        if path == "/api/monitor":
            with lock:
                return self.json(
                    {
                        "port": monitor["path"] if monitor else None,
                        "lines": list(lines),
                        "values": values,
                        "image": image,
                        "device": device,
                    }
                )
        if match := re.fullmatch(r"/api/artifact/([a-f0-9]{32})", path):
            folder = DATA / "artifacts"
            manifest = folder / f"{match[1]}.json"
            binary = folder / f"{match[1]}.bin"
            if manifest.is_file():
                checksum = json.loads(manifest.read_text(encoding="utf-8"))["images"][
                    "firmware.bin"
                ]["sha256"]
                if not re.fullmatch(r"[a-f0-9]{64}", checksum):
                    return self.json(
                        {
                            "error": "The stored firmware manifest contains an invalid checksum."
                        },
                        409,
                    )
                binary = folder / f"{checksum}.bin"
                if binary.is_file():
                    data = binary.read_bytes()
                    if sha256(data).hexdigest() != checksum:
                        return self.json(
                            {
                                "error": "The stored firmware failed its integrity check."
                            },
                            409,
                        )
                    return self.send_bytes(
                        200, data, "application/octet-stream", "firmware.bin"
                    )
            if binary.is_file():
                return self.send_bytes(
                    200, binary.read_bytes(), "application/octet-stream", "firmware.bin"
                )
        if match := re.fullmatch(r"/api/artifact/([a-f0-9]{32})/manifest", path):
            manifest = DATA / "artifacts" / f"{match[1]}.json"
            if manifest.is_file():
                return self.send_bytes(
                    200,
                    manifest.read_bytes(),
                    "application/json",
                    "firmware-manifest.json",
                )
        if match := re.fullmatch(r"/api/artifact/([a-f0-9]{32})/sbom", path):
            manifest = DATA / "artifacts" / f"{match[1]}.json"
            if manifest.is_file():
                document = build_inventory(
                    json.loads(manifest.read_text(encoding="utf-8"))
                )
                return self.send_bytes(
                    200,
                    json.dumps(document, indent=2).encode(),
                    "application/json",
                    "firmware.cdx.json",
                )
        if not path.startswith("/api/"):
            file = (SITE / unquote(path).lstrip("/")).resolve()
            if file.is_relative_to(SITE):
                if not file.is_file() and (path == "/" or not file.suffix):
                    file = SITE / "index.html"
                if file.is_file():
                    mime = mimetypes.guess_type(file)[0] or "application/octet-stream"
                    return self.send_bytes(200, file.read_bytes(), mime)
        return self.json(
            {"error": "Resource not found. Build the Angular UI with npm run build."},
            404,
        )

    def native_working_copy(self, project_id, identifier, action, payload):
        if not gateway_events.operator_secret():
            return self.json({"error": "Configure workspace operator authentication."}, 403)
        folder = DATA / "native-app-sessions"
        if action in ("display-start", "display-stop"):
            if payload:
                raise ValueError("Display lifecycle requests take no options.")
            directory, info = native_app_sessions.session_record(folder, project_id, identifier)
            if action == "display-start":
                kicad_display.start(directory)
            else:
                kicad_display.stop(directory)
            return self.json({**info, "running": kicad_display.running(directory)})
        if identifier:
            directory, info = native_app_sessions.session_record(folder, project_id, identifier)
            if kicad_display.running(directory):
                raise project_core.Conflict("Save in KiCad and stop the editor before committing or discarding.")
        if action == "discard":
            if payload:
                raise ValueError("Discard takes no options.")
            native_app_sessions.discard(folder, project_id, identifier)
            return self.json({"discarded": True})
        if action in ("commit", "commit-documents"):
            if set(payload) != {"expected_revision"} or type(payload["expected_revision"]) is not int:
                raise ValueError("Choose the current project revision before importing KiCad changes.")
            with database() as db:
                db.execute("BEGIN IMMEDIATE")
                engine = engineering_engine(db)
                snapshot = engine.projects.get(project_id)
                if snapshot.revision != payload["expected_revision"]:
                    raise project_core.Conflict("Project revision changed; reconcile the KiCad working copy.")
                source = snapshot
                if action == "commit-documents" and engine.projects.workspace_only_since(
                    snapshot, info["source_revision"]
                ):
                    source = engine.projects.get_revision(project_id, info["source_revision"])
                result_id, content = native_app_sessions.kicad_board_for_import(
                    folder, source, identifier
                )
                result = engine.command(project_id, {
                    "command": "CommitKiCadDocument" if action == "commit-documents" else "SynchronizeKiCadTracks",
                    "expected_revision": snapshot.revision,
                    "arguments": {"base_result_id": result_id, "board_content": content},
                })
            return self.json(result)
        if (
            set(payload) != {"expected_revision", "result_id"}
            or type(payload["expected_revision"]) is not int
            or not isinstance(payload["result_id"], str)
            or not re.fullmatch(r"[a-f0-9]{32}", payload["result_id"])
        ):
            raise ValueError("Choose the project revision and KiCad schematic result.")
        with database() as db:
            db.execute("BEGIN IMMEDIATE")
            engine = engineering_engine(db)
            snapshot = engine.projects.get(project_id)
            if snapshot.revision != payload["expected_revision"]:
                raise project_core.Conflict("Project revision changed; generate new KiCad documents.")
            result = engine.result(project_id, payload["result_id"])
            evidence = result["evidence"]
            if result["kind"] != "pcb" or evidence.get("scope") != "kicad-schematic-erc":
                raise ValueError("Generate the KiCad project and schematic before preparing a copy.")
            session = native_app_sessions.prepare(
                folder, snapshot, result, "kicad",
                [evidence["artifact"], *evidence["schematic_artifacts"]],
            )
        return self.json(session, 201)

    def do_POST(self):
        if not self.local():
            return self.json({"error": "PA-OS runs on localhost."}, 403)
        if not self.gateway_authorized():
            return
        try:
            path = urlparse(self.path).path
            draft_route = re.fullmatch(DRAFT_ROUTE, path)
            length = int(self.headers.get("Content-Length", "0"))
            limit = ide.MAX_REQUEST_BYTES if draft_route else 100_000
            if (
                self.headers.get_content_type() != "application/json"
                or not 1 <= length <= limit
            ):
                raise ValueError(f"Expected a JSON request up to {limit} bytes.")
            payload = json.loads(self.rfile.read(length))
            if not isinstance(payload, dict):
                raise ValueError("Expected a JSON object.")
            if match := re.fullmatch(
                r"/api/engineering/projects/([a-f0-9]{32})/native-working-copies(?:/([a-f0-9]{32})/(commit-documents|commit|discard|display-start|display-stop))?",
                path,
            ):
                with native_app_sessions.LOCK:
                    return self.native_working_copy(*match.groups(), payload)
            if match := re.fullmatch(
                r"/api/engineering/projects/([a-f0-9]{32})/commands", path
            ):
                with database() as db:
                    db.execute("BEGIN IMMEDIATE")
                    result = engineering_engine(db).command(match[1], payload)
                return self.json(result)
            if match := re.fullmatch(
                r"/api/engineering/projects/([a-f0-9]{32})/(validate|simulate|circuit|guided-build|spice|spice-netlist|pcb-export|pcb-drc|pcb-schematic|pcb-fabrication)",
                path,
            ):
                if set(payload) != {"expected_revision", "arguments"} or not isinstance(
                    payload["arguments"], dict
                ):
                    raise ValueError("Send expected_revision and operation arguments.")
                with database() as db:
                    engine = engineering_engine(db)
                    snapshot = engine.projects.get(match[1])
                    if (
                        type(payload["expected_revision"]) is not int
                        or snapshot.revision != payload["expected_revision"]
                    ):
                        raise project_core.Conflict(
                            "Project revision changed; reload before running this operation."
                        )
                    project = engine.projection(snapshot)
                if match[2] in (
                    "spice",
                    "spice-netlist",
                    "pcb-export",
                    "pcb-drc",
                    "pcb-schematic",
                    "pcb-fabrication",
                    "circuit",
                    "guided-build",
                ):
                    kind, evidence = engine.tool_evidence(
                        snapshot, match[2], payload["arguments"]
                    )
                elif match[2] == "validate":
                    if payload["arguments"]:
                        raise ValueError("Validation accepts no additional arguments.")
                    evidence, kind = validate(project), "validation"
                else:
                    if set(payload["arguments"]) != {"duration", "inputs"}:
                        raise ValueError("Simulation requires duration and inputs.")
                    evidence = simulate_project(
                        project,
                        payload["arguments"]["duration"],
                        payload["arguments"]["inputs"],
                    )
                    kind = "simulation"
                with database() as db:
                    db.execute("BEGIN IMMEDIATE")
                    result = engineering_engine(db).record_result(
                        snapshot.id,
                        snapshot.revision,
                        snapshot.semantic_hash,
                        kind,
                        evidence,
                    )
                return self.json(result)
            if path == "/api/system/preferences":
                return self.json(
                    system_settings.save_preferences(
                        DATA, payload, workspace_preferences()["firstBootComplete"]
                    )
                )
            if path == "/api/system/control":
                return self.json(host_action(payload))
            if path == "/api/display/preview":
                checks = validate(payload)
                with lock:
                    return self.json(
                        display.live_preview(
                            payload,
                            MODULES,
                            checks,
                            device,
                            sample_records,
                            bool(monitor),
                            devices.now(),
                        )
                    )
            if path == "/api/gps":
                checks = validate(payload)
                with lock:
                    matching = bool(
                        device
                        and checks["revisions"].get("topology")
                        == device.get("topology")
                    )
                    return self.json(
                        gps.status(
                            payload,
                            bool(monitor),
                            matching,
                            gps_observation,
                            devices.now(),
                        )
                    )
            if path in ("/api/gps/history", "/api/gps/replay"):
                checks = validate(payload)
                topology = checks["revisions"].get("topology")
                if not topology or "neo-6m" not in payload.get("modules", []):
                    raise ValueError(
                        "Select a valid project with a GPS receiver to export its history."
                    )
                with database() as db:
                    records = gps.history(db, topology)
                    if path == "/api/gps/replay":
                        if checks["errors"]:
                            raise ValueError(" ".join(checks["errors"]))
                        return self.json(
                            gps.replay(
                                list(reversed(records)),
                                payload.get("hardwareSettings", {}).get("neo-6m"),
                            )
                        )
                    return self.json(
                        {
                            "source": "runtime serial GPS observations",
                            "topology": topology,
                            "records": records,
                        }
                    )
            if draft_route:
                if set(payload) != {"expected_revision", "files"}:
                    raise ValueError(
                        "Send the expected source revision and a list of user files."
                    )
                try:
                    with database() as db:
                        updated = ide.save_draft(
                            db,
                            draft_route[1],
                            payload["expected_revision"],
                            payload["files"],
                        )
                    return self.json(updated)
                except ide.Conflict as error:
                    return self.json({"error": str(error)}, 409)
                except FileNotFoundError as error:
                    return self.json({"error": str(error)}, 404)
            if path == "/api/ide/scaffold":
                if payload.get("mode") not in ide_build.SCAFFOLDS:
                    raise ValueError("Choose a Hybrid or Expert scaffold.")
                return self.json(ide_build.SCAFFOLDS[payload["mode"]])
            if path in ("/api/ide/source", "/api/ide/source/export"):
                prepared, libraries = inspected_user_source(payload)
                files = [{**file, "readonly": True} for file in prepared["build_files"]]
                files.extend(
                    [
                        {
                            "path": "scenario.ir.json",
                            "content": json.dumps(prepared["plan"], indent=2),
                            "readonly": True,
                        },
                        {
                            "path": "libraries.lock.json",
                            "content": json.dumps(
                                prepared["dependency_lock"], indent=2
                            ),
                            "readonly": True,
                        },
                    ]
                )
                if path.endswith("/export"):
                    from io import BytesIO
                    from zipfile import ZipFile, ZIP_DEFLATED

                    buffer = BytesIO()
                    with ZipFile(buffer, "w", ZIP_DEFLATED) as archive:
                        for file in files:
                            archive.writestr(file["path"], file["content"])
                        if libraries:
                            for file in prepared["dependency_lock"]["files"]:
                                archive.write(
                                    libraries / file["path"], "lib/" + file["path"]
                                )
                    return self.send_bytes(
                        200,
                        buffer.getvalue(),
                        "application/zip",
                        "pa-os-user-firmware.zip",
                    )
                return self.json(
                    {
                        "revision": prepared["composition_sha256"],
                        "topology": prepared["topology"],
                        "scenario": prepared["revision"],
                        "source_identity": prepared["source_identity"],
                        "source_mode": prepared["source_mode"],
                        "files": files,
                    }
                )
            if path == "/api/ide/generated":
                return self.json(ide.inspect_generated(payload))
            if path == "/api/storage/backup":
                if payload:
                    raise ValueError("The backup request takes no options.")
                return self.json(create_workspace_backup(), 201)
            if path == "/api/projects/new":
                template = payload.get("template")
                if isinstance(template, str) and template.startswith("signed:"):
                    with database() as db:
                        return self.json(scenario_packages.instantiate(db, template))
                return self.json(new_project(template))
            if path == "/api/packages/scenario":
                with database() as db:
                    return self.json(
                        {
                            "id": scenario_packages.install(
                                db, payload, DATA / "scenario-keys"
                            )
                        },
                        201,
                    )
            if path == "/api/projects/save":
                return self.json(save_project(payload))
            if path == "/api/validate":
                return self.json(validate(payload))
            if path == "/api/wiring/reconnect":
                return self.json(
                    reconnect(
                        payload.get("project"),
                        payload.get("key"),
                        payload.get("gpio"),
                        payload.get("disconnect", False),
                    )
                )
            if path == "/api/commissioning":
                with lock:
                    return self.json(
                        commissioning_status(
                            payload.get("project"), payload.get("port")
                        )
                    )
            if path == "/api/commissioning/led":
                return self.json(
                    test_led(payload.get("project"), payload.get("port")), 202
                )
            if path == "/api/simulate":
                return self.json(
                    simulate_project(
                        payload.get("project"),
                        payload.get("duration"),
                        payload.get("inputs"),
                    )
                )
            if path == "/api/report":
                checks = validate(payload)
                return self.json(
                    {
                        "schema": 1,
                        "name": payload.get("name"),
                        "board": payload.get("board"),
                        "validation_scope": "Declared wiring only. Physical conditions are not measured.",
                        **checks,
                    }
                )
            if path == "/api/job":
                return self.json(start_job(payload), 202)
            if (
                path == "/api/job/cancel"
                and isinstance(payload, dict)
                and set(payload) == {"id"}
            ):
                return self.json(cancel_job(payload["id"]), 202)
            if path == "/api/monitor":
                if payload.get("port"):
                    start_monitor(payload["port"])
                else:
                    stop_monitor()
                return self.json({"ok": True})
            if path == "/api/source":
                files = ide.generated_files(firmware(payload))
                return self.send_bytes(
                    200,
                    ide.archive_files(files),
                    "application/zip",
                    "pa-os-firmware.zip",
                )
            self.json({"error": "Resource not found."}, 404)
        except project_core.Conflict as error:
            self.json({"error": str(error)}, 409)
        except FileNotFoundError as error:
            self.json({"error": str(error)}, 404)
        except (
            ValueError,
            RuntimeError,
            OSError,
            serial.SerialException,
            sqlite3.Error,
        ) as error:
            self.json({"error": str(error)}, 400)

    def log_request(self, code="-", size="-"):
        super().log_request(code, size)
        system_status.record_request(self.command, code)

    def log_message(self, template, *args):
        if args and "/api/monitor " not in args[0] and "/api/job " not in args[0]:
            super().log_message(template, *args)


def recover_interrupted_jobs():
    with database() as db:
        db.execute(
            """UPDATE deployment_attempts SET state = 'failed', finished = ?, detail = ?
                      WHERE state = 'running'""",
            (devices.now(), "Service stopped before runtime verification."),
        )
    if job and job["state"] == "failed":
        persist_last_job()


if __name__ == "__main__":
    if os.environ.get("PAOS_HOST_PROFILE") == "rpi3bplus":
        from .host_platform import enforce

        enforce()
    with storage.file_lock(
        DATA / ".service.lock", "This PA OS workspace is already open."
    ):
        job = load_last_job()
        recover_interrupted_jobs()
        publish_job_state()
        port = int(os.environ.get("PAOS_PORT", 8765))
        with ThreadingHTTPServer(("127.0.0.1", port), Api) as http:
            system_status.configure_logging(DATA)
            print(f"PA-OS workspace: http://127.0.0.1:{port}", flush=True)
            http.serve_forever()
