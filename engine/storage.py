"""Durable workspace storage, backup, and recovery into a separate data directory."""

import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import sqlite3
import tempfile
import uuid
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

from . import devices, gps, ide, scenario_packages, project_core, pee, mqtt_local

DATABASE = "projects.sqlite"
SCHEMA = 6
BACKUP_SCHEMA = 1
SNAPSHOT = re.compile(r"paos-\d{8}T\d{6}Z-[0-9a-f]{32}\.zip")
RESTORED = re.compile(r"restored-[0-9a-f]{32}")
MAX_ENTRIES = 10_000
BUFFER_SIZE = 1024 * 1024
TABLES = {"projects", "project_revisions", "managed_devices", "deployment_attempts", "scenario_packages"}


def sync_directory(path):
    if os.name != "nt":
        fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}-")
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
        sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


@contextmanager
def file_lock(path, conflict):
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise RuntimeError(conflict) from error
        yield


def migrate(db):
    db.execute("BEGIN IMMEDIATE")
    version = db.execute("PRAGMA user_version").fetchone()[0]
    if version > SCHEMA:
        raise ValueError("The workspace was created by a newer PA OS version.")
    if version == SCHEMA:
        return
    db.execute("""CREATE TABLE IF NOT EXISTS projects (
        id TEXT PRIMARY KEY, document TEXT NOT NULL, updated INTEGER NOT NULL
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS project_revisions (
        revision INTEGER PRIMARY KEY, project_id TEXT NOT NULL,
        document TEXT NOT NULL, saved INTEGER NOT NULL
    )""")
    db.execute("""CREATE INDEX IF NOT EXISTS project_revisions_lookup
        ON project_revisions(project_id, revision DESC)""")
    devices.migrate(db)
    scenario_packages.migrate(db)
    ide.migrate(db)
    gps.migrate(db)
    project_core.migrate(db)
    pee.migrate(db)
    mqtt_local.migrate(db)
    repository = project_core.ProjectRepository(db)
    for identifier, document in db.execute("SELECT id,document FROM projects").fetchall():
        if db.execute("SELECT 1 FROM engineering_projects WHERE id=?", (identifier,)).fetchone():
            continue
        legacy = json.loads(document)
        workspace = {"layout": legacy["layout"]} if "layout" in legacy else {}
        try:
            model = project_core.from_legacy(legacy)
        except ValueError:
            # Preserve historical incomplete drafts verbatim; no executable conversion is claimed.
            model = {"schema": project_core.SCHEMA, "metadata": {"name": str(legacy.get("name") or "Recovered legacy draft")},
                     **{key: {} for key in project_core.SECTIONS}}
            model["extensions"] = {"unconverted_legacy": legacy, "migration_status": "requires-review"}
        repository.commit(identifier, 0, model, workspace, "MigrateLegacyProject")
    db.execute(f"PRAGMA user_version = {SCHEMA}")


@contextmanager
def database(root):
    root.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(root / DATABASE, timeout=10)) as db:
        db.row_factory = sqlite3.Row
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA:
            raise ValueError("The workspace was created by a newer PA OS version.")
        if db.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            db.execute("PRAGMA journal_mode = WAL")
        db.execute("PRAGMA synchronous = FULL")
        if version != SCHEMA:
            with db:
                migrate(db)
        with db:
            yield db


def snapshot_path(root, name):
    if not isinstance(name, str) or not SNAPSHOT.fullmatch(name):
        raise ValueError("Select a PA OS backup by its archive name.")
    path = root / "recovery" / name
    if path.parent.is_symlink() or path.is_symlink() or not path.is_file():
        raise FileNotFoundError("The selected backup does not exist.")
    return path


def snapshot_info(path):
    stat = path.stat()
    return {"name": path.name, "bytes": stat.st_size, "created_ms": stat.st_mtime_ns // 1_000_000}


def export_backup(root, name, destination):
    archive = snapshot_path(root, name)
    if not isinstance(destination, str):
        raise ValueError("Choose a local ZIP destination.")
    target = Path(destination)
    if not target.is_absolute() or target.suffix.lower() != ".zip":
        raise ValueError("Choose an absolute path for the exported ZIP.")
    if target.resolve() == archive.resolve():
        raise ValueError("Choose a different destination for the backup.")
    with tempfile.TemporaryDirectory(dir=target.parent, prefix=".paos-export-") as work:
        temporary = Path(work) / "backup.zip"
        with archive.open("rb") as source, temporary.open("xb") as output:
            shutil.copyfileobj(source, output, BUFFER_SIZE)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, target)
        sync_directory(target.parent)
    return target


def verify_database(db):
    version = db.execute("PRAGMA user_version").fetchone()[0]
    names = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    required = TABLES | {"firmware_drafts"} if version >= 2 else TABLES
    if version >= 3:
        required |= {"gps_observations"}
    if version >= 4:
        required |= {"engineering_projects", "engineering_revisions", "engineering_events"}
    if version >= 5:
        required |= {"engineering_results"}
    if version >= 6:
        required |= {"mqtt_outbox"}
    if not 1 <= version <= SCHEMA or not required <= names or db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("The backup contains an unsupported or corrupt workspace database.")


def status(root):
    usage = shutil.disk_usage(root)
    database_path = root / DATABASE
    if database_path.is_file():
        try:
            with closing(sqlite3.connect(database_path.as_uri() + "?mode=ro", uri=True)) as db:
                healthy = db.execute("PRAGMA quick_check(1)").fetchone() == ("ok",)
            database_state = "ok" if healthy else "check-failed"
        except sqlite3.Error:
            database_state = "unavailable"
    else:
        database_state = "not-created"
    return {"path": str(root), "total_bytes": usage.total, "used_bytes": usage.used, "free_bytes": usage.free,
            "database": database_state, "backups": list_backups(root)}


def list_backups(root):
    backups = []
    recovery = root / "recovery"
    for path in (() if recovery.is_symlink() else recovery.glob("paos-*.zip")):
        if SNAPSHOT.fullmatch(path.name) and not path.is_symlink() and path.is_file():
            try:
                backups.append(snapshot_info(path))
            except FileNotFoundError:
                continue
    return sorted(backups, key=lambda item: (item["created_ms"], item["name"]), reverse=True)


def restored_workspace_path(root, name):
    if not isinstance(name, str) or not RESTORED.fullmatch(name):
        raise ValueError("Select a restored workspace by its recovery name.")
    path = root / "recovery" / name
    database_path = path / DATABASE
    if (path.parent.is_symlink() or path.is_symlink() or not path.is_dir()
            or database_path.is_symlink() or not database_path.is_file()):
        raise FileNotFoundError("The restored workspace directory is unavailable.")
    return path.absolute()


def list_restored_workspaces(root):
    recovery = root / "recovery"
    if recovery.is_symlink():
        return []
    copies = []
    for path in recovery.glob("restored-*"):
        try:
            copies.append(snapshot_info(restored_workspace_path(root, path.name)))
        except (FileNotFoundError, ValueError):
            continue
    return sorted(copies, key=lambda item: (item["created_ms"], item["name"]), reverse=True)


def backup_entry(name):
    if name in (DATABASE, "last-job.json"):
        return True
    if name.startswith("ide-libraries/"):
        parts = name.split("/")
        safe = (3 <= len(parts) <= 18 and len(name) <= 400 and re.fullmatch(r"[a-f0-9]{64}", parts[1])
                and all(part not in ("", ".", "..") and not part.endswith((".", " "))
                        and not PureWindowsPath(part).is_reserved()
                        and not any(ord(c) < 32 or c in ':\\' for c in part) for part in parts))
        return bool(safe and ((len(parts) == 3 and parts[2] == "locked.json")
                            or len(parts) >= 5 and parts[2] == "packages"))
    directory, separator, filename = name.partition("/")
    extensions = {"artifacts": (".bin", ".json"), "scenario-keys": (".der",), "config": (".json",)}
    return (bool(separator) and directory in extensions and not PureWindowsPath(filename).is_reserved()
            and bool(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}", filename))
            and filename.endswith(extensions[directory]))


def transfer(source, target):
    digest = sha256()
    size = 0
    while chunk := source.read(BUFFER_SIZE):
        digest.update(chunk)
        size += len(chunk)
        target.write(chunk)
    return {"bytes": size, "sha256": digest.hexdigest()}


def create_backup(root):
    recovery = root / "recovery"
    if recovery.is_symlink():
        raise ValueError("The workspace recovery directory must be a local directory.")
    recovery.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = recovery / f"paos-{stamp}-{uuid.uuid4().hex}.zip"
    with tempfile.TemporaryDirectory(dir=recovery, prefix=".paos-backup-") as work:
        snapshot = Path(work) / DATABASE
        with database(root) as source, closing(sqlite3.connect(snapshot)) as replica:
            source.backup(replica)
            replica.execute("PRAGMA journal_mode = DELETE")
            verify_database(replica)
        files = [(DATABASE, snapshot)]
        for path in [root / "last-job.json", *(path for name in ("artifacts", "config", "scenario-keys")
                                               for path in (root / name).glob("*"))]:
            relative = path.relative_to(root).as_posix()
            if backup_entry(relative) and path.is_file() and not path.is_symlink() and not path.parent.is_symlink():
                files.append((relative, path))
        library_root = root / "ide-libraries"
        if library_root.is_dir() and not library_root.is_symlink() and library_root.resolve().is_relative_to(root.resolve()):
            for cache in library_root.iterdir():
                if cache.is_dir() and (cache / "locked.json").is_file():
                    for path in cache.rglob("*"):
                        relative = path.relative_to(root).as_posix()
                        if backup_entry(relative) and path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(library_root.resolve()):
                            files.append((relative, path))
        if len(files) > MAX_ENTRIES:
            raise ValueError("This workspace has too many files for one backup.")
        temporary = Path(work) / target.name
        entries = {}
        with ZipFile(temporary, "w", ZIP_DEFLATED) as archive:
            for name, path in sorted(files):
                with path.open("rb") as source, archive.open(name, "w", force_zip64=True) as output:
                    entries[name] = transfer(source, output)
            manifest = json.dumps({"schema": BACKUP_SCHEMA, "files": entries}, sort_keys=True).encode()
            if len(manifest) > 2 * BUFFER_SIZE:
                raise ValueError("This workspace has too much backup integrity metadata for one archive.")
            archive.writestr("manifest.json", manifest)
        with temporary.open("r+b") as handle:
            os.fsync(handle.fileno())
        os.replace(temporary, target)
        sync_directory(recovery)
    return snapshot_info(target)


def archive_entries(archive):
    entries = archive.infolist()
    names = {entry.filename for entry in entries}
    if (len(entries) > MAX_ENTRIES + 1 or len({name.casefold() for name in names}) != len(entries)
            or "manifest.json" not in names or DATABASE not in names or any(entry.flag_bits & 1 for entry in entries)
            or any(name != "manifest.json" and not backup_entry(name) for name in names)):
        raise ValueError("The backup is missing required files or contains unsupported paths.")
    if archive.getinfo("manifest.json").file_size > 2 * BUFFER_SIZE:
        raise ValueError("The backup manifest is too large.")
    manifest = json.loads(archive.read("manifest.json"))
    files = manifest.get("files") if isinstance(manifest, dict) else None
    if not isinstance(files, dict) or manifest.get("schema") != BACKUP_SCHEMA or files.keys() != names - {"manifest.json"}:
        raise ValueError("The backup manifest does not match the archive.")
    for name, record in files.items():
        if (not isinstance(record, dict) or type(record.get("bytes")) is not int
                or record["bytes"] != archive.getinfo(name).file_size
                or not isinstance(record.get("sha256"), str) or not re.fullmatch(r"[a-f0-9]{64}", record["sha256"])):
            raise ValueError("The backup contains an invalid integrity record.")
    return files


def restore_backup(archive_path, destination):
    destination = destination.absolute()
    if destination.exists() or destination.is_symlink():
        raise ValueError("Restore destination already exists. Choose a new workspace directory.")
    with ZipFile(archive_path, "r") as archive:
        files = archive_entries(archive)
        if shutil.disk_usage(destination.parent).free < sum(record["bytes"] for record in files.values()):
            raise ValueError("There is insufficient free space to restore the workspace.")
        with tempfile.TemporaryDirectory(dir=destination.parent, prefix=".paos-restore-") as work:
            staged = Path(work) / "restored"
            staged.mkdir(mode=0o700)
            for name, record in files.items():
                path = staged / name
                path.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as source, path.open("xb") as target:
                    if transfer(source, target) != record:
                        raise ValueError(f"Backup integrity check failed for {name}.")
                    target.flush()
                    os.fsync(target.fileno())
                if path.parent != staged:
                    sync_directory(path.parent)
            uri = (staged / DATABASE).as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True)) as db:
                verify_database(db)
            sync_directory(staged)
            if destination.exists() or destination.is_symlink():
                raise ValueError("Restore destination already exists. Choose a new workspace directory.")
            staged.rename(destination)
            sync_directory(destination.parent)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("status", "backup"):
        commands.add_parser(name).add_argument("--data", type=Path,
                                             default=Path(os.environ.get("PAOS_DATA", ".work")))
    restore = commands.add_parser("restore")
    restore.add_argument("archive", type=Path)
    restore.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "restore":
            result = {"restored": str(restore_backup(args.archive, args.destination))}
        else:
            root = args.data.resolve()
            result = status(root) if args.command == "status" else create_backup(root)
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, sqlite3.Error, BadZipFile) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
