import unittest
from engine import gps
from engine.project import new_project, firmware, simulate_project


class GpsReplayTests(unittest.TestCase):
    def row(self, at, longitude=0, speed=1, state="valid", device="a"):
        return {
            "at": at,
            "latitude": 0 if state == "valid" else None,
            "longitude": longitude if state == "valid" else None,
            "state": state,
            "speed": speed if state == "valid" else None,
            "device_id": device,
            "revision": "r",
        }

    def test_replay_motion_distance_noise_gap_and_identity(self):
        records = [
            self.row(100),
            self.row(1100, 0.0001),
            self.row(2100, 0.0001, 0),
            self.row(3100, state="waiting"),
            self.row(4100, 1),
            self.row(5100, 2),
            self.row(6100, 2.0001, device="b"),
        ]
        result = gps.replay(records, {"distanceStepM": 10})
        frames = result["frames"]
        self.assertEqual(result["mode"], "recorded-telemetry-replay")
        self.assertEqual(frames[0]["movement_started"], 1)
        self.assertEqual(frames[1]["distance_event"], 1)
        self.assertGreater(frames[1]["distance"], 11)
        self.assertEqual(frames[2]["movement_stopped"], 1)
        self.assertIsNone(frames[3]["distance"])
        self.assertEqual(frames[1]["distance"], result["distance_metres"])
        self.assertNotEqual(frames[4]["segment"], frames[1]["segment"])
        self.assertNotEqual(frames[6]["segment"], frames[5]["segment"])
        self.assertEqual(gps.replay([])["frames"], [])
        self.assertLess(
            gps.metres_between(self.row(0, 179.999), self.row(1, -179.999)), 223
        )

    def test_named_events_compile_and_simulate(self):
        p = new_project()
        p["modules"] = ["neo-6m", "led"]
        p["rules"] = [
            {
                "source": "neo-6m.distance_event",
                "op": "gte",
                "threshold": 1,
                "target": "led",
                "value": 1,
                "holdMs": 0,
            }
        ]
        self.assertIn("neo_6m::read_distance_event", firmware(p)["source"])
        trace = simulate_project(
            p,
            400,
            [
                {"at": 0, "sensor": "neo-6m.distance_event", "value": 1},
                {"at": 201, "sensor": "neo-6m.distance_event", "value": 0},
            ],
        )["trace"]
        self.assertEqual(trace[1]["outputs"]["led"], 1)
        self.assertIsNone(trace[-1]["outputs"]["led"])
