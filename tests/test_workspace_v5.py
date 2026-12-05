import unittest
from copy import deepcopy

from engine.project import firmware, new_project, reconnect, simulate_project, validate


def comparison(op, threshold):
    return {"kind": "comparison", "source": "hc-sr04", "op": op, "threshold": threshold}


def stimulus(*samples):
    return [{"at": at, "sensor": "hc-sr04", "value": value} for at, value in samples]


class DisconnectedSignalTests(unittest.TestCase):
    def test_disconnect_clears_approvals_blocks_build_and_can_reconnect(self):
        project = new_project("proximity-led")
        checks = validate(project)
        project["confirmations"] = [item["key"] for item in checks["confirmations"]]
        original = firmware(project)
        key = "hc-sr04.TRIG"
        opened = reconnect(project, key, None, disconnect=True)
        self.assertEqual(opened["disconnected"], [key])
        self.assertEqual(opened["confirmations"], [])
        self.assertFalse(opened["validation"]["deployable"])
        self.assertIsNone(
            next(
                wire["gpio"]
                for wire in opened["validation"]["connections"]
                if wire.get("key") == key
            )
        )
        draft = {
            **project,
            **{
                field: opened[field]
                for field in ("wiring", "disconnected", "confirmations")
            },
        }
        with self.assertRaisesRegex(ValueError, "is disconnected"):
            firmware(draft)
        automatic = reconnect(draft, key, None)
        restored = {**draft, "disconnected": automatic["disconnected"]}
        self.assertEqual(firmware(restored), original)


class CompoundScenarioTests(unittest.TestCase):
    def setUp(self):
        self.project = new_project("radar")
        self.rule = self.project["rules"][0]
        self.project["rules"] = [self.rule]
        self.composer = {
            "where": {
                "kind": "and",
                "children": [
                    comparison("lt", 40),
                    {"kind": "not", "children": [comparison("lt", 10)]},
                ],
            },
            "actions": [
                {"target": "sg90", "value": 90, "delayMs": 0},
                {"target": "sg90", "value": 60, "delayMs": 200},
                {"target": "sg90", "value": 30, "delayMs": 200},
            ],
            "actionMode": "sequence",
            "release": {"mode": "duration", "ms": 600},
        }

    def test_nested_condition_sequence_and_fixed_release_rearm(self):
        self.rule["composer"] = self.composer
        simulation = simulate_project(
            self.project, 1400, stimulus((0, None), (201, 20), (1001, 50), (1201, 20))
        )
        self.assertEqual(
            [(tick["at"], tick["outputs"]["sg90"]) for tick in simulation["trace"]],
            [
                (0, None),
                (200, None),
                (400, 90),
                (600, 60),
                (800, 30),
                (1000, None),
                (1200, None),
                (1400, 90),
            ],
        )
        image = firmware(self.project)
        self.assertEqual(simulation["ir"], image["plan"])
        self.assertEqual(image["plan"]["schema"], 2)
        self.assertIn(" V2 200 1 ", image["command"])
        self.assertIn(image["command"], image["source"])
        self.assertEqual(
            [op["op"] for op in image["plan"]["rules"][0]["expression"]],
            ["lt", "lt", "not", "and"],
        )

    def test_stop_condition_and_legacy_priority_in_mixed_project(self):
        original = deepcopy(self.rule)
        self.rule["composer"] = {
            **self.composer,
            "release": {"mode": "condition", "when": comparison("gte", 50)},
        }
        self.project["rules"].append(original)
        data = stimulus((0, 20), (201, 40), (401, 55))
        trace = simulate_project(self.project, 600, data)["trace"]
        self.assertEqual(
            [row["outputs"]["sg90"] for row in trace], [None, 90, 60, original["value"]]
        )
        self.assertEqual(trace[1]["active_rules"], [1, 2])
        self.project["rules"].reverse()
        trace = simulate_project(self.project, 600, data)["trace"]
        self.assertEqual(trace[1]["outputs"]["sg90"], original["value"])

    def test_legacy_wire_and_missing_reading_hold(self):
        image = firmware(self.project)
        data = stimulus((0, 20), (201, None))
        trace = simulate_project(self.project, 12000, data)["trace"]
        self.assertEqual(image["plan"]["schema"], 1)
        self.assertEqual(
            image["command"].split()[3:],
            [
                "200",
                "1",
                "0",
                "0",
                str(self.rule["threshold"]),
                "2",
                "180",
                str(self.rule["holdMs"]),
            ],
        )
        self.assertEqual(trace[2]["outputs"]["sg90"], 180)
        self.assertEqual(trace[-1]["at"], 200 + self.rule["holdMs"])
        self.assertIsNone(trace[-1]["outputs"]["sg90"])

    def test_invalid_combinations_are_blocked_before_firmware_generation(self):
        for change, expected in [
            (
                {
                    "where": {
                        "kind": "not",
                        "children": [comparison("lt", 10), comparison("lt", 20)],
                    }
                },
                "exactly one",
            ),
            ({"actions": [{"target": "hc-sr04", "value": 1}]}, "installed actuator"),
            (
                {"actions": [{"target": "sg90", "value": 1, "delayMs": 600000}] * 2},
                "Timing",
            ),
            ({"release": {"mode": "manual"}}, "Unsupported release"),
        ]:
            with self.subTest(change=change):
                self.rule["composer"] = {**self.composer, **change}
                self.assertFalse(validate(self.project)["deployable"])
                with self.assertRaisesRegex(ValueError, expected):
                    firmware(self.project)
