import tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from tools import dev_controller as d
from tools import execution_policy as p


class BudgetAcceptanceTests(unittest.TestCase):
    def exercise(self, implemented, passed, recovery=False):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = root / "tasks.json"
            task = {
                "id": "work",
                "mode": "agent",
                "routing": "engineering",
                "checks": [{"id": "required", "command": ["unused"]}],
            }
            d.write(manifest, {"tasks": [task]})
            report = {
                "state": "implemented" if implemented else "in_progress",
                "summary": "preserved",
                "evidence": ["existing artifact"],
            }
            result = {
                "report": report,
                "exit_code": 0,
                "routing": {},
                "usage": {
                    "input_tokens": 999999,
                    "cached_input_tokens": 900000,
                    "output_tokens": 20000,
                    "reasoning_output_tokens": 3000,
                },
                "elapsed_seconds": 1,
            }
            state = {
                "tasks": {},
                "usage": {},
                "attempts": 0,
                "active": None,
                "execution_policy_version": 2,
            }
            if recovery:
                old = root / "old"
                old.mkdir()
                d.write(old / "agent-result.json", result)
                state["tasks"]["work"] = {
                    "state": "pending",
                    "attempts": [{"run": str(old)}],
                }
            with patch.object(d, "ROOT", root), patch.object(
                d, "STATE_DIR", root
            ), patch.object(d, "STOP", root / "stop"), patch.object(
                d, "MANIFEST", manifest
            ), patch.object(
                d, "initialize", return_value=state
            ), patch.object(
                d, "build_index"
            ), patch.object(
                p, "snapshot", return_value={}
            ), patch.object(
                p, "violations", return_value=[]
            ), patch.object(
                d, "run_agent", return_value=result
            ) as agent, patch.object(
                d,
                "run_check",
                return_value={
                    "id": "required",
                    "state": "passed" if passed else "failed",
                },
            ) as check:
                d.run(1)
            entry = state["tasks"]["work"]
            self.assertTrue(entry["budget_exceeded"])
            self.assertEqual(entry["last_report"], report)
            self.assertEqual(
                entry["state"],
                (
                    "verified"
                    if implemented and passed
                    else "budget_wait" if not implemented else "in_progress"
                ),
            )
            self.assertEqual(check.call_count, 1 if implemented else 0)
            self.assertEqual(agent.call_count, 0 if recovery else 1)

    def test_completed_over_budget_passes(self):
        self.exercise(True, True)

    def test_completed_over_budget_failed_acceptance(self):
        self.exercise(True, False)

    def test_incomplete_over_budget_checkpoints(self):
        self.exercise(False, False)

    def test_checkpoint_recovery_without_agent(self):
        self.exercise(True, True, True)

    def test_truncated_result_recovers_final_jsonl_report(self):
        import json

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "result.json").write_text("")
            report = {"state": "implemented", "summary": "finished"}
            (root / "events.jsonl").write_text(
                json.dumps(
                    {
                        "type": "item.completed",
                        "item": {"type": "agent_message", "text": json.dumps(report)},
                    }
                )
                + "\n"
            )
            result = d.completed_checkpoint(
                {"attempts": [{"run": str(root), "exit_code": 1}]}
            )
            self.assertEqual(result["report"], report)
            self.assertEqual(result["original_exit_code"], 1)

    def test_reasoning_not_added_to_output(self):
        self.assertEqual(
            p.token_breakdown(
                {
                    "input_tokens": 100,
                    "cached_input_tokens": 80,
                    "output_tokens": 30,
                    "reasoning_output_tokens": 10,
                }
            ),
            {
                "cached_input_tokens": 80,
                "uncached_input_tokens": 20,
                "output_tokens": 30,
                "reasoning_output_tokens": 10,
            },
        )


if __name__ == "__main__":
    unittest.main()
