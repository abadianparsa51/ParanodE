import unittest
from engine import gps, server
from engine.project import CATALOG, firmware, new_project


class GpsStudioTests(unittest.TestCase):
    def test_registry_and_generated_parser(self):
        self.assertTrue(any(item["id"] == "neo-6m" and "NEO-6MV2" in item["name"] for item in CATALOG["modules"]))
        project = new_project()
        project["modules"] = ["neo-6m"]
        source = firmware(project)["source"]
        self.assertIn("decodeFix", source)
        self.assertIn("neo_6m::telemetry();", source)
        self.assertNotIn('@GPS_TELEMETRY@', source)

    def test_serial_observation_and_six_states(self):
        project = {"modules": ["neo-6m"]}
        self.assertEqual(gps.status({}, False, False, None, 0)["state"], "Module Missing")
        self.assertEqual(gps.status(project, False, False, None, 0)["state"], "Module Installed")
        self.assertEqual(gps.status(project, True, False, None, 0)["state"], "Disconnected")
        self.assertEqual(gps.status(project, True, True, None, 0)["state"], "Waiting for Fix")
        record = gps.parse("GPS neo-6m valid 48.1173 11.5166667 545.4 11.52 84.4 12:35:19 8 0.9 1", 100)
        self.assertEqual(gps.status(project, True, True, record, 200)["state"], "Valid Fix")
        self.assertEqual(gps.status(project, True, True, record, 4000)["state"], "Disconnected")
        server.log_line("GPS neo-6m valid 999 11 0 0 0 12:00:00 8 1 1")
        self.assertEqual(server.gps_observation["state"], "invalid")
        self.assertEqual(gps.status(project, True, True, server.gps_observation, server.devices.now())["state"], "Invalid Data")

    def test_invalid_fix_never_retains_coordinates(self):
        record = gps.parse("GPS neo-6m waiting 48 11 545 0 0 12:00:00 0 99 0", 100)
        self.assertIsNone(record["latitude"])
        with self.assertRaises(ValueError):
            gps.parse("GPS neo-6m valid NA NA NA 0 NA - -1 NA -1", 100)

    def test_negative_one_coordinate_is_a_real_measurement(self):
        parsed = gps.parse("GPS neo-6m valid -1 -1 -1 0 0 12:00:00 8 1 1", 0)
        self.assertEqual(parsed["latitude"], -1)
        self.assertEqual(parsed["longitude"], -1)
        self.assertEqual(parsed["altitude"], -1)
