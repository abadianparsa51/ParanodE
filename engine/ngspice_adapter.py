"""Bounded process adapters for the ngspice console and shared library."""

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

SLOTS = threading.BoundedSemaphore(1)
MAX_OUTPUT = 32 * 1024 * 1024


def executable():
    configured = os.environ.get("PARANODE_NGSPICE")
    candidate = configured or shutil.which("ngspice") or shutil.which("ngspice_con")
    if not candidate:
        raise RuntimeError(
            "BLOCKED: ngspice console is not installed/configured on this execution host."
        )
    path = Path(candidate)
    if configured and not path.is_absolute():
        raise ValueError("PARANODE_NGSPICE must name an absolute executable path.")
    if not path.is_file():
        raise RuntimeError("BLOCKED: configured ngspice executable is unavailable.")
    return path.resolve()


def identify():
    path = executable()
    result = subprocess.run(
        [str(path), "--version"],
        capture_output=True,
        timeout=5,
        text=True,
        encoding="utf-8",
        errors="replace",
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    match = re.search(r"ngspice-(\d+)", result.stdout + result.stderr)
    if result.returncode or not match:
        raise RuntimeError(
            "The configured executable did not identify itself as ngspice."
        )
    return {
        "name": "ngspice",
        "version": match[1],
        "executable_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "platform": os.name,
        "binary_path": str(path),
    }


def execute(netlist, cancel=None, timeout=20, *, backend="console"):
    """Accept generated model text only; browser requests never choose commands/files."""
    if not SLOTS.acquire(blocking=False):
        raise RuntimeError(
            "Another electrical simulation is running; retry after it finishes."
        )
    try:
        if cancel is not None and cancel.is_set():
            raise RuntimeError("Electrical simulation cancelled.")
        if backend == "console":
            identity = identify()
        elif backend == "shared":
            configured = os.environ.get("PARANODE_LIBNGSPICE")
            library = Path(configured or "")
            if not configured or not library.is_absolute() or not library.is_file():
                raise RuntimeError(
                    "BLOCKED: configure an installed absolute PARANODE_LIBNGSPICE library."
                )
            library = library.resolve()
            identity = {
                "name": "libngspice",
                "library_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
                "platform": os.name,
                "binary_path": str(library),
            }
        else:
            raise ValueError("Unsupported ngspice backend.")
        with tempfile.TemporaryDirectory(prefix="paranode-spice-") as directory:
            folder = Path(directory)
            source = folder / "circuit.cir"
            raw = folder / "result.raw"
            log = folder / "run.log"
            console = folder / "console.log"
            source.write_text(netlist, encoding="ascii")
            if backend == "console":
                command = [
                    identity["binary_path"],
                    "-n",
                    "-b",
                    "-r",
                    str(raw),
                    "-o",
                    str(log),
                    str(source),
                ]
            else:
                command = [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("ngspice_worker.py")),
                    identity["binary_path"],
                ]
            started = time.monotonic()
            with console.open("wb") as output:
                process = subprocess.Popen(
                    command,
                    cwd=folder,
                    stdin=subprocess.DEVNULL,
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    env={**os.environ, "OMP_NUM_THREADS": "1", "LC_ALL": "C"},
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                try:
                    while process.poll() is None:
                        if cancel is not None and cancel.is_set():
                            raise RuntimeError("Electrical simulation cancelled.")
                        if time.monotonic() - started > timeout:
                            raise RuntimeError(
                                "Electrical simulation exceeded its execution time limit."
                            )
                        if (
                            sum(
                                file.stat().st_size
                                for file in (raw, log, console)
                                if file.exists()
                            )
                            > MAX_OUTPUT
                        ):
                            raise RuntimeError(
                                "Electrical simulation exceeded its output quota."
                            )
                        time.sleep(0.025)
                finally:
                    if process.poll() is None:
                        process.kill()
                        process.wait(timeout=5)
            if (
                sum(
                    file.stat().st_size for file in (raw, log, console) if file.exists()
                )
                > MAX_OUTPUT
            ):
                raise RuntimeError("Electrical simulation exceeded its output quota.")
            report = log if log.exists() else console
            with report.open("rb") as stream:
                stream.seek(max(0, report.stat().st_size - 12000))
                detail = stream.read().decode("utf-8", errors="replace")
            if process.returncode:
                raise RuntimeError("ngspice failed: " + detail)
            if backend == "shared":
                with console.open("rb") as stream:
                    banner = stream.read(16384).decode("utf-8", errors="replace")
                match = re.search(
                    r"ngspice[- ](\d+)(?:[.](\d+))?", banner, re.IGNORECASE
                )
                if not match:
                    raise RuntimeError(
                        "The configured shared library did not report an ngspice version."
                    )
                identity["version"] = match[0].split()[-1].removeprefix("ngspice-")
            if not raw.is_file() or raw.stat().st_size > MAX_OUTPUT:
                raise RuntimeError("ngspice returned no bounded raw result.")
            return {
                "tool": identity,
                "raw": raw.read_text(encoding="ascii"),
                "log": detail,
                "elapsed_seconds": time.monotonic() - started,
            }
    finally:
        SLOTS.release()
