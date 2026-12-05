import unittest
from copy import deepcopy
from unittest.mock import patch

from engine.project import MODULES, firmware, new_project, simulate_project, validate


class NmeaGpsTests(unittest.TestCase):
    def setUp(self):
        self.project = new_project()
        self.project["modules"] = ["neo-6m", "led"]
        self.project["rules"] = [
            {
                "source": "neo-6m",
                "target": "led",
                "op": "lt",
                "threshold": 1,
                "value": 1,
                "holdMs": 0,
            }
        ]

    def test_uart_confirmation_and_firmware_settings(self):
        checks = validate(self.project)
        self.assertFalse(checks["errors"])
        self.assertFalse(checks["deployable"])
        guard_keys = [guard["key"] for guard in checks["confirmations"]]
        self.assertIn("neo-6m.uart-3v3", guard_keys)
        self.project["confirmations"] = guard_keys
        self.assertTrue(validate(self.project)["deployable"])
        gps = next(
            wire for wire in checks["connections"] if wire.get("key") == "neo-6m.TX"
        )
        self.assertEqual(gps["mode"], "uart")
        original = firmware(self.project)
        self.assertIn("#include <driver/uart.h>", original["source"])
        self.assertIn("constexpr int UART_NUMBER = 1;", original["source"])
        self.assertIn(f"constexpr int TX = {gps['gpio']};", original["source"])
        self.assertIn("constexpr int GPS_BAUD = 9600;", original["source"])
        self.project["hardwareSettings"] = {"neo-6m": {"baud": 38400}}
        changed = firmware(self.project)
        self.assertIn("constexpr int GPS_BAUD = 38400;", changed["source"])
        self.assertNotEqual(original["topology"], changed["topology"])
        self.assertEqual(original["revision"], changed["revision"])
        self.assertFalse(validate(self.project)["deployable"])
        self.project["hardwareSettings"]["neo-6m"]["baud"] = 10000
        self.assertTrue(
            any(
                "unsupported value for baud" in error
                for error in validate(self.project)["errors"]
            )
        )

    def test_uart_and_pin_collisions_are_rejected(self):
        self.project["wiring"] = {"neo-6m.TX": 1}
        self.assertTrue(
            any("Serial TX" in error for error in validate(self.project)["errors"])
        )
        duplicate = {**deepcopy(MODULES["neo-6m"]), "id": "other-uart"}
        self.project["wiring"] = {}
        self.project["modules"].append("other-uart")
        with patch.dict(MODULES, {"other-uart": duplicate}), patch(
            "engine.project.driver_source", return_value=""
        ):
            self.assertIn(
                "UART1 is reserved by both neo-6m and other-uart.",
                validate(self.project)["errors"],
            )

    def test_missing_data_and_zero_speed_are_distinct(self):
        timeline = [
            {"at": 0, "sensor": "neo-6m", "value": None},
            {"at": 300, "sensor": "neo-6m", "value": 0},
            {"at": 500, "sensor": "neo-6m", "value": None},
        ]
        simulation = simulate_project(self.project, 600, timeline)
        self.assertEqual(
            [(tick["at"], tick["outputs"]["led"]) for tick in simulation["trace"]],
            [(0, None), (200, None), (400, 1), (600, None)],
        )
