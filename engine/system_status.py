"""Local host diagnostics for the PA OS System Manager."""

import logging
import os
import platform
import shutil
import subprocess
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path

STARTED_AT = time.monotonic()
CORE_UNIT = "pa-os-core.service"
SYS_NET = Path("/sys/class/net")
PROC_NET = Path("/proc/net")
LOG_LINES = 40
CORE_LOG = logging.getLogger("paos.core")
CORE_LOG.propagate = False


def configure_logging(data_dir):
    """Keep operator-facing records separate from the host journal."""
    path = Path(data_dir) / "logs" / "core.log"
    try:
        path.parent.mkdir(exist_ok=True)
        handler = RotatingFileHandler(
            path, maxBytes=128 * 1024, backupCount=1, encoding="utf-8"
        )
    except OSError:
        return
    formatter = logging.Formatter(
        "%(asctime)s %(levelname)s %(message)s", datefmt="%Y-%m-%dT%H:%M:%SZ"
    )
    formatter.converter = time.gmtime
    handler.setFormatter(formatter)
    for old in CORE_LOG.handlers[:]:
        CORE_LOG.removeHandler(old)
        old.close()
    CORE_LOG.addHandler(handler)
    CORE_LOG.setLevel(logging.INFO)
    CORE_LOG.info("Core service started.")


def record_request(command, code):
    if not CORE_LOG.handlers or not isinstance(code, int) or not 400 <= code <= 599:
        return
    method = command if command in ("GET", "POST", "HEAD") else "Unknown method"
    CORE_LOG.warning("%s returned HTTP %d.", method, code)


def _read(path):
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _default_network_routes(proc_net):
    defaults = set()
    for line in _read(proc_net / "route").splitlines()[1:]:
        fields = line.split()
        if len(fields) >= 8 and fields[1] == fields[7] == "00000000":
            try:
                if int(fields[3], 16) & 1:
                    defaults.add((fields[0], "IPv4"))
            except ValueError:
                continue
    for line in _read(proc_net / "ipv6_route").splitlines():
        fields = line.split()
        if len(fields) == 10 and fields[0] == "0" * 32 and fields[1] == "00":
            try:
                flags = int(fields[8], 16)
                if flags & 1 and not flags & 0x200:
                    defaults.add((fields[9], "IPv6"))
            except ValueError:
                continue
    return defaults


def _network(sys_net=SYS_NET, proc_net=PROC_NET):
    defaults = _default_network_routes(proc_net)
    interfaces = []
    try:
        names = sorted(sys_net.iterdir())
    except OSError:
        return None
    for interface in names:
        if interface.name != "lo":
            interfaces.append(
                {
                    "name": interface.name,
                    "state": _read(interface / "operstate") or "unknown",
                    "carrier": {"0": False, "1": True}.get(
                        _read(interface / "carrier")
                    ),
                    "default_routes": sorted(
                        family for name, family in defaults if name == interface.name
                    ),
                }
            )
    return interfaces


def _memory(path=Path("/proc/meminfo")):
    sizes = {}
    for line in _read(path).splitlines():
        key, _, value = line.partition(":")
        fields = value.split()
        if (
            key in ("MemTotal", "MemAvailable")
            and len(fields) == 2
            and fields[0].isascii()
            and fields[0].isdigit()
        ):
            sizes[key] = int(fields[0]) * 1024
    return (
        {"total_bytes": sizes["MemTotal"], "available_bytes": sizes["MemAvailable"]}
        if len(sizes) == 2
        else None
    )


def _core_logs(live):
    journalctl = shutil.which("journalctl") if live else None
    if not journalctl:
        return {"state": "unavailable", "lines": []}
    try:
        result = subprocess.run(
            [
                journalctl,
                "--unit",
                CORE_UNIT,
                "--boot",
                "--lines",
                str(LOG_LINES),
                "--no-pager",
                "--output",
                "short-iso",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"state": "unavailable", "lines": []}
    lines = [
        line[:500]
        for line in result.stdout.splitlines()[-LOG_LINES:]
        if line and line != "-- No entries --"
    ]
    if result.returncode != 0 or (result.stderr and not lines):
        return {"state": "unavailable", "lines": []}
    return {"state": "available", "lines": lines}


def _workspace_logs(data_dir):
    try:
        with (Path(data_dir) / "logs" / "core.log").open("rb") as log:
            end = log.seek(0, os.SEEK_END)
            offset = max(0, end - 32 * 1024)
            log.seek(offset)
            if offset:
                log.readline()
            content = log.read(32 * 1024).decode("utf-8", errors="replace")
    except OSError:
        return None
    return {
        "state": "available",
        "lines": [line[:500] for line in content.splitlines()[-LOG_LINES:]],
    }


def status(data_dir, *, live=None):
    host = platform.system()
    linux = host == "Linux"
    live = linux and (os.environ.get("PAOS_LIVE") == "1" if live is None else live)
    try:
        distribution = (
            platform.freedesktop_os_release()["PRETTY_NAME"] if linux else host
        )
    except (OSError, KeyError):
        distribution = host
    return {
        "environment": "live" if live else "host",
        "distribution": distribution,
        "kernel": platform.release(),
        "architecture": platform.machine(),
        "logical_cpus": os.cpu_count(),
        "service_uptime_seconds": max(0, int(time.monotonic() - STARTED_AT)),
        "memory": _memory() if linux else None,
        "interfaces": _network() if linux else None,
        "core_log": _workspace_logs(data_dir) or _core_logs(live),
    }
