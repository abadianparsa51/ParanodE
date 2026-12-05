import base64
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from engine import hdl_adapters, pee, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import BOARDS, MODULES, new_project, reconnect, validate


class FpgaDeploymentPreflightTests(unittest.TestCase):
    def test_preflight_is_bound_to_the_checked_artifact_and_exact_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            session = NativeSession(data)
            self.addCleanup(session.jobs.shutdown)
            model = project_core.from_legacy(new_project("proximity-led"))
            with storage.database(data) as db:
                engine = pee.EngineeringEngine(db, validate, reconnect, BOARDS, MODULES)
                origin = engine.projects.commit("fpga", 0, model, {}, "ImportLegacy")
                engine.projects.commit("other", 0, model, {}, "ImportLegacy")
                artifact = b"fixture for artifact integrity, not a physical bitstream"
                checksum = sha256(artifact).hexdigest()
                evidence = {
                    "scope": "fpga-build",
                    "target": hdl_adapters.TARGET,
                    "bitstream": base64.b64encode(artifact).decode("ascii"),
                    "bitstream_sha256": checksum,
                }
                build = engine.record_result(
                    origin.id,
                    origin.revision,
                    origin.semantic_hash,
                    "digital",
                    evidence,
                )

            def execute(
                operation, arguments, project=origin.id, revision=origin.revision
            ):
                return session.handle(
                    {
                        "id": 1,
                        "method": "tool",
                        "params": {
                            "project_id": project,
                            "expected_revision": revision,
                            "operation": operation,
                            "arguments": arguments,
                        },
                    }
                )

            args = {
                "result_id": build["id"],
                "target": hdl_adapters.TARGET,
                "bitstream_sha256": checksum,
            }
            operation = "fpga-deployment-preflight"
            checked = execute(operation, args)["result"]
            self.assertEqual(checked["kind"], "deployment")
            self.assertEqual(checked["semantic_hash"], origin.semantic_hash)
            self.assertEqual(checked["evidence"]["status"], "BLOCKED")
            self.assertEqual(checked["evidence"]["physical_acceptance"], "NOT_VERIFIED")
            self.assertEqual(checked["evidence"]["build_result_id"], build["id"])
            self.assertEqual(checked["evidence"]["bitstream_sha256"], checksum)
            self.assertIn(
                "integrity",
                execute(operation, {**args, "bitstream_sha256": "wrong"})["error"][
                    "message"
                ],
            )
            self.assertIn(
                "does not exist",
                execute(operation, args, project="other")["error"]["message"],
            )
            refusal = execute("fpga-deploy", {**args, "confirmed": True})["error"]
            self.assertEqual(refusal["code"], "engineering_failed")
            self.assertEqual(refusal["message"], checked["evidence"]["reason"])

            with storage.database(data) as db:
                engine = pee.EngineeringEngine(db, validate, reconnect, BOARDS, MODULES)
                current = engine.projects.commit(
                    origin.id,
                    origin.revision,
                    model,
                    {"pane": "digital"},
                    "SetWorkspace",
                )
                self.assertEqual(current.semantic_hash, origin.semantic_hash)
                self.assertTrue(engine.result(origin.id, checked["id"])["stale"])
                self.assertFalse(engine.result(origin.id, build["id"])["stale"])
            self.assertIn(
                "exact current revision",
                execute(operation, args, revision=current.revision)["error"]["message"],
            )
