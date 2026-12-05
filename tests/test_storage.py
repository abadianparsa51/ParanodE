from contextlib import closing
from http.client import HTTPConnection
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from engine import devices, server, storage
from engine.project import new_project, validate


class WorkspaceStorageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.root = self.directory / "workspace"
        self.root.mkdir()

    def test_legacy_database_is_migrated_in_place(self):
        project = new_project("proximity-led") | {"layout": {"boardRotation": 180}}
        with closing(sqlite3.connect(self.root / storage.DATABASE)) as legacy, legacy:
            legacy.execute(
                "CREATE TABLE projects (id TEXT PRIMARY KEY, document TEXT NOT NULL, updated INTEGER NOT NULL)"
            )
            legacy.execute(
                "INSERT INTO projects VALUES (?, ?, ?)",
                ("existing", json.dumps(project), 1),
            )
            devices.migrate(legacy)
            devices.observe(legacy, "a" * 12, "COM3", "b" * 16, "c" * 16)
        with storage.database(self.root) as db:
            self.assertEqual(
                db.execute("PRAGMA user_version").fetchone()[0], storage.SCHEMA
            )
            self.assertEqual(db.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(db.execute("PRAGMA synchronous").fetchone()[0], 2)
            self.assertEqual(
                json.loads(db.execute("SELECT document FROM projects").fetchone()[0]),
                project,
            )
            self.assertEqual(devices.inventory(db)["devices"][0]["port"], "COM3")

    def test_online_snapshot_preserves_project_state_and_restores_to_new_directory(
        self,
    ):
        project = new_project("proximity-led")
        project["layout"] = {
            "modules": {"hc-sr04": {"x": -15, "y": 30, "side": "left"}}
        }
        project["packageLock"] = validate(project)["packageLock"]
        project["rules"][0]["composer"] = {
            "where": {
                "kind": "comparison",
                "source": "hc-sr04",
                "op": "lt",
                "threshold": 24,
            },
            "actions": [{"target": "led", "value": 1, "delayMs": 200}],
            "release": {"mode": "duration", "ms": 1000},
        }
        for name, value in {
            "config/settings.json": b'{"locale":"fa"}',
            "artifacts/firmware.bin": b"firmware",
            "scenario-keys/signer.der": b"public key",
            "last-job.json": b'{"state":"complete"}',
        }.items():
            storage.atomic_write(self.root / name, value)
        with patch.object(server, "DATA", self.root):
            saved = server.save_project(project)
        with storage.database(self.root) as writer:
            devices.observe(writer, "a" * 12, "COM3", "b" * 16, "c" * 16)
        with storage.database(self.root) as writer:
            writer.execute(
                "DELETE FROM projects"
            )  # Still uncommitted during the online backup.
            backup = storage.create_backup(self.root)
            writer.rollback()
        archive = storage.snapshot_path(self.root, backup["name"])
        checked = storage.status(self.root)
        self.assertEqual(checked["database"], "ok")
        self.assertGreater(checked["free_bytes"], 0)
        self.assertEqual(checked["backups"], [backup])
        restored = storage.restore_backup(archive, self.directory / "restored")
        with patch.object(server, "DATA", restored):
            self.assertEqual(server.list_projects(), [saved])
            self.assertEqual(len(server.project_history(saved["id"])), 1)
            with server.database() as db:
                self.assertEqual(
                    devices.inventory(db)["devices"][0]["reported"], "c" * 16
                )
        self.assertEqual(
            (restored / "config/settings.json").read_bytes(), b'{"locale":"fa"}'
        )
        self.assertEqual(
            (restored / "artifacts/firmware.bin").read_bytes(), b"firmware"
        )
        self.assertEqual(
            (restored / "scenario-keys/signer.der").read_bytes(), b"public key"
        )
        with self.assertRaisesRegex(ValueError, "already exists"):
            storage.restore_backup(archive, restored)

    def test_corrupt_snapshot_leaves_no_destination_and_cannot_escape(self):
        storage.atomic_write(self.root / "config/settings.json", b"keep")
        backup = storage.create_backup(self.root)
        archive = storage.snapshot_path(self.root, backup["name"])
        with ZipFile(archive) as original:
            contents = {entry: original.read(entry) for entry in original.namelist()}
        target = self.directory / "restored"
        damaged = self.directory / "damaged.zip"
        cases = [
            ({**contents, "config/settings.json": b"oops"}, "integrity check failed"),
            ({**contents, "../outside.txt": b"escape"}, "unsupported paths"),
        ]
        for entries, message in cases:
            with self.subTest(message=message):
                with ZipFile(damaged, "w") as modified:
                    for name, content in entries.items():
                        modified.writestr(name, content)
                with self.assertRaisesRegex(ValueError, message):
                    storage.restore_backup(damaged, target)
                self.assertFalse(target.exists())
                self.assertFalse((self.directory / "outside.txt").exists())
        self.assertEqual((self.root / "config/settings.json").read_bytes(), b"keep")

    def test_failed_atomic_replace_preserves_previous_contents(self):
        path = self.root / "last-job.json"
        storage.atomic_write(path, b"previous")
        with patch.object(storage.os, "replace", side_effect=OSError("replace failed")):
            with self.assertRaisesRegex(OSError, "replace failed"):
                storage.atomic_write(path, b"new")
        self.assertEqual(path.read_bytes(), b"previous")
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_crash_recovery_closes_interrupted_history_without_a_job_file(self):
        with patch.object(server, "DATA", self.root), patch.object(server, "job", None):
            project = new_project("proximity-led")
            with server.database() as db:
                devices.begin(
                    db, "interrupted", "flash", project, "COM3", "a" * 16, "b" * 16
                )
            server.recover_interrupted_jobs()
            with server.database() as db:
                attempt = devices.inventory(db)["unlinked"][0]
        self.assertEqual(attempt["state"], "failed")
        self.assertIn("before runtime verification", attempt["detail"])

    def test_loopback_backup_can_be_created_and_downloaded(self):
        with (
            patch.object(server, "DATA", self.root),
            patch.object(server, "job", None),
            patch.object(server.Api, "log_message"),
            server.ThreadingHTTPServer(("127.0.0.1", 0), server.Api) as http,
        ):
            thread = threading.Thread(target=http.serve_forever)
            thread.start()
            connection = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
            try:
                connection.request(
                    "POST",
                    "/api/storage/backup",
                    "{}",
                    {"Content-Type": "application/json"},
                )
                response = connection.getresponse()
                self.assertEqual(response.status, 201)
                backup = json.loads(response.read())
                connection.request("GET", f"/api/storage/backup/{backup['name']}")
                response = connection.getresponse()
                self.assertEqual(response.status, 200)
                self.assertEqual(response.getheader("Content-Type"), "application/zip")
                with ZipFile(io.BytesIO(response.read())) as archive:
                    self.assertIn(storage.DATABASE, archive.namelist())
                connection.request("GET", "/api/storage")
                response = connection.getresponse()
                self.assertEqual(json.loads(response.read())["backups"], [backup])
                connection.request(
                    "GET", "/api/storage/backup/%2e%2e%2fprojects.sqlite"
                )
                response = connection.getresponse()
                self.assertEqual(response.status, 404)
                response.read()
            finally:
                connection.close()
                http.shutdown()
                thread.join()
