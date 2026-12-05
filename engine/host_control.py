"""Root-owned, peer-authenticated Linux host controls for the PA OS kiosk.

Run only through pa-os-system.service. The HTTP Core remains unprivileged.
"""

import ipaddress
import json
import math
import os
from pathlib import Path
import re
import socket
import stat
import subprocess
import tempfile
import threading
import time
import uuid

SOCKET_PATH = "/run/pa-os-system/control.sock"
STATE_PATH = "/var/lib/pa-os-system"
TRANSFORMS = (
    "normal",
    "90",
    "180",
    "270",
    "flipped",
    "flipped-90",
    "flipped-180",
    "flipped-270",
)
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def authorize_peer(uid, allowed_uid):
    require(
        type(uid) is int and uid in (0, allowed_uid),
        "Unauthorized system-control peer.",
    )


def terse(line):
    result, text, escaped = [], "", False
    for char in line:
        if escaped:
            text += char
            escaped = False
        elif char == "\\":
            escaped = True
        elif char == ":":
            result.append(text)
            text = ""
        else:
            text += char
    if escaped:
        text += "\\"
    return [*result, text]


def parse_displays(text):
    outputs, current = [], None
    for line in text.splitlines():
        if header := re.fullmatch(
            r'([A-Za-z0-9][A-Za-z0-9_.-]{0,63}) "([^\r\n]{0,256})"', line
        ):
            current = {
                "name": header[1],
                "description": header[2],
                "enabled": False,
                "modes": [],
                "scale": 1.0,
                "transform": "normal",
            }
            outputs.append(current)
        elif current:
            stripped = line.strip()
            if stripped.startswith("Enabled: "):
                current["enabled"] = stripped == "Enabled: yes"
            elif stripped.startswith("Scale: "):
                current["scale"] = float(stripped.split(": ", 1)[1])
            elif stripped.startswith("Transform: "):
                current["transform"] = stripped.split(": ", 1)[1]
            elif mode := re.fullmatch(
                r"(\d+)x(\d+) px(?:, ([0-9.]+) Hz)?(?: \(([^)]+)\))?", stripped
            ):
                if len(current["modes"]) < 128:
                    current["modes"].append(
                        {
                            "width": int(mode[1]),
                            "height": int(mode[2]),
                            "refresh": round(float(mode[3] or 0) * 1000),
                            "current": "current" in (mode[4] or ""),
                            "preferred": "preferred" in (mode[4] or ""),
                        }
                    )
    return outputs[:8]


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(dir=path.parent, prefix=".paos-")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, sort_keys=True, allow_nan=False)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def wifi_profile(interface, ssid, security, password):
    """Send secrets over the local D-Bus API rather than process arguments or logs."""
    import dbus

    bus = dbus.SystemBus()
    settings = dbus.Interface(
        bus.get_object(
            "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager/Settings"
        ),
        "org.freedesktop.NetworkManager.Settings",
    )
    identifier = str(
        uuid.uuid5(
            uuid.NAMESPACE_URL, "pa-os-wifi:" + interface + ":" + ssid + ":" + security
        )
    )
    existing, previous = None, None
    try:
        path = settings.GetConnectionByUuid(identifier)
        existing = dbus.Interface(
            bus.get_object("org.freedesktop.NetworkManager", path),
            "org.freedesktop.NetworkManager.Settings.Connection",
        )
        previous = existing.GetSettings()
        if security != "open":
            try:
                for key, value in existing.GetSecrets(
                    "802-11-wireless-security"
                ).items():
                    previous.setdefault(
                        key, dbus.Dictionary({}, signature="sv")
                    ).update(value)
            except dbus.DBusException as error:
                raise RuntimeError(
                    "Existing Wi-Fi credentials could not be preserved safely."
                ) from error
        configuration = dbus.Dictionary(
            {
                key: dbus.Dictionary(value, signature="sv")
                for key, value in previous.items()
            },
            signature="sa{sv}",
        )
    except dbus.DBusException:
        configuration = dbus.Dictionary({}, signature="sa{sv}")
    configuration["connection"] = dbus.Dictionary(
        {
            "id": "PA OS " + ssid,
            "uuid": identifier,
            "type": "802-11-wireless",
            "interface-name": interface,
            "autoconnect": dbus.Boolean(True),
        },
        signature="sv",
    )
    configuration["802-11-wireless"] = dbus.Dictionary(
        {"ssid": dbus.ByteArray(ssid.encode("utf-8")), "mode": "infrastructure"},
        signature="sv",
    )
    if security != "open":
        configuration["802-11-wireless-security"] = dbus.Dictionary(
            {"key-mgmt": security, "psk": password}, signature="sv"
        )
    configuration.setdefault(
        "ipv4", dbus.Dictionary({"method": "auto"}, signature="sv")
    )
    configuration.setdefault(
        "ipv6", dbus.Dictionary({"method": "auto"}, signature="sv")
    )
    if existing:
        existing.Update(configuration)
    else:
        path = settings.AddConnection(configuration)
        existing = dbus.Interface(
            bus.get_object("org.freedesktop.NetworkManager", path),
            "org.freedesktop.NetworkManager.Settings.Connection",
        )

    def rollback():
        if previous is not None:
            existing.Update(previous)
        else:
            existing.Delete()

    return identifier, rollback


class Controller:
    def __init__(
        self,
        state=STATE_PATH,
        runner=None,
        display_runner=None,
        wifi_writer=None,
        clock=time.time,
        scheduler=threading.Timer,
    ):
        self.state = Path(state)
        self.state.mkdir(parents=True, exist_ok=True)
        self.run = runner or self.command
        self.wlr = display_runner or self.display_command
        self.wifi_writer = wifi_writer or wifi_profile
        self.clock, self.scheduler = clock, scheduler
        self.lock = threading.RLock()
        self.pending, self.timer, self.display_error = None, None, ""
        self.display_touched = False
        pending_file = self.state / "pending-display.json"
        if pending_file.is_file():
            try:
                recovered = json.loads(pending_file.read_text(encoding="utf-8"))
                require(
                    isinstance(recovered, dict)
                    and set(recovered)
                    == {"previous", "configuration", "description", "token", "expires"}
                    and isinstance(recovered["token"], str)
                    and re.fullmatch(r"[a-f0-9]{32}", recovered["token"])
                    and isinstance(recovered["previous"], dict)
                    and isinstance(recovered["configuration"], dict)
                    and isinstance(recovered["description"], str),
                    "Invalid display recovery state.",
                )
                recovered["expires"] = self.clock()
                self.pending = recovered
            except (OSError, ValueError, KeyError):
                self.display_error = "Saved display recovery data is invalid; choose and verify a reported mode."

    @staticmethod
    def command(arguments, account=None, environment=None):
        identity = (
            {"user": account.pw_uid, "group": account.pw_gid, "extra_groups": []}
            if account
            else {}
        )
        result = subprocess.run(
            arguments,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=8 if "/usr/bin/wlr-randr" in arguments else 27,
            env={**(environment or os.environ), "LC_ALL": "C"},
            **identity,
        )
        if result.returncode:
            raise RuntimeError("The system command did not complete successfully.")
        return result.stdout

    def display_command(self, arguments):
        import pwd

        user = pwd.getpwnam("paos")
        runtime = Path("/run/user") / str(user.pw_uid)
        sockets = [
            path
            for path in runtime.glob("wayland-*")
            if not path.name.endswith(".lock")
            and path.stat().st_uid == user.pw_uid
            and stat.S_ISSOCK(path.stat().st_mode)
        ]
        if not sockets:
            raise RuntimeError("The kiosk display session is unavailable.")
        environment = {
            "PATH": "/usr/bin:/bin",
            "HOME": user.pw_dir,
            "XDG_RUNTIME_DIR": str(runtime),
            "WAYLAND_DISPLAY": sorted(sockets)[0].name,
        }
        return self.command(
            ["/usr/bin/wlr-randr", *arguments], account=user, environment=environment
        )

    def network(self):
        devices, connections = [], []
        for line in self.run(
            [
                "/usr/bin/nmcli",
                "-t",
                "-f",
                "DEVICE,TYPE,STATE,CONNECTION",
                "device",
                "status",
            ]
        ).splitlines()[:64]:
            fields = terse(line)
            if len(fields) == 4 and fields[1] in ("ethernet", "wifi"):
                devices.append(
                    dict(zip(("interface", "type", "state", "connection"), fields))
                )
        for line in self.run(
            [
                "/usr/bin/nmcli",
                "-t",
                "-f",
                "UUID,NAME,TYPE,DEVICE",
                "connection",
                "show",
            ]
        ).splitlines()[:128]:
            fields = terse(line)
            if (
                len(fields) == 4
                and UUID.fullmatch(fields[0])
                and fields[2]
                in ("802-3-ethernet", "802-11-wireless", "ethernet", "wifi")
            ):
                connections.append(
                    dict(zip(("uuid", "name", "type", "interface"), fields))
                )
        return devices, connections

    def scan_wifi(self, request):
        require(set(request) == {"action", "interface"}, "Invalid Wi-Fi scan fields.")
        require(
            any(
                d["interface"] == request["interface"] and d["type"] == "wifi"
                for d in self.network()[0]
            ),
            "Choose an available Wi-Fi interface.",
        )
        points = []
        for line in self.run(
            [
                "/usr/bin/nmcli",
                "-t",
                "-f",
                "IN-USE,SSID,SIGNAL,SECURITY",
                "device",
                "wifi",
                "list",
                "ifname",
                request["interface"],
            ]
        ).splitlines()[:64]:
            fields = terse(line)
            if len(fields) == 4 and fields[1] and fields[2].isdigit():
                points.append(
                    {
                        "ssid": fields[1],
                        "signal": min(100, int(fields[2])),
                        "security": fields[3],
                        "current": fields[0] == "*",
                    }
                )
        return {"access_points": points}

    def displays(self):
        return parse_displays(self.wlr([]))

    def status(self):
        result = {
            "available": True,
            "devices": [],
            "connections": [],
            "displays": [],
            "errors": {},
            "pending_display": None,
        }
        try:
            result["devices"], result["connections"] = self.network()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            result["errors"]["network"] = "NetworkManager controls are unavailable."
        try:
            result["displays"] = self.displays()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
            result["errors"]["display"] = "The kiosk display session is unavailable."
        with self.lock:
            if self.pending:
                result["pending_display"] = {
                    "token": self.pending["token"],
                    "seconds": max(
                        0, math.ceil(self.pending["expires"] - self.clock())
                    ),
                }
            if self.display_error:
                result["errors"]["display"] = self.display_error
        return result

    def connection(self, identifier):
        require(
            isinstance(identifier, str) and UUID.fullmatch(identifier),
            "Choose an existing connection UUID.",
        )
        require(
            any(item["uuid"] == identifier for item in self.network()[1]),
            "The selected network connection is unavailable.",
        )
        properties = (
            "ipv4.method",
            "ipv4.addresses",
            "ipv4.gateway",
            "ipv4.dns",
            "ipv4.ignore-auto-dns",
        )
        values = self.run(
            [
                "/usr/bin/nmcli",
                "-g",
                ",".join(properties),
                "connection",
                "show",
                "uuid",
                identifier,
            ]
        ).splitlines()
        require(
            len(values) == len(properties),
            "NetworkManager returned incomplete IPv4 configuration.",
        )
        return dict(zip(properties, values))

    def apply_network(self, request):
        require(
            set(request) == {"action", "uuid", "method", "address", "gateway", "dns"},
            "Invalid network configuration fields.",
        )
        previous = self.connection(request["uuid"])
        require(
            request["method"] in ("auto", "manual"), "Choose automatic or manual IPv4."
        )
        require(
            all(
                isinstance(request[key], str) and len(request[key]) <= 256
                for key in ("address", "gateway", "dns")
            ),
            "Invalid IPv4 text.",
        )
        values = {
            "ipv4.method": request["method"],
            "ipv4.addresses": "",
            "ipv4.gateway": "",
            "ipv4.dns": "",
            "ipv4.ignore-auto-dns": "no",
        }
        if request["method"] == "manual":
            address = ipaddress.IPv4Interface(request["address"])
            require(1 <= address.network.prefixlen <= 32, "Choose a valid IPv4 prefix.")
            gateway = (
                ipaddress.IPv4Address(request["gateway"])
                if request["gateway"]
                else None
            )
            require(
                gateway is None or gateway in address.network,
                "The gateway must belong to the selected subnet.",
            )
            dns = [
                str(ipaddress.IPv4Address(item.strip()))
                for item in request["dns"].split(",")
                if item.strip()
            ]
            require(len(dns) <= 4, "Choose at most four IPv4 DNS servers.")
            values.update(
                {
                    "ipv4.addresses": str(address),
                    "ipv4.gateway": str(gateway) if gateway else "",
                    "ipv4.dns": ",".join(dns),
                    "ipv4.ignore-auto-dns": "yes" if dns else "no",
                }
            )

        def modify(configuration):
            args = ["/usr/bin/nmcli", "connection", "modify", "uuid", request["uuid"]]
            for key, value in configuration.items():
                args.extend((key, value))
            self.run(args)

        modify(values)
        try:
            self.run(
                [
                    "/usr/bin/nmcli",
                    "--wait",
                    "20",
                    "connection",
                    "up",
                    "uuid",
                    request["uuid"],
                ]
            )
        except (OSError, RuntimeError, subprocess.SubprocessError):
            modify(previous)
            try:
                self.run(
                    [
                        "/usr/bin/nmcli",
                        "--wait",
                        "20",
                        "connection",
                        "up",
                        "uuid",
                        request["uuid"],
                    ]
                )
            except (OSError, RuntimeError, subprocess.SubprocessError):
                pass
            raise RuntimeError(
                "Network activation failed; the previous profile configuration was restored."
            )
        return {"applied": True, "uuid": request["uuid"]}

    def join_wifi(self, request):
        require(
            set(request) == {"action", "interface", "ssid", "security", "password"},
            "Invalid Wi-Fi fields.",
        )
        require(
            any(
                d["interface"] == request["interface"] and d["type"] == "wifi"
                for d in self.network()[0]
            ),
            "Choose an available Wi-Fi interface.",
        )
        ssid, security, password = (
            request["ssid"],
            request["security"],
            request["password"],
        )
        require(
            isinstance(ssid, str)
            and 1 <= len(ssid.encode("utf-8")) <= 32
            and not any(c in ssid for c in "\0\r\n"),
            "SSID must be 1–32 UTF-8 bytes.",
        )
        require(
            security in ("open", "wpa-psk", "sae")
            and isinstance(password, str)
            and not any(c in password for c in "\0\r\n"),
            "Unsupported Wi-Fi security.",
        )
        require(
            security == "open"
            and password == ""
            or security == "sae"
            and 1 <= len(password.encode("utf-8")) <= 63
            or security == "wpa-psk"
            and (
                8 <= len(password.encode("utf-8")) <= 63
                or bool(re.fullmatch(r"[a-fA-F0-9]{64}", password))
            ),
            "Enter a valid personal-network passphrase.",
        )
        try:
            identifier, rollback = self.wifi_writer(
                request["interface"], ssid, security, password
            )
        except Exception as error:
            raise RuntimeError(
                "NetworkManager could not save the requested Wi-Fi profile."
            ) from error
        try:
            self.run(
                [
                    "/usr/bin/nmcli",
                    "--wait",
                    "20",
                    "connection",
                    "up",
                    "uuid",
                    identifier,
                    "ifname",
                    request["interface"],
                ]
            )
        except (OSError, RuntimeError, subprocess.SubprocessError):
            rollback()
            raise RuntimeError(
                "Wi-Fi activation failed; the profile change was reverted."
            )
        return {"applied": True, "uuid": identifier}

    def validate_display(self, configuration):
        require(
            isinstance(configuration, dict)
            and set(configuration)
            == {"output", "width", "height", "refresh", "scale", "transform"},
            "Invalid display configuration fields.",
        )
        output = next(
            (
                item
                for item in self.displays()
                if item["name"] == configuration["output"] and item["enabled"]
            ),
            None,
        )
        require(output is not None, "Choose an active kiosk display.")
        require(
            all(
                type(configuration[key]) is int
                for key in ("width", "height", "refresh")
            ),
            "Choose a reported display mode.",
        )
        require(
            any(
                all(
                    mode[key] == configuration[key]
                    for key in ("width", "height", "refresh")
                )
                for mode in output["modes"]
            ),
            "The display does not report that resolution and refresh rate.",
        )
        require(
            type(configuration["scale"]) in (int, float)
            and math.isfinite(configuration["scale"])
            and 0.5 <= configuration["scale"] <= 3
            and configuration["transform"] in TRANSFORMS,
            "Choose a supported display scale and rotation.",
        )
        return output

    def verify_display(self, configuration):
        observed = self.validate_display(configuration)
        require(
            observed["transform"] == configuration["transform"]
            and abs(observed["scale"] - configuration["scale"]) < 0.001
            and any(
                mode["current"]
                and all(
                    mode[key] == configuration[key]
                    for key in ("width", "height", "refresh")
                )
                for mode in observed["modes"]
            ),
            "The compositor did not confirm the selected display configuration.",
        )

    def set_display(self, configuration):
        self.validate_display(configuration)
        mode = f"{configuration['width']}x{configuration['height']}"
        if configuration["refresh"]:
            mode += f"@{configuration['refresh']/1000:.6f}Hz"
        self.wlr(
            [
                "--output",
                configuration["output"],
                "--mode",
                mode,
                "--scale",
                str(configuration["scale"]),
                "--transform",
                configuration["transform"],
            ]
        )
        self.verify_display(configuration)

    def apply_display(self, request):
        require(set(request) == {"action", "configuration"}, "Invalid display request.")
        with self.lock:
            require(
                self.pending is None,
                "Confirm or revert the current display trial first.",
            )
            output = self.validate_display(request["configuration"])
            mode = next((mode for mode in output["modes"] if mode["current"]), None)
            require(
                mode is not None, "The current display mode cannot be recovered safely."
            )
            previous = {
                **{key: mode[key] for key in ("width", "height", "refresh")},
                "output": output["name"],
                "scale": output["scale"],
                "transform": output["transform"],
            }
            pending = {
                "previous": previous,
                "configuration": dict(request["configuration"]),
                "description": output["description"],
                "token": uuid.uuid4().hex,
                "expires": self.clock() + 30,
            }
            atomic_json(self.state / "pending-display.json", pending)
            self.display_touched = True
            self.pending = pending
            self.timer = self.scheduler(
                30, lambda: self.expire_display(pending["token"])
            )
            self.timer.daemon = True
            self.timer.start()
            try:
                self.set_display(request["configuration"])
                observed = {**self.pending, "expires": self.clock() + 30}
                atomic_json(self.state / "pending-display.json", observed)
                self.pending = observed
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                self.revert_display()
                raise
            return {
                "pending_display": {
                    "token": self.pending["token"],
                    "seconds": max(
                        0, math.ceil(self.pending["expires"] - self.clock())
                    ),
                }
            }

    def expire_display(self, token):
        with self.lock:
            if not self.pending or self.pending["token"] != token:
                return
            remaining = self.pending["expires"] - self.clock()
            if remaining > 0:
                self.timer = self.scheduler(
                    remaining, lambda: self.expire_display(token)
                )
                self.timer.daemon = True
                self.timer.start()
            else:
                self.revert_display()

    def confirm_display(self, token):
        with self.lock:
            require(
                isinstance(token, str)
                and self.pending
                and token == self.pending["token"]
                and self.clock() < self.pending["expires"],
                "The display trial expired or changed.",
            )
            self.verify_display(self.pending["configuration"])
            atomic_json(
                self.state / "display.json",
                {
                    "configuration": self.pending["configuration"],
                    "description": self.pending["description"],
                },
            )
            if self.timer:
                self.timer.cancel()
            self.pending = None
            (self.state / "pending-display.json").unlink(missing_ok=True)
            self.display_error = ""
            return {"applied": True}

    def revert_display(self):
        with self.lock:
            if not self.pending:
                return {"reverted": False}
            try:
                self.set_display(self.pending["previous"])
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
                self.display_error = "Display rollback could not reach the kiosk; retrying after reconnect."
                if self.timer:
                    self.timer.cancel()
                token = self.pending["token"]
                self.pending["expires"] = self.clock()
                self.timer = self.scheduler(2, lambda: self.expire_display(token))
                self.timer.daemon = True
                self.timer.start()
                return {"reverted": False, "error": self.display_error}
            if self.timer:
                self.timer.cancel()
            self.pending = None
            (self.state / "pending-display.json").unlink(missing_ok=True)
            self.display_error = ""
            return {"reverted": True}

    def recover_display(self):
        # Cage can start long after the system service; wait for its real socket/output.
        while True:
            try:
                if not self.displays():
                    time.sleep(1)
                    continue
                with self.lock:
                    if self.display_touched:
                        return
                    if self.pending and not self.revert_display().get("reverted"):
                        raise RuntimeError(
                            "Pending display recovery is waiting for the compositor."
                        )
                    if (self.state / "display.json").is_file():
                        saved = json.loads(
                            (self.state / "display.json").read_text(encoding="utf-8")
                        )
                        output = self.validate_display(saved["configuration"])
                        require(
                            output["description"] == saved["description"],
                            "The saved display belongs to another monitor.",
                        )
                        self.set_display(saved["configuration"])
                    self.display_error = ""
                    return
            except (ValueError, KeyError):
                self.display_error = "Saved display settings do not match the current output; choose and verify a reported mode."
                return
            except (OSError, RuntimeError, subprocess.SubprocessError):
                time.sleep(1)

    def dispatch(self, request):
        require(
            isinstance(request, dict) and isinstance(request.get("action"), str),
            "Invalid system-control request.",
        )
        action = request["action"]
        if action == "status":
            require(set(request) == {"action"}, "Unexpected status fields.")
            return self.status()
        with self.lock:
            require(
                self.pending is None or action in ("display-confirm", "display-revert"),
                "Confirm or revert the current display trial first.",
            )
            if action == "network-detail":
                require(
                    set(request) == {"action", "uuid"}, "Invalid connection request."
                )
                return {"configuration": self.connection(request["uuid"])}
            if action == "wifi-scan":
                return self.scan_wifi(request)
            if action == "network-apply":
                return self.apply_network(request)
            if action == "wifi-join":
                return self.join_wifi(request)
            if action == "display-apply":
                return self.apply_display(request)
            if action == "display-confirm":
                require(
                    set(request) == {"action", "token"}, "Invalid display confirmation."
                )
                return self.confirm_display(request["token"])
            if action == "display-revert":
                require(set(request) == {"action"}, "Invalid display revert.")
                self.display_touched = True
                return self.revert_display()
            if action == "power":
                require(
                    set(request) == {"action", "operation", "confirmed"}
                    and request.get("confirmed") is True
                    and request.get("operation") in ("reboot", "poweroff"),
                    "Confirm reboot or poweroff explicitly.",
                )
                require(
                    self.pending is None,
                    "Confirm or revert the display trial before powering down.",
                )
                self.run(["/usr/bin/systemctl", "--no-block", request["operation"]])
                return {"requested": request["operation"]}
        raise ValueError("Unsupported system-control action.")


def serve():
    import pwd
    import socketserver
    import struct

    require(
        os.name == "posix" and os.geteuid() == 0,
        "The system controller must run in its root-owned Linux service.",
    )
    user = pwd.getpwnam("paos")
    controller = Controller()

    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.connection.settimeout(5)
            try:
                _, uid, _ = struct.unpack(
                    "3i",
                    self.connection.getsockopt(
                        socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i")
                    ),
                )
                authorize_peer(uid, user.pw_uid)
                line = self.rfile.readline(16385)
                require(
                    len(line) <= 16384 and line.endswith(b"\n"),
                    "System-control request exceeds its bound.",
                )
                response = controller.dispatch(json.loads(line))
            except (
                ValueError,
                OSError,
                RuntimeError,
                subprocess.SubprocessError,
            ) as error:
                response = {"error": str(error)}
            self.wfile.write(
                json.dumps(response, allow_nan=False).encode("utf-8") + b"\n"
            )

    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    path = Path(SOCKET_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        require(
            stat.S_ISSOCK(path.stat().st_mode) and path.stat().st_uid == 0,
            "Unexpected system-control socket path.",
        )
        path.unlink()
    with Server(str(path), Handler) as server:
        os.chown(path, 0, user.pw_gid)
        os.chmod(path, 0o660)
        threading.Thread(target=controller.recover_display, daemon=True).start()
        server.serve_forever()


if __name__ == "__main__":
    import sys

    require(sys.argv[1:] == ["--serve"], "Use the root-owned pa-os-system.service.")
    serve()
