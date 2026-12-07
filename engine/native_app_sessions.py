"""Private working copies seeded from revision-bound native tool evidence."""

import base64
import hashlib
import json
import os
import re
import shutil
import threading
import uuid

from . import project_core

def policy_limit(name, default):
    value = int(os.environ.get(name, default))
    if value < 1:
        raise ValueError(f"{name} must be a positive integer.")
    return value


MAX_SESSIONS = policy_limit("PAOS_NATIVE_MAX_COPIES", 32)
MAX_FILE_BYTES = policy_limit("PAOS_NATIVE_MAX_FILE_BYTES", 64 * 1024**2)
MAX_FILES = policy_limit("PAOS_NATIVE_MAX_FILES", 256)
MAX_COPY_BYTES = policy_limit("PAOS_NATIVE_MAX_COPY_BYTES", 256 * 1024**2)
LOCK = threading.RLock()


def prepare(root, snapshot, result, application, artifacts):
    if (
        result["project_id"] != snapshot.id
        or result["revision"] != snapshot.revision
        or result["semantic_hash"] != snapshot.semantic_hash
        or result["stale"]
    ):
        raise project_core.Conflict("Generate native documents for the current project revision.")
    if not 1 <= len(artifacts) <= MAX_FILES:
        raise ValueError("Native working copy has an unsupported file count.")

    total = 0
    files = {}
    descriptors = []
    for artifact in artifacts:
        name = artifact["name"]
        if (
            not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", name)
            or name == "session.json"
            or name in files
        ):
            raise ValueError("Native working copy has an invalid or duplicate file name.")
        size = artifact["bytes"]
        if type(size) is not int or not 0 < size <= MAX_FILE_BYTES:
            raise ValueError("Native artifact exceeds the working-copy size limit.")
        total += size
        if total > MAX_COPY_BYTES:
            raise ValueError("Native working copy exceeds the configured total size.")
        encoded = artifact["content"]
        if artifact["encoding"] != "base64" or len(encoded) != 4 * ((size + 2) // 3):
            raise ValueError("Native artifact has an invalid encoding.")
        data = base64.b64decode(encoded, validate=True)
        digest = hashlib.sha256(data).hexdigest()
        if len(data) != size or digest != artifact["sha256"]:
            raise ValueError("Native artifact failed integrity verification.")
        files[name] = data
        descriptors.append({"name": name, "bytes": size, "sha256": digest})

    identifier = uuid.uuid4().hex
    session = {
        "id": identifier,
        "application": application,
        "state": "prepared",
        "project_id": snapshot.id,
        "source_revision": snapshot.revision,
        "source_semantic_hash": snapshot.semantic_hash,
        "source_result_id": result["id"],
        "tool": result["evidence"]["tool"],
        "files": descriptors,
    }
    with LOCK:
        root.mkdir(mode=0o700, exist_ok=True)
        if sum(1 for entry in root.iterdir() if not entry.name.startswith(".")) >= MAX_SESSIONS:
            raise RuntimeError("Native working-copy capacity reached.")
        pending = root / ("." + identifier)
        pending.mkdir(mode=0o700)
        try:
            for name, data in files.items():
                (pending / name).write_bytes(data)
            (pending / "session.json").write_text(json.dumps(session), encoding="utf-8")
            pending.rename(root / identifier)
        finally:
            if pending.exists():
                shutil.rmtree(pending)
    return session


def session_record(root, project_id, identifier):
    directory = root / identifier
    try:
        info = json.loads((directory / "session.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FileNotFoundError("Native working copy does not exist.") from None
    if info["project_id"] != project_id:
        raise FileNotFoundError("Native working copy does not exist.")
    return directory, info


def additional_kicad_files(directory, names):
    return sorted(
        path.name
        for path in directory.iterdir()
        if path.name not in names
        and (
            (path.suffix.startswith(".kicad_") and path.suffix != ".kicad_prl")
            or path.name.endswith((".pretty", "-lib-table"))
        )
    )


def review_kicad_files(directory, info):
    from .kicad_adapter import contents

    files = []
    for item in info["files"]:
        path = directory / item["name"]
        try:
            digest = hashlib.sha256(contents(path)).hexdigest()
        except (ValueError, OSError):
            state = "unreadable" if path.is_symlink() or path.exists() else "missing"
        else:
            state = "unchanged" if digest == item["sha256"] else "modified"
        files.append({
            "name": item["name"],
            "state": state,
            "blocks_import": state != "unchanged" and (
                item["name"] != "project.kicad_pcb" or state != "modified"
            ),
        })
    for name in additional_kicad_files(directory, {item["name"] for item in info["files"]}):
        files.append({"name": name, "state": "added", "blocks_import": True})
    return files


def kicad_board_for_import(root, snapshot, identifier):
    from .kicad_adapter import contents

    with LOCK:
        directory, info = session_record(root, snapshot.id, identifier)
        if info["source_revision"] != snapshot.revision:
            raise project_core.Conflict("KiCad working copy is based on a stale project revision.")
        if (
            info["application"] != "kicad"
            or info["source_semantic_hash"] != snapshot.semantic_hash
        ):
            raise ValueError("Choose a KiCad working copy for the current project.")
        names = {item["name"] for item in info["files"]}
        for item in info["files"]:
            if item["name"] != "project.kicad_pcb" and hashlib.sha256(
                contents(directory / item["name"])
            ).hexdigest() != item["sha256"]:
                raise ValueError("KiCad board import cannot accept changes to the other saved documents.")
        if additional_kicad_files(directory, names):
            raise ValueError("The KiCad working copy contains unsupported additional project files.")
        data = contents(directory / "project.kicad_pcb")
        return info["source_result_id"], base64.b64encode(data).decode("ascii")


def discard(root, project_id, identifier):
    with LOCK:
        directory, _ = session_record(root, project_id, identifier)
        shutil.rmtree(directory)
