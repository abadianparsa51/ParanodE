import unittest
from engine.circuit import analyze


class CircuitTests(unittest.TestCase):
    def setUp(self):
        self.registry = {
            "source": {
                "pins": {
                    "V": {"role": "power-output", "drive_voltage": 5},
                    "G": {"role": "ground"},
                }
            },
            "chip": {
                "pins": {
                    "V": {
                        "role": "power-input",
                        "minimum_voltage": 3,
                        "maximum_voltage": 3.6,
                    },
                    "IN": {"role": "input", "maximum_voltage": 3.6},
                    "G": {"role": "ground"},
                }
            },
            "resistor": {"pins": {"1": {"role": "passive"}, "2": {"role": "passive"}}},
        }
        self.model = {
            "hardware": {
                "components": [
                    {"id": "s", "profile": "source"},
                    {"id": "u", "profile": "chip"},
                    {"id": "r", "profile": "resistor"},
                ]
            },
            "circuit": {"nets": [], "breadboards": []},
        }

    def end(self, c, p):
        return {"component": c, "pin": p}

    def wire(self, i, *ends):
        return {"id": i, "terminals": [self.end(*end) for end in ends]}

    def test_short_contention_floating_and_voltage_are_real_graph_checks(self):
        self.model["circuit"]["nets"] = [
            self.wire("power", ("s", "V"), ("u", "V")),
            self.wire("short", ("s", "V"), ("u", "G")),
        ]
        codes = [e["code"] for e in analyze(self.model, self.registry)["errors"]]
        self.assertIn("supply-short", codes)
        self.assertIn("voltage-incompatible", codes)
        self.assertIn("floating-input", codes)
        self.model["hardware"]["components"].append({"id": "s2", "profile": "source"})
        self.model["circuit"]["nets"].append(
            self.wire("contention", ("s", "V"), ("s2", "V"))
        )
        self.assertIn(
            "output-contention",
            [e["code"] for e in analyze(self.model, self.registry)["errors"]],
        )

    def test_breadboard_strips_rail_breaks_and_passive_parts_do_not_short(self):
        self.model["circuit"]["breadboards"] = [
            {
                "id": "bb",
                "rows": 2,
                "strips": [["a", "b", "c", "d", "e"], ["f", "g", "h", "i", "j"]],
                "rails": [
                    {"id": "positive-left", "holes": ["p1", "p2"]},
                    {"id": "positive-right", "holes": ["p3", "p4"]},
                ],
                "placements": [
                    {"terminal": self.end("r", "1"), "hole": "a1"},
                    {"terminal": self.end("r", "2"), "hole": "f1"},
                ],
            }
        ]
        result = analyze(self.model, self.registry)

        def net(c, p):
            return next(
                n["id"] for n in result["nets"] if self.end(c, p) in n["terminals"]
            )

        self.assertEqual(net("bb", "a1"), net("bb", "e1"))
        self.assertNotEqual(net("bb", "a1"), net("bb", "a2"))
        self.assertNotEqual(net("bb", "e1"), net("bb", "f1"))
        self.assertNotEqual(net("r", "1"), net("r", "2"))
        self.assertEqual(net("bb", "p1"), net("bb", "p2"))
        self.assertNotEqual(net("bb", "p2"), net("bb", "p3"))
        self.assertFalse(result["physical_verified"])

    def test_unknown_terminals_and_duplicate_hole_occupancy_are_rejected(self):
        self.model["circuit"]["nets"] = [
            self.wire("bad", ("s", "V"), ("missing", "pin"))
        ]
        with self.assertRaises(ValueError):
            analyze(self.model, self.registry)
        self.model["circuit"]["nets"] = []
        self.model["circuit"]["breadboards"] = [
            {
                "id": "bb",
                "rows": 1,
                "strips": [["a", "b"]],
                "rails": [],
                "placements": [
                    {"terminal": self.end("r", "1"), "hole": "a1"},
                    {"terminal": self.end("r", "2"), "hole": "a1"},
                ],
            }
        ]
        with self.assertRaisesRegex(ValueError, "occupied"):
            analyze(self.model, self.registry)
