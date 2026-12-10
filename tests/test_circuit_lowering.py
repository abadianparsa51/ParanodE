from copy import deepcopy
import unittest
from engine.project import new_project, validate, firmware, BOARDS, MODULES
from engine.circuit_lowering import lower


class LoweringTests(unittest.TestCase):
    def setUp(self):
        self.project = new_project()
        self.project["modules"] = ["bh1750"]
        self.project["engineeringCircuit"] = {
            "nets": [
                self.net("sda", ("bh1750", "SDA"), ("$board", "21")),
                self.net("scl", ("bh1750", "SCL"), ("$board", "22")),
                self.net("power", ("bh1750", "VCC"), ("$board", "3V3")),
                self.net("ground", ("bh1750", "GND"), ("$board", "GND")),
            ],
            "breadboards": [],
        }

    def net(self, id, *ends):
        return {"id": id, "terminals": [{"component": c, "pin": p} for c, p in ends]}

    def test_actual_firmware_uses_declared_pins_not_legacy_defaults(self):
        self.project["wiring"] = {"bh1750.SDA": 18, "bh1750.SCL": 19}
        before = deepcopy(self.project)
        checks = validate(self.project)
        self.assertEqual(checks["errors"], [])
        self.assertEqual(
            {
                wire["key"]: wire["gpio"]
                for wire in checks["connections"]
                if "key" in wire
            },
            {"bh1750.SDA": 21, "bh1750.SCL": 22},
        )
        self.assertEqual(self.project, before)
        generated = firmware(self.project)
        self.assertIn("constexpr int SDA_PIN = 21;", generated["source"])
        self.assertIn("constexpr int SCL_PIN = 22;", generated["source"])
        lowered, evidence = lower(self.project, BOARDS, MODULES)
        self.assertFalse(evidence["physical_verified"])
        self.assertEqual(lowered["wiring"]["bh1750.SDA"], 21)

    def test_disconnected_signal_cannot_auto_allocate(self):
        self.project["engineeringCircuit"]["nets"].pop(0)
        self.assertTrue(validate(self.project)["errors"])
        with self.assertRaises(ValueError):
            firmware(self.project)

    def test_missing_power_and_ground_rejected(self):
        for index in (2, 3):
            project = deepcopy(self.project)
            project["engineeringCircuit"]["nets"].pop(index)
            self.assertTrue(validate(project)["errors"])

    def test_gpio_compatibility_and_shorts(self):
        project = deepcopy(self.project)
        project["engineeringCircuit"]["nets"][0]["terminals"][1]["pin"] = "6"
        self.assertTrue(validate(project)["errors"])
        self.project["engineeringCircuit"]["nets"].append(
            self.net("short", ("$board", "3V3"), ("$board", "GND"))
        )
        self.assertTrue(validate(self.project)["errors"])

    def test_unlowered_ideal_and_duplicate_identity_rejected(self):
        project = deepcopy(self.project)
        project["modules"].append("ideal-resistor")
        project["engineeringComponents"] = [
            {"id": "bh1750", "profile": "bh1750"},
            {
                "id": "r1",
                "profile": "ideal-resistor",
                "parameters": {"resistance": 330},
            },
        ]
        self.assertTrue(validate(project)["errors"])

    def test_two_gpio_or_signal_ground_connections_rejected(self):
        for endpoint in [("$board", "19"), ("$board", "GND")]:
            project = deepcopy(self.project)
            project["engineeringCircuit"]["nets"][0]["terminals"].append(
                {"component": endpoint[0], "pin": endpoint[1]}
            )
            self.assertTrue(validate(project)["errors"])

    def test_required_external_guard_not_silently_removed(self):
        project = new_project()
        project["modules"] = ["led"]
        project["engineeringCircuit"] = {
            "nets": [
                self.net("anode", ("led", "ANODE"), ("$board", "21")),
                self.net("ground", ("led", "Cathode"), ("$board", "GND")),
            ],
            "breadboards": [],
        }
        project["confirmations"] = ["led.ANODE"]
        self.assertTrue(validate(project)["errors"])

    def test_direct_five_volt_supply_not_substituted(self):
        modules = deepcopy(MODULES)
        modules["bh1750"]["voltage"] = 5
        with self.assertRaisesRegex(ValueError, "supply"):
            lower(self.project, BOARDS, modules)

    def test_breadboard_conductors_lower_without_merging_split_rows(self):
        circuit = self.project["engineeringCircuit"]
        circuit["breadboards"] = [
            {
                "id": "bb",
                "rows": 2,
                "strips": [["a", "b"]],
                "rails": [],
                "placements": [
                    {"terminal": {"component": "bh1750", "pin": "SDA"}, "hole": "a1"}
                ],
            }
        ]
        circuit["nets"][0] = self.net("sda", ("bb", "b1"), ("$board", "21"))
        self.assertEqual(validate(self.project)["errors"], [])
        circuit["nets"][0] = self.net("sda", ("bb", "b2"), ("$board", "21"))
        self.assertTrue(validate(self.project)["errors"])


class ComponentPartitionTests(unittest.TestCase):

    def setUp(self):

        from engine.circuit_lowering import (
            partition_components,
        )

        self.partition = partition_components

        self.registry = {
            "active-profile": {
                "firmware_supported": True,
            },
            "passive-profile": {
                "firmware_supported": False,
            },
        }

    def test_partitions_by_capability(self):

        components = [
            {
                "id": "device1",
                "profile": "active-profile",
            },
            {
                "id": "passive1",
                "profile": "passive-profile",
            },
        ]

        firmware, circuit = self.partition(
            components,
            self.registry,
        )

        self.assertEqual(firmware, [components[0]])
        self.assertEqual(circuit, [components[1]])

        self.assertEqual(len(components), 2)

    def test_unknown_profile_rejected(self):

        components = [
            {
                "id": "unknown1",
                "profile": "unknown-profile",
            },
        ]

        with self.assertRaisesRegex(
            ValueError,
            "Unknown component profile",
        ):
            self.partition(
                components,
                self.registry,
            )

    def test_missing_capability_rejected(self):

        registry = {
            "incomplete-profile": {},
        }

        components = [
            {
                "id": "component1",
                "profile": "incomplete-profile",
            },
        ]

        with self.assertRaisesRegex(
            ValueError,
            "Missing firmware capability",
        ):
            self.partition(
                components,
                registry,
            )

    def test_empty_collection(self):

        firmware, circuit = self.partition(
            [],
            self.registry,
        )

        self.assertEqual(firmware, [])
        self.assertEqual(circuit, [])


if __name__ == "__main__":
    unittest.main()
