import copy, unittest
from tools import execution_policy as p


class BudgetWindowsTests(unittest.TestCase):
    def test_window_recovery_keeps_cumulative_history(self):
        task = {"routing": "routine"}
        entry = {
            "state": "budget_wait",
            "attempts": [
                {
                    "usage": {
                        "input_tokens": 80000,
                        "cached_input_tokens": 79000,
                        "output_tokens": 2000,
                    }
                }
            ],
            "policy_usage": {
                "input_tokens": 80000,
                "cached_input_tokens": 79000,
                "output_tokens": 2000,
            },
            "last_report": {"state": "in_progress", "next_action": "finish"},
            "session_id": "keep",
        }
        history = copy.deepcopy(entry["attempts"])
        usage = copy.deepcopy(entry["policy_usage"])
        self.assertTrue(p.task_exhausted(task, entry))
        self.assertTrue(p.recover_window(task, entry))
        self.assertFalse(p.task_exhausted(task, entry))
        self.assertEqual(entry["attempts"], history)
        self.assertEqual(entry["policy_usage"], usage)
        self.assertEqual(entry["session_id"], "keep")
        self.assertEqual(entry["last_report"]["next_action"], "finish")

    def test_cumulative_ceiling_prevents_restart_loop(self):
        entry = {"attempts": [{}] * p.MAX_TOTAL_ATTEMPTS, "policy_usage": {}}
        self.assertFalse(p.recover_window({}, entry))

    def test_provider_waits_do_not_spend_windows(self):
        entry = {"attempts": [{"acceptance": "waiting-for-usage", "usage": None}] * 20}
        self.assertFalse(p.task_exhausted({}, entry))
        self.assertEqual(p.window_usage(entry), ({}, 0))

    def test_no_reasoning_double_count(self):
        entry = {
            "attempts": [
                {
                    "usage": {
                        "output_tokens": 50,
                        "reasoning_output_tokens": 20,
                        "input_tokens": 100,
                        "cached_input_tokens": 90,
                    }
                }
            ]
        }
        usage, _ = p.window_usage(entry)
        self.assertEqual(p.token_breakdown(usage)["output_tokens"], 50)
        self.assertEqual(p.token_breakdown(usage)["uncached_input_tokens"], 10)


if __name__ == "__main__":
    unittest.main()
