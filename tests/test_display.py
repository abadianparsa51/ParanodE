import unittest
from copy import deepcopy
from engine.project import firmware, new_project, validate


class DisplayDesignTests(unittest.TestCase):
    def test_monochrome_image_is_validated_and_compiled_as_static_pixel_data(self):
        project = self.project()
        widget = {
            "id": "image",
            "type": "bitmap",
            "x": 8,
            "y": 80,
            "scale": 2,
            "width": 8,
            "height": 2,
            "data": "ff81",
            "color": "#abcdef",
        }
        project["displayDesigns"]["st7735r-adafruit-358"]["screens"][0][
            "widgets"
        ].append(widget)
        generated = firmware(project)
        self.assertIn(
            "static const uint8_t bitmap2[] = {0xff, 0x81}", generated["source"]
        )
        self.assertIn("::drawBitmap(bitmap2, 8, 80, 8, 2,", generated["source"])
        for change in ({"data": "zz"}, {"width": 65}, {"height": 0}, {"x": 120}):
            invalid = deepcopy(project)
            invalid["displayDesigns"]["st7735r-adafruit-358"]["screens"][0]["widgets"][
                -1
            ].update(change)
            self.assertTrue(validate(invalid)["errors"])
        colored = deepcopy(project)
        bitmap = colored["displayDesigns"]["st7735r-adafruit-358"]["screens"][0][
            "widgets"
        ][-1]
        bitmap.update({"format": "rgb565", "width": 2, "height": 1, "data": "f80007e0"})
        source = firmware(colored)["source"]
        self.assertIn("static const uint16_t bitmap2[] = {0xf800, 0x07e0}", source)
        self.assertIn("::drawImage(bitmap2", source)

    def test_screen_switch_actions_reach_ir_simulator_and_bounded_runtime(self):
        from engine.project import simulate_project

        project = self.project()
        design = project["displayDesigns"]["st7735r-adafruit-358"]
        design["screens"].append(
            {
                "name": "Second",
                "background": "#000000",
                "widgets": [
                    {
                        "id": "second",
                        "type": "text",
                        "text": "SECOND",
                        "color": "#ffffff",
                        "x": 0,
                        "y": 0,
                        "scale": 1,
                    }
                ],
            }
        )
        project["rules"] = [
            {
                "source": "neo-6m.fix",
                "op": "gte",
                "threshold": 1,
                "target": "st7735r-adafruit-358.screen",
                "value": 1,
                "holdMs": 0,
            }
        ]
        generated = firmware(project)
        self.assertIn("case 0: {", generated["source"])
        self.assertIn("case 1: {", generated["source"])
        self.assertIn('drawText("SECOND"', generated["source"])
        self.assertIn("status_screen, 0, 0, 0.0f, 1.0f, 0, true}", generated["source"])
        result = simulate_project(
            project,
            600,
            [
                {"at": 0, "sensor": "neo-6m.fix", "value": 1},
                {"at": 201, "sensor": "neo-6m.fix", "value": 0},
            ],
        )
        self.assertEqual(
            result["trace"][1]["outputs"]["st7735r-adafruit-358.screen"], 1
        )
        self.assertIsNone(result["trace"][-1]["outputs"]["st7735r-adafruit-358.screen"])
        for invalid in (0.5, 2, -1):
            project["rules"][0]["value"] = invalid
            self.assertTrue(validate(project)["errors"])
        project["rules"][0]["value"] = 1
        project.pop("displayDesigns")
        self.assertTrue(validate(project)["errors"])

    def test_smart_gps_reference_generates_its_saved_design(self):
        project = new_project("smart-gps-display")
        self.assertIn("displayDesigns", project)
        self.assertIn("GPS STATUS", firmware(project)["source"])

    def project(self):
        project = new_project()
        project["modules"] = ["neo-6m", "st7735r-adafruit-358"]
        project["displayDesigns"] = {
            "st7735r-adafruit-358": {
                "active": 0,
                "screens": [
                    {
                        "name": "Position",
                        "background": "#001020",
                        "widgets": [
                            {
                                "id": "title",
                                "type": "text",
                                "text": "GPS",
                                "color": "#ffffff",
                                "x": 0,
                                "y": 0,
                                "scale": 2,
                            },
                            {
                                "id": "latitude",
                                "type": "metric",
                                "text": "LAT:",
                                "source": "neo-6m.latitude",
                                "color": "#ffcc00",
                                "x": 0,
                                "y": 24,
                                "scale": 1,
                                "decimals": 6,
                            },
                        ],
                    }
                ],
            }
        }
        return project

    def test_design_lowers_to_inline_firmware_and_changes_only_appropriate_identity(
        self,
    ):
        project = self.project()
        image = firmware(project)
        self.assertIn('::drawText("GPS", 0, 0', image["source"])
        self.assertIn('"%s%.*f", "LAT:", 6, readings[', image["source"])
        self.assertIn("updateDisplays();", image["source"])
        self.assertNotIn('#include "font.inc"', image["source"])
        moved = deepcopy(project)
        moved["layout"] = {"boardRotation": 180}
        self.assertEqual(firmware(moved), image)
        changed = deepcopy(project)
        changed["displayDesigns"]["st7735r-adafruit-358"]["screens"][0]["widgets"][0][
            "text"
        ] = "GPS FIX"
        self.assertNotEqual(firmware(changed)["topology"], image["topology"])
        self.assertEqual(firmware(changed)["revision"], image["revision"])

    def test_invalid_bounds_and_bindings_block_build(self):
        for patch in (
            {"x": 128},
            {"scale": 4},
            {"text": "UNSUPPORTED~"},
            {"color": "red"},
        ):
            project = self.project()
            project["displayDesigns"]["st7735r-adafruit-358"]["screens"][0]["widgets"][
                0
            ].update(patch)
            self.assertTrue(validate(project)["errors"])
        project = self.project()
        project["modules"].remove("neo-6m")
        with self.assertRaisesRegex(ValueError, "installed sensor channel"):
            firmware(project)
