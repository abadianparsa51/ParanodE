"""Bounded native stdio IPC boundary over the existing PEE/UPM; no HTTP runtime."""

import argparse, base64, json, os, sqlite3, stat, subprocess, sys, zlib
from pathlib import Path
from dataclasses import asdict
from uuid import uuid4
from zipfile import BadZipFile
from . import (
    storage,
    pee,
    project_core,
    ide,
    ide_build,
    ide_dependencies,
    native_firmware_jobs,
)
from .metrics import resources
from .native_jobs import NativeJobs
from .native_instruments import capabilities as tool_capabilities
from .hdl_adapters import capabilities as hdl_capabilities
from .project import (
    BOARDS,
    CATALOG,
    MODULES,
    validate,
    reconnect,
    firmware,
    simulate_project,
)

MAX_MESSAGE = 100_000


def with_scenario_channels(snapshot):
    model = snapshot["model"]
    installed = {
        part["profile"]
        for part in model["hardware"].get("components", [])
        if part["profile"] in MODULES
    }
    ids, profiles = resources(installed, MODULES, model["display"])
    channels = {
        group: [
            {"id": key, "name": profiles[key]["name"], field: profiles[key][field]}
            for key in ids
            if profiles[key].get(field)
        ]
        for group, field in [("sensors", "metric"), ("actuators", "action")]
    }
    return {**snapshot, "scenario_channels": channels}


class NativeSession:
    def __init__(self, data):
        self.data = Path(data)
        self.jobs = NativeJobs(self.data)

    def dispatch(self, request):
        if (
            not isinstance(request, dict)
            or set(request) != {"id", "method", "params"}
            or not isinstance(request["params"], dict)
        ):
            raise ValueError("IPC requires id, method and params.")
        method, args = request["method"], request["params"]
        if method == "workspaceBackups" and not args:
            return {
                "backups": storage.list_backups(self.data),
                "copies": storage.list_restored_workspaces(self.data),
            }
        if method == "openWorkspaceCopy" and set(args) == {"name"}:
            return {
                "opened": str(storage.restored_workspace_path(self.data, args["name"]))
            }
        if method == "exportWorkspaceBackup" and set(args) == {"name", "path"}:
            return {"exported": str(storage.export_backup(self.data, args["name"], args["path"]))}
        if method == "createWorkspaceBackup" and not args:
            with self.jobs.workspace_lease():
                created = storage.create_backup(self.data)
            return {"backup": created, "backups": storage.list_backups(self.data)}
        if method == "restoreWorkspaceBackup" and set(args) == {"name"}:
            archive = storage.snapshot_path(self.data, args["name"])
            return self.restore_workspace(archive)
        if method == "importWorkspaceBackup" and set(args) == {"path"}:
            if not isinstance(args["path"], str) or not Path(args["path"]).is_absolute():
                raise ValueError("Choose a local workspace backup file.")
            flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
            with os.fdopen(os.open(args["path"], flags), "rb") as archive:
                if not stat.S_ISREG(os.fstat(archive.fileno()).st_mode):
                    raise ValueError("Choose a regular workspace backup file.")
                return self.restore_workspace(archive)
        if method == "firmwareScaffold" and set(args) == {"mode"}:
            if (
                not isinstance(args["mode"], str)
                or args["mode"] not in ide_build.SCAFFOLDS
            ):
                raise ValueError("Choose a Hybrid or Expert scaffold.")
            return ide_build.SCAFFOLDS[args["mode"]]
        if method == "boardCatalog" and not args:
            return [
                {
                    key: board[key]
                    for key in ("id", "name", "chip", "description", "flash", "pins")
                }
                for board in CATALOG["boards"]
            ]
        with storage.database(self.data) as db:
            engine = pee.EngineeringEngine(db, validate, reconnect, BOARDS, MODULES)
            if method == "circuitComponentCatalog" and not args:
                return {
                    "primitives": [
                        profile
                        for profile in engine.registry.values()
                        if profile["electrical_model"] == "ideal-primitive"
                    ],
                    "pins": {
                        identity: list(profile["pins"])
                        for identity, profile in engine.registry.items()
                    },
                }
            if method == "createProject" and set(args) == {"name"}:
                db.execute("BEGIN IMMEDIATE")
                return with_scenario_channels(engine.create_project(args["name"]))
            if method in (
                "packageCatalog",
                "packageImport",
                "packageChange",
                "packagePermission",
                "packageExecute",
            ):
                from . import package_manager

                return package_manager.native(self.data, engine, method, args)
            if method in ("toolCapabilities", "jobStatus") and set(args) == {
                "project_id"
            }:
                snapshot = engine.projects.get(args["project_id"])
                if method == "toolCapabilities":
                    return tool_capabilities(snapshot.model["hardware"]["board"])
                return self.jobs.status(snapshot.id)
            if method == "hdlCapabilities" and not args:
                return hdl_capabilities()
            if method in ("jobCancel", "jobResult") and set(args) == {
                "project_id",
                "id",
            }:
                snapshot = engine.projects.get(args["project_id"])
                if not isinstance(args["id"], str):
                    raise ValueError("Choose a job or result identifier.")
                if method == "jobCancel":
                    return self.jobs.request_cancel(snapshot.id, args["id"])
                result = engine.result(snapshot.id, args["id"])
                draft_revision = result["evidence"].get("source_revision")
                if (
                    draft_revision is not None
                    and ide.snapshot(db, snapshot.id)["revision"] != draft_revision
                ):
                    result["stale"] = True
                return result
            if method == "jobStart" and set(args) == {
                "project_id",
                "expected_revision",
                "operation",
                "arguments",
            }:
                snapshot = engine.projects.get(args["project_id"])
                if (
                    type(args["expected_revision"]) is not int
                    or snapshot.revision != args["expected_revision"]
                ):
                    raise project_core.Conflict(
                        "Project revision changed; reload before engineering execution."
                    )
                return self.jobs.start(
                    engine, snapshot, args["operation"], args["arguments"]
                )
            if method == "projects":
                if args:
                    raise ValueError("projects accepts no parameters.")
                return [
                    with_scenario_channels(engine.snapshot(row[0]))
                    for row in db.execute(
                        "SELECT id FROM engineering_projects ORDER BY id"
                    )
                ]
            if method == "capabilities" and not args:
                return {
                    "sensors": [
                        {"id": key, "name": module["name"], "metric": module["metric"]}
                        for key, module in MODULES.items()
                        if module.get("metric")
                    ],
                    "actuators": [
                        {"id": key, "name": module["name"], "action": module["action"]}
                        for key, module in MODULES.items()
                        if module.get("action")
                    ],
                }
            if method == "simulate" and set(args) == {
                "project_id",
                "expected_revision",
                "duration",
                "inputs",
            }:
                db.execute("BEGIN IMMEDIATE")
                snapshot = engine.projects.get(args["project_id"])
                if (
                    type(args["expected_revision"]) is not int
                    or snapshot.revision != args["expected_revision"]
                ):
                    raise project_core.Conflict(
                        "Project revision changed; reload before simulation."
                    )
                evidence = simulate_project(
                    engine.projection(snapshot), args["duration"], args["inputs"]
                )
                return engine.record_result(
                    snapshot.id,
                    snapshot.revision,
                    snapshot.semantic_hash,
                    "simulation",
                    evidence,
                )
            if method == "snapshot" and set(args) == {"project_id"}:
                return with_scenario_channels(engine.snapshot(args["project_id"]))
            if method == "projectRevisions" and set(args) == {"project_id", "before"}:
                return engine.projects.revisions(args["project_id"], args["before"])
            if method == "projectRevision" and set(args) == {"project_id", "revision"}:
                db.execute("BEGIN")
                historical = engine.projects.get_revision(
                    args["project_id"], args["revision"]
                )
                return {
                    **asdict(historical),
                    "current_revision": engine.projects.get(historical.id).revision,
                }
            if (
                method == "sourceDraft"
                and set(args) in ({"project_id"}, {"project_id", "revision"})
            ) or (method == "sourceDiff" and set(args) == {"project_id", "revision"}):
                db.execute("BEGIN")
                snapshot = engine.projects.get(args["project_id"])
                revision = args.get("revision")
                if "revision" in args and (
                    type(revision) is not int or not 0 <= revision <= ide.MAX_REVISIONS
                ):
                    raise ValueError("Choose a saved source revision.")
                if method == "sourceDiff":
                    return ide.diff(db, snapshot.id, revision)
                return ide.draft(db, snapshot.id, revision)
            if method == "saveSourceDraft" and set(args) == {
                "project_id",
                "expected_revision",
                "files",
            }:
                snapshot = engine.projects.get(args["project_id"])
                return ide.save_draft(
                    db, snapshot.id, args["expected_revision"], args["files"]
                )
            if method == "inspectFirmwareSource" and set(args) == {
                "project_id",
                "expected_revision",
                "arguments",
            }:
                db.execute("BEGIN")
                snapshot = engine.projects.get(args["project_id"])
                if (
                    type(args["expected_revision"]) is not int
                    or snapshot.revision != args["expected_revision"]
                ):
                    raise project_core.Conflict(
                        "Project revision changed; reload before inspecting firmware."
                    )
                if not isinstance(args["arguments"], dict) or set(args["arguments"]) - {
                    "mode",
                    "source_revision",
                }:
                    raise ValueError("Choose a source mode and its saved revision.")
                project, mode, draft, _ = native_firmware_jobs.freeze(
                    engine, snapshot, "build", args["arguments"]
                )
                if draft is None:
                    inspection = ide.inspect_generated(project)
                else:
                    _, requested = ide_build.checked_snapshot(project, mode, draft)
                    _, lock = ide_dependencies.resolve(
                        self.data, requested, lambda _: None, existing_only=True
                    )
                    prepared = ide_build.prepare(project, mode, draft, lock)
                    inspection = {
                        "source_mode": mode,
                        "source_revision": draft["revision"],
                        "source_identity": prepared["source_identity"],
                        "composition_sha256": prepared["composition_sha256"],
                        "files": [
                            {**file, "readonly": True}
                            for file in prepared["build_files"]
                        ],
                    }
                return {
                    **inspection,
                    "project_id": snapshot.id,
                    "project_revision": snapshot.revision,
                    "semantic_hash": snapshot.semantic_hash,
                }
            if method == "tool" and set(args) == {
                "project_id",
                "expected_revision",
                "operation",
                "arguments",
            }:
                snapshot = engine.projects.get(args["project_id"])
                if (
                    type(args["expected_revision"]) is not int
                    or snapshot.revision != args["expected_revision"]
                ):
                    raise project_core.Conflict(
                        "Project revision changed; reload before engineering execution."
                    )
                if not isinstance(args["operation"], str) or not isinstance(
                    args["arguments"], dict
                ):
                    raise ValueError(
                        "Engineering tools require an operation and typed arguments."
                    )
                kind, evidence = engine.tool_evidence(
                    snapshot, args["operation"], args["arguments"]
                )
                if not db.in_transaction:
                    db.execute("BEGIN IMMEDIATE")
                return engine.record_result(
                    snapshot.id,
                    snapshot.revision,
                    snapshot.semantic_hash,
                    kind,
                    evidence,
                )
            if method == "importPcbTracks" and set(args) == {
                "project_id",
                "expected_revision",
                "base_result_id",
                "path",
            }:
                from .kicad_adapter import MAX_ARTIFACT

                if not isinstance(args["path"], str):
                    raise ValueError("Choose a local KiCad board file.")
                path = Path(args["path"])
                if not path.is_absolute() or path.is_symlink() or not path.is_file():
                    raise ValueError("Choose a regular local KiCad board file.")
                flags = (
                    os.O_RDONLY
                    | getattr(os, "O_NONBLOCK", 0)
                    | getattr(os, "O_NOFOLLOW", 0)
                    | getattr(os, "O_BINARY", 0)
                )
                with os.fdopen(os.open(path, flags), "rb") as file:
                    metadata = os.fstat(file.fileno())
                    if (
                        not stat.S_ISREG(metadata.st_mode)
                        or metadata.st_size > MAX_ARTIFACT
                    ):
                        raise ValueError(
                            "Choose a regular KiCad board file up to 2 MiB."
                        )
                    content = file.read(MAX_ARTIFACT + 1)
                if len(content) > MAX_ARTIFACT:
                    raise ValueError("KiCad board exceeds 2 MiB.")
                request = {
                    "command": "SynchronizeKiCadTracks",
                    "expected_revision": args["expected_revision"],
                    "arguments": {
                        "base_result_id": args["base_result_id"],
                        "board_content": base64.b64encode(content).decode("ascii"),
                    },
                }
                db.execute("BEGIN IMMEDIATE")
                return with_scenario_channels(
                    engine.command(args["project_id"], request)
                )
            if method == "command" and set(args) == {"project_id", "request"}:
                db.execute("BEGIN IMMEDIATE")
                return with_scenario_channels(
                    engine.command(args["project_id"], args["request"])
                )
            if method == "events" and set(args) == {"project_id", "after"}:
                if type(args["after"]) is not int or args["after"] < 0:
                    raise ValueError("Invalid event cursor.")
                return engine.projects.events(args["project_id"], args["after"])
            if method in ("validate", "firmware", "circuit") and set(args) == {
                "project_id",
                "expected_revision",
            }:
                snapshot = engine.projects.get(args["project_id"])
                if (
                    type(args["expected_revision"]) is not int
                    or snapshot.revision != args["expected_revision"]
                ):
                    raise project_core.Conflict(
                        "Project revision changed; reload before engineering execution."
                    )
                if method == "circuit":
                    kind, evidence = engine.tool_evidence(snapshot, "circuit", {})
                    return engine.record_result(
                        snapshot.id,
                        snapshot.revision,
                        snapshot.semantic_hash,
                        kind,
                        evidence,
                    )
                project = engine.projection(snapshot)
                evidence = (
                    validate(project) if method == "validate" else firmware(project)
                )
                return engine.record_result(
                    snapshot.id,
                    snapshot.revision,
                    snapshot.semantic_hash,
                    "validation" if method == "validate" else "firmware",
                    evidence,
                )
            raise ValueError("Unknown native method or invalid parameters.")

    def restore_workspace(self, archive):
        recovery = self.data / "recovery"
        if recovery.is_symlink():
            raise ValueError("The workspace recovery directory must be a local directory.")
        recovery.mkdir(parents=True, exist_ok=True)
        try:
            restored = storage.restore_backup(archive, recovery / f"restored-{uuid4().hex}")
        except (BadZipFile, zlib.error) as error:
            raise ValueError("The selected workspace backup is not a valid ZIP archive.") from error
        except sqlite3.DatabaseError as error:
            raise ValueError("The backup contains an unreadable workspace database.") from error
        return {
            "restored": str(restored),
            "restored_name": restored.name,
            "backups": storage.list_backups(self.data),
            "copies": storage.list_restored_workspaces(self.data),
        }

    def handle(self, request):
        identifier = request.get("id") if isinstance(request, dict) else None
        try:
            return {"id": identifier, "result": self.dispatch(request)}
        except (ValueError, FileNotFoundError) as error:
            return {
                "id": identifier,
                "error": {
                    "code": (
                        "conflict"
                        if isinstance(error, (project_core.Conflict, ide.Conflict))
                        else "invalid_request"
                    ),
                    "message": str(error),
                },
            }
        except (RuntimeError, OSError, subprocess.SubprocessError) as error:
            return {
                "id": identifier,
                "error": {"code": "engineering_failed", "message": str(error)},
            }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, type=Path)
    args = parser.parse_args()
    session = NativeSession(args.data)
    while True:
        line = sys.stdin.buffer.readline(ide.MAX_REQUEST_BYTES + 1)
        if not line:
            session.jobs.shutdown()
            return
        try:
            request = json.loads(line) if len(line) <= ide.MAX_REQUEST_BYTES else None
        except (ValueError, UnicodeError, RecursionError):
            request = None
        if len(line) > MAX_MESSAGE and not (
            isinstance(request, dict) and request.get("method") == "saveSourceDraft"
        ):
            print(
                json.dumps(
                    {
                        "id": None,
                        "error": {
                            "code": "message_too_large",
                            "message": "Native IPC message exceeds the operation limit.",
                        },
                    }
                ),
                flush=True,
            )
            session.jobs.shutdown()
            raise SystemExit(2)
        response = (
            session.handle(request)
            if request is not None
            else {
                "id": None,
                "error": {"code": "invalid_json", "message": "Malformed IPC JSON."},
            }
        )
        print(json.dumps(response, ensure_ascii=True, allow_nan=False), flush=True)


if __name__ == "__main__":
    main()
