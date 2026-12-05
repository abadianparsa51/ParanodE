import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from engine import ide, ide_build, ide_dependencies, server, storage
from engine.project import new_project, firmware


class SourceModeTests(unittest.TestCase):
    def setUp(self):
        self.project = new_project("proximity-led")
        self.project["id"] = "a" * 32

    def snapshot(self, mode):
        return {"revision": 1, "files": [dict(ide_build.SCAFFOLDS[mode])]}

    def test_source_identity_expert_contract_and_immutable_staging(self):
        hybrid = ide_build.prepare(self.project, "hybrid", self.snapshot("hybrid"))
        expert = ide_build.prepare(self.project, "expert", self.snapshot("expert"))
        self.assertNotEqual(hybrid["source_identity"], expert["source_identity"])
        self.assertNotEqual(
            firmware(self.project)["source_identity"], hybrid["source_identity"]
        )
        self.assertIn("void paosBegin()", expert["source"])
        self.assertNotIn("@USER", expert["source"])
        self.assertEqual(expert["plan"]["rules"], [])
        modified = self.snapshot("hybrid")
        modified["files"][0]["content"] += "\n// changed\n"
        self.assertNotEqual(
            hybrid["source_identity"],
            ide_build.prepare(self.project, "hybrid", modified)["source_identity"],
        )
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            ide_build.write_build(expert, folder)
            self.assertTrue(
                (folder / "src/main.cpp").read_text().startswith("#include <Arduino.h>")
            )
            self.assertIn(
                "void paosPoll()", (folder / "src/paos-runtime.cpp").read_text()
            )
            (folder / "src/untracked.cpp").write_text("int untracked;")
            with self.assertRaisesRegex(ValueError, "Unexpected source"):
                ide_build.write_build(expert, folder)

    def test_source_and_dependency_validation(self):
        with self.assertRaisesRegex(ValueError, "main.cpp"):
            ide_build.prepare(self.project, "expert", self.snapshot("hybrid"))
        with self.assertRaisesRegex(ValueError, "retains"):
            ide_build.prepare(self.project, "hybrid", self.snapshot("expert"))
        for dependency in [
            {"name": "https://example.com/code", "version": "1.2.3"},
            {"name": "owner/lib", "version": "^1.2.3"},
            {"name": "owner/lib; echo x", "version": "1.2.3"},
        ]:
            with self.subTest(dependency=dependency), self.assertRaises(ValueError):
                ide_build.dependencies(
                    [
                        {
                            "path": "user/dependencies.json",
                            "content": json.dumps({"libraries": [dependency]}),
                        }
                    ]
                )

    def test_real_gcc_diagnostic_paths(self):
        found = ide_build.diagnostics(
            [
                "src/user/hooks.cpp:3:8: error: invalid conversion",
                "C:\\Temp\\src\\main.cpp:10: warning: unused variable",
                "Linking program",
            ]
        )
        self.assertEqual(found[0]["line"], 3)
        self.assertEqual(found[0]["column"], 8)
        self.assertEqual(found[1]["severity"], "warning")

    def test_serial_source_guard_retains_legacy_no_code_and_rejects_other_sources(self):
        connection = MagicMock()

        def reply(lines, required):
            def receive(serial, collect, done):
                for line in lines:
                    collect(line)

            with patch.object(server, "receive", side_effect=receive):
                return server.serial_reply(connection, "HELLO", "READY ", required)

        ready = "READY " + ("a" * 16) + " " + ("b" * 16)
        identity = "c" * 64
        self.assertEqual(reply([ready], ("no-code", None)), ready)
        self.assertIsNone(reply([ready], ("expert", identity)))
        self.assertIsNone(
            reply(["SOURCE expert " + identity, ready], ("no-code", None))
        )
        self.assertIsNone(
            reply(["SOURCE expert " + ("d" * 64), ready], ("expert", identity))
        )
        self.assertEqual(
            reply(["SOURCE expert " + identity, ready], ("expert", identity)), ready
        )


class LibraryLockTests(unittest.TestCase):
    def test_lock_records_content_and_rejects_host_scripts_and_changes(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory) / "packages"
            library = folder / "Example"
            library.mkdir(parents=True)
            manifest = library / "library.json"
            manifest.write_text(json.dumps({"name": "Example", "version": "1.2.3"}))
            (library / "Example.h").write_text("int example();")
            locked = ide_dependencies.inventory(folder)
            destination = Path(directory) / "build" / "lib"
            ide_dependencies.stage(folder, destination, locked)
            self.assertEqual(ide_dependencies.inventory(destination), locked)
            (library / "Example.h").write_text("int changed();")
            with self.assertRaisesRegex(ValueError, "changed after resolution"):
                ide_dependencies.stage(folder, destination, locked)
            manifest.write_text(
                json.dumps(
                    {
                        "name": "Example",
                        "version": "1.2.3",
                        "build": {"extraScript": "host.py"},
                    }
                )
            )
            with self.assertRaisesRegex(ValueError, "Host build scripts"):
                ide_dependencies.inventory(folder)

    def test_library_lock_and_content_survive_workspace_backup_restore(self):
        from engine.project import content_digest

        requested = [{"name": "owner/Example", "version": "1.2.3"}]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory) / "workspace"
            cache = root / "ide-libraries" / content_digest(requested)
            package = cache / "packages" / "Example"
            package.mkdir(parents=True)
            (package / "library.json").write_text(
                json.dumps({"name": "Example", "version": "1.2.3"})
            )
            (package / ".piopm").write_text(
                json.dumps({"spec": {"owner": "owner", "name": "Example"}})
            )
            (package / "Example.h").write_text("int example();")
            locked = ide_dependencies.inventory(cache / "packages")
            (cache / "locked.json").write_text(
                json.dumps({"requested": requested, "inventory": locked})
            )
            backup = storage.create_backup(root)
            restored = Path(directory) / "restored"
            storage.restore_backup(root / "recovery" / backup["name"], restored)
            with patch.object(
                ide_dependencies.subprocess,
                "Popen",
                side_effect=AssertionError(
                    "Offline reuse must not start package installation"
                ),
            ):
                folder, recovered = ide_dependencies.resolve(
                    restored, requested, lambda message: None, existing_only=True
                )
            with storage.file_lock(
                folder.parent / ".resolve.lock", "writer lock"
            ), patch.object(
                ide_dependencies.subprocess,
                "Popen",
                side_effect=AssertionError("A published lock is read-only"),
            ):
                self.assertEqual(
                    ide_dependencies.resolve(
                        restored, requested, lambda message: None, existing_only=True
                    )[1],
                    locked,
                )
            self.assertEqual(recovered, locked)
            self.assertEqual(
                (folder / "Example" / "Example.h").read_text(), "int example();"
            )
            self.assertFalse(
                storage.backup_entry(
                    "ide-libraries/" + ("a" * 64) + "/packages/x/../../outside.h"
                )
            )


class CustomDeploymentTests(unittest.TestCase):
    def test_custom_flash_requires_source_and_hardware_identity_before_verification(
        self,
    ):
        p = new_project("proximity-led")
        p["id"] = "a" * 32
        snapshot = {"revision": 1, "files": [dict(ide_build.SCAFFOLDS["hybrid"])]}
        source = {"mode": "hybrid", "snapshot": snapshot}
        from engine.project import content_digest

        empty = {"packages": [], "files": [], "sha256": content_digest([])}
        generated = ide_build.prepare(p, "hybrid", snapshot, empty)
        for identify in (True, False):
            with self.subTest(
                identify=identify
            ), tempfile.TemporaryDirectory() as directory:
                job = {
                    "id": "custom-test",
                    "state": "running",
                    "stage": "validate",
                    "log": [],
                }
                port = {"path": "TEST", "serial": None}

                def exchange(entry, attempts, command, expected, device_id=None):
                    self.assertEqual(entry["source_mode"], "hybrid")
                    self.assertEqual(
                        entry["source_identity"], generated["source_identity"]
                    )
                    if command == "HELLO":
                        return (
                            f"READY {generated['topology']} {generated['revision']}",
                            "TEST",
                        )
                    if command == "WHO":
                        return ("DEVICE " + ("b" * 12) if identify else None), "TEST"
                    self.fail("Unexpected custom deployment command " + command)

                manifest = {"images": {"firmware.bin": {"sha256": "c" * 64}}}
                with patch.object(server, "DATA", Path(directory)), patch.object(
                    server, "job", job
                ), patch.object(server, "stop_monitor"), patch.object(
                    server, "persist_last_job"
                ), patch.object(
                    server, "run_platformio"
                ) as compiler, patch.object(
                    server, "store_build", return_value=manifest
                ), patch.object(
                    server, "exchange", side_effect=exchange
                ):
                    server.run_job("flash", p, port, job["id"], source)
                    with server.database() as db:
                        inventory = server.devices.inventory(db)
                self.assertEqual(job["state"], "complete" if identify else "failed")
                if identify:
                    self.assertEqual(
                        inventory["devices"][0]["attempts"][0]["action"], "hybrid-flash"
                    )
                    self.assertEqual(
                        inventory["devices"][0]["attempts"][0]["state"], "verified"
                    )
                else:
                    self.assertEqual(inventory["unlinked"][0]["state"], "failed")
                self.assertEqual(compiler.call_count, 2)

    def test_custom_job_freezes_saved_revision_and_rejects_stale_or_unconfirmed_flash(
        self,
    ):
        with tempfile.TemporaryDirectory() as directory, patch.object(
            server, "DATA", Path(directory)
        ), patch.object(server, "job", None), patch.object(
            server, "persist_last_job"
        ), patch.object(
            server.threading, "Thread"
        ) as thread:
            p = server.save_project(new_project("proximity-led"))
            with server.database() as db:
                saved = ide.save_draft(
                    db, p["id"], 0, [dict(ide_build.SCAFFOLDS["hybrid"])]
                )
            request = {
                "project": p,
                "source_mode": "hybrid",
                "source_revision": saved["revision"],
                "action": "compile",
            }
            result = server.start_job(request)
            self.assertEqual(result["source_mode"], "hybrid")
            self.assertEqual(
                thread.call_args.kwargs["args"][4]["snapshot"]["files"], saved["files"]
            )
            with self.assertRaisesRegex(ValueError, "source revision changed"):
                server.start_job({**request, "source_revision": saved["revision"] + 1})
            with self.assertRaisesRegex(ValueError, "Confirm the saved user source"):
                server.start_job({**request, "action": "flash"})
