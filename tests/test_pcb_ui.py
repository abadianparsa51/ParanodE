"""PCB Studio functional acceptance against the real service and installed KiCad."""

from contextlib import ExitStack
import os, subprocess, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from engine import server


class PcbUITests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_native_mapping_drc_and_conflict_guards(self):
        root = Path(__file__).resolve().parents[1]
        self.assertTrue((server.SITE / "index.html").is_file(), "Build Angular first")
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
                    ["node", "tests/pcb_studio.cjs"],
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


if __name__ == "__main__":
    unittest.main()
