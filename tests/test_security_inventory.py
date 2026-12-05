from email.message import Message
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from engine import security_inventory as inventory


class SecurityInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_real_installed_distribution_metadata_and_license(self):
        from importlib.metadata import distribution

        dist = distribution("pip")
        with patch.object(inventory.metadata, "distributions", return_value=[dist]):
            (row,) = inventory.python_inventory()
        self.assertEqual(row["version"], dist.version)
        self.assertGreater(row["files_listed"], 10)
        self.assertEqual(len(row["inventory_sha256"]), 64)
        self.assertTrue(row["license_files"])
        self.assertGreater(row["observed_bytes"], 1000)

    def test_dpkg_source_version_architecture_and_copyright_bytes(self):
        for name in ("var/lib/dpkg", "etc", "usr/share/doc/example"):
            (self.root / name).mkdir(parents=True)
        (self.root / "etc/os-release").write_text('ID=debian\nVERSION_ID="13"\n')
        (self.root / "var/lib/dpkg/status").write_text(
            "Package: example\nSource: source-pkg (1:1.2-3)\nStatus: install ok installed\n"
            "Architecture: arm64\nVersion: 1:1.2-3+b1\n\nPackage: removed\nStatus: deinstall ok config-files\n"
        )
        (self.root / "usr/share/doc/example/copyright").write_bytes(b"fixture terms")
        (row,) = inventory.debian_inventory(self.root)
        self.assertEqual(
            (row["architecture"], row["source"], row["source_version"]),
            ("arm64", "source-pkg", "1:1.2-3"),
        )
        self.assertEqual(
            row["license_files"][0]["sha256"], sha256(b"fixture terms").hexdigest()
        )

    def test_version_specific_advisory_missing_offline_and_failed_refresh(self):
        row = {"ecosystem": "PyPI", "name": "example", "version": "1.0"}
        self.assertEqual(
            inventory.advisories(row, self.root, False)["status"], "NOT_VERIFIED"
        )
        response = {
            "info": {"name": "example", "version": "1.0"},
            "vulnerabilities": [
                {"id": "test-record", "aliases": [], "fixed_in": ["2.0"]}
            ],
        }
        with patch.object(inventory, "get_json", return_value=(response, "a" * 64)):
            checked = inventory.advisories(row, self.root, True)
        self.assertEqual(checked["findings"][0]["fixed_in"], ["2.0"])
        self.assertEqual(
            inventory.advisories(row, self.root, False)["queried_at"],
            checked["queried_at"],
        )
        self.assertEqual(
            inventory.advisories({**row, "version": "2.0"}, self.root, False)["status"],
            "NOT_VERIFIED",
        )
        with patch.object(inventory, "get_json", side_effect=OSError("unavailable")):
            self.assertEqual(
                inventory.advisories(row, self.root, True)["status"], "NOT_VERIFIED"
            )
        self.assertEqual(
            inventory.advisories({**row, "ecosystem": "PlatformIO"}, self.root, True)[
                "status"
            ],
            "NOT_VERIFIED",
        )
