import unittest
from copy import deepcopy

from engine.project import (
    ADC_PINS,
    firmware,
    new_project,
    reconnect,
    simulate_project,
    validate,
)


class ExpansionControlTests(unittest.TestCase):
    def test_button_and_knob_drive_the_existing_scenario_pipeline(self):
        project = new_project("button-knob-led")
        inputs = [
            {"at": 0, "sensor": "tactile-button", "value": 0},
            {"at": 0, "sensor": "potentiometer-b10k", "value": 70},
            {"at": 201, "sensor": "tactile-button", "value": 1},
            {"at": 401, "sensor": "potentiometer-b10k", "value": 49},
        ]
        trace = simulate_project(project, 600, inputs)["trace"]
        self.assertEqual(
            [row["outputs"]["led"] for row in trace], [None, None, 1, None]
        )
        result = validate(project)
        self.assertFalse(result["deployable"])
        self.assertIn("10 kΩ bias resistor", [item["name"] for item in result["bom"]])
        wiper = next(
            wire
            for wire in result["connections"]
            if wire.get("key") == "potentiometer-b10k.WIPER"
        )
        self.assertIn(wiper["gpio"], ADC_PINS[project["board"]])
        with self.assertRaisesRegex(ValueError, "incompatible"):
            reconnect(project, wiper["key"], 25)

    def test_calibration_bounds_and_new_electrical_approval(self):
        project = new_project("button-knob-led")
        project["confirmations"] = [
            item["key"] for item in validate(project)["confirmations"]
        ]
        previous = firmware(project)
        self.assertTrue(validate(project)["deployable"])
        project["hardwareSettings"] = {
            "tactile-button": {"activeHigh": 1, "debounceMs": 45},
            "potentiometer-b10k": {"minCount": 200, "maxCount": 3600},
        }
        image = firmware(project)
        self.assertIn("constexpr int ACTIVE_HIGH = 1;", image["source"])
        self.assertIn("constexpr int DEBOUNCE_MS = 45;", image["source"])
        self.assertIn("constexpr int MAX_COUNT = 3600;", image["source"])
        self.assertNotEqual(image["topology"], previous["topology"])
        self.assertEqual(image["revision"], previous["revision"])
        self.assertFalse(validate(project)["deployable"])
        project["hardwareSettings"]["potentiometer-b10k"]["minCount"] = 3800
        self.assertIn("must be below", " ".join(validate(project)["errors"]))

    def test_variant_display_capability_and_profile_power_are_enforced(self):
        project = new_project("button-knob-led")
        project["modules"].append("st7735r-adafruit-358")
        draft = deepcopy(project["rules"][0]["composer"])
        draft["actions"] = [
            {"target": "st7735r-adafruit-358", "value": 72, "delayMs": 0}
        ]
        project["rules"] = [{"composer": draft}]
        self.assertIn("SPI.begin(CLK, -1, MOSI, CS);", firmware(project)["source"])
        self.assertIn(
            "constexpr int SLEEP_ON_RELEASE = 1;", firmware(project)["source"]
        )
        trace = simulate_project(
            project,
            200,
            [
                {"at": 0, "sensor": "tactile-button", "value": 1},
                {"at": 0, "sensor": "potentiometer-b10k", "value": 60},
            ],
        )
        self.assertEqual(trace["trace"][-1]["outputs"]["st7735r-adafruit-358"], 72)
        draft["actions"][0]["value"] = 101
        self.assertIn("supported value", " ".join(validate(project)["errors"]))
