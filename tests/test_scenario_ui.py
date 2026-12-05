"""Scenario UI acceptance using an isolated real service."""

from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from engine import server


class ScenarioUITests(unittest.TestCase):
    def test_xor_edit_simulate_reload(self):
        self.run_browser("tests/scenario_extended.cjs")

    def test_v3_runtime_edit_simulate_reload(self):
        self.run_browser("tests/scenario_runtime_v3.cjs")

    def run_browser(self, script):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue(
            (server.SITE / "index.html").is_file(), "Run npm run build first"
        )
        with ExitStack() as stack:
            data = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(patch.object(server, "DATA", Path(data)))
            stack.enter_context(patch.object(server.Api, "log_message"))
            http = stack.enter_context(
                server.ThreadingHTTPServer(("127.0.0.1", 0), server.Api)
            )
            thread = threading.Thread(target=http.serve_forever)
            thread.start()
            try:
                result = subprocess.run(
                    ["node", script],
                    cwd=root,
                    env={
                        **os.environ,
                        "PAOS_TEST_URL": f"http://127.0.0.1:{http.server_port}",
                    },
                    capture_output=True,
                    text=True,
                    timeout=120,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                print(result.stdout.strip())
            finally:
                http.shutdown()
                thread.join()
