from contextlib import ExitStack
from hashlib import sha256
from http.client import HTTPConnection
from io import BytesIO
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from engine import ide, server, storage
from engine.project import new_project


class WorkbenchApiTests(unittest.TestCase):
    def setUp(self):
        contexts = ExitStack()
        self.addCleanup(contexts.close)
        directory = contexts.enter_context(tempfile.TemporaryDirectory())
        self.data = Path(directory)
        contexts.enter_context(patch.object(server, "DATA", self.data))
        contexts.enter_context(patch.object(server.Api, "log_message"))
        http = contexts.enter_context(
            server.ThreadingHTTPServer(("127.0.0.1", 0), server.Api)
        )
        thread = threading.Thread(target=http.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        self.http = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
        self.addCleanup(self.http.close)
        self.project = server.save_project(new_project("proximity-led"))
        self.draft_path = f"/api/ide/draft/{self.project['id']}"

    def call(self, path, data=None):
        if data is None:
            self.http.request("GET", path)
        else:
            self.http.request(
                "POST", path, json.dumps(data), {"Content-Type": "application/json"}
            )
        response = self.http.getresponse()
        body = response.read()
        return response.status, (
            json.loads(body)
            if response.getheader("Content-Type") == "application/json"
            else body
        )

    def test_generated_inspection_matches_existing_export_and_build_identity(self):
        status, generated = self.call("/api/ide/generated", self.project)
        self.assertEqual(status, 200)
        status, payload = self.call("/api/source", self.project)
        self.assertEqual(status, 200)
        with ZipFile(BytesIO(payload)) as archive:
            self.assertEqual(
                archive.namelist(), [file["path"] for file in generated["files"]]
            )
            for file in generated["files"]:
                self.assertTrue(file["readonly"])
                self.assertEqual(archive.read(file["path"]).decode(), file["content"])
        composed = server.firmware(self.project)
        self.assertEqual(
            generated["revision"],
            server.content_digest([composed["ini"], composed["source"]]),
        )
        layout_only = {**self.project, "layout": {"boardRotation": 180}}
        self.assertEqual(self.call("/api/ide/generated", layout_only)[1], generated)

    def test_draft_revisions_conflict_diff_restore_and_never_change_generation(self):
        initial = self.call("/api/ide/generated", self.project)[1]
        files = [
            {"path": "user/hardware/extension.cpp", "content": "void example() {}\n"}
        ]
        self.assertEqual(self.call(self.draft_path)[1]["revision"], 0)
        status, saved = self.call(
            self.draft_path, {"expected_revision": 0, "files": files}
        )
        self.assertEqual(status, 200)
        self.assertEqual(saved["revision"], 1)
        self.assertEqual(
            self.call(self.draft_path, {"expected_revision": 0, "files": []})[0], 409
        )
        renamed = [
            {
                "path": "user/renamed.cpp",
                "content": "void example() { digitalWrite(2, HIGH); }\n",
            }
        ]
        status, updated = self.call(
            self.draft_path, {"expected_revision": 1, "files": renamed}
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["revision"], 2)
        self.assertEqual(
            self.call(self.draft_path, {"expected_revision": 2, "files": renamed})[1],
            updated,
        )
        changes = self.call(self.draft_path + "/1/diff")[1]
        self.assertEqual(
            [(file["path"], file["change"]) for file in changes["files"]],
            [("user/hardware/extension.cpp", "deleted"), ("user/renamed.cpp", "added")],
        )
        self.assertIn("+void example()", changes["files"][1]["patch"])
        with ZipFile(BytesIO(self.call(self.draft_path + "/export")[1])) as archive:
            self.assertEqual(archive.namelist(), ["user/renamed.cpp"])
            self.assertEqual(
                archive.read("user/renamed.cpp").decode(), renamed[0]["content"]
            )
        old = self.call(self.draft_path + "/1")[1]
        restored = self.call(
            self.draft_path, {"expected_revision": 2, "files": old["files"]}
        )[1]
        self.assertEqual(restored["revision"], 3)
        self.assertEqual(restored["files"], files)
        self.assertEqual([item["revision"] for item in restored["history"]], [3, 2, 1])
        self.assertEqual(self.call("/api/ide/generated", self.project)[1], initial)
        draft_backup = storage.create_backup(self.data)
        self.assertEqual(storage.status(self.data)["backups"], [draft_backup])

    def test_protected_paths_and_unsaved_expert_jobs_are_rejected(self):
        for path in (
            "src/main.cpp",
            "user/../src/main.cpp",
            "user/CON.cpp",
            "user/a/../../b.cpp",
            "user/foo.exe",
        ):
            with self.subTest(path=path):
                self.assertEqual(
                    self.call(
                        self.draft_path,
                        {
                            "expected_revision": 0,
                            "files": [{"path": path, "content": ""}],
                        },
                    )[0],
                    400,
                )
        self.assertEqual(
            self.call(
                self.draft_path,
                {
                    "expected_revision": 0,
                    "files": [
                        {"path": "user/A.cpp", "content": ""},
                        {"path": "user/a.cpp", "content": ""},
                    ],
                },
            )[0],
            400,
        )
        self.assertEqual(self.call("/api/ide/draft/" + "1" * 32)[0], 404)
        status, result = self.call(
            "/api/job",
            {"project": self.project, "action": "compile", "source_mode": "expert"},
        )
        self.assertEqual(status, 400)
        self.assertIn("source revision", result["error"])


class DraftStorageTests(unittest.TestCase):
    def test_v1_archive_still_restores_and_migrates(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            original = base / "original"
            with storage.database(original) as db:
                db.execute("INSERT INTO projects VALUES ('legacy', '{}', 1)")
                db.execute("DROP TABLE firmware_drafts")
                db.execute("PRAGMA user_version = 1")
            database_file = original / storage.DATABASE
            database_bytes = database_file.read_bytes()
            archived = base / "v06.zip"
            with ZipFile(archived, "w") as archive:
                archive.writestr(storage.DATABASE, database_bytes)
                archive.writestr(
                    "manifest.json",
                    json.dumps(
                        {
                            "schema": 1,
                            "files": {
                                storage.DATABASE: {
                                    "bytes": len(database_bytes),
                                    "sha256": sha256(database_bytes).hexdigest(),
                                }
                            },
                        }
                    ),
                )
            restored = storage.restore_backup(archived, base / "restored")
            with storage.database(restored) as db:
                current = ide.draft(db, "legacy")
                current_revision = db.execute("PRAGMA user_version").fetchone()[0]
            self.assertEqual(current["revision"], 0)
            self.assertEqual(current_revision, storage.SCHEMA)

    def test_v2_archive_keeps_the_full_source_history(self):
        with tempfile.TemporaryDirectory() as folder:
            base = Path(folder)
            original = base / "original"
            with storage.database(original) as db:
                db.execute("INSERT INTO projects VALUES ('example', '{}', 1)")
            for revision, body in enumerate(
                ("void tick() {}", "void tick() { yield(); }")
            ):
                with storage.database(original) as db:
                    ide.save_draft(
                        db,
                        "example",
                        revision,
                        [{"path": "user/tick.cpp", "content": body}],
                    )
            backup = storage.create_backup(original)
            restored = storage.restore_backup(
                storage.snapshot_path(original, backup["name"]), base / "restored"
            )
            with storage.database(restored) as db:
                current = ide.draft(db, "example")
                prior = ide.draft(db, "example", 1)
            self.assertEqual(
                [entry["revision"] for entry in current["history"]], [2, 1]
            )
            self.assertEqual(prior["files"][0]["content"], "void tick() {}")
