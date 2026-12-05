import json
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from engine import (
    debian_profiles,
    engineering_packages as pkg,
    package_manager,
    package_profiles,
    profile_inventory,
)


class ProfileMediaTests(unittest.TestCase):
    def test_conflicts_virtual_versions_alternatives_and_essential(self):
        try:
            import debian.debian_support
            import pysat.solvers
        except ImportError:
            self.skipTest(
                "Install the Debian publisher dependencies to run this solver test."
            )

        def row(name, **fields):
            return {"Package": name, "Version": "1", **fields}

        records = [
            row(
                "tool",
                Depends="provider (>= 1:1.0) | fallback, helper:any",
                Conflicts="bad",
            ),
            row("bad", Provides="provider (= 1:2.0)"),
            row("too-old", Provides="provider (= 1:1.0~rc1)"),
            row("fallback"),
            row("helper", **{"Multi-Arch": "allowed", "Pre-Depends": "base"}),
            row("base", Essential="yes", Depends="helper"),
        ]
        closures, packages = debian_profiles.resolve(records, "arm64", ["tool"])
        self.assertEqual(closures["tool"], ["base", "fallback", "helper", "tool"])
        self.assertEqual(
            packages["tool"]["resolved_dependencies"], ["fallback", "helper"]
        )
        with self.assertRaisesRegex(ValueError, "co-installable"):
            debian_profiles.resolve(records[:-1], "arm64", ["tool"])

    def test_no_corrupt_cache_admission_or_license_link_escape(self):
        with tempfile.TemporaryDirectory() as work:
            cache = Path(work)
            row = {
                "SHA256": sha256(b"ok").hexdigest(),
                "Size": "2",
                "Filename": "pool/main/a/a/a.deb",
            }
            (cache / (row["SHA256"] + ".deb")).write_bytes(b"no")
            with self.assertRaisesRegex(ValueError, "verification"):
                debian_profiles.cached_archive(row, cache, False)
            with self.assertRaisesRegex(ValueError, "Unsafe"):
                debian_profiles.cached_archive(
                    {**row, "Filename": "pool/main/../outside.deb"}, cache, False
                )
        path = "usr/share/doc/real/copyright"
        self.assertEqual(
            profile_inventory.lookup_license(
                "alias",
                {path: {"sha256": "abc"}},
                {"usr/share/doc/alias": "usr/share/doc/real"},
            )["path"],
            path,
        )
        self.assertIsNone(
            profile_inventory.lookup_license(
                "alias", {}, {"usr/share/doc/alias": "usr/share/doc/alias"}
            )
        )

    def test_offline_media_roundtrip_atomic_failure_and_staging(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            private, public = root / "key", root / "public"
            pkg.signatures.openssl("genpkey", "-algorithm", "Ed25519", "-out", private)
            pkg.signatures.openssl("pkey", "-in", private, "-pubout", "-out", public)
            bundle = root / "portable.paopkg"
            package_profiles.publish(bundle, private, "2.0.0")
            roots = {"core-engineering": "2.0.0"}
            with pkg.registry(root / "source") as catalog:
                pkg.signatures.trust(public, catalog.keys)
                catalog.import_bundle(bundle)
                package_manager.export_media(catalog, root / "media", roots)
            bad = root / "media/zz-failed.paopkg"
            bad.write_bytes(b"invalid")
            with self.assertRaises(ValueError), pkg.registry(root / "dest") as dest:
                pkg.signatures.trust(public, dest.keys)
                package_manager.import_media(dest, bad.parent)
            with pkg.registry(root / "dest") as dest:
                self.assertEqual(dest.status()["packages"], [])
                bad.unlink()
                package_manager.import_media(dest, bad.parent)
                with self.assertRaisesRegex(ValueError, "active"):
                    package_manager.stage(
                        dest, root / "out", "core-engineering", "2.0.0"
                    )
                dest.change("install", 0, "core-engineering", "2.0.0")
                package_manager.stage(dest, root / "out", "core-engineering", "2.0.0")
                self.assertIn(
                    "esp32-devkit",
                    json.loads(
                        (root / "out/hardware-registry/locks.json").read_bytes()
                    ),
                )
                with self.assertRaisesRegex(ValueError, "new output"):
                    package_manager.stage(
                        dest, root / "out", "core-engineering", "2.0.0"
                    )
