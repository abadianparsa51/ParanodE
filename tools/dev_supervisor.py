"""Local, bounded restart supervisor; no inference requests of its own."""

import argparse, os, sys, time, subprocess, traceback
from pathlib import Path
import dev_controller as c


def supervise(retry_checks=None):
    if os.environ.get("PARANODE_CONTROLLER_CHILD"):
        raise RuntimeError("Nested controller forbidden")
    if c.record_alive(c.read(c.STATE_DIR / "state.json", {}).get("supervisor")):
        print("Existing supervisor is already running", flush=True)
        return 0
    c.STATE_DIR.mkdir(parents=True, exist_ok=True)
    with c.file_lock(c.STATE_DIR / "supervisor.lock", "Supervisor already running"):
        state = c.read(c.STATE_DIR / "state.json", {})
        if c.record_alive(state.get("controller")):
            print("Existing controller is already running", flush=True)
            return 0
        with c.file_lock(c.STATE_DIR / "controller.lock", "Controller already running"):
            identity = c.process_identity(os.getpid())
            if identity is None:
                raise RuntimeError("Cannot establish supervisor process ownership")
            state = c.initialize()
            state["supervisor"] = {"pid": os.getpid(), "identity": identity}
            c.save(state)
        c.STOP.unlink(missing_ok=True)
        env = dict(os.environ, PARANODE_SUPERVISED="1", PYTHONUNBUFFERED="1")
        print(f'Supervisor running. Log: {c.STATE_DIR / "supervisor.log"}', flush=True)
        crashes = 0
        command = [sys.executable, "-u", str(Path(c.__file__)), "run"]
        if retry_checks:
            command.extend(["--retry-checks", retry_checks])
        while not c.STOP.exists():
            with (c.STATE_DIR / "supervisor.log").open("a", encoding="utf-8") as log:
                log.write(f"{c.now()} controller launch\n")
                log.flush()
                child = subprocess.Popen(
                    command, cwd=c.ROOT, env=env, stdout=log, stderr=subprocess.STDOUT
                )
                try:
                    while child.poll() is None:
                        time.sleep(1)
                except KeyboardInterrupt:
                    c.STOP.write_text(c.now())
                    child.wait(timeout=60)
                    return 0
                code = child.returncode
                log.write(f"{c.now()} controller exit={code}\n")
            if code == 0 or c.STOP.exists() or retry_checks:
                return code
            crashes += 1
            if crashes >= 3:
                print(
                    "Supervisor stopped after three crashes; inspect supervisor.log",
                    flush=True,
                )
                return code
            print(
                f"Controller crashed; retry {crashes}/3 in 60 seconds. See supervisor.log",
                flush=True,
            )
            if not c.wait_until(time.time() + 60):
                return 0
        return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry-checks")
    args = parser.parse_args()
    try:
        sys.exit(supervise(args.retry_checks))
    except Exception:
        traceback.print_exc()
        sys.exit(1)
