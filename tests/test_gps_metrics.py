import unittest
from copy import deepcopy
from engine.project import MODULES, firmware, new_project, simulate_project, validate
from engine.metrics import resources


class NamedGpsMetricTests(unittest.TestCase):
    def test_geofence_and_fix_event_channels_validate_and_simulate(self):
        project = self.project()
        project["hardwareSettings"] = {
            "neo-6m": {
                "geofenceEnabled": 1,
                "geofenceLatitude": 48117300,
                "geofenceLongitude": 11516667,
                "geofenceRadius": 150,
            }
        }
        composer = project["rules"][0]["composer"]
        composer["where"] = {
            "kind": "comparison",
            "source": "neo-6m.geofence",
            "op": "gte",
            "threshold": 1,
        }
        composer["release"] = {
            "mode": "condition",
            "when": {
                "kind": "comparison",
                "source": "neo-6m.fix_lost",
                "op": "gte",
                "threshold": 1,
            },
        }
        generated = firmware(project)
        self.assertIn("constexpr int GEOFENCE_LAT = 48117300;", generated["source"])
        simulation = simulate_project(
            project,
            600,
            [
                {"at": 0, "sensor": "neo-6m.geofence", "value": 1},
                {"at": 0, "sensor": "neo-6m.fix_lost", "value": 0},
                {"at": 201, "sensor": "neo-6m.fix_lost", "value": 1},
            ],
        )
        self.assertEqual(simulation["trace"][1]["outputs"]["led"], 1)
        self.assertIsNone(simulation["trace"][-1]["outputs"]["led"])
        project["hardwareSettings"]["neo-6m"]["geofenceLatitude"] = 90000001
        self.assertTrue(validate(project)["errors"])

    def project(self):
        project = new_project()
        project["modules"] = ["neo-6m", "led"]
        project["rules"] = [
            {
                "composer": {
                    "where": {
                        "kind": "and",
                        "children": [
                            {
                                "kind": "comparison",
                                "source": "neo-6m.fix",
                                "op": "gte",
                                "threshold": 1,
                            },
                            {
                                "kind": "comparison",
                                "source": "neo-6m.altitude",
                                "op": "gte",
                                "threshold": 1200,
                            },
                        ],
                    },
                    "actions": [{"target": "led", "value": 1, "delayMs": 0}],
                    "actionMode": "parallel",
                    "release": {
                        "mode": "condition",
                        "when": {
                            "kind": "comparison",
                            "source": "neo-6m.fix",
                            "op": "lt",
                            "threshold": 1,
                        },
                    },
                }
            }
        ]
        return project

    def test_named_channels_lower_to_real_runtime_driver_indices(self):
        project = self.project()
        generated = firmware(project)
        ids, profiles = resources(project["modules"], MODULES)
        self.assertEqual(ids[:2], ["led", "neo-6m"])
        self.assertIn("neo-6m.altitude", profiles)
        self.assertIn(
            '"neo-6m.altitude", nullptr, neo_6m::read_altitude', generated["source"]
        )
        self.assertIn("neo_6m::read_fix", generated["source"])
        self.assertIn(str(ids.index("neo-6m.altitude")) + " 1200", generated["command"])
        self.assertFalse(validate(project)["errors"])
        reordered = deepcopy(MODULES)
        reordered["neo-6m"]["metrics"] = dict(
            reversed(list(reordered["neo-6m"]["metrics"].items()))
        )
        self.assertEqual(resources(project["modules"], reordered)[0], ids)

    def test_simulation_fix_loss_releases_and_missing_metric_does_not_activate(self):
        project = self.project()
        result = simulate_project(
            project,
            800,
            [
                {"at": 0, "sensor": "neo-6m.fix", "value": 1},
                {"at": 201, "sensor": "neo-6m.altitude", "value": 1500},
                {"at": 401, "sensor": "neo-6m.fix", "value": 0},
            ],
        )
        self.assertEqual(
            [(row["at"], row["outputs"]["led"]) for row in result["trace"]],
            [(0, None), (200, None), (400, 1), (600, None)],
        )
        self.assertEqual(result["ir"], firmware(project)["plan"])
        project["calibration"] = {"neo-6m.altitude": 1}
        self.assertIn(
            "Invalid calibration offset", " ".join(validate(project)["errors"])
        )
        project.pop("calibration")
        project["modules"] = ["led"]
        self.assertTrue(validate(project)["errors"])
