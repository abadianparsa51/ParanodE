import unittest

from engine.project import CATALOG, firmware, new_project, validate


class ProjectTests(unittest.TestCase):
    def test_sample_projects_compile_into_valid_source(self):
        for template in CATALOG["templates"]:
            with self.subTest(template=template["id"]):
                project = new_project(template["id"])
                result = validate(project)
                self.assertFalse(result["errors"])
                self.assertEqual(result["deployable"], not result["confirmations"])
                project["confirmations"] = [
                    item["key"] for item in result["confirmations"]
                ]
                self.assertTrue(validate(project)["deployable"])
                self.assertIn("void setup()", firmware(project)["source"])

    def test_manual_pins_are_reserved_before_auto_assignment(self):
        project = new_project("distance")
        project["wiring"] = {"jqc-3ff.IN": 25}
        result = validate(project)
        assignments = {
            item["key"]: item["gpio"]
            for item in result["connections"]
            if "gpio" in item
        }
        self.assertEqual(assignments["jqc-3ff.IN"], 25)
        self.assertEqual(len(assignments), len(set(assignments.values())))
        project["wiring"]["hc-sr04.TRIG"] = 25
        self.assertTrue(
            any("assigned to both" in error for error in validate(project)["errors"])
        )
        project["wiring"]["hc-sr04.TRIG"] = 34
        self.assertTrue(
            any("cannot use GPIO 34" in error for error in validate(project)["errors"])
        )

    def test_radar_servo_pin_is_manual_and_guarded(self):
        project = new_project("radar")
        self.assertIn(
            "esp32-cam.gpio15",
            [item["key"] for item in validate(project)["confirmations"]],
        )
        project["wiring"] = {}
        self.assertTrue(
            any("No available GPIO" in error for error in validate(project)["errors"])
        )

    def test_scenario_edits_preserve_topology_and_change_config_revision(self):
        project = new_project("distance")
        first = firmware(project)
        project["rules"][0]["threshold"] = 75
        changed = firmware(project)
        self.assertEqual(first["topology"], changed["topology"])
        self.assertNotEqual(first["revision"], changed["revision"])
        project["wiring"]["hc-sr04.TRIG"] = 23
        self.assertNotEqual(first["topology"], firmware(project)["topology"])


if __name__ == "__main__":
    unittest.main()
