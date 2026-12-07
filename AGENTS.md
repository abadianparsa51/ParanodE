# ParanodE implementation

On `architecture/web-first`, [the Web-first Master Engineering Directive](docs/PARANODE_WEB_FIRST_DIRECTIVE.md) supersedes conflicting native desktop and initial hardware-baseline requirements below. Keep the native implementation and its acceptance evidence as a recoverable baseline until the corresponding web workflows pass integrated acceptance. Preserve the remaining approved engineering scope and evidence requirements.

- Preserve the complete scope in docs/PARANODE_MASTER_DIRECTIVE.md and docs/PARANODE_AUTONOMOUS_DIRECTIVE.md. Track progress in MASTER_IMPLEMENTATION_CHECKLIST.md; old TASKS.md retains legacy evidence.
- Read the latest checkpoint and only relevant files. Query .work/development/source-index.json for relevant paths/symbols; never dump the complete index or lockfiles. Reuse working engines/UPM/PEE; one authoritative model and semantic mutation path.
- Preserve data, stable identities, migrations, electrical guards, explicit flash verification, unsupported-operation failures and source-revision provenance. Physical tests are NOT_VERIFIED until actual hardware evidence exists.
- Run focused tests; comprehensive regression at acceptance gates. Record actual commands/results/artifact paths. Never replace engineering behavior with mock values or count compilation as physical acceptance.
- Controller: tools/dev_controller.py; one startup command: .\Develop-ParanodE.ps1. Do not start nested controllers when PARANODE_CONTROLLER_CHILD=1. Never bypass approvals/security/usage limits. Do not modify task acceptance checks merely to make them pass.
- Keep source/code changes reviewable and checkpoints current. No broad repeat scans, unnecessary frameworks or verbose progress. Never claim unmeasured token/resource savings.

- Mandatory: docs/NATIVE_ARCHITECTURE_AUDIT.md. Preserve design/reference and the native Qt/QML and ARM64 baseline as historical implementation evidence. On the Web-first branch, Angular owns the ParanodE workspace and native tools remain native. Preserve the engineering scope and require actual evidence for acceptance.

- Current execution policy: docs/PARANODE_EXECUTION_V2.md; The historical Raspberry Pi 3 Model B+ release baseline does not constrain initial Web-first functional development. Preserve Master scope. Native IPC is engine/native_ipc.py; reuse PEE rather than HTTP in native clients. Persisted waiting/running is not proof of a live controller; check process identity.

- Authoritative unified execution policy: docs/PARANODE_UNIFIED_EXECUTION.md (supersedes conflicting execution text; preserves all Master scope). Keep the existing dependency graph and controller while migrating custom UI to the Web workspace.
