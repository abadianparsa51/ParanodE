"""Workspace launcher for the web migration tools and native desktop."""

import argparse
from collections import deque
import errno
from http.client import HTTPConnection, HTTPException
import json
import os
from pathlib import Path
import platform
import shutil
import shlex
import socket
import subprocess
import sys
import venv
from html.parser import HTMLParser
from urllib.parse import urlsplit

import dev_controller as controller

ROOT = controller.ROOT
WORK = controller.STATE_DIR
ENVIRONMENT = ROOT / ".venv312"
PYTHON = ENVIRONMENT / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
APPLICATIONS = {
    "web": ["-m", "engine.server"],
    "native": [
        "-m",
        "native.main",
        "--data",
        os.environ.get("PAOS_DATA", str(ROOT / ".work")),
    ],
}
CHECKPOINT = ROOT / ".development/HANDOFF.md"


class EntrypointAssets(HTMLParser):
    def __init__(self):
        super().__init__()
        self.assets = []

    def handle_starttag(self, tag, attributes):
        attributes = dict(attributes)
        if tag == "script" and attributes.get("src"):
            self.assets.append(attributes["src"])
        elif tag == "link" and attributes.get("rel") == "stylesheet":
            self.assets.append(attributes["href"])


def run(arguments, **kwargs):
    subprocess.run(arguments, cwd=ROOT, check=True, **kwargs)


def require_python():
    if not PYTHON.is_file():
        raise RuntimeError(
            "Project Python environment is missing. Run ./paranode setup."
        )
    run(
        [
            str(PYTHON),
            "-c",
            "import sys; assert sys.version_info[:2] == (3, 12), sys.version",
        ]
    )


def web_dependencies_current():
    expected = controller.read(ROOT / "package-lock.json")["packages"]
    try:
        installed = controller.read(ROOT / "node_modules/.package-lock.json", {}).get(
            "packages", {}
        )
    except ValueError:
        return False
    for name, package in expected.items():
        if not name or (package.get("optional") and name not in installed):
            continue
        local = installed.get(name, {})
        if any(
            local.get(field) != package.get(field) for field in ("version", "integrity")
        ):
            return False
        if not (ROOT / name / "package.json").is_file():
            return False
    return bool(installed) and installed.keys() <= expected.keys()


def setup():
    if sys.version_info[:2] != (3, 12):
        raise RuntimeError("Set PARANODE_BOOTSTRAP_PYTHON to a Python 3.12 executable.")
    npm = controller.npm_command()
    WORK.mkdir(parents=True, exist_ok=True)
    with controller.file_lock(WORK / "setup.lock", "Setup is already running"):
        if not PYTHON.is_file():
            if ENVIRONMENT.exists():
                raise RuntimeError(f"Existing environment needs repair: {ENVIRONMENT}")
            venv.EnvBuilder(with_pip=True).create(ENVIRONMENT)
        require_python()
        pip_install = [
            str(PYTHON),
            "-m",
            "pip",
            "install",
            "--retries",
            "3",
            "-c",
            "tools/requirements-development.lock",
        ]
        run([*pip_install, "-r", "requirements.txt"])
        if web_dependencies_current():
            print("Node dependencies match package-lock.json.", flush=True)
        else:
            run([*npm, "ci"])
        run([*npm, "run", "build"])
        run(
            [
                *pip_install,
                "-r",
                "requirements.txt",
                "-r",
                "native/requirements.txt",
                "-r",
                "native/requirements-extensions.txt",
            ]
        )
        run([str(PYTHON), "-m", "pip", "check"])


def check_web_build():
    site = ROOT / "dist/pa-os/browser"
    parser = EntrypointAssets()
    try:
        parser.feed((site / "index.html").read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise RuntimeError("Web build missing. Run npm run build.") from error
    if not any(urlsplit(asset).path.endswith(".js") for asset in parser.assets):
        raise RuntimeError("Web build has no JavaScript entrypoint. Run npm run build.")
    for asset in parser.assets:
        url = urlsplit(asset)
        if (
            not url.netloc
            and not url.scheme
            and not (site / url.path.lstrip("/")).is_file()
        ):
            raise RuntimeError(f"Web build asset missing: {asset}. Run npm run build.")


def check_port():
    port = int(os.environ.get("PAOS_PORT", "8765"))
    if not 1 <= port <= 65535:
        raise ValueError("PAOS_PORT must be between 1 and 65535.")
    with socket.socket() as listener:
        if os.name == "nt":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", port))
        except OSError as error:
            if error.errno in (errno.EADDRINUSE, 10048):
                return verify_web_listener(port)
            raise RuntimeError(
                f"Cannot bind 127.0.0.1:{port}: {error}. Check ./paranode status."
            ) from error


def verify_web_listener(port):
    endpoint = f"127.0.0.1:{port}"
    lsof = shutil.which("lsof")
    if not lsof:
        raise RuntimeError(
            f"{endpoint} is occupied and listener ownership could not be verified."
        )

    def listener_pids():
        result = subprocess.run(
            [lsof, "-nP", f"-iTCP@{endpoint}", "-sTCP:LISTEN", "-Fp"],
            capture_output=True,
            text=True,
            timeout=3,
        )
        return {
            int(line[1:])
            for line in result.stdout.splitlines()
            if line.startswith("p") and line[1:].isdigit()
        }

    pids = listener_pids()
    if len(pids) != 1:
        raise RuntimeError(
            f"{endpoint} is occupied and has no uniquely verified listener."
        )
    pid = pids.pop()
    identity = controller.process_identity(pid)
    cwd = subprocess.run(
        [lsof, "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
        capture_output=True,
        text=True,
        timeout=3,
    )
    command = subprocess.run(
        ["ps", "-ww", "-p", str(pid), "-o", "command="],
        capture_output=True,
        text=True,
        timeout=3,
    )
    args = shlex.split(command.stdout)
    if (
        not identity
        or command.returncode
        or f"n{ROOT}" not in cwd.stdout.splitlines()
        or args[-2:] != APPLICATIONS["web"]
        or not args
        or not Path(args[0]).name.lower().startswith("python")
    ):
        raise RuntimeError(
            f"{endpoint} is occupied by PID {pid}; ParanodE workspace ownership is unverified."
        )

    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", "/api/system/status")
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f"HTTP {response.status}")
        status = json.loads(response.read(256 * 1024))
        if (
            not isinstance(status, dict)
            or type(status.get("service_uptime_seconds")) is not int
        ):
            raise RuntimeError("Unexpected system status response")
        connection.request("GET", "/")
        response = connection.getresponse()
        if (
            response.status != 200
            or response.read(1024 * 1024)
            != (ROOT / "dist/pa-os/browser/index.html").read_bytes()
        ):
            raise RuntimeError("Served entry point differs from this workspace build")
    except (HTTPException, OSError, ValueError, RuntimeError) as error:
        raise RuntimeError(
            f"ParanodE PID {pid} on {endpoint} failed its health check: {error}"
        ) from error
    finally:
        connection.close()
    if controller.process_identity(pid) != identity or listener_pids() != {pid}:
        raise RuntimeError(f"{endpoint} changed ownership during verification.")
    return f"healthy ParanodE at http://{endpoint}/ (PID {pid})"


def doctor():
    failures = 0

    def check(label, probe):
        nonlocal failures
        try:
            value = probe()
            print(f"OK {label}" + (f" ({value})" if value else ""), flush=True)
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
            print(f"FAIL {label}: {error}", flush=True)
            failures += 1

    check("Python environment", require_python)
    check("Python packages", lambda: run([str(PYTHON), "-m", "pip", "check"]))
    check(
        "Qt, serial, PlatformIO, MQTT and WASM imports",
        lambda: run(
            [
                str(PYTHON),
                "-c",
                "import PySide6.QtQuick, serial, platformio, paho.mqtt.client, wasmtime",
            ]
        ),
    )
    check("Python and Node architecture", check_architecture)
    for name in ("npm", "git", "codex"):
        check(name, lambda name=name: tool(name))
    environment = controller.environment()
    for name, key in (
        ("ngspice", "PARANODE_NGSPICE"),
        ("kicad-cli", "PARANODE_KICAD"),
        ("mosquitto", "PAOS_TEST_MOSQUITTO"),
    ):
        check(name, lambda name=name, key=key: tool(name, environment.get(key)))
    check("Web build", check_web_build)
    check("Web port", check_port)
    return int(bool(failures))


def tool(name, override=None):
    executable = shutil.which(override or name)
    if not executable:
        raise RuntimeError(f"Install {name} or configure its executable path.")
    if name == "kicad-cli":
        result = subprocess.run(
            [executable, "version"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return f"{executable}, version {result.stdout.strip()}"
    return executable


def normalize_architecture(arch):
    return {"arm64": "aarch64", "x64": "x86_64", "amd64": "x86_64"}.get(arch, arch)


def check_architecture():
    host = platform.machine().lower()
    if sys.platform == "darwin":
        arm = subprocess.run(
            ["sysctl", "-n", "hw.optional.arm64"], capture_output=True, text=True
        )
        if arm.stdout.strip() == "1":
            host = "arm64"
    binaries = (
        subprocess.check_output(
            [str(PYTHON), "-c", "import platform; print(platform.machine())"], text=True
        ).strip(),
        subprocess.check_output(
            [tool("node"), "-p", "process.arch"], text=True
        ).strip(),
    )
    if any(
        normalize_architecture(value.lower()) != normalize_architecture(host)
        for value in binaries
    ):
        raise RuntimeError(
            f"Host {host}, Python {binaries[0]}, Node {binaries[1]}. Select matching binaries."
        )
    return host


def launch(name):
    require_python()
    if name == "web":
        check_web_build()
        if existing := check_port():
            print(existing)
            return 0
    WORK.mkdir(parents=True, exist_ok=True)
    file = WORK / f"{name}.json"
    with controller.file_lock(
        WORK / f"{name}.lock", f"{name} already launched in this workspace"
    ):
        if controller.record_alive(controller.read(file)):
            raise RuntimeError(
                f"A previously launched {name} process is still running."
            )
        if name == "web":
            if existing := check_port():
                print(existing)
                return 0
        environment = dict(os.environ)
        configured = controller.environment()
        for key in ("PARANODE_NGSPICE", "PARANODE_KICAD"):
            value = configured.get(key)
            if value:
                environment[key] = value
        with (WORK / f"{name}.log").open("a", encoding="utf-8") as log:
            process = subprocess.Popen(
                [str(PYTHON), *APPLICATIONS[name]],
                cwd=ROOT,
                env=environment,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
            try:
                identity = controller.process_identity(process.pid)
                if identity is None:
                    if process.poll() is not None:
                        return process.returncode
                    raise RuntimeError(f"Cannot establish {name} process ownership.")
                controller.write(file, {"pid": process.pid, "identity": identity})
                print(f"{name} PID {process.pid}. Log: {log.name}", flush=True)
                result = process.wait()
                return result if result >= 0 else 128 - result
            finally:
                if process.poll() is None:
                    process.terminate()
                    process.wait(timeout=15)
                file.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "setup",
            "doctor",
            *APPLICATIONS,
            "test",
            "status",
            "develop",
            "stop",
            "logs",
            "checkpoint",
        ],
    )
    parser.add_argument("test_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if args.test_args and command not in ("test", "develop"):
        parser.error("Additional arguments are supported by test and develop.")
    if command == "setup":
        setup()
    elif command == "doctor":
        return doctor()
    elif command in APPLICATIONS:
        return launch(command)
    elif command == "test":
        require_python()
        run(
            [
                str(PYTHON),
                "-m",
                "unittest",
                *(args.test_args or ["discover", "-s", "tests"]),
            ],
            env=controller.environment(),
        )
    elif command == "develop":
        require_python()
        os.execv(
            str(PYTHON),
            [str(PYTHON), str(ROOT / "tools/dev_supervisor.py"), *args.test_args],
        )
    elif command in ("status", "stop"):
        failed = False
        for name in APPLICATIONS:
            record = controller.read(WORK / f"{name}.json")
            if command == "status":
                state = (
                    "live"
                    if controller.record_alive(record)
                    else ("stale" if record else "untracked")
                )
                if name == "web":
                    try:
                        state = check_port() or state
                    except (
                        OSError,
                        RuntimeError,
                        ValueError,
                        subprocess.SubprocessError,
                    ) as error:
                        state = str(error)
                print(f"{name}: {state}", flush=True)
            elif not controller.terminate_recorded(record):
                print(f"{name} did not exit after the stop request", file=sys.stderr)
                failed = True
        controller.main([command])
        return int(failed)
    elif command == "logs":
        for path in (
            WORK / "supervisor.log",
            *(WORK / f"{name}.log" for name in APPLICATIONS),
        ):
            if path.is_file():
                print(path)
                with path.open(encoding="utf-8", errors="replace") as log:
                    print("".join(deque(log, maxlen=25)), end="")
    elif command == "checkpoint":
        print(CHECKPOINT.read_text(encoding="utf-8"), end="")
        revision = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        )
        print(f"\nCurrent Git commit — `{revision.strip()}`")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as error:
        print(error, file=sys.stderr)
        sys.exit(error.returncode if error.returncode > 0 else 128 - error.returncode)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    except KeyboardInterrupt:
        sys.exit(130)
