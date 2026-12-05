import tempfile, unittest
from pathlib import Path
from tools.native_release_gates import evaluate, GATES


class NativeReleaseTests(unittest.TestCase):
    def test_no_evidence_cannot_release(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(set(evaluate(folder).values()), {"NOT_VERIFIED"})

    def test_all_requirements_enumerated(self):
        self.assertEqual(len(GATES), 11)


if __name__ == "__main__":
    unittest.main()
