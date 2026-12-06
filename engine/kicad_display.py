"""Private Linux X11 and RFB processes for authenticated KiCad working copies."""

import atexit
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

from .native_app_sessions import policy_limit

CAPACITY = policy_limit("PAOS_KICAD_MAX_DISPLAYS", 4)
SESSIONS = {}
LOCK = threading.Lock()


def viewer_root():
    root = Path(os.environ.get("PAOS_NOVNC_ROOT", "/usr/share/novnc")).resolve()
    if not (root / "core/rfb.js").is_file():
        raise FileNotFoundError("Install noVNC on the gateway host.")
    return root


def providers():
    if sys.platform != "linux":
        raise RuntimeError("KiCad display sessions require Linux.")
    commands = {}
    for name in ("Xvfb", "xauth", "x11vnc", "pcbnew"):
        command = shutil.which(name)
        if command is None:
            raise RuntimeError(f"Install {name} on the Linux gateway host.")
        commands[name] = command
    viewer_root()
    return commands


class Display:
    def __init__(self, folder):
        self.folder = folder
        self.runtime = tempfile.TemporaryDirectory(prefix="paos-x11-")
        self.root = Path(self.runtime.name)
        self.socket = self.root / "rfb"
        self.processes = []
        self.connected = False
        self.closed = threading.Event()

    def launch(self, commands):
        display_number = str(100 + secrets.randbelow(600))
        display = ":" + display_number
        authority = self.root / "Xauthority"
        home = self.folder / ".editor-home"
        home.mkdir(mode=0o700, exist_ok=True)
        env = {"HOME": str(home), "DISPLAY": display, "XAUTHORITY": str(authority),
               "PATH": os.defpath, "LANG": "C.UTF-8"}
        subprocess.run(
            [commands["xauth"], "-q", "-f", authority, "add", display,
             "MIT-MAGIC-COOKIE-1", secrets.token_hex(16)],
            env=env, check=True, timeout=5, capture_output=True,
        )
        with (self.folder / "display.log").open("wb") as log:
            reader, writer = os.pipe()
            try:
                self.spawn(
                    [commands["Xvfb"], display, "-displayfd", str(writer),
                     "-screen", "0", "1440x1000x24", "-nolisten", "tcp", "-auth", authority],
                    env, log, pass_fds=(writer,),
                )
            finally:
                os.close(writer)
            try:
                if not select.select([reader], [], [], 10)[0] or os.read(reader, 32).strip() != display_number.encode():
                    raise RuntimeError("The isolated X11 display did not start. See display.log.")
            finally:
                os.close(reader)
            rfb = self.spawn(
                [commands["x11vnc"], "-display", display, "-auth", authority, "-forever",
                 "-unixsockonly", self.socket, "-rfbport", "0", "-nopw", "-noremote",
                 "-nosel", "-noxdamage"],
                env, log,
            )
            deadline = time.monotonic() + 10
            while not self.socket.is_socket():
                if rfb.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("The private KiCad display socket did not start. See display.log.")
                time.sleep(0.05)
            if manager := shutil.which("openbox"):
                self.spawn([manager], env, log)
            self.spawn([commands["pcbnew"], self.folder / "project.kicad_pcb"], env, log)

    def spawn(self, command, env, log, **kwargs):
        process = subprocess.Popen(
            command, cwd=self.folder, env=env, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT, start_new_session=True, **kwargs,
        )
        self.processes.append(process)
        return process

    def close(self):
        self.closed.set()
        for sig in (signal.SIGTERM, signal.SIGKILL):
            for process in reversed(self.processes):
                if process.poll() is None:
                    try:
                        os.killpg(process.pid, sig)
                    except ProcessLookupError:
                        pass
            for process in self.processes:
                try:
                    process.wait(timeout=1)
                except subprocess.TimeoutExpired:
                    pass
        self.runtime.cleanup()

    def supervise(self):
        try:
            while not self.closed.wait(0.25):
                if any(process.poll() is not None for process in self.processes):
                    break
        finally:
            with LOCK:
                if SESSIONS.get(self.folder) is self:
                    SESSIONS.pop(self.folder)
                    self.close()


def start(folder):
    with LOCK:
        if folder in SESSIONS:
            return
        if len(SESSIONS) >= CAPACITY:
            raise RuntimeError("KiCad display capacity reached.")
        commands = providers()
        display = Display(folder)
        try:
            display.launch(commands)
        except BaseException as error:
            display.close()
            if isinstance(error, (OSError, subprocess.SubprocessError)):
                raise RuntimeError("The Linux KiCad provider failed to launch.") from error
            raise
        SESSIONS[folder] = display
        threading.Thread(target=display.supervise, daemon=True).start()


def stop(folder):
    with LOCK:
        if display := SESSIONS.pop(folder, None):
            display.close()


def running(folder):
    with LOCK:
        return folder in SESSIONS


@contextmanager
def connect(folder):
    with LOCK:
        display = SESSIONS.get(folder)
        if display is None or display.connected:
            raise RuntimeError("The KiCad display is stopped or already has an active viewer.")
        display.connected = True
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as transport:
            transport.settimeout(2)
            transport.connect(str(display.socket))
            yield transport
    finally:
        with LOCK:
            display.connected = False


@atexit.register
def shutdown():
    for folder in list(SESSIONS):
        stop(folder)


def relay(handler, transport, ticket):
    from websockets.datastructures import Headers
    from websockets.frames import Opcode
    from websockets.http11 import Request
    from websockets.protocol import State
    from websockets.server import ServerProtocol

    protocol = ServerProtocol(subprotocols=[ticket], max_size=1024 * 1024)
    response = protocol.accept(Request(handler.path, Headers(handler.headers.raw_items())))
    protocol.send_response(response)
    handler.connection.settimeout(2)

    def flush():
        for data in protocol.data_to_send():
            if data:
                handler.connection.sendall(data)

    try:
        flush()
        handler.log_request(response.status_code)
        while protocol.state is State.OPEN:
            ready = select.select([handler.connection, transport], [], [], 1)[0]
            if handler.connection in ready:
                data = handler.rfile.read1(65536)
                if not data:
                    break
                protocol.receive_data(data)
                for frame in protocol.events_received():
                    if frame.opcode is Opcode.TEXT:
                        protocol.send_close(1003, "Binary RFB required")
                        break
                    if frame.opcode in (Opcode.BINARY, Opcode.CONT):
                        transport.sendall(frame.data)
                flush()
            if transport in ready and protocol.state is State.OPEN:
                data = transport.recv(65536)
                if not data:
                    break
                protocol.send_binary(data)
                flush()
        if protocol.state is State.OPEN:
            protocol.send_close(1000)
            flush()
    except OSError:
        # Either end may disconnect independently of the display lifecycle.
        pass
