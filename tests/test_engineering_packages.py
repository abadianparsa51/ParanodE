import copy
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from engine import engineering_packages as pkg, package_profiles, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import new_project, package_lock, MODULES


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.source = Path(temp.name)
        cls.private = cls.source / "private.pem"
        cls.public = cls.source / "public.pem"
        pkg.signatures.openssl("genpkey", "-algorithm", "Ed25519", "-out", cls.private)
        pkg.signatures.openssl(
            "pkey", "-in", cls.private, "-pubout", "-out", cls.public
        )
        cls.bundle = cls.source / "core.paopkg"
        cls.publication = package_profiles.publish(cls.bundle, cls.private, "1.0.0")

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.session = NativeSession(self.data)
        with pkg.registry(self.data) as catalog:
            pkg.signatures.trust(self.public, catalog.keys)
            catalog.import_bundle(self.bundle)

    def native(self, method, **params):
        return self.session.dispatch({"id": 1, "method": method, "params": params})

    def change(self, action, generation, name=None, version=None):
        return self.native(
            "packageChange",
            action=action,
            generation=generation,
            name=name,
            version=version,
        )

    def revised(self, **changes):
        with pkg.registry(self.data) as catalog:
            doc = copy.deepcopy(
                catalog._signed("core-engineering", "1.0.0")["document"]
            )
        signed = pkg.signatures.sign({**doc, **changes}, self.private)
        path = self.data / "update.paopkg"
        with ZipFile(path, "w") as archive:
            archive.writestr("index.json", json.dumps([signed]))
        return path

    def test_native_install_exact_dependency_update_rollback_remove_export(self):
        status = self.change("install", 0, "core-engineering", "1.0.0")
        self.assertEqual(
            {p["id"] for p in status["packages"] if p["active"]},
            {"hardware-registry", "core-engineering"},
        )
        update = self.revised(version="1.1.0")
        with pkg.registry(self.data) as catalog:
            catalog.import_bundle(update)
        self.change("install", 1, "core-engineering", "1.1.0")
        with self.assertRaisesRegex(ValueError, "Refresh"):
            self.change("rollback", 1)
        self.assertEqual(
            self.change("rollback", 2)["roots"], {"core-engineering": "1.0.0"}
        )
        self.assertEqual(self.change("remove", 3, "core-engineering")["roots"], {})
        self.change("rollback", 4)
        export = self.data / "export.paopkg"
        with pkg.registry(self.data) as catalog:
            catalog.export(export, {"core-engineering": "1.0.0"})
        with pkg.registry(self.data / "second") as restored:
            with self.assertRaisesRegex(ValueError, "not trusted"):
                restored.import_bundle(export)
            pkg.signatures.trust(self.public, restored.keys)
            restored.import_bundle(export)
            restored.change("install", 0, "core-engineering", "1.0.0")
            files = restored._signed("hardware-registry", "1.0.0")["document"]["files"]
            payload = bytearray()
            restored.contents(files["locks.json"], payload.extend)
            self.assertEqual(
                json.loads(payload)["esp32-devkit"],
                package_lock("esp32-devkit", MODULES),
            )
        self.assertIn(
            "kicad", self.publication["missing_profile_dependencies"]["pcb-engineering"]
        )

    def test_signature_payload_target_and_immutability_fail_atomically(self):
        for change in ("signature", "payload", "extra"):
            path = self.data / (change + ".paopkg")
            with ZipFile(self.bundle) as original, ZipFile(path, "w") as altered:
                for name in original.namelist():
                    content = original.read(name)
                    if change == "signature" and name == "index.json":
                        entries = json.loads(content)
                        entries[0]["document"]["source"] = "changed"
                        content = json.dumps(entries).encode()
                    if change == "payload" and name.startswith("objects/"):
                        content = bytes(b ^ 1 for b in content)
                    altered.writestr(name, content)
                if change == "extra":
                    altered.writestr("../outside", b"unlisted")
            with self.subTest(change=change), self.assertRaises(
                ValueError
            ), pkg.registry(self.data) as catalog:
                catalog.import_bundle(path)
        other = "linux-arm64" if pkg.host_target() != "linux-arm64" else "windows-amd64"
        for changes, error in (
            ({"targets": [other]}, "incompatible"),
            ({"license": "different"}, "immutable"),
        ):
            path = self.revised(**changes)
            with self.assertRaisesRegex(ValueError, error), pkg.registry(
                self.data
            ) as catalog:
                catalog.import_bundle(path)
        self.assertEqual(
            self.change("install", 0, "core-engineering", "1.0.0")["generation"], 1
        )

    def test_cycle_missing_and_conflicting_pins_leave_selection_intact(self):
        self.change("install", 0, "core-engineering", "1.0.0")
        for name, deps in (
            ("pcb-engineering", {"digital-logic": "1.0.0"}),
            ("digital-logic", {"pcb-engineering": "1.0.0"}),
            ("iot-engineering", {"hardware-registry": "2.0.0"}),
        ):
            path = self.revised(id=name, dependencies=deps)
            with pkg.registry(self.data) as catalog:
                catalog.import_bundle(path)
        for name, error in (
            ("digital-logic", "cycle"),
            ("iot-engineering", "Conflicting"),
        ):
            with self.assertRaisesRegex(ValueError, error):
                self.change("install", 1, name, "1.0.0")
        with self.assertRaisesRegex(ValueError, "Missing package"):
            self.change("install", 1, "absent", "1.0.0")
        self.assertEqual(
            self.native("packageCatalog")["roots"], {"core-engineering": "1.0.0"}
        )

    def test_project_and_digest_scoped_execution_and_revocation(self):
        with storage.database(self.data) as db:
            for name in ("left", "right"):
                project_core.ProjectRepository(db).commit(
                    name, 0, project_core.from_legacy(new_project()), {}, "Create"
                )
        status = self.change("install", 0, "hardware-inspector", "1.0.0")
        extension = next(p for p in status["packages"] if p["kind"] == "extension")
        args = {
            "project_id": "left",
            "expected_revision": 1,
            "name": extension["id"],
            "digest": extension["digest"],
        }
        with self.assertRaisesRegex(ValueError, "Explicit permission"):
            self.native("packageExecute", **args)
        with self.assertRaisesRegex(ValueError, "exact requested"):
            self.native(
                "packagePermission",
                **args,
                allow=True,
                permissions=["project.identity"],
            )
        self.native(
            "packagePermission",
            **args,
            allow=True,
            permissions=extension["permissions"],
        )
        result = self.native("packageExecute", **args)
        self.assertEqual(set(result["evidence"]["output"]), {"hardware.summary"})
        self.assertEqual(
            result["evidence"]["output"]["hardware.summary"]["board"],
            new_project()["board"],
        )
        self.assertEqual(result["revision"], 1)
        for different in (
            {"project_id": "right"},
            {"expected_revision": 2},
            {"digest": "0" * 64},
        ):
            with self.assertRaises(ValueError):
                self.native("packageExecute", **{**args, **different})
        self.native(
            "packagePermission",
            **args,
            allow=False,
            permissions=extension["permissions"],
        )
        with self.assertRaisesRegex(ValueError, "Explicit permission"):
            self.native("packageExecute", **args)
        self.native(
            "packagePermission",
            **args,
            allow=True,
            permissions=extension["permissions"],
        )
        self.change("remove", 1, "hardware-inspector")
        self.change("rollback", 2)
        with self.assertRaisesRegex(ValueError, "Explicit permission"):
            self.native("packageExecute", **args)

    def test_inbox_and_storage_tamper(self):
        self.native("packageCatalog")
        with self.assertRaises(ValueError):
            self.native("packageImport", bundle="../bad.paopkg")
        with pkg.registry(self.data) as catalog:
            catalog.db.execute("UPDATE chunks SET content=x'00' WHERE n=0")
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.change("install", 0, "core-engineering", "1.0.0")
        self.assertEqual(self.native("packageCatalog")["generation"], 0)

    def test_isolated_wasm_reads_only_projection_and_enforces_fuel_and_imports(self):
        try:
            import wasmtime
        except ImportError:
            self.skipTest("Optional Wasmtime runtime is unavailable.")
        with storage.database(self.data) as db:
            project_core.ProjectRepository(db).commit(
                "work", 0, project_core.from_legacy(new_project()), {}, "Create"
            )
        for generation, (name, body) in enumerate(
            (
                ("echo", "local.get 1 i64.extend_i32_u"),
                ("loop", "(loop $again br $again) i64.const 0"),
                ("imported", "i64.const 0"),
            )
        ):
            external = (
                '(import "wasi_snapshot_preview1" "random_get" (func))'
                if name == "imported"
                else ""
            )
            wasm = wasmtime.wat2wasm(
                f'(module {external} (memory (export "memory") 1) '
                f'(func (export "inspect") (param i32 i32) (result i64) {body}))'
            )
            binary = self.data / "code.wasm"
            binary.write_bytes(wasm)
            with pkg.registry(self.data) as catalog:
                template = catalog._signed("hardware-inspector", "1.0.0")["document"]
            descriptor = self.data / "descriptor.json"
            descriptor.write_text(
                json.dumps(
                    {
                        **template,
                        "id": name,
                        "files": {"extension.wasm": binary.name},
                        "memory_mib": 1,
                    }
                )
            )
            bundle = self.data / "wasm.paopkg"
            pkg.pack(bundle, [descriptor], self.private)
            with pkg.registry(self.data) as catalog:
                catalog.import_bundle(bundle)
            status = self.change("install", generation, name, "1.0.0")
            ext = next(p for p in status["packages"] if p["id"] == name)
            args = {
                "project_id": "work",
                "expected_revision": 1,
                "name": name,
                "digest": ext["digest"],
            }
            self.native(
                "packagePermission", **args, allow=True, permissions=ext["permissions"]
            )
            if name == "echo":
                result = self.native("packageExecute", **args)
                self.assertEqual(
                    set(result["evidence"]["output"]), {"hardware.summary"}
                )
                self.assertEqual(result["evidence"]["backend"], "wasmtime/51.0.0")
            else:
                with self.assertRaisesRegex(
                    RuntimeError, "WebAssembly extension failed"
                ):
                    self.native("packageExecute", **args)
