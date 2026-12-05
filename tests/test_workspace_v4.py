import unittest
from copy import deepcopy

from engine import commissioning
from engine.project import firmware, new_project, reconnect, simulate_project, validate


class WorkspaceRevisionTests(unittest.TestCase):
    def test_layout_does_not_change_build_inputs_or_approvals(self):
        project = new_project("proximity-led")
        project["confirmations"] = [
            item["key"] for item in validate(project)["confirmations"]
        ]
        moved = {**project, "layout": {"modules": {"led": {"x": 50, "y": 30}}}}
        self.assertNotEqual(
            validate(project)["revisions"]["layout"],
            validate(moved)["revisions"]["layout"],
        )
        self.assertTrue(validate(moved)["deployable"])
        self.assertEqual(firmware(project), firmware(moved))

    def test_gpio_reconnection_updates_firmware_and_invalidates_confirmations(self):
        project = new_project("proximity-led")
        project["confirmations"] = [
            item["key"] for item in validate(project)["confirmations"]
        ]
        connections = {
            wire["key"]: wire
            for wire in validate(project)["connections"]
            if "key" in wire
        }
        trig = connections["hc-sr04.TRIG"]
        used = {wire["gpio"] for wire in connections.values()}
        pin = next(pin for pin in trig["options"] if pin not in used)
        change = reconnect(project, trig["key"], pin)
        self.assertFalse(change["validation"]["deployable"])
        self.assertEqual(change["confirmations"], [])
        changed = {
            **project,
            "wiring": change["wiring"],
            "confirmations": change["confirmations"],
        }
        self.assertIn(f"constexpr int TRIG = {pin};", firmware(changed)["source"])
        self.assertNotEqual(
            firmware(changed)["topology"], firmware(project)["topology"]
        )
        self.assertEqual(firmware(changed)["revision"], firmware(project)["revision"])
        with self.assertRaisesRegex(ValueError, "already assigned"):
            reconnect(project, trig["key"], connections["led.ANODE"]["gpio"])
        with self.assertRaisesRegex(ValueError, "incompatible"):
            reconnect(project, trig["key"], 0)

    def test_order_changes_runtime_revision_and_simulator_winner(self):
        project = new_project("radar")
        rule = {**project["rules"][0], "uid": "first"}
        competitor = {**rule, "uid": "second", "value": 60}
        project["rules"] = [rule, competitor]
        reordered = {**project, "rules": [competitor, rule]}
        stimulus = [{"at": 0, "sensor": "hc-sr04", "value": 15}]
        self.assertEqual(
            simulate_project(project, 400, stimulus)["trace"][-1]["outputs"]["sg90"],
            180,
        )
        self.assertEqual(
            simulate_project(reordered, 400, stimulus)["trace"][-1]["outputs"]["sg90"],
            60,
        )
        self.assertEqual(firmware(project)["topology"], firmware(reordered)["topology"])
        self.assertNotEqual(
            firmware(project)["revision"], firmware(reordered)["revision"]
        )
        disabled = deepcopy(project)
        disabled["rules"][0]["enabled"] = False
        self.assertEqual(
            simulate_project(disabled, 400, stimulus)["trace"][-1]["outputs"]["sg90"],
            60,
        )

    def test_led_test_is_gated_by_wiring_and_exact_reported_revisions(self):
        project = new_project("proximity-led")
        checks = validate(project)
        device = {
            "topology": checks["revisions"]["topology"],
            "revision": checks["revisions"]["scenario"],
        }
        self.assertFalse(
            commissioning.status(
                project, checks, "USB", "USB", device, {}, 0, ["USB"], None, None
            )["canTestLed"]
        )
        project["confirmations"] = [item["key"] for item in checks["confirmations"]]
        checks = validate(project)
        readings = {"hc-sr04": {"at": 100, "state": "reported", "value": 23}}
        result = commissioning.status(
            project, checks, "USB", "USB", device, readings, 4000, ["USB"], None, None
        )
        self.assertEqual(result["connection"], "reported-match")
        self.assertEqual(result["samples"]["hc-sr04"]["state"], "stale")
        self.assertTrue(result["canTestLed"])
        device["revision"] = "0" * 16
        self.assertFalse(
            commissioning.status(
                project, checks, "USB", "USB", device, readings, 0, ["USB"], None, None
            )["canTestLed"]
        )

    def test_calibration_changes_scenario_only_and_drives_simulation(self):
        project = new_project("proximity-led")
        calibrated = {**project, "calibration": {"hc-sr04": -3.5}}
        readings = [{"at": 0, "sensor": "hc-sr04", "value": 32}]
        self.assertIsNone(
            simulate_project(project, 400, readings)["trace"][-1]["outputs"]["led"]
        )
        step = simulate_project(calibrated, 400, readings)["trace"][-1]
        self.assertEqual(step["inputs"]["hc-sr04"], 28.5)
        self.assertEqual(step["outputs"]["led"], 1)
        old, new = firmware(project), firmware(calibrated)
        self.assertEqual(old["topology"], new["topology"])
        self.assertNotEqual(old["revision"], new["revision"])
        self.assertIn(" CAL 1 0 -3.5", new["command"])

    def test_diagnostics_have_separate_bootloader_and_configuration_states(self):
        self.assertEqual(
            commissioning.deployment_diagnostic(
                {
                    "state": "failed",
                    "stage": "flash",
                    "log": ["Failed to connect to ESP32"],
                }
            )["code"],
            "bootloader-no-response",
        )
        self.assertEqual(
            commissioning.deployment_diagnostic(
                {"state": "failed", "stage": "configure", "log": ["ACK missing"]}
            )["code"],
            "configuration-unacknowledged",
        )
