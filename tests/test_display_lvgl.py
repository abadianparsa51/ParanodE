import unittest
from copy import deepcopy

from engine.project import firmware, new_project, validate


def lvgl_project():
    project = new_project("smart-gps-display")
    project["gpsConfiguration"] = {
        "polygon": [[10, 179], [10, -179], [12, -179], [12, 179]]
    }
    design = project["displayDesigns"]["st7735r-adafruit-358"]
    design.update(renderer="lvgl", theme="flat", resolution=[128, 150])
    design["screens"].append(
        {
            "name": "DETAILS",
            "background": "#080808",
            "widgets": [
                {
                    "id": "label",
                    "type": "text",
                    "text": "FIX",
                    "x": 0,
                    "y": 0,
                    "scale": 1,
                    "color": "#ffffff",
                    "font": "compact",
                }
            ],
        }
    )
    for i, kind in enumerate(("chart", "indicator", "button")):
        fields = {
            "type": kind,
            "id": kind,
            "x": i * 36,
            "y": 105,
            "width": 35,
            "height": 26,
            "scale": 1,
            "color": "#b5ff00",
            "source": "neo-6m.fix",
            "text": "GO" if kind == "button" else "",
        }
        if kind == "button":
            fields["target"] = 1
        design["screens"][0]["widgets"].append(fields)
    return project


class LVGLTests(unittest.TestCase):
    def test_generation_preserves_source_identity_and_real_driver(self):
        result = firmware(lvgl_project())
        for token in (
            "lv_display_create(128, 150)",
            "lv_chart_set_next_value",
            "lv_button_create",
            "lv_obj_send_event",
            "st7735r_adafruit_358::drawImage",
            "LV_CHART_POINT_NONE",
        ):
            self.assertIn(token, result["source"])
        self.assertIn("lib_deps = lvgl/lvgl@9.2.2", result["ini"])
        self.assertNotIn("lvgl", firmware(new_project("smart-gps-display"))["ini"])
        self.assertEqual(
            result["source_identity"], firmware(lvgl_project())["source_identity"]
        )

    def test_room_and_boolean_event_validation(self):
        project = lvgl_project()
        large = deepcopy(project)
        large["displayDesigns"]["st7735r-adafruit-358"]["resolution"] = [128, 161]
        self.assertTrue(validate(large)["errors"])
        project["displayDesigns"]["st7735r-adafruit-358"]["screens"][0]["widgets"][-1][
            "source"
        ] = "neo-6m"
        self.assertTrue(
            any("Boolean" in error for error in validate(project)["errors"])
        )
