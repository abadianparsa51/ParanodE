# Engineering contract

[AGENTS.md](../AGENTS.md) defines repository rules. The [unified execution directive](../docs/PARANODE_UNIFIED_EXECUTION.md) governs execution. Use the existing task graph and one controller and supervisor per workspace.

The [handoff](HANDOFF.md) is the human-readable recovery checkpoint. The controller owns `.work/development/state.json` and its run evidence. [STATUS.json](STATUS.json) points to both. Keep implementation scope progress in the [master checklist](../MASTER_IMPLEMENTATION_CHECKLIST.md).

Reviewers can use these files and the cited evidence. No live reviewer connection has been verified.
