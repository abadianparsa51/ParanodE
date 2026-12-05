"""Real KiCad export acceptance with explicit library/pad assignments."""

import base64, hashlib, os, unittest
from copy import deepcopy
from engine import kicad_adapter, component_registry
from engine.project import BOARDS, MODULES, new_project
from engine.project_core import from_legacy


class PcbAdapterTests(unittest.TestCase):
    def setUp(self):
        self.registry = component_registry.contracts(BOARDS, MODULES)
        self.model = from_legacy(new_project())
        self.model["hardware"]["components"] = [
            {
                "id": "r1",
                "profile": "ideal-resistor",
                "parameters": {"resistance": 1000},
            },
            {
                "id": "r2",
                "profile": "ideal-resistor",
                "parameters": {"resistance": 2000},
            },
        ]
        self.model["circuit"]["nets"] = [
            {
                "id": "shared",
                "terminals": [
                    {"component": "r1", "pin": "2"},
                    {"component": "r2", "pin": "1"},
                ],
            }
        ]
        self.layout = {
            "width_mm": 40,
            "height_mm": 30,
            "placements": [
                {
                    "component": id,
                    "footprint": "Resistor_SMD:R_0603_1608Metric",
                    "pads": {"1": "1", "2": "2"},
                    "x_mm": 10 + index * 10,
                    "y_mm": 10,
                    "rotation_deg": 0,
                }
                for index, id in enumerate(["r1", "r2"])
            ],
        }
        self.model["pcb"] = self.layout

    def test_declared_mapping_validation(self):
        before = deepcopy(self.model)
        result = kicad_adapter.validate(self.model, self.registry, self.layout)
        self.assertEqual(self.model, before)
        self.assertEqual(len(result["nets"]), 3)
        for change in ["path", "pad", "missing", "bounds"]:
            layout = deepcopy(self.layout)
            if change == "path":
                layout["placements"][0]["footprint"] = "../outside:part"
            if change == "pad":
                layout["placements"][0]["pads"]["2"] = "1"
            if change == "missing":
                layout["placements"].pop()
            if change == "bounds":
                layout["placements"][0]["x_mm"] = float("nan")
            with self.assertRaises(ValueError):
                kicad_adapter.validate(self.model, self.registry, layout)

    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_actual_kicad_serialized_pad_net_identity(self):
        result = kicad_adapter.execute(self.model, self.registry)
        artifact = result["artifact"]
        data = base64.b64decode(artifact["content"])
        self.assertEqual(hashlib.sha256(data).hexdigest(), artifact["sha256"])
        self.assertIn(b"(kicad_pcb", data)
        mapping = result["verified_pad_nets"]
        self.assertEqual(mapping["r1:2"], mapping["r2:1"])
        self.assertNotEqual(mapping["r1:1"], mapping["r1:2"])
        self.assertEqual(result["tool"]["version"], "10.0.8")
        self.assertFalse(result["manufacturing_ready"])
        self.assertFalse(result["physical_verified"])
        bad = deepcopy(self.model)
        bad["pcb"]["placements"][0]["pads"] = {"1": "1", "2": "9"}
        with self.assertRaisesRegex(RuntimeError, "pad numbers"):
            kicad_adapter.execute(bad, self.registry)

    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_actual_drc_reports_unrouted_and_overlapping_pads(self):
        result = kicad_adapter.execute(self.model, self.registry, run_drc=True)
        self.assertEqual(result["drc"]["state"], "violations")
        self.assertEqual(result["drc"]["exit_code"], 5)
        self.assertEqual(result["drc"]["board_sha256"], result["artifact"]["sha256"])
        self.assertEqual(len(result["drc"]["report"]["unconnected_items"]), 1)
        self.assertFalse(result["manufacturing_ready"])
        overlap = deepcopy(self.model)
        overlap["pcb"]["placements"][1]["x_mm"] = 10
        checked = kicad_adapter.execute(overlap, self.registry, run_drc=True)
        self.assertTrue(checked["drc"]["report"]["violations"])


if __name__ == "__main__":
    unittest.main()
