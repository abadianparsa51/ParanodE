"""Run approved tool argument vectors with bounded logs and process-tree cancellation."""

from contextlib import contextmanager
import os
import queue
import signal
import subprocess
import threading
import time
from pathlib import Path


class Cancelled(RuntimeError):
    pass


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise Cancelled("Engineering job cancelled.")


def stop_tree(process):
    if os.name == "nt":
        taskkill = Path(os.environ["SystemRoot"]) / "System32" / "taskkill.exe"
        try:
            subprocess.run(
                [str(taskkill), "/PID", str(process.pid), "/T", "/F"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        finally:
            if process.poll() is None:
                process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


@contextmanager
def process_tree(process):
    try:
        yield
    finally:
        # The reader owns stdout. Popen's context manager would perform an
        # unbounded stream close here if a rogue descendant inherited the pipe.
        process.wait(timeout=5)


def run(argv, log, *, cwd=None, env=None, cancel=None, timeout=120):
    check_cancel(cancel)
    lines = queue.Queue(maxsize=32)
    closed = threading.Event()

    def read_output(stream):
        try:
            for line in iter(lambda: stream.readline(4096), ""):
                while not closed.is_set():
                    try:
                        lines.put(line, timeout=0.05)
                        break
                    except queue.Full:
                        continue
                if closed.is_set():
                    break
        finally:
            stream.close()
            while not closed.is_set():
                try:
                    lines.put(None, timeout=0.05)
                    break
                except queue.Full:
                    continue

    process = subprocess.Popen(
        argv,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        start_new_session=os.name != "nt",
    )
    with process_tree(process):
        threading.Thread(
            target=read_output, args=(process.stdout,), daemon=True
        ).start()
        deadline = time.monotonic() + timeout
        ended = False
        try:
            while True:
                check_cancel(cancel)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise RuntimeError(
                        f"{Path(argv[0]).name} timed out after {timeout} seconds."
                    )
                if ended:
                    status = process.poll()
                    if status is not None:
                        return status
                    closed.wait(min(0.05, remaining))
                    continue
                try:
                    line = lines.get(timeout=min(0.05, remaining))
                except queue.Empty:
                    continue
                if line is None:
                    ended = True
                else:
                    log(line.rstrip("\r\n"))
        except BaseException:
            stop_tree(process)
            raise
        finally:
            closed.set()
