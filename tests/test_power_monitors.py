import unittest
from engine.project import new_project, validate, firmware, simulate_project


class PowerMonitorTests(unittest.TestCase):
    def test_shared_bus_metrics_and_approval(self):
        p = new_project()
        p["modules"] = ["ina219-adafruit", "max17048-adafruit", "led"]
        p["rules"] = [
            {
                "source": "max17048-adafruit.voltage",
                "op": "lt",
                "threshold": 3.4,
                "target": "led",
                "value": 1,
                "holdMs": 0,
            }
        ]
        result = validate(p)
        self.assertEqual(result["errors"], [])
        self.assertFalse(result["deployable"])
        p["confirmations"] = [g["key"] for g in result["confirmations"]]
        self.assertTrue(validate(p)["deployable"])
        source = firmware(p)["source"]
        self.assertIn("ina219_adafruit::read_power", source)
        self.assertIn("max17048_adafruit::read_voltage", source)
        trace = simulate_project(
            p, 200, [{"at": 0, "sensor": "max17048-adafruit.voltage", "value": 3.2}]
        )["trace"]
        self.assertEqual(trace[-1]["outputs"]["led"], 1)
        p["hardwareSettings"] = {"ina219-adafruit": {"gainPermille": 1050}}
        self.assertFalse(validate(p)["deployable"])
        p["hardwareSettings"]["ina219-adafruit"]["shuntMicroOhms"] = 0
        self.assertTrue(validate(p)["errors"])

    def test_divider_worst_case_and_adc_assignment(self):
        p = new_project()
        p["modules"] = ["voltage-divider"]
        result = validate(p)
        self.assertEqual(result["errors"], [])
        self.assertFalse(result["deployable"])
        self.assertIn("analogReadMilliVolts(SENSE)", firmware(p)["source"])
        p["hardwareSettings"] = {"voltage-divider": {"maximumMv": 33000}}
        self.assertTrue(any("worst-case" in e for e in validate(p)["errors"]))
        p["hardwareSettings"]["voltage-divider"]["maximumMv"] = 24000
        p["confirmations"] = [g["key"] for g in validate(p)["confirmations"]]
        self.assertTrue(validate(p)["deployable"])
        p["hardwareSettings"]["voltage-divider"]["tolerancePermille"] = 20
        self.assertFalse(validate(p)["deployable"])
        p["wiring"] = {"voltage-divider.SENSE": 25}
        self.assertTrue(any("cannot use" in e for e in validate(p)["errors"]))

    def test_oled_uses_shared_bus_and_release(self):
        p = new_project()
        p["modules"] = ["ina219-adafruit", "ssd1306-adafruit-326"]
        p["rules"] = [
            {
                "source": "ina219-adafruit",
                "op": "gte",
                "threshold": 0.5,
                "target": "ssd1306-adafruit-326",
                "value": 75,
                "holdMs": 0,
            }
        ]
        self.assertEqual(validate(p)["errors"], [])
        source = firmware(p)["source"]
        self.assertIn("ssd1306_adafruit_326::drive", source)
        trace = simulate_project(
            p,
            400,
            [
                {"at": 0, "sensor": "ina219-adafruit", "value": 1},
                {"at": 201, "sensor": "ina219-adafruit", "value": 0},
            ],
        )["trace"]
        self.assertEqual(trace[1]["outputs"]["ssd1306-adafruit-326"], 75)
        self.assertIsNone(trace[-1]["outputs"]["ssd1306-adafruit-326"])
