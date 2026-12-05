import json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from tools import dev_controller as d


class ControllerTests(unittest.TestCase):
    def test_dependencies(self):
        tasks = [{"id": "a"}, {"id": "b", "depends": ["a"]}]
        self.assertEqual(d.select_task(tasks, {})["id"], "a")
        self.assertEqual(d.select_task(tasks, {"a": {"state": "verified"}})["id"], "b")
        self.assertIsNone(d.select_task(tasks, {"a": {"state": "blocked"}}))

    def test_credit_limit(self):
        self.assertIsNotNone(
            d.limit_event(
                {
                    "type": "error",
                    "message": "Your workspace is out of credits. Add credits to continue.",
                }
            )
        )

    def test_actual_usage_only(self):
        self.assertEqual(
            d.usage_event({"type": "error", "usage": {"input_tokens": 42}}), {}
        )
        self.assertEqual(
            d.usage_event(
                {
                    "type": "turn.completed",
                    "usage": {"input_tokens": 42, "bad": True, "negative": -1},
                }
            ),
            {"input_tokens": 42},
        )

    def test_quota_not_routing(self):
        self.assertIsNone(
            d.limit_event(
                {"type": "error", "message": "workspace routing discovery failed"}
            )
        )
        self.assertEqual(
            d.limit_event(
                {
                    "type": "turn.failed",
                    "error": {"message": "rate limit retry after 60 seconds"},
                }
            )["retry_after_seconds"],
            60,
        )

    def test_empty_and_skipped_tests_not_acceptance(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "empty").mkdir()
            with patch.object(d, "STOP", root / "stop"):
                result = d.run_check(
                    {
                        "id": "empty",
                        "command": [
                            "{python}",
                            "-m",
                            "unittest",
                            "discover",
                            "-s",
                            str(root / "empty"),
                        ],
                    },
                    root,
                    d.environment(),
                )
            self.assertEqual(result["state"], "not_verified")

    def test_lock_prevents_concurrent_writer(self):
        with tempfile.TemporaryDirectory() as folder:
            lock = Path(folder) / "controller.lock"
            with d.file_lock(lock, "already running"):
                with self.assertRaisesRegex(RuntimeError, "already running"):
                    with d.file_lock(lock, "already running"):
                        pass

    def test_check_persists_owned_process_identity(self):
        import os

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            seen = []
            with patch.object(d, "STOP", root / "stop"):
                result = d.run_check(
                    {
                        "id": "child",
                        "command": ["{python}", "-c", 'print("check completed")'],
                    },
                    root,
                    d.environment(),
                    lambda pid, identity, log: seen.append((pid, identity, log)),
                )
            self.assertEqual(result["state"], "passed")
            self.assertEqual(len(seen), 1)
            self.assertIsNotNone(seen[0][1])
            self.assertNotEqual(seen[0][0], os.getpid())

    def test_second_run_cannot_cancel_existing_stop_request(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            stop = root / "stop"
            stop.touch()
            with patch.object(d, "STATE_DIR", root), patch.object(d, "STOP", stop):
                with d.file_lock(root / "controller.lock", "locked"):
                    with self.assertRaises(RuntimeError):
                        d.run(1)
                self.assertTrue(stop.exists())

    def test_identity_current(self):
        import os

        self.assertIsNotNone(d.process_identity(os.getpid()))

    def test_persistent_wait_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            stop = Path(folder) / "stop"
            stop.touch()
            with patch.object(d, "STOP", stop):
                self.assertFalse(d.wait_until(__import__("time").time() + 10))


if __name__ == "__main__":
    unittest.main()
