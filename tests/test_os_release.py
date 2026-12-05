import hashlib
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from engine import os_release, scenario_packages


class OsReleaseTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.artifact = self.root / "pa-os-amd64.iso"
        self.payload = b"release integrity fixture"
        self.artifact.write_bytes(self.payload)
        self.document = {
            "schema": 1,
            "release": "0.6.0",
            "architecture": "amd64",
            "artifacts": {
                self.artifact.name: {
                    "bytes": len(self.payload),
                    "sha256": hashlib.sha256(self.payload).hexdigest(),
                }
            },
        }

    def test_trusted_key_signs_release_and_artifact_change_is_rejected(self):
        private = self.root / "private.pem"
        public = self.root / "public.pem"
        try:
            scenario_packages.openssl(
                "genpkey", "-algorithm", "Ed25519", "-out", private
            )
        except RuntimeError as error:
            self.skipTest(str(error))
        scenario_packages.openssl("pkey", "-in", private, "-pubout", "-out", public)
        keys = self.root / "trusted"
        signed = os_release.sign_release(self.document, self.root, private)
        with self.assertRaisesRegex(ValueError, "OS release signer is not trusted"):
            os_release.verify_release(signed, self.root, keys)
        scenario_packages.trust(public, keys)
        self.assertEqual(
            os_release.verify_release(signed, self.root, keys), self.document
        )
        altered = deepcopy(signed)
        altered["document"]["release"] = "0.7.0"
        with self.assertRaisesRegex(ValueError, "signature operation"):
            os_release.verify_release(altered, self.root, keys)
        self.artifact.write_bytes(self.payload.upper())
        with self.assertRaisesRegex(ValueError, "artifact integrity"):
            os_release.verify_release(signed, self.root, keys)

    def test_release_manifest_never_loads_artifacts_outside_its_directory(self):
        for path in ("../outside.log", "C:outside.log", "nested\\bad.log"):
            with self.subTest(path=path):
                document = deepcopy(self.document)
                document["artifacts"][path] = {"bytes": 1, "sha256": "0" * 64}
                with self.assertRaisesRegex(
                    ValueError, "Invalid release artifact path"
                ):
                    os_release.check_artifacts(document, self.root)
