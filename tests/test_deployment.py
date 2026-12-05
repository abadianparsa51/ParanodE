import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from engine import server
from engine.project import firmware, new_project


class DeploymentTests(unittest.TestCase):
    def test_clean_uses_existing_toolchain_without_device_or_artifact_publication(self):
        project = new_project("proximity-led")
        job = {"id": "clean-test", "stage": "validate", "state": "running", "log": []}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(server, "DATA", Path(folder)),
            patch.object(server, "job", job),
            patch.object(server, "persist_last_job"),
            patch.object(server, "run_platformio") as compiler,
            patch.object(server, "store_build") as store,
            patch.object(server, "exchange") as exchange,
        ):
            server.run_job("clean", project, None, job["id"])
        self.assertEqual(job["state"], "complete")
        self.assertEqual(job["stage"], "clean")
        self.assertEqual(compiler.call_args.args[1:], ("--target", "clean"))
        store.assert_not_called()
        exchange.assert_not_called()

    def test_apply_updates_a_matching_runtime_without_compiling(self):
        project = new_project("radar")
        generated = firmware(project)
        identifier = "test"
        job = {"id": identifier, "stage": "validate", "state": "running", "log": []}
        port = {"path": "COM_TEST", "serial": "test"}
        greeting = f"READY {generated['topology']} 0000000000000000"
        acknowledgement = f"ACK {generated['revision']}"
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(server, "DATA", Path(folder)),
            patch.object(server, "job", job),
            patch.object(server, "stop_monitor"),
            patch.object(server, "persist_last_job"),
            patch.object(server, "run_platformio") as compiler,
            patch.object(
                server,
                "exchange",
                side_effect=[
                    (greeting, port["path"]),
                    (None, port["path"]),
                    (acknowledgement, port["path"]),
                ],
            ) as exchange,
        ):
            server.run_job("apply", project, port, identifier)
        self.assertEqual(job["state"], "complete")
        self.assertEqual(job["stage"], "verify")
        self.assertEqual(exchange.call_args.args[2], generated["command"])
        compiler.assert_not_called()

    def test_apply_does_not_flash_an_incompatible_runtime(self):
        project = new_project("proximity-led")
        job = {"id": "mismatch", "stage": "validate", "state": "running", "log": []}
        port = {"path": "COM_TEST", "serial": None}
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(server, "DATA", Path(folder)),
            patch.object(server, "job", job),
            patch.object(server, "stop_monitor"),
            patch.object(server, "run_platformio") as compiler,
            patch.object(
                server,
                "exchange",
                return_value=("READY 0000000000000000 0000000000000000", port["path"]),
            ),
        ):
            server.run_job("apply", project, port, "mismatch")
            with server.database() as db:
                result = server.devices.inventory(db)
        compiler.assert_not_called()
        self.assertEqual(job["state"], "failed")
        self.assertEqual(result["unlinked"][0]["state"], "failed")

    def test_missing_ack_does_not_replace_a_reported_revision(self):
        project = new_project("proximity-led")
        job = {"id": "no-ack", "stage": "validate", "state": "running", "log": []}
        port = {"path": "COM_TEST", "serial": None}
        old_revision = "f" * 16
        topology = firmware(project)["topology"]
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(server, "DATA", Path(folder)),
            patch.object(server, "job", job),
            patch.object(server, "stop_monitor"),
            patch.object(
                server,
                "exchange",
                side_effect=[
                    (f"READY {topology} {old_revision}", port["path"]),
                    ("DEVICE cc0000000000", port["path"]),
                    (None, port["path"]),
                ],
            ),
        ):
            server.run_job("apply", project, port, job["id"])
            with server.database() as db:
                result = server.devices.inventory(db)["devices"][0]
        self.assertEqual(job["state"], "failed")
        self.assertEqual(result["reported"], old_revision)
        self.assertEqual(result["attempts"][0]["state"], "failed")

    def test_camera_frame_is_published_only_after_complete_serial_frame(self):
        with (
            patch.object(server, "image", None),
            patch.object(server, "frame_buffer", None),
        ):
            server.log_line("JPEG BEGIN")
            server.log_line("JPEG ffd8")
            self.assertIsNone(server.image)
            server.log_line("JPEG ffd9")
            server.log_line("JPEG END")
            self.assertEqual(server.image, "data:image/jpeg;base64,/9j/2Q==")


if __name__ == "__main__":
    unittest.main()
