import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from engine import devices, scenario_packages, server
from engine.project import MODULES, firmware, new_project, validate
from engine.sbom import build_inventory


class WorkspaceTests(unittest.TestCase):
    def test_sbom_links_the_application_hash_and_reports_incomplete_coverage(self):
        document = build_inventory(
            {
                "id": "a" * 32,
                "platform": "espressif32@6.10.0",
                "board": "esp32-devkit",
                "created_ms": 0,
                "revision": "b" * 16,
                "toolPackages": {"tool-scons": "4.40801.0"},
                "packages": {
                    "modules": {"led": {"version": "1.0.0", "sha256": "c" * 64}}
                },
                "images": {"firmware.bin": {"sha256": "d" * 64}},
            }
        )
        self.assertEqual(
            document["metadata"]["component"]["hashes"][0]["content"], "d" * 64
        )
        self.assertEqual(document["compositions"], [{"aggregate": "incomplete"}])
        self.assertEqual(document["components"][0]["name"], "led")

    def test_i2c_shares_signal_pins_and_rejects_conflicting_locks(self):
        project = new_project("proximity-led")
        project["modules"].extend(["bh1750", "adxl345"])
        project["wiring"]["bh1750.SDA"] = 21
        result = validate(project)
        self.assertFalse(result["errors"])
        pins = {
            wire["key"]: wire["gpio"] for wire in result["connections"] if "key" in wire
        }
        self.assertEqual(pins["adxl345.SDA"], 21)
        self.assertEqual(pins["adxl345.SCL"], pins["bh1750.SCL"])
        self.assertNotEqual(pins["adxl345.SDA"], pins["adxl345.SCL"])
        project["wiring"]["adxl345.SDA"] = 22
        self.assertIn("shared i2c.SDA", " ".join(validate(project)["errors"]))

    def test_shared_address_and_rail_limits_prevent_deployment(self):
        project = new_project("proximity-led")
        project["modules"].extend(["bh1750", "adxl345"])
        project["powerLimits"] = {"3V3": 1}
        with patch.dict(MODULES, {"bh1750": {**MODULES["bh1750"], "i2cAddress": 83}}):
            result = validate(project)
        self.assertFalse(result["deployable"])
        self.assertIn("I²C address 0x53", " ".join(result["errors"]))
        self.assertIn("3V3 estimate of 7 mA", " ".join(result["errors"]))

    def test_only_verified_revision_can_be_a_rollback_target(self):
        project = {**new_project("proximity-led"), "id": "a" * 32}
        project["confirmations"] = [
            item["key"] for item in validate(project)["confirmations"]
        ]
        revisions = [project]
        altered = deepcopy(project)
        altered["rules"][0]["threshold"] = 44
        revisions.append(altered)
        with tempfile.TemporaryDirectory() as directory, patch.object(
            server, "DATA", Path(directory)
        ):
            with server.database() as db:
                for index, example in enumerate(revisions):
                    data = firmware(example)
                    devices.begin(
                        db,
                        str(index),
                        "apply",
                        example,
                        "test",
                        data["topology"],
                        data["revision"],
                    )
                    devices.attach(db, str(index), "aa0000000000")
                    devices.finish(
                        db,
                        str(index),
                        "verified" if index == 0 else "failed",
                        "test fixture",
                    )
                self.assertEqual(
                    devices.previous(
                        db,
                        "aa0000000000",
                        data["topology"],
                        data["revision"],
                        project["id"],
                    ),
                    project,
                )
                self.assertIsNone(
                    devices.previous(
                        db,
                        "aa0000000000",
                        data["topology"],
                        firmware(project)["revision"],
                        project["id"],
                    )
                )

    def test_real_ed25519_signature_accepts_trusted_package_and_rejects_tampering(self):
        project = new_project("proximity-led")
        project.pop("confirmations")
        project["packageLock"] = validate(project)["packageLock"]
        document = {
            "schema": 1,
            "id": "test-led",
            "version": "1.2.3",
            "project": project,
        }
        with tempfile.TemporaryDirectory() as location, patch.object(
            server, "DATA", Path(location)
        ):
            folder = Path(location)
            try:
                private, public = folder / "private.pem", folder / "public.pem"
                scenario_packages.openssl(
                    "genpkey", "-algorithm", "ED25519", "-out", private
                )
            except RuntimeError as error:
                self.skipTest(str(error))
            public.write_bytes(
                scenario_packages.openssl("pkey", "-in", private, "-pubout")
            )
            signed = scenario_packages.sign(document, private)
            keys = folder / "scenario-keys"
            with server.database() as db:
                with self.assertRaisesRegex(ValueError, "not trusted"):
                    scenario_packages.install(db, signed, keys)
                scenario_packages.trust(public, keys)
                identifier = scenario_packages.install(db, signed, keys)
                self.assertEqual(
                    scenario_packages.instantiate(db, identifier)["confirmations"], []
                )
                changed = json.loads(json.dumps(signed))
                changed["document"]["project"]["rules"][0]["threshold"] = 55
                with self.assertRaisesRegex(ValueError, "signature operation"):
                    scenario_packages.install(db, changed, keys)
