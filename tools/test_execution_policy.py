import unittest, tempfile, subprocess
from pathlib import Path
from tools import execution_policy as p


class PolicyTests(unittest.TestCase):
    def test_budget(self):
        t = {"routing": "routine"}
        self.assertFalse(
            p.exhausted(t, {"input_tokens": 10000, "cached_input_tokens": 9000})
        )
        self.assertTrue(
            p.exhausted(t, {"input_tokens": 80000, "cached_input_tokens": 79999})
        )
        self.assertTrue(p.exhausted(t, {"output_tokens": 2000}))

    def test_attempts(self):
        self.assertFalse(
            p.task_exhausted(
                {}, {"attempts": [{"acceptance": "waiting-for-usage"}] * 4}
            )
        )
        self.assertTrue(p.task_exhausted({}, {"attempts": [{}, {}]}))

    def test_migration(self):
        s = {
            "tasks": {
                "native-workspace": {"state": "verified", "attempts": [{}]},
                "circuit-firmware-lowering": {"state": "verified"},
            },
            "usage": {"input_tokens": 123},
        }
        p.migrate(s)
        self.assertEqual(s["tasks"]["native-workspace"]["state"], "pending")
        self.assertEqual(s["tasks"]["circuit-firmware-lowering"]["state"], "verified")
        self.assertEqual(s["usage"]["input_tokens"], 123)
        p.migrate(s)
        self.assertEqual(
            s["tasks"]["native-workspace"]["previous_acceptance_state"], "verified"
        )

    def test_scope(self):
        self.assertEqual(
            p.violations(
                {"allowed_paths": ["native/*", "tools/*"]},
                {"native/a": "a", "tools/dev_controller.py": "a"},
                {"native/a": "b", "tools/dev_controller.py": "b", "src/a": "c"},
            ),
            ["src/a", "tools/dev_controller.py"],
        )

    def test_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            f = Path(d) / "a"
            f.write_text("a")
            before = p.snapshot(d)
            f.write_text("b")
            self.assertNotEqual(before, p.snapshot(d))

    def test_cached_snapshot_detects_same_size_edit(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            f = Path(d) / "a"
            f.write_text("a")
            cache = {}
            before = p.snapshot(d, cache)
            self.assertEqual(before, p.snapshot(d, cache))
            f.write_text("b")
            self.assertNotEqual(before, p.snapshot(d, cache))


if __name__ == "__main__":
    unittest.main()
