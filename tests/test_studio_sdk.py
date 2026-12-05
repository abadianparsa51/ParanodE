import subprocess, unittest
from pathlib import Path


class StudioSdkTests(unittest.TestCase):
    def test_http_revision_conflict_and_provenance(self):
        result = subprocess.run(
            ["node", "tests/studio_sdk.cjs"],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
