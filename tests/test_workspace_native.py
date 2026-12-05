"""Functional native Workspace acceptance against the real HTTP service and built UI."""

from contextlib import ExitStack
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch
from engine import server


class NativeWorkspaceTests(unittest.TestCase):
    def test_functional_native_workspace(self):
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
                env = {
                    **os.environ,
                    "PAOS_TEST_URL": f"http://127.0.0.1:{http.server_port}",
                }
                result = subprocess.run(
                    ["node", "tests/native_workspace.cjs"],
                    cwd=root,
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=180,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                print(result.stdout.strip())
            finally:
                http.shutdown()
                thread.join()


if __name__ == "__main__":
    unittest.main()
