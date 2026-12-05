import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from engine import offline
from engine.project import BOARDS, PLATFORM, new_project, write_firmware


class OfflineToolchainTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cache = self.root / "cache"
        self.env = offline.build_environment(
            {"PAOS_OFFLINE": "1", "PLATFORMIO_CORE_DIR": str(self.cache)}
        )
        platform_name, version = PLATFORM.split("@", 1)
        self.platform = self.cache / "platforms" / platform_name
        self.add_package(self.platform, platform_name, version, "platform.py")
        (self.platform / "boards").mkdir()
        for board in BOARDS.values():
            (self.platform / "boards" / f'{board["pio"]}.json').write_text(
                "{}", encoding="utf-8"
            )
        for name, marker in offline.PACKAGE_FILES.items():
            if offline.os.name == "nt" and marker.startswith("bin/"):
                marker += ".exe"
            self.add_package(self.cache / "packages" / name, name, "1.2.3", marker)
        offline.write_json(
            self.cache / offline.MANIFEST, offline.create_manifest(self.cache)
        )

    def add_package(self, directory, name, version, marker):
        required = directory / marker
        required.parent.mkdir(parents=True, exist_ok=True)
        required.write_text("", encoding="utf-8")
        (directory / ".piopm").write_text(
            json.dumps({"name": name, "version": version}), encoding="utf-8"
        )

    def project(self, board_id):
        project = new_project("radar" if board_id == "esp32-cam" else "proximity-led")
        project["board"] = board_id
        target = self.root / board_id
        write_firmware(project, target)
        return target

    def test_supported_targets_resolve_only_the_seeded_packages(self):
        self.assertEqual(
            self.env["PLATFORMIO_SETTING_CHECK_PLATFORMIO_INTERVAL"], "365000"
        )
        self.assertEqual(
            Path(self.env["PLATFORMIO_PACKAGES_DIR"]),
            (self.cache / "packages").resolve(),
        )
        for board in BOARDS:
            with self.subTest(board=board):
                offline.preflight(self.project(board), self.env)

    def test_missing_or_mismatched_packages_fail_before_platformio(self):
        devkit = self.project("esp32-devkit")
        s3 = self.project("esp32-s3-mini")
        riscv = self.cache / "packages" / "toolchain-riscv32-esp" / ".piopm"
        riscv.unlink()
        offline.preflight(devkit, self.env)
        with self.assertRaisesRegex(
            RuntimeError, "missing or incomplete: toolchain-riscv32-esp"
        ):
            offline.preflight(s3, self.env)
        riscv.write_text(
            '{"name":"toolchain-riscv32-esp","version":"2.0.0"}', encoding="utf-8"
        )
        with self.assertRaisesRegex(
            RuntimeError, "version mismatch for toolchain-riscv32-esp"
        ):
            offline.preflight(s3, self.env)

    def test_development_builds_do_not_require_a_seed(self):
        env = offline.build_environment({})
        offline.preflight(self.root / "no-project", env)
        self.assertNotIn("PLATFORMIO_CORE_DIR", env)

    def test_network_isolation_gate(self):
        with patch.object(offline.platform, "system", return_value="Linux"):
            with patch.object(offline.socket, "if_nameindex", return_value=[(1, "lo")]):
                offline.check_network_isolated()
            with patch.object(
                offline.socket, "if_nameindex", return_value=[(1, "lo"), (2, "eth0")]
            ):
                with self.assertRaisesRegex(RuntimeError, "Found: eth0"):
                    offline.check_network_isolated()

    def test_missing_offline_manifest_and_board_fail_with_diagnostics(self):
        target = self.project("esp32-devkit")
        (self.platform / "boards" / "esp32dev.json").unlink()
        with self.assertRaisesRegex(
            RuntimeError, "missing PlatformIO board definition esp32dev"
        ):
            offline.preflight(target, self.env)
        (self.cache / offline.MANIFEST).unlink()
        with self.assertRaisesRegex(
            RuntimeError, "metadata or project configuration is unavailable"
        ):
            offline.preflight(target, self.env)
