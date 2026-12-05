from copy import deepcopy
import unittest
from engine import display
from engine.project import MODULES, firmware, new_project, validate, simulate_project


class RichDisplayTests(unittest.TestCase):
    def project(self):
        p = new_project()
        p["modules"] = ["ssd1306-adafruit-326", "ina219-adafruit", "led"]
        widgets = [
            {
                "id": "text",
                "type": "text",
                "text": "POWER",
                "x": 0,
                "y": 0,
                "scale": 1,
                "font": "compact",
                "color": "#ffffff",
            }
        ]
        for i, kind in enumerate(["rect", "line", "ellipse", "bar"]):
            widgets.append(
                {
                    "id": kind,
                    "type": kind,
                    "x": i * 25,
                    "y": 20,
                    "width": 20,
                    "height": 10,
                    "scale": 1,
                    "filled": False,
                    "color": "#ffffff",
                    **({"source": "ina219-adafruit"} if kind == "bar" else {}),
                }
            )
        p["displayDesigns"] = {
            "ssd1306-adafruit-326": {
                "active": 0,
                "screens": [
                    {"name": "Power", "background": "#000000", "widgets": widgets}
                ],
            }
        }
        return p

    def test_fonts_drawing_panel_and_named_actions(self):
        p = self.project()
        p["rules"] = [
            {
                "source": "ina219-adafruit",
                "op": "gte",
                "threshold": 1,
                "target": "ssd1306-adafruit-326.invert",
                "value": 1,
                "holdMs": 0,
            }
        ]
        image = firmware(p)
        self.assertIn("ssd1306_adafruit_326::flush();", image["source"])
        self.assertIn('::drawText("POWER", 0, 0, 65535, 1, 2);', image["source"])
        for fn in ["drawRect", "drawLine", "drawEllipse"]:
            self.assertIn("ssd1306_adafruit_326::" + fn + "(", image["source"])
        trace = simulate_project(
            p,
            400,
            [
                {"at": 0, "sensor": "ina219-adafruit", "value": 2},
                {"at": 201, "sensor": "ina219-adafruit", "value": 0},
            ],
        )["trace"]
        self.assertEqual(trace[1]["outputs"]["ssd1306-adafruit-326.invert"], 1)
        self.assertIsNone(trace[-1]["outputs"]["ssd1306-adafruit-326.invert"])
        for patch in [
            {"y": 63},
            {"width": 129},
            {"height": 0},
            {"filled": 1},
            {"scale": 2},
        ]:
            invalid = deepcopy(p)
            invalid["displayDesigns"]["ssd1306-adafruit-326"]["screens"][0]["widgets"][
                -1
            ].update(patch)
            self.assertTrue(validate(invalid)["errors"])
        p["displayDesigns"]["ssd1306-adafruit-326"]["screens"][0]["widgets"][0][
            "font"
        ] = "unknown"
        self.assertTrue(validate(p)["errors"])

    def test_preview_only_fresh_matching_runtime_values(self):
        p = self.project()
        checks = validate(p)
        device = {
            "topology": checks["revisions"]["topology"],
            "revision": checks["revisions"]["scenario"],
        }
        samples = {"ina219-adafruit": {"at": 1000, "state": "reported", "value": 2}}

        def preview(now=2000, connected=True):
            return display.live_preview(
                p, MODULES, checks, device, samples, connected, now
            )

        self.assertEqual(preview()["values"]["ina219-adafruit"], 2)
        self.assertIsNone(preview(5001)["values"]["ina219-adafruit"])
        self.assertFalse(preview(connected=False)["matched"])
        device["revision"] = "wrong"
        self.assertIsNone(preview()["values"]["ina219-adafruit"])
