import tempfile
import unittest
from pathlib import Path

from engine import geospatial, gps, gpsd, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import firmware, new_project, validate


class GPSPolygonTests(unittest.TestCase):
    def test_antimeridian_boundary_and_invalid_polygon(self):
        points = geospatial.polygon([[10, 179], [10, -179], [12, -179], [12, 179]])
        self.assertTrue(geospatial.contains(points, 11, -180))
        self.assertTrue(geospatial.contains(points, 10, 179.1))
        self.assertFalse(geospatial.contains(points, 11, 0))
        with self.assertRaises(ValueError):
            geospatial.polygon([[0, 0], [3, 3], [0, 3], [2, 0]])

    def test_revisioned_fence_is_used_for_offline_firmware_and_simulation(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            project = new_project("smart-gps-display")
            with storage.database(root) as db:
                repository = project_core.ProjectRepository(db)
                repository.commit(
                    "test", 0, project_core.from_legacy(project), {}, "Import"
                )
            session = NativeSession(root)
            fence = {"polygon": [[10, 179], [10, -179], [12, -179], [12, 179]]}

            def request(method, **params):
                return session.dispatch(
                    {
                        "id": 1,
                        "method": method,
                        "params": {"project_id": "test", **params},
                    }
                )

            result = request(
                "command",
                request={
                    "expected_revision": 1,
                    "command": "ConfigureGPS",
                    "arguments": {"configuration": fence},
                },
            )
            self.assertEqual(result["model"]["gps"], fence)
            result = request("firmware", expected_revision=2)["evidence"]
            self.assertNotEqual(
                result["topology"], validate(project)["revisions"]["topology"]
            )
            self.assertIn("neo_6m::read_polygon_geofence", result["source"])
            self.assertNotIn("read_polygon_geofence", firmware(project)["source"])
            run = request(
                "tool",
                expected_revision=2,
                operation="gps-fence-test",
                arguments={"points": [[11, 175], [11, -180], [11, -170]]},
            )
            self.assertEqual(run["revision"], 2)
            self.assertEqual(run["evidence"]["mode"], "simulated")
            self.assertTrue(run["evidence"]["frames"][1]["entered"])
            self.assertTrue(run["evidence"]["frames"][2]["exited"])

    def test_missing_speed_and_fix_breaks_do_not_invent_transitions(self):
        first = gpsd.observation({"mode": 2, "lat": 10.001, "lon": 11.001}, 750)
        self.assertIsNone(first["speed"])
        self.assertIsNone(first["altitude"])
        absent = gpsd.observation({"mode": 1, "lat": 30, "lon": 10}, 1750)
        third = gpsd.observation({"mode": 2, "lat": 10.001, "lon": 11.003}, 2750)
        route = gps.replay([first, absent, third])
        points = geospatial.polygon(
            [[10, 11], [10.002, 11], [10.002, 11.002], [10, 11.002]]
        )
        result = geospatial.route_fence(route, points)
        self.assertEqual(
            [frame["inside"] for frame in result["frames"]], [True, None, False]
        )
        self.assertFalse(
            any(frame["entered"] or frame["exited"] for frame in result["frames"])
        )

    def test_wgs84_inverse_and_projection(self):
        try:
            import geographiclib
            import pyproj
        except ImportError:
            self.skipTest("GeographicLib and pyproj are optional host tools.")
        distance = geospatial.geodesic((0, 0), (0, 1))
        self.assertAlmostEqual(distance["distance_metres"], 111319.49079, places=4)
        self.assertEqual(distance["heading_degrees"], 90)
        result = geospatial.project((0, 1), 3857)
        self.assertAlmostEqual(result["x"], 111319.49079, places=4)
        self.assertEqual(result["y"], 0)
