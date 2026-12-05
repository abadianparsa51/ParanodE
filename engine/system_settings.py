"""Persistent workspace preferences and the narrow Linux system-control client."""

import json
from pathlib import Path
import platform
import socket

from . import storage

CONTROL_SOCKET = "/run/pa-os-system/control.sock"
MAX_MESSAGE = 128 * 1024


def preferences(root, legacy_workspace=False):
    path = Path(root) / "config" / "settings.json"
    defaults = {
        "schema": 1,
        "revision": 0,
        "locale": "en",
        "experience": "standard",
        "firstBootComplete": bool(legacy_workspace),
    }
    if not path.is_file():
        return defaults
    if path.is_symlink() or not path.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Workspace preferences must remain inside the data directory.")
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(
            "Workspace preferences are invalid; restore a verified backup."
        )
    result = {**defaults, **value}
    if (
        result.get("schema") != 1
        or type(result.get("revision")) is not int
        or result["revision"] < 0
        or result.get("locale") not in ("en", "fa")
        or result.get("experience") not in ("guided", "standard", "expert")
        or type(result.get("firstBootComplete")) is not bool
    ):
        raise ValueError("Workspace preferences contain unsupported settings.")
    return {key: result[key] for key in defaults}


def save_preferences(root, payload, legacy_workspace=False):
    if not isinstance(payload, dict) or set(payload) != {
        "expected_revision",
        "locale",
        "experience",
        "firstBootComplete",
    }:
        raise ValueError(
            "Send the current preference revision, locale, experience and setup state."
        )
    if (
        type(payload["expected_revision"]) is not int
        or payload["locale"] not in ("en", "fa")
        or payload["experience"] not in ("guided", "standard", "expert")
        or type(payload["firstBootComplete"]) is not bool
    ):
        raise ValueError(
            "Choose a supported language, experience mode and setup state."
        )
    folder = Path(root) / "config"
    if folder.is_symlink() or not folder.resolve().is_relative_to(Path(root).resolve()):
        raise ValueError("Workspace preferences cannot escape the data directory.")
    folder.mkdir(parents=True, exist_ok=True)
    with storage.file_lock(
        folder / ".settings.lock", "Preferences are being saved by another request."
    ):
        current = preferences(root, legacy_workspace)
        if payload["expected_revision"] != current["revision"]:
            raise ValueError("Preferences changed elsewhere. Refresh before saving.")
        result = {
            **current,
            **{
                key: payload[key]
                for key in ("locale", "experience", "firstBootComplete")
            },
            "revision": current["revision"] + 1,
        }
        target = folder / "settings.json"
        if target.is_symlink() or not target.resolve().is_relative_to(
            Path(root).resolve()
        ):
            raise ValueError("Workspace preferences cannot escape the data directory.")
        storage.atomic_write(
            target,
            json.dumps(result, ensure_ascii=False, sort_keys=True).encode("utf-8"),
        )
        return result


def control(request):
    if platform.system() != "Linux":
        if request.get("action") == "status":
            return {
                "available": False,
                "reason": "Host controls require the PA OS Linux system service.",
                "devices": [],
                "connections": [],
                "displays": [],
                "pending_display": None,
            }
        raise RuntimeError("Host controls require the PA OS Linux system service.")
    message = json.dumps(request, allow_nan=False).encode("utf-8") + b"\n"
    if len(message) > 16384:
        raise ValueError("The system-control request is too large.")
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(60)
            connection.connect(CONTROL_SOCKET)
            connection.sendall(message)
            data = bytearray()
            while b"\n" not in data:
                chunk = connection.recv(min(4096, MAX_MESSAGE + 1 - len(data)))
                if not chunk:
                    raise RuntimeError(
                        "The system service closed the request without a result."
                    )
                data.extend(chunk)
                if len(data) > MAX_MESSAGE:
                    raise RuntimeError("The system-control response exceeds its bound.")
        result = json.loads(bytes(data).split(b"\n", 1)[0])
        if not isinstance(result, dict):
            raise RuntimeError("The system service returned invalid data.")
        if "error" in result:
            raise RuntimeError(result["error"])
        return result
    except OSError as error:
        if request.get("action") == "status":
            return {
                "available": False,
                "reason": "The Linux system-control service is unavailable.",
                "devices": [],
                "connections": [],
                "displays": [],
                "pending_display": None,
            }
        raise RuntimeError(
            "The Linux system-control service is unavailable."
        ) from error
