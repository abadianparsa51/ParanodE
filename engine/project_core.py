"""Authoritative revisioned Project Core. No UI, device or external tool dependencies."""

from copy import deepcopy
from dataclasses import dataclass
import hashlib
import json
import time
import uuid

from . import digital_logic, geospatial, mqtt_local

SCHEMA = 1
SECTIONS = (
    "hardware",
    "circuit",
    "behavior",
    "simulation",
    "firmware",
    "build",
    "deployment",
    "diagnostics",
    "display",
    "gps",
    "pcb",
    "artifacts",
    "extensions",
)


class Conflict(ValueError):
    pass


def encoded(value):
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def digest(value):
    return hashlib.sha256(encoded(value).encode("utf-8")).hexdigest()


def validate(model):
    if (
        not isinstance(model, dict)
        or type(model.get("schema")) is not int
        or model.get("schema") != SCHEMA
        or not isinstance(model.get("metadata"), dict)
    ):
        raise ValueError("Unsupported Unified Project Model.")
    if (
        not isinstance(model["metadata"].get("name"), str)
        or not 1 <= len(model["metadata"]["name"].strip()) <= 80
    ):
        raise ValueError("Project name is required.")
    if any(not isinstance(model.get(section), dict) for section in SECTIONS):
        raise ValueError("Engineering sections must be objects.")
    components = model["hardware"].get("components", [])
    if not isinstance(components, list) or any(
        not isinstance(c, dict)
        or not isinstance(c.get("id"), str)
        or not c["id"]
        or not isinstance(c.get("profile"), str)
        or not c["profile"]
        for c in components
    ):
        raise ValueError("Components require stable identities and profile references.")
    ids = [c["id"] for c in components]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate component identity.")
    if "digital" in model:
        digital_logic.validate(model["digital"])
    geospatial.validate(model["gps"])
    mqtt_local.validate(model.get("communication", {}))
    encoded(model)
    return model


def from_legacy(document):
    """Preserve every legacy field; unknown fields remain round-trippable extensions."""
    if not isinstance(document, dict) or document.get("schema") != 1:
        raise ValueError("Unsupported legacy project schema.")
    result = {
        "schema": SCHEMA,
        "metadata": {"name": document.get("name", "Untitled Project")},
        **{key: {} for key in SECTIONS},
    }
    modules = document.get("modules", [])
    if not isinstance(modules, list) or any(not isinstance(m, str) for m in modules):
        raise ValueError("Invalid legacy modules.")
    components = deepcopy(
        document.get(
            "engineeringComponents", [{"id": m, "profile": m} for m in modules]
        )
    )
    if (
        not isinstance(components, list)
        or any(not isinstance(item, dict) for item in components)
        or [item.get("profile") for item in components] != modules
    ):
        raise ValueError(
            "Use Project Core component commands to change a native component collection."
        )
    result["hardware"] = {
        "board": document.get("board"),
        "components": components,
        "settings": deepcopy(document.get("hardwareSettings", {})),
    }
    result["circuit"] = {
        "assignments": deepcopy(document.get("wiring", {})),
        "disconnected": deepcopy(document.get("disconnected", [])),
        "confirmations": deepcopy(document.get("confirmations", [])),
        "nets": deepcopy(document.get("engineeringCircuit", {}).get("nets", [])),
        "breadboards": deepcopy(
            document.get("engineeringCircuit", {}).get("breadboards", [])
        ),
    }
    result["behavior"] = {
        "format": "paos-rules-v1",
        "rules": deepcopy(document.get("rules", [])),
        "interval": document.get("interval", 200),
    }
    result["display"] = deepcopy(document.get("displayDesigns", {}))
    result["gps"] = deepcopy(document.get("gpsConfiguration", {}))
    result["extensions"] = {"legacy": deepcopy(document)}
    result["extensions"]["legacy"].pop("layout", None)
    result["extensions"]["legacy"].pop("gpsConfiguration", None)
    return validate(result)


def update_from_legacy(current, document):
    """Legacy adapters may edit their owned fields, never erase newer Studio sections."""
    converted = from_legacy(document)
    if current is None:
        return converted
    result = deepcopy(current)
    for key in ("metadata", "hardware", "circuit", "behavior"):
        result[key] = {**result[key], **converted[key]}
    result["display"] = converted["display"]
    if "gpsConfiguration" in document:
        result["gps"] = converted["gps"]
    result["extensions"] = {
        **result["extensions"],
        "legacy": converted["extensions"]["legacy"],
    }
    return validate(result)


def to_legacy(model, workspace=None):
    validate(model)
    result = deepcopy(model["extensions"].get("legacy", {}))
    result.update(
        schema=1,
        name=model["metadata"]["name"],
        board=model["hardware"].get("board"),
        modules=[c["profile"] for c in model["hardware"].get("components", [])],
        wiring=deepcopy(model["circuit"].get("assignments", {})),
        rules=deepcopy(model["behavior"].get("rules", [])),
    )
    for key, value in [
        ("hardwareSettings", model["hardware"].get("settings", {})),
        ("disconnected", model["circuit"].get("disconnected", [])),
        ("confirmations", model["circuit"].get("confirmations", [])),
        ("displayDesigns", model["display"]),
    ]:
        if value or key in result:
            result[key] = deepcopy(value)
    if "interval" in result or model["behavior"].get("interval", 200) != 200:
        result["interval"] = model["behavior"]["interval"]
    result.pop("engineeringComponents", None)
    if any(
        item["id"] != item["profile"] or item.get("parameters")
        for item in model["hardware"].get("components", [])
    ):
        result["engineeringComponents"] = deepcopy(model["hardware"]["components"])
    result.pop("engineeringCircuit", None)
    if model["circuit"].get("nets") or model["circuit"].get("breadboards"):
        result["engineeringCircuit"] = deepcopy(
            {key: model["circuit"].get(key, []) for key in ("nets", "breadboards")}
        )
    if workspace and "layout" in workspace:
        result["layout"] = deepcopy(workspace["layout"])
    if model["gps"]:
        result["gpsConfiguration"] = deepcopy(model["gps"])
    return result


def migrate(db):
    db.execute(
        """CREATE TABLE IF NOT EXISTS engineering_projects(
        id TEXT PRIMARY KEY, revision INTEGER NOT NULL, model TEXT NOT NULL, workspace TEXT NOT NULL, semantic_hash TEXT NOT NULL)"""
    )
    db.execute("""CREATE TABLE IF NOT EXISTS engineering_revisions(
        project_id TEXT NOT NULL, revision INTEGER NOT NULL, model TEXT NOT NULL, workspace TEXT NOT NULL,
        semantic_hash TEXT NOT NULL, command TEXT NOT NULL, created_ms INTEGER NOT NULL,
        PRIMARY KEY(project_id,revision))""")
    db.execute(
        """CREATE TABLE IF NOT EXISTS engineering_events(
        sequence INTEGER PRIMARY KEY, project_id TEXT NOT NULL, revision INTEGER NOT NULL, event TEXT NOT NULL)"""
    )


@dataclass(frozen=True)
class Snapshot:
    id: str
    revision: int
    model: dict
    workspace: dict
    semantic_hash: str


class ProjectRepository:
    def __init__(self, db):
        self.db = db

    def get(self, identifier):
        row = self.db.execute(
            "SELECT revision,model,workspace,semantic_hash FROM engineering_projects WHERE id=?",
            (identifier,),
        ).fetchone()
        if row is None:
            raise FileNotFoundError("Engineering project does not exist.")
        return Snapshot(
            identifier, row[0], json.loads(row[1]), json.loads(row[2]), row[3]
        )

    def revisions(self, identifier, before=None):
        if not isinstance(identifier, str):
            raise ValueError("Choose a project.")
        self.get(identifier)
        if before is not None and (type(before) is not int or not 1 <= before < 2**63):
            raise ValueError("Choose a valid project revision cursor.")
        rows = self.db.execute(
            """SELECT revision, command, created_ms, semantic_hash FROM engineering_revisions
               WHERE project_id=? AND (? IS NULL OR revision<?) ORDER BY revision DESC LIMIT 51""",
            (identifier, before, before),
        ).fetchall()
        return {
            "project_id": identifier,
            "before": rows[49][0] if len(rows) > 50 else None,
            "revisions": [
                {
                    "revision": row[0],
                    "command": row[1],
                    "created_ms": row[2],
                    "semantic_hash": row[3],
                }
                for row in rows[:50]
            ],
        }

    def get_revision(self, identifier, revision):
        if (
            not isinstance(identifier, str)
            or type(revision) is not int
            or not 1 <= revision < 2**63
        ):
            raise ValueError("Choose a valid saved revision.")
        row = self.db.execute(
            """SELECT model, workspace, semantic_hash FROM engineering_revisions
               WHERE project_id=? AND revision=?""",
            (identifier, revision),
        ).fetchone()
        if row is None:
            raise FileNotFoundError("Project revision does not exist.")
        return Snapshot(
            identifier, revision, json.loads(row[0]), json.loads(row[1]), row[2]
        )

    def workspace_only_since(self, snapshot, source_revision):
        if not 0 < source_revision < snapshot.revision:
            return False
        return self.db.execute(
            """SELECT 1 FROM engineering_revisions
               WHERE project_id=? AND revision>? AND revision<=?
                 AND (command != 'SetWorkspace' OR semantic_hash != ?)
               LIMIT 1""",
            (snapshot.id, source_revision, snapshot.revision, snapshot.semantic_hash),
        ).fetchone() is None

    def commit(self, identifier, expected_revision, model, workspace, command):
        validate(model)
        if (
            not isinstance(workspace, dict)
            or type(expected_revision) is not int
            or expected_revision < 0
            or not isinstance(command, str)
            or not command
        ):
            raise ValueError("Invalid project command/revision/workspace.")
        if (
            not isinstance(identifier, str)
            or not 1 <= len(identifier) <= 128
            or any(ord(c) < 32 for c in identifier)
        ):
            raise ValueError("Invalid project identity.")
        previous = self.db.execute(
            "SELECT revision,semantic_hash FROM engineering_projects WHERE id=?",
            (identifier,),
        ).fetchone()
        actual = previous[0] if previous else 0
        if actual != expected_revision:
            raise Conflict(
                "Project revision changed; reload before applying this command."
            )
        revision = actual + 1
        semantic_hash = digest(model)
        model_json = encoded(model)
        workspace_json = encoded(workspace)
        if previous:
            changed = self.db.execute(
                "UPDATE engineering_projects SET revision=?,model=?,workspace=?,semantic_hash=? WHERE id=? AND revision=?",
                (
                    revision,
                    model_json,
                    workspace_json,
                    semantic_hash,
                    identifier,
                    actual,
                ),
            ).rowcount
            if changed != 1:
                raise Conflict("Concurrent project mutation.")
        else:
            self.db.execute(
                "INSERT INTO engineering_projects VALUES(?,?,?,?,?)",
                (identifier, revision, model_json, workspace_json, semantic_hash),
            )
        self.db.execute(
            "INSERT INTO engineering_revisions VALUES(?,?,?,?,?,?,?)",
            (
                identifier,
                revision,
                model_json,
                workspace_json,
                semantic_hash,
                command,
                time.time_ns() // 1000000,
            ),
        )
        event = {
            "type": "ProjectChanged",
            "command": command,
            "semantic_changed": not previous or previous[1] != semantic_hash,
            "semantic_hash": semantic_hash,
            "revision": revision,
        }
        self.db.execute(
            "INSERT INTO engineering_events(project_id,revision,event) VALUES(?,?,?)",
            (identifier, revision, encoded(event)),
        )
        return self.get(identifier)

    def restore(self, identifier, expected_revision, revision):
        row = self.db.execute(
            "SELECT model,workspace FROM engineering_revisions WHERE project_id=? AND revision=?",
            (identifier, revision),
        ).fetchone()
        if row is None:
            raise FileNotFoundError("Project revision does not exist.")
        return self.commit(
            identifier,
            expected_revision,
            json.loads(row[0]),
            json.loads(row[1]),
            "RestoreRevision",
        )

    def events(self, identifier, after=0):
        return [
            {"sequence": row[0], **json.loads(row[1])}
            for row in self.db.execute(
                "SELECT sequence,event FROM engineering_events WHERE project_id=? AND sequence>? ORDER BY sequence LIMIT 1000",
                (identifier, after),
            )
        ]
