import json
import tempfile
import unittest
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from engine import server
from engine.allocation import assign_pins
from engine.project import firmware, new_project, simulate_project, validate


class EngineeringSliceTests(unittest.TestCase):
    def test_allocator_recovers_from_a_greedy_dead_end(self):
        self.assertEqual(
            assign_pins({"A": [1, 2], "B": [1, 3], "C": [1, 3]}, {}),
            {"A": 2, "B": 3, "C": 1},
        )

    def test_led_and_echo_are_guarded_and_drawn_with_real_components(self):
        project = new_project("proximity-led")
        result = validate(project)
        guards = {item["key"] for item in result["confirmations"]}
        self.assertEqual(guards, {"hc-sr04.ECHO.divider-v2", "led.ANODE"})
        self.assertIn({"name": "330 Ω resistor", "quantity": 1}, result["bom"])
        self.assertFalse(
            any(
                wire.get("rail") == "3V3"
                for wire in result["connections"]
                if wire["module"] == "led"
            )
        )
        project["confirmations"] = ["hc-sr04.ECHO", "led.ANODE"]
        self.assertFalse(validate(project)["deployable"])
        project["confirmations"] = list(guards)
        self.assertTrue(validate(project)["deployable"])

    def test_simulation_uses_last_match_and_drops_unavailable_readings(self):
        project = new_project("proximity-led")
        inputs = [
            {"at": 799, "sensor": "hc-sr04", "value": 15},
            {"at": 1800, "sensor": "hc-sr04", "value": None},
        ]
        result = simulate_project(project, 3000, inputs)
        self.assertEqual(result["mode"], "logical-simulation")
        led_states = [(row["at"], row["outputs"]["led"]) for row in result["trace"]]
        self.assertEqual(led_states, [(0, None), (800, 1.0), (1800, 1.0), (2600, None)])
        self.assertEqual(result["ir"], firmware(project)["plan"])

    def test_simulation_rejects_out_of_range_input(self):
        with self.assertRaisesRegex(ValueError, "outside the sensor range"):
            simulate_project(
                new_project("proximity-led"),
                3000,
                [{"at": 0, "sensor": "hc-sr04", "value": 401}],
            )

    def test_package_hash_mismatch_blocks_build(self):
        project = new_project("proximity-led")
        project["packageLock"] = validate(project)["packageLock"]
        project["packageLock"]["modules"]["led"]["sha256"] = "obsolete"
        with self.assertRaisesRegex(ValueError, "hardware package revisions differ"):
            firmware(project)

    def test_history_retains_old_and_new_documents_and_reuses_identical_saves(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            server, "DATA", Path(folder)
        ):
            first = server.save_project(new_project("proximity-led"))
            second = server.save_project({**first, "name": "Changed"})
            server.save_project(second)
            history = server.project_history(first["id"])
            self.assertEqual(
                [item["project"]["name"] for item in history],
                ["Changed", "Proximity LED"],
            )
            self.assertIn("led", history[0]["project"]["packageLock"]["modules"])

    def test_artifact_names_are_sha256_of_contents(self):
        project = new_project("proximity-led")
        with tempfile.TemporaryDirectory() as folder, patch.object(
            server, "DATA", Path(folder)
        ):
            directory = Path(folder)
            for name in ("firmware.bin", "bootloader.bin", "partitions.bin"):
                (directory / name).write_bytes(name.encode())
            server.store_build("slice", project, firmware(project), directory)
            manifest = json.loads(
                (directory / "artifacts" / "slice.json").read_text(encoding="utf-8")
            )
            for name, entry in manifest["images"].items():
                self.assertEqual(entry["sha256"], sha256(name.encode()).hexdigest())
                self.assertEqual(
                    (directory / "artifacts" / f"{entry['sha256']}.bin").read_bytes(),
                    name.encode(),
                )

    def test_serial_missing_reading_removes_stale_value(self):
        with patch.object(server, "values", {}):
            server.log_line("VALUE hc-sr04 15.000")
            server.log_line("VALUE hc-sr04 NA")
            self.assertNotIn("hc-sr04", server.values)

    def test_interrupted_job_is_not_restored_as_a_verified_deployment(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(
            server, "DATA", Path(folder)
        ):
            job = {"id": "unfinished", "state": "running", "stage": "flash", "log": []}
            with patch.object(server, "job", job):
                server.persist_last_job()
            restored = server.load_last_job()
            self.assertEqual(restored["state"], "failed")
            self.assertIn("before the job could be verified", restored["log"][-1])
