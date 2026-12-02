# Adaptive model routing

The existing controller selects the lowest policy tier capable of the task. This is the owner's requested cost/capability ordering, not a measured pricing or savings claim:

| Task routing | Model | Reasoning |
| --- | --- | --- |
| routine | gpt-6-luna | low |
| engineering (default) | gpt-6.2-sol | medium |
| critical | gpt-6.2-astra | high |

Builds, test execution, indexing, locks, checkpoint operations and dependency checks remain deterministic Python/CLI operations and never request an AI model.

Before every AI attempt, `tools/model_routing.py` starts the installed native Codex app-server, negotiates initialize, reads the authenticated account and requests all visible `model/list` pages. It selects only an advertised model with the required reasoning effort. An account fingerprint is hashed; raw account identifiers and credentials are not persisted. No guess from a model name or an unrelated cache establishes availability. Discovery failure blocks model execution with a diagnostic. The live inventory is retained in `.work/development/model-inventory.json`.

When a requested tier is unavailable, the next advertised tier is chosen automatically. One failed acceptance may escalate capability once to the next tier; the maximum tier is bounded. An explicitly unsupported model is excluded for that task. Usage-limit, credit, authentication and provider-routing failures do not escalate capability. Existing sessions resume with explicit model/reasoning flags, preserving context and permission/sandbox settings. Existing three-failure acceptance guard remains in effect; no acceptance requirement is weakened.

Each task's `attempts` entries and each run's `attempt.json` retain selected model/reasoning/source, elapsed time, retry index, actual usage when `turn.completed` exposes it, exit status and acceptance check results. Unknown token consumption is `null`, never zero. Task and global token totals retain the existing records. Task agent/check runtimes accumulate separately. Old runs without routing metadata are historical unknowns, not retroactively fabricated.

Tests: `python -m unittest discover -s tests -p test_model_routing.py` and `test_dev_controller.py`. Protocol/subprocess fixtures verify controller behavior only; they are not live engineering or inference evidence. Actual authenticated discovery on this host confirmed the three configured model/reasoning pairs. Charged inference acceptance is currently blocked by the account's out-of-credits response. The controller waits and resumes without bypassing account limits.

Startup remains `.\Develop-ParanodE.ps1`; no manual model selection is required.
