"""Private working copies seeded from revision-bound native tool evidence."""

import base64
import hashlib
import json
import re
import shutil
import threading
import uuid

from . import project_core

MAX_SESSIONS = 12
MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_FILES = 32
LOCK = threading.Lock()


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
                raise ValueError("KiCad import supports routing edits only. Other saved files changed.")
        if any(
            path.name not in names
            and (
                (path.suffix.startswith(".kicad_") and path.suffix != ".kicad_prl")
                or path.name.endswith((".pretty", "-lib-table"))
            )
            for path in directory.iterdir()
        ):
            raise ValueError("The KiCad working copy contains unsupported additional project files.")
        data = contents(directory / "project.kicad_pcb")
        return info["source_result_id"], base64.b64encode(data).decode("ascii")


def discard(root, project_id, identifier):
    with LOCK:
        directory, _ = session_record(root, project_id, identifier)
        shutil.rmtree(directory)
