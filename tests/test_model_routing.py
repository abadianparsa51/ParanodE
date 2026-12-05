import json, sys, tempfile, unittest
from pathlib import Path
from tools import model_routing as r


class ModelRoutingTests(unittest.TestCase):
    def inventory(self):
        return {
            "source": "authenticated-cli-model-list",
            "account_fingerprint": "test-account",
            "models": {m: [e] for m, e in r.ROUTES},
        }

    def test_actual_manifest_utf8_and_classification(self):
        from tools import dev_controller as d

        manifest = d.read(d.MANIFEST)
        for task in manifest["tasks"]:
            self.assertIn(task["routing"], r.TIERS)
        routes = {task["id"]: task["routing"] for task in manifest["tasks"]}
        self.assertEqual(routes["scenario-runtime-semantics"], "critical")
        self.assertEqual(routes["pcb-spice-tool-adapters"], "engineering")

    def test_requested_routing_levels(self):
        for tier, (model, effort) in zip(
            ["routine", "engineering", "critical"], r.ROUTES
        ):
            route = r.select({"routing": tier}, {}, self.inventory())
            self.assertEqual(
                (route["model"], route["reasoning_effort"]), (model, effort)
            )

    def test_unavailable_models_are_not_attempted(self):
        inventory = self.inventory()
        del inventory["models"]["gpt-6-luna"]
        self.assertEqual(
            r.select({"routing": "routine"}, {}, inventory)["model"], "gpt-6.2-sol"
        )
        inventory["models"]["gpt-6.2-sol"] = ["low"]
        self.assertEqual(
            r.select({"routing": "routine"}, {}, inventory)["model"], "gpt-6.2-astra"
        )
        with self.assertRaises(RuntimeError):
            r.select({"routing": "critical"}, {}, {**inventory, "models": {}})

    def test_escalation_is_bounded_and_never_downgrades(self):
        entry = {}
        route = r.select({"routing": "routine"}, entry, self.inventory())
        self.assertTrue(r.escalate(entry, route))
        route = r.select({"routing": "routine"}, entry, self.inventory())
        self.assertEqual(route["level"], 1)
        self.assertTrue(r.escalate(entry, route))
        route = r.select({"routing": "routine"}, entry, self.inventory())
        self.assertFalse(r.escalate(entry, route))

    def test_unsupported_excluded_but_quota_not_model_failure(self):
        self.assertTrue(r.unsupported("model gpt-6-luna is not supported"))
        self.assertFalse(
            r.unsupported("Your workspace is out of credits. Add credits to continue.")
        )
        self.assertEqual(
            r.select(
                {"routing": "routine"},
                {"unsupported_models": ["gpt-6-luna"]},
                self.inventory(),
            )["model"],
            "gpt-6.2-sol",
        )

    def test_resume_and_model_arguments_preserve_guards(self):
        route = r.select({"routing": "engineering"}, {}, self.inventory())
        args = r.agent_arguments(
            ["codex.exe"], "session", route, "schema.json", "result.json"
        )
        self.assertEqual(args[:4], ["codex.exe", "exec", "resume", "session"])
        self.assertIn("gpt-6.2-sol", args)
        self.assertIn('model_reasoning_effort="medium"', args)
        self.assertIn('approval_policy="never"', args)
        self.assertIn('sandbox_mode="workspace-write"', args)

    def test_live_protocol_transport_with_fixture_cli(self):
        # Deterministic subprocess tests the protocol; it is not evidence of live model inference.
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "provider.py"
            script.write_text("""import json,sys
for line in sys.stdin:
 request=json.loads(line)
 if 'id' not in request:continue
 method=request['method']
 result={'userAgent':'fixture'} if method=='initialize' else {'account':{'type':'chatgpt','email':'private@example.invalid'}} if method=='account/read' else {'data':[{'model':'gpt-6-luna','supportedReasoningEfforts':[{'reasoningEffort':'low'}]}]}
 print(json.dumps({'id':request['id'],'result':result}),flush=True)
""")
            inventory = r.discover([sys.executable, str(script)], folder, timeout=10)
            self.assertEqual(inventory["models"], {"gpt-6-luna": ["low"]})
            self.assertNotIn("private@", json.dumps(inventory))

    def test_controller_records_attempt_usage_route_and_acceptance(self):
        from tools import dev_controller as d
        from unittest.mock import patch

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            script = root / "exec_fixture.py"
            script.write_text("""import json,sys
from pathlib import Path
report={'state':'implemented','summary':'fixture acceptance','changed_files':[],'evidence':[],'blockers':[],'next_action':'done'}
Path(sys.argv[sys.argv.index('-o')+1]).write_text(json.dumps(report))
print(json.dumps({'type':'turn.completed','usage':{'input_tokens':12,'output_tokens':3}}),flush=True)
""")
            manifest = root / "tasks.json"
            d.write(
                manifest,
                {
                    "tasks": [
                        {
                            "id": "routine-fixture",
                            "mode": "agent",
                            "routing": "routine",
                            "checks": [
                                {
                                    "id": "deterministic",
                                    "command": [
                                        sys.executable,
                                        "-c",
                                        'print("passed")',
                                    ],
                                }
                            ],
                        }
                    ]
                },
            )
            state = {
                "tasks": {},
                "usage": {},
                "attempts": 0,
                "active": None,
                "state": "initialized",
            }
            with patch.object(d, "STATE_DIR", root), patch.object(
                d, "STOP", root / "stop"
            ), patch.object(d, "MANIFEST", manifest), patch.object(
                d, "initialize", return_value=state
            ), patch.object(
                d, "build_index"
            ), patch.object(
                d, "cli_command", return_value=[sys.executable, str(script)]
            ), patch.object(
                d, "prompt_for", return_value="Fixture task"
            ), patch.object(
                r, "discover", return_value=self.inventory()
            ):
                d.run(1)
            saved = d.read(root / "state.json")
            entry = saved["tasks"]["routine-fixture"]
            self.assertEqual(entry["state"], "verified")
            attempt = entry["attempts"][0]
            self.assertEqual(attempt["routing"]["model"], "gpt-6-luna")
            self.assertEqual(attempt["usage"], {"input_tokens": 12, "output_tokens": 3})
            self.assertEqual(attempt["retry"], 0)
            self.assertEqual(attempt["acceptance"]["checks"][0]["state"], "passed")
            self.assertGreater(attempt["elapsed_seconds"], 0)


if __name__ == "__main__":
    unittest.main()
