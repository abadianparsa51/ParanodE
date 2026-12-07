# ParanodE master implementation checklist

Scope: [approved directive](docs/PARANODE_MASTER_DIRECTIVE.md). Existing TASKS.md remains the legacy feature/evidence ledger. No section is complete without its full acceptance evidence.

| Section | State | Requirement |
| --- | --- | --- |
| 1 | NOT IMPLEMENTED | Product Identity |
| 2 | IN_PROGRESS | Existing Project Integration |
| 3 | IN_PROGRESS | Mandatory Architecture |
| 4 | IN_PROGRESS | ParanodE Engineering Engine |
| 5 | IN_PROGRESS | Unified Project Model |
| 6 | IN_PROGRESS | Cross-Studio Synchronization |
| 7 | IN_PROGRESS | Hardware and Component Registry |
| 8 | IN_PROGRESS | Wiring and Circuit Studio |
| 9 | IN_PROGRESS | Breadboard Studio |
| 10 | NOT IMPLEMENTED | Scenario Studio |
| 11 | IN_PROGRESS | Simulation Studio |
| 12 | NOT IMPLEMENTED | PCB Studio — Native KiCad Integration |
| 13 | IN_PROGRESS | Electrical Analysis and Power Studio |
| 14 | IN_PROGRESS | Digital Logic and FPGA Studio |
| 15 | NOT IMPLEMENTED | Embedded IDE |
| 16 | NOT IMPLEMENTED | Firmware and Build Engine |
| 17 | NOT IMPLEMENTED | Deployment and Debug Studio |
| 18 | NOT IMPLEMENTED | Logic Analyzer and Diagnostics |
| 19 | NOT IMPLEMENTED | Display Designer |
| 20 | NOT IMPLEMENTED | GPS and Geospatial Studio |
| 21 | NOT IMPLEMENTED | Communication and IoT Studio |
| 22 | NOT IMPLEMENTED | Mechanical and Manufacturing Studio |
| 23 | IN_PROGRESS | Engineering Package Manager |
| 24 | IN_PROGRESS | Module and Scenario Marketplace |
| 25 | NOT IMPLEMENTED | Operating System Integration |
| 26 | NOT IMPLEMENTED | Performance and Resource Management |
| 27 | IN_PROGRESS | Security and Reliability |
| 28 | NOT IMPLEMENTED | Mandatory Architecture Rules |
| 29 | IN_PROGRESS | Implementation Order |
| 30 | IN_PROGRESS | Mandatory Acceptance Tests |
| 31 | NOT IMPLEMENTED | Required Deliverables |
| 32 | NOT IMPLEMENTED | Execution Directive |

## Checkpoint 2026-12-01

- Workspace: D:/Parsa-File&Doc/ParanodE.OS-Applications/PA-OS; sibling new UI: ../ParanodE-UI-UX.
- Source backup: .work/master-backups/20261201T142329-sources.zip (268 files plus SHA256 inventory); consistent SQLite backup alongside it.
- Original approved directive persisted verbatim in docs/PARANODE_MASTER_DIRECTIVE.md.
- Implemented engine/project_core.py: versioned semantic model, lossless legacy template conversion, separate Workspace data, stable existing module references, optimistic revision commits, immutable revision history, transactional event outbox and revision restoration.
- Storage schema 4 transactionally backfills existing projects. Unconvertible historical drafts are preserved verbatim and explicitly marked requires-review; original rows remain unchanged. Legacy saves commit through Project Core and write their compatibility projection within the same transaction.
- Tests: full Python suite 110 PASS. Existing OS-03 browser/settings and System Manager narrow-viewport/backup regressions PASS before master changes.
- Remaining core work: authoritative read/command/query API, server/client optimistic writes, complete typed circuit/behavior/tool contracts, new Workspace conversion and cross-Studio binding. No complete PEE/Workspace claim.
- Prerequisites still unverified: runnable ARM64/Linux image builder, physical Raspberry Pi/MCU/instruments, exact board/package capability data. Continue independent work.
- Next: connect authoritative Project Core queries/commands and revision-bound result invalidation; preserve legacy API and new Workspace design.

- Added revision/model/Workspace and event queries under /api/engineering/projects/{id}; legacy saves accept optional expected_revision and reject stale updates before any write. Four focused core tests passed, including atomic compatibility projection and stale-save rejection. Full suite after query/guard integration: 111 passed.

## PEE command/result checkpoint

- Implemented engine/pee.py application service with injected validation/reconnection/catalog dependencies. Commands publish canonical state, legacy projection, history and event outbox transactionally. Existing saves/list queries now return/preserve optimistic revision tokens; Angular autosave carries the latest token across in-flight local edits.
- Added real HTTP command/query/result routes, cursor-based events, source-bound validation and deterministic behavioral simulation. Results become stale after semantic changes and are refused if inputs change during execution. Workspace-only revisions preserve semantic validity.
- Commands: rename, Workspace state, board replacement, component add/remove, pin reconnect/disconnect, scenario replacement, display designs, simulation configuration and revision restoration. No unrestricted shell route. Rules referencing removed components remain visible and invalid for explicit repair. Existing circuit metadata and component identities survive legacy adapters.
- Added versioned model JSON schema and docs/project-core.md. Storage schema 5 preserves prior schema 1–4 backups/migrations and includes result records in recovery.
- Verification: full Python suite 118 PASS; Angular production build PASS. Focused HTTP tests prove conflicts, source revisions, simulation, cursor progression and stale-result visibility. Full 32-section scope remains active and incomplete.
- Next executable work: new Workspace integration against these APIs, typed multi-instance/circuit contracts and complete semantic mutation routing. External tool integrations and ARM64 image remain pending, not accepted.

## Circuit/registry checkpoint

- Implemented engine/circuit.py declared net graph: registered terminal identities, equipotential union, explicit breadboard strip/row/rail-segment connectivity and pin placement, duplicate occupancy/endpoint rejection, active-output contention, supply-to-ground shorts, voltage mismatch, missing supply/ground and floating-input checks. Unknown limits and unverified pull-ups remain warnings with coverage, not invented verification.
- Added engine/component_registry.py adapted bundled contracts and explicit ideal R/C/L/DC-source primitives. Ideal models are labelled nonphysical and require finite, bounded user parameters. Multiple passive instances retain distinct ids/values through compatibility save/export.
- Connected ReplaceCircuit/AddCircuitComponent/RemoveCircuitComponent and revision-bound `/circuit` results to Project Core/PEE. GET `/api/engineering/registry` exposes declared capabilities. Native graph/components remain linked in compatibility projections; the legacy firmware adapter explicitly refuses unlowered native circuits rather than using unrelated automatic wiring.
- Legacy saves now preserve unknown Studio sections/Workspace state; native graph/component edits must use core commands. Native data cannot silently disappear through an older UI. Existing active-component removal preserves circuit-only parts and does not silently delete broken behavioral references.
- Evidence: 124 Python tests PASS, including graph continuity/short/voltage/occupancy checks, real HTTP native graph/results, compiler refusal, clearing/recovery, multi-instance round trips and cross-Studio data preservation. No physical breadboard, SPICE or MCU electrical simulation success is claimed.
- Specification: docs/circuit-engine.md and updated versioned model schema. Circuit-to-firmware lowering, new Workspace wiring controls, passive electrical analysis, verified board pin maps, complete component categories and external adapters remain unfinished.
- Environment check: ngspice and kicad-cli are not currently on PATH. Continue model/adapter/Workspace work; execution acceptance requires the actual tools. Next: formal SPICE conversion and tool capability discovery, then new Workspace integration against the shared model. Full approved 32-section scope remains unchanged.

## Actual ngspice integration checkpoint

- Downloaded and executed official Windows x64 ngspice 47 console. Tool binary/archive observed hashes, source URLs, license text, generated reference netlists, raw results and logs are retained under .work/releases/master/ngspice-47. This is not ARM64 or physical acceptance.
- Implemented strict engine/spice.py shared-model conversion and bounded engine/ngspice_adapter.py process execution. Ideal R/C/L and independent DC/AC source coverage only; unsupported components/analysis syntax, missing reference, excessive sweeps, nonfinite parameters/results and ambiguous raw files fail explicitly. No arbitrary SPICE script or shell browser API.
- Added revision-bound /spice-netlist (source-only) and /spice (real execution) endpoints plus actual tool discovery. Existing core parameter commands preserve instance identity/connectivity and invalidate prior results. Execution uses one slot, bounded time/output/point counts, no local/user spiceinit and explicit cancellation support at the adapter boundary.
- Evidence: all 134 Python tests PASS with the real executable configured. Actual operating point/current, DC sweep, AC gain/complex RC, RC transient, HTTP provenance/recomputation and stale-result checks passed. No mocked solver result substitutes for these checks.
- Operator configuration: PARANODE_NGSPICE=C:/Temp/paranode-tools/ngspice-47/runtime/Spice64/bin/ngspice_con.exe. Discovery remains host-environment specific; it is not silently persisted or installed as a default package. KiCad, libngspice, ARM64 images and hardware gates remain pending.
- Documentation: docs/ngspice-adapter.md. Next: connect actual electrical workflows to the preserved new Workspace through PEE, expand supported model/tool contracts without inventing models, and continue the complete approved directive.

## Autonomous controller and shared Studio SDK checkpoint — 2026-12-02

- Lightweight single-writer controller initialized: `.\Develop-ParanodE.ps1`; deterministic source index, baseline source/SQLite backups, dependency selection, process-identity recovery, persistent JSONL/results/check logs, actual CLI token metrics only, quota wait/resume and stop. Six controller tests PASS. Missing/zero/skipped unittest execution cannot count as acceptance. Resume arguments verified against installed CLI help.
- Recovery batch core/PEE/engineering HTTP/real ngspice checks all PASS; evidence `.work/development/runs/00001-recover-baseline`. This verifies the existing bounded baseline, not complete product acceptance.
- Shared native Studio SDK implemented and adopted in Circuit Studio: canonical reads, revisioned commands, typed HTTP errors, event cursor subscriptions with disposal/in-flight response suppression, stale result checks. SDK actual HTTP test PASS; Angular production build PASS; real Chromium Circuit Studio acceptance PASS (external synchronization, pending local edits, actual ngspice results, parameter invalidation, placement and mobile layout). Evidence `.work/development/runs/00002-shared-studio-sdk`, `.work/studio-sdk-build.log`, `.work/studio-sdk-browser.log`.
- Autonomous CLI provider execution is BLOCKED by actual `workspace routing discovery failed` / HTTP404; captured `.work/development/cli-smoke.jsonl`. This is not a usage-limit response. No turn.completed token metrics were returned; consumption remains unknown. Independent implementation continues in the active session.
- Full native Workspace, remaining engineering integrations and final ARM64 OS build/sign/target measurements remain unfinished. Physical acceptance NOT_VERIFIED. No desktop evidence certifies ARM64 or complete product readiness.

## Native firmware lowering checkpoint — 2026-12-02

- Implemented `engine/circuit_lowering.py` and connected it to existing firmware validation. Declared nets/breadboard conductors resolve exact GPIOs; legacy assignments cannot substitute missing native wiring. Reuses all existing board, current, package, GPIO and scenario checks.
- Supported direct bundled modules retain existing stable identities. Unsupported passive networks, required resistors/drivers/level shifters, onboard modules, protocols without native contracts and ambiguous/missing signal/supply references fail explicitly. Physical acceptance remains NOT_VERIFIED.
- Nine focused conversion/guard tests PASS; seven engineering HTTP tests PASS, including actual generated pin constants, revision provenance and invalidation. Full Python regression before the final HTTP addition: 150 tests PASS. Controller now has eight tests PASS, including exclusive locking and persisted check-process identity.
- Source and generated build project: `.work/verify-native-lowering`; actual PlatformIO ESP32 compilation is in progress, installing the missing host toolchain/framework. Do not count this build as passed until `.work/native-lowering-firmware.log` records success.
- CLI retry now executes real tools successfully. The earlier routing failure is historical; autonomous Workspace batch is running under the single controller. Full approved scope remains unchanged.


## Native Workspace batch checkpoint — 2026-12-02

- **native-workspace: IMPLEMENTED for the bounded batch.** Shared SDK dependency retained; full master/autonomous directive scope remains active and incomplete. Existing engineering views now render in a native Workspace tools window; Circuit Studio and the project inspector are separate native windows. The preserved black/lime identity, taskbar, drag, cascade, minimize/restore, maximize and close operate in process, without an iframe, simulated-control replacement or independent engineering model.
- Native lifecycle/layout is `workspace.nativeWindows`, committed through revision-checked PEE `SetWorkspace`. Semantic hashes/results remain unchanged by layout commits. Unknown Workspace/window data is preserved. External events synchronize layout. Project switches reset defaults before restoring that project's layout. SDK subscriptions dispose on destruction. Pending edits block destructive close/reload; operation controls disable while commits are active. Visual revision updates preserve the existing Studio undo history and pending parameter values. Existing electrical/deployment guards and explicit flash workflow are retained.
- Backups before source changes: `.work/native-workspace-backup/` and its `sha256.json`. No controller was launched; controller acceptance checks were not changed.
- `npm run build`: PASS; final log `.work/native-workspace-build.log`. Existing 500 kB warning budget remains unchanged: final initial bundle **536.14 kB** (warning, not an ARM64 memory benchmark).
- `python -m unittest discover -s tests -p test_workspace_native.py`: **1 PASS**, actual temporary-database HTTP service and Chromium; log `.work/native-workspace-test.log`. Verifies real circuit add/parameter edit, pending-edit close guard, PEE rename, semantic/layout separation, native drag, external layout events, minimize/maximize/close/reload recovery, existing Board Manager port scan and Scenario/Deploy views, narrow layout and no iframes/page errors. Test prerequisites used: `PAOS_PLAYWRIGHT=C:/Temp/paos-verification/node_modules/playwright`, `PAOS_BROWSER=C:/Program Files/Google/Chrome/Application/chrome.exe`. Missing dependencies fail explicitly, never skip.
- `python -m unittest discover -s tests -p test_studio_sdk.py`: **1 PASS**, `.work/native-workspace-sdk-test.log`; `python -m unittest discover -s tests -p test_engineering_http.py`: **7 PASS**, `.work/native-workspace-http-test.log`.
- `python .work/native-workspace-regression.py` runs unchanged `node tests/circuit_studio.cjs` against an isolated real service: **PASS**, `.work/native-workspace-circuit-test.log`. Real ngspice result/provenance/export, parameter invalidation, persistence, external changes/pending edits and mobile layout passed. Executable configured with `PARANODE_NGSPICE=C:/Temp/paranode-tools/ngspice-47/runtime/Spice64/bin/ngspice_con.exe`. Final browser checks ran sequentially after a concurrent run encountered a local connection refusal.
- Visually reviewed `.work/native-workspace-desktop.png` and `.work/native-workspace-mobile.png`; projected engineering views retain their theme contrast. Test-driven fixes address revision races and navigation during an in-flight window save.
- Limits: existing routed engineering views share one tools window; this batch does not add unsupported Studios/tools. Full OS integration, memory-aware target acceptance, signed ARM64 image/boot and complete product acceptance remain pending. Physical acceptance **NOT_VERIFIED**; workstation browser/build/ngspice evidence is not Raspberry Pi or hardware evidence.
- Next: continue the next approved controller batch using these contracts; retain the full checklist and all remaining hardware/OS acceptance gates.

## Verified native Workspace and firmware checkpoint — 2026-12-02

- Bounded `native-workspace` batch verified by the controller: native Circuit Studio/project inspector plus existing engineering views in shared windows, layout lifecycle persistence, external updates, edit guards and existing workflow regression. Actual build, browser acceptance and isolated-database tests PASS. Full product/ARM64/physical acceptance remains unfinished.
- `circuit-firmware-lowering` verified: focused conversion and circuit regression checks PASS; seven engineering HTTP tests PASS; real ESP32 build PASS using canonical project revision 1. Firmware is 308032 bytes. Snapshot, source, tool/build log and image hashes retained under `.work/releases/master/native-lowering`; controller evidence `.work/development/manual-native-lowering/evidence.json`.
- Initial manual compile under the repository path failed because Windows toolchain commands mishandled `&`. Existing server already isolates compilation in system temp. Reused that approach; actual safe-path compile succeeded in 41.81 seconds, followed by canonical-revision cached acceptance. No product build-path workaround or deployment guard was removed.
- Controller tests now nine PASS, including concurrent-writer locking, process identity persistence and preserving a stop request against a second rejected start. Historical CLI routing failure recovered; actual CLI token usage is now persisted when exposed. Continue remaining dependency batches automatically; hardware and ARM64 OS signatures are not certified.

## Scenario runtime semantics checkpoint — 2026-12-02

- **scenario-runtime-semantics: IN_PROGRESS. The approved bounded batch is NOT accepted.** Full master/autonomous directive scope remains unchanged. This checkpoint implements and verifies only an incremental XOR capability within the existing composer/typed IR; passing the named checks does not certify the missing requirements.
- Added typed XOR groups to the existing Scenario Studio wrap control and compiler. XOR lowers to existing V2 AND/OR/NOT opcodes, preserving current serial configuration/runtime compatibility and unavailable-input semantics. Existing compiled-expression capacity (15 operations) rejects excessive expansion explicitly. No new authoritative model, PEE mutation path, engine rewrite, controller invocation or controller acceptance change.
- `python -m unittest discover -s tests -p test_scenario_extended.py`: **4 PASS**; `.work/scenario-extended-test.log`. Covers nine truth-table/unavailable-input combinations, capacity rejection, deterministic delayed actions and priority arbitration. Includes actual MSVC compilation and execution of the production `matches()` C++ function extracted from `engine/runtime.cpp`, compared with Python on the same nine cases. This is native evaluator evidence, not a complete firmware/runtime feature acceptance test.
- `python -m unittest discover -s tests -p test_project.py`: **4 PASS**; `.work/scenario-project-test.log`.
- `npm run build`: **PASS**, `.work/scenario-build.log`; existing unchanged 500 kB warning budget reports 536.20 kB initial bundle. Compilation is not physical acceptance.
- `python -m unittest discover -s tests -p test_scenario_ui.py`: **1 PASS**, actual isolated temporary-database HTTP service and Chromium; `.work/scenario-ui-test.log`. Prerequisites: `PAOS_PLAYWRIGHT=C:/Temp/paos-verification/node_modules/playwright`, `PAOS_BROWSER=C:/Program Files/Google/Chrome/Application/chrome.exe`. Tests actual UI XOR wrapping/editing, canonical save, HTTP simulation with active output and reload persistence. Screenshot `.work/scenario-xor-ui.png` visually reviewed. Earlier locator failures were corrected in the new test; no product acceptance checks were weakened.
- Remaining acceptance work: typed event subscriptions/edge detection/debounce/hysteresis; state machines/variables/parameters/arithmetic and signal comparisons; timer/scheduling/timeout contracts; reusable functions; explicit arbitration/conflict policies beyond existing ordered first-rule ownership; equivalent simulation/generated-runtime semantics and complete native/UI evidence for all these features. Existing delays, releases, priorities and independent rules remain the baseline, not evidence that these missing features exist.
- Physical acceptance **NOT_VERIFIED**. No actual board, flash, electrical or ARM64 acceptance is claimed. Next: extend the existing typed IR and serial compatibility contract for state/expression/event execution, implement matching bounded Python/C++ execution and Studio edits, then run the full bounded batch acceptance before marking IMPLEMENTED.

## Interrupted V3 recovery and real tool preparation — 2026-12-02

- CLI stopped with actual `Your workspace is out of credits. Add credits to continue.` on attempts 5/6. Controller now classifies that response as a usage limit, tolerates an empty final report, and retains a waiting checkpoint instead of losing the task on JSON parsing. Ten controller tests PASS. No credit/permission bypass; independent local work continues.
- Recovered unfinished V3 compiler/runtime sources. Six new V3 contract tests PASS, including 64 actual production C++ expression-evaluator cases against Python, typed function inlining/recursion/type rejection, register read-before-write, dynamic-output bounds, parameter immutability/state types, event debounce/hysteresis and missing input. `.work/scenario-v3-contracts.log`. This does not certify complete event/state-machine/runtime/UI acceptance.
- Real V3 ESP32 compilation initially FAILED with static DRAM overflow (23696 bytes). Replaced two maximum-size runtime arrays with checked RAII-owned allocations sized to the parsed rule count. Parsing remains staged; allocation/validation failure preserves the installed configuration. Actual ESP32 compilation now PASS, static RAM 39736/327680 bytes, flash 298113/1310720 bytes. `.work/v3-firmware-build.log`; runtime heap consumption and maximum-rule on-device acceptance remain NOT_VERIFIED.
- Full recovered baseline regression before the six added V3 tests: 161 Python tests PASS, including actual isolated native Workspace Chromium acceptance, with ngspice and browser paths configured. `.work/resume-python-regression.log`.
- Official KiCad 10.0.8 Windows x64 installer downloaded, observed SHA256 recorded and Authenticode Valid (KICAD SERVICES CORPORATION). Extracted host tools; actual `kicad-cli --version` exit0/version10.0.8 with isolated official config/doc paths. Evidence `.work/releases/master/kicad-10.0.8`; full copyright retained. PCB adapter/ARM64 verification remain unfinished. Host tool prerequisites are available in `.work/development/host.json`.
- Full scope remains open. Next: finish V3 Python/C++ execution equivalence, transactional parser and UI acceptance; then continue actual KiCad adapter. Physical, final ARM64 OS build/signing and target resource gates remain NOT_VERIFIED.

## Adaptive model routing checkpoint — 2026-12-02

- Implemented the active adaptive-routing goal in the existing controller. Routine→gpt-6-luna/low; engineering→gpt-6.2-sol/medium; critical architecture/firmware/security/release→gpt-6.2-astra/high. Deterministic builds/checks/index/dependency operations never invoke a model.
- Actual authenticated installed-CLI app-server discovery confirmed all three model/reasoning pairs. Protocol schema came from installed CLI generation; no model availability was invented. Live source/account fingerprint/inventory persisted in `.work/development/model-inventory.json`. Missing/unsupported combinations are skipped; discovery failure prevents an unverified model invocation.
- Failed acceptance can escalate to the next supported tier; explicit unsupported-model responses are excluded to avoid repeated failed requests. Quota/credits/auth/provider errors do not cause escalation. Model/reasoning, real exposed usage, elapsed time, retry and acceptance results persist per task and run, including failed/quota attempts. Existing progress and guards preserved.
- Seven routing tests and ten controller tests PASS, including actual fixture subprocess protocol and complete fixture controller execution/acceptance/usage recording. These fixtures are not claims of live charged inference. Actual charged CLI execution remains blocked by `Your workspace is out of credits. Add credits to continue.`; usage recovery remains automatic and no limits are bypassed.
- Independent V3 repair verification: seven V3 tests PASS, including production transactional C++ parser/state execution and invalid-CONFIG state preservation; actual ESP32 firmware compilation PASS after removing maximum-size static staging arrays. V3 Chromium UI edit/canonical persistence/revision-bound simulation/reload PASS, `.work/scenario-v3-ui-final.log`. Angular production build PASS with existing 560.25 kB initial bundle warning. Full regression before the final two added tests: 167 PASS. Scenario batch is still IN_PROGRESS, not certified complete.
- Details: docs/adaptive-model-routing.md. Startup remains `.\Develop-ParanodE.ps1`. All full-product, physical, ARM64 OS build/signing and target resource acceptance requirements remain unchanged.

- Adaptive routing final verification: 8 routing tests + 10 controller tests PASS. Fixed the task-manifest Windows cp1252 write by saving canonical UTF-8; added a regression checking actual manifest encoding/classifications. Selected route is persisted while the child is active and in final attempt records. Controller restarted successfully with preserved waiting-for-usage checkpoint; no charged inference or unnecessary model escalation was attempted. Startup remains .\Develop-ParanodE.ps1.

## Continued V3 equivalence and actual KiCad adapter — 2026-12-02

- Continued from preserved checkpoints without starting a duplicate controller. Existing routed controller is still waiting for the real out-of-credits restriction; active task remains scenario-runtime-semantics. No credit/permission bypass or complete-product claim.
- Added full native timeline equivalence acceptance to the V3 test suite. Production C++ CONFIG parser/sample engine matches Python for periodic scheduling/timeouts, debounced hysteresis events, named-state transitions and priority/exclusive/min/max/sum arbitration. Eight V3 contract tests PASS. Invalid appended CONFIG is rejected without replacing the installed state. Physical/target maximum-runtime-heap gates remain NOT_VERIFIED.
- Implemented actual engine/kicad_adapter.py + isolated trusted kicad_worker.py. Explicit UPM footprint/pad/placement mapping, PEE ReplacePCBLayout, and revision-bound HTTP /pcb-export produce actual native KiCad files through the installed pcbnew engine. Missing libraries/pads, path traversal, ambiguous mapping and invalid geometry fail explicitly. Generated board is reopened and every serialized component-pad/net assignment checked against canonical connectivity.
- Actual 2-test KiCad adapter acceptance PASS and 8-test engineering HTTP acceptance PASS. Provenance, stale revision refusal, semantic invalidation and Workspace-only validity retention verified. Reference artifact `.work/releases/master/kicad-native-export/project.kicad_pcb` is 8991 bytes; snapshot/result/hash/mapping retained alongside it. r1:2 and r2:1 reopen on the same real KiCad net. This is an unrouted connectivity export, NOT fabrication/DRC/ERC/physical acceptance. Complete PCB Studio, production exports, bidirectional sync and ARM64 integration remain unfinished; pcb-spice-tool-adapters remains IN_PROGRESS in scope.
- Complete regression with actual ngspice, KiCad and Chromium configured: 181 tests PASS in 53.468 seconds, `.work/pcb-full-regression.log`. Includes actual V3 UI/canonical persistence/simulation/reload, legacy XOR UI, native Workspace regression, KiCad round-trip and production C++ execution. No skipped acceptance tests counted. Documentation: docs/kicad-adapter.md.
- Next: complete remaining V3 acceptance/target constraints and full PCB engineering workflow; continue other dependency batches when CLI credit is available. Full approved 30 Studios/20 phases/32-section scope remains unchanged. Final ARM64 OS build/signing/resource and physical hardware acceptance remain NOT_VERIFIED.

## Mandatory native architecture checkpoint — 2026-12-02

- Registered docs/NATIVE_ARCHITECTURE_AUDIT.md and eleven fail-closed native release gates. Angular/Chromium/HTTP evidence is migration infrastructure, not native desktop acceptance. UPM/PEE verified at implementation level; native Qt/QML desktop/SDK not implemented; target boot/image/resource gates blocked pending real evidence.
- Preserved authoritative reachable UI source/assets/screenshots once in design/reference (84 files, inventory hashes, tokens and served HTML). No redesign or duplicate controller launched. Native visual/interaction/target acceptance remains unverified.
- Native gate tests 2 PASS; controller regression 10 PASS. Existing PCB UI/DRC work preserved: actual browser acceptance previously passed; no full PCB/native release claim.

## Execution V2 registration and native IPC — 2026-12-02

- Registered authoritative docs/PARANODE_EXECUTION_V2.md in AGENTS/controller context, preserving Master scope and existing roadmap/checkpoints. Production target explicitly Raspberry Pi 3 Model B+, ARM64/1 GB/32 GB.
- Implemented actual bounded stdio native IPC over the existing PEE/UPM: snapshot/projects/events, transactional revisioned commands, validation and firmware results. No HTTP/browser import or runtime dependency. Native subprocess acceptance verifies saved project read/rename, stale mutation rejection and generated firmware provenance. Oversize input exits fail-closed. Two actual IPC tests PASS. This is native IPC foundation, not a finished Qt/QML desktop/SDK or hardware acceptance.
- Hardened eleven native gates to require concrete passed criteria, execution exit0, relevant revision, limitations and hash-matching artifacts. Missing/malformed evidence fails closed. Native gate tests 2 PASS, controller tests 10 PASS. No release gate newly certified.
- Existing PCB UI/DRC work preserved; real DRC and browser tests passed in preceding checkpoint work. Qt/PySide6/PyQt6 are absent on this host; native desktop implementation/visual acceptance remain pending. ARM64 build/physical target/resource and credits remain unresolved blockers. No duplicate controller launched. Next: finish current Scenario acceptance and establish Qt/QML bindings to this IPC, preserve original design.

## Actual native Qt/QML execution checkpoint — 2026-12-02

- Resolved host Qt dependency automatically: project-local PySide6-Essentials/shiboken6 6.8.3 installed from complete verified ZIP wheels reused from pip cache. Full Addons download was stopped after verifying ownership; no concurrent pip installation. native/requirements.txt pins the minimal runtime. Dependency license metadata retained `.work/native-qt/dependency-licenses.json`; official licensing/platform references in evidence. Redistribution audit remains incomplete. ARM64 Linux support does not certify Raspberry Pi 3 target/glibc/graphics/resources.
- Implemented actual Qt/QML source, shared reference-palette tokens, reusable buttons/windows, launcher/saved-project selection, native project property inspector, engineering result pane and circuit graph canvas. Native SDK uses QProcess + existing PEE stdio IPC; real project mutations, validation, firmware generation, cross-process revision polling and Workspace position persistence. No browser/HTTP runtime is started. Existing web migration code/data preserved.
- Actual graphical test PASS: QML compilation/load and native window execution; real QTest mouse clicks rename saved project, execute validation and generate revision-bound firmware; drag commits position through PEE, minimize/restore works. Separate native IPC 2 tests PASS. Native screenshots `.work/native-qt/desktop.png`; source hashes/verification `.work/native-qt/evidence.json`. A real native app is launched with isolated persisted reference data `.work/native-preview`; pid/logs under `.work/native-qt`. No original user database was replaced.
- Compared actual native capture 1440x900 with preserved original screenshot 1912x956 and reference colors/shell dimensions. Header56/rail64/footer44 reused. Full scene-aligned visual regression, original icons/menus/dialogs/layout fidelity, full canvas/inspectors, all 30 Studios, native vertical-slice compilation/deployment, ARM64 OS and physical resource acceptance remain IN_PROGRESS/NOT_VERIFIED; no native release gate certified. This is a working native foundation, not an accepted complete reproduction or final OS.
- Actual token consumption of this assistant turn is not exposed. Historical CLI metrics preserved; no savings/percentage claim. Next: native original-design fidelity and functional circuit/Scenario Studio expansion through shared SDK; continue target build and watchdog recovery independently.

## Unified policy and native Scenario simulation — 2026-12-02

- Registered docs/PARANODE_UNIFIED_EXECUTION.md as authoritative consolidated policy in AGENTS/controller context. Historical Master, V2, checkpoints, all approved Studio/phase scope and native release gates preserved. No duplicate controller launched.
- Added native IPC capability query and revision-controlled Scenario simulation using the existing simulate_project/PEE engine. Execution and result recording use one immediate transaction; generated results preserve project revision and semantic identity. Invalid sensor ranges and stale revisions fail explicitly.
- Added actual native QML Simulation window/launcher control and shared SDK simulation binding; installed project sensors come from IPC capabilities, not fabricated UI values. Real native QTest mouse click runs Proximity LED reference scenario with hc-sr04 input20, verifies LED output1 and source revision3. Existing rename/validation/firmware, drag persistence and minimize controls also passed.
- Three native IPC tests PASS; actual graphical Qt integration test PASS. Screenshot `.work/native-qt/simulation-desktop.png` and hashes `.work/native-qt/simulation-evidence.json`; earlier native screenshots/evidence preserved. This is host Qt execution and logical scenario simulation, not physical sensor/flash/ARM64 verification, full original UI design reproduction or all 30 Studios acceptance.
- Token usage for this active assistant execution is not exposed; historical CLI metrics preserved without a savings claim. Remaining work includes native hardware/wiring/scenario authoring controls, full visual equivalence, actual native build/deploy flow, controller recovery and ARM64 OS/physical/resource acceptance. Next executable task: native hardware/wiring editing through existing revisioned PEE commands.


## Shared native Studio SDK checkpoint — 2026-12-02

- Batch `shared-studio-sdk`: native implementation and focused cross-Studio verification complete. Required Qt check remains blocked. The Qt SDK now uses the existing PEE stdio snapshot, command and event contracts. It tracks per-project event cursors, rejects stale writes, invalidates results on semantic changes, and disposes pending responses on project switch or shutdown. Results keep their source revision and semantic hash. Circuit component drags retain local positions across refreshes and conflicts until an explicit retry saves them through PEE. Scenario drafts keep their source project and revision. Both native entry points use the same SDK.
- Host verification used `.\.venv\Scripts\python.exe` with PySide6 6.8.3. `-m unittest discover -s tests -p test_native_ipc.py` passed 3 tests and `-m unittest discover -s tests -p test_pee.py` passed 5. With `QT_QPA_PLATFORM=offscreen`, `-m unittest discover -s tests -p test_native_studio_sdk.py` passed 3 tests covering two actual PEE processes, cross-Studio updates, draft retention and retry, event deduplication, result invalidation, errors, lifecycle cleanup, and Qt controls clicked after opening their windows.
- The unchanged required command `-m unittest discover -s tests -p test_native_qt.py` failed at `tests/test_native_qt.py:31` under both Windows Qt and offscreen Qt. It clicks Rename while Project model is still closed, so the project remains at revision 1. The new Qt test confirms the control starts hidden and rename succeeds through the existing Project model button. Preserve normal window visibility and the existing acceptance tests. Batch acceptance awaits a separately authorized correction to open the Project model and Engineering windows before interaction and a rerun of the required check.
- Physical hardware, Linux ARM64 target, and native release acceptance remain NOT_VERIFIED. Earlier Angular and Chromium results are migration evidence.

## Authorized native Qt acceptance correction — 2026-12-02

- Test-only correction opens Project before rename, Engineering before validation/firmware, and raises Project before drag. Product window visibility and behavior unchanged; every existing assertion preserved. Actual Qt check 1 PASS, native Studio SDK 3 PASS, native IPC 3 PASS, PEE 5 PASS (12 total). Evidence .work/development/native-sdk-authorized-acceptance/evidence.json. shared-studio-sdk now verified for its bounded native acceptance; no final release gate certified. Existing controller resumes the next eligible task without resetting history.

## Native Qt Workspace batch checkpoint — 2026-12-02

- **IMPLEMENTED for the bounded native-workspace batch covering sections 1, 2, 6, 25, 26 and 28.** Scenario, Wiring, Project, Engineering and Simulation use the Qt/QML Workspace and shared Studio SDK over PEE stdio IPC. Window activation now persists stacking order in the project’s local Workspace layout. A native click-and-restart test verifies foreground recovery with the engineering revision unchanged.
- Windows Qt host verification used `.venv/Scripts/python.exe` with PySide6 6.8.3 and `QT_QUICK_CONTROLS_STYLE=Basic`. `-m unittest discover -s tests -p <file>` passed for `test_native_ipc.py` (3), `test_native_qt.py` (1), `test_native_reference_capture.py` (1), `test_native_studio_sdk.py` (3) and `test_native_workspace_layout.py` (1). Logs are in `.work/native-qt/<file>.rerun.log`. Existing acceptance tests and controller settings were preserved.
- `tools/native_visual_check.py design/reference/screenshots/scenario-studio.jpg .work/native-qt/scenario-studio.png` passed at **4.88%** mismatch against the 5% threshold. The 1912×956 capture is from the actual Qt Scenario Studio with live PEE results. Comparison log `.work/native-qt/native-visual.rerun.log`. The match covers the bounded visual check. Native migration of the other reference Studios, full desktop visual and interaction coverage, Linux ARM64 target evidence and physical acceptance remain open. Physical acceptance is **NOT_VERIFIED**.

## Budget-independent engineering acceptance recovery — 2026-12-02

- Inspected execution_policy.exhausted before changing control flow: input_tokens includes cached input; policy separately caps total input, uncached input=input-cached, and output. Existing thresholds unchanged. Reasoning remains a separate reported subset and is never added to output totals.
- Completed agent turns are no longer killed upon receiving over-budget usage. Reports/checkpoints/attempt metrics and agent-result.json persist before budget decisions. Implemented tasks always run mandatory acceptance despite overruns; only passing all checks verifies work. budget_exceeded is independent metadata. Incomplete over-budget work remains checkpointed and blocked from more AI by existing policy.
- Recovered the completed native-workspace report from the existing 00018 JSONL final message (original exit1/report truncation preserved as provenance). No AI implementation repeated. Actual required native-ipc, native-qt, native-reference-capture and native-visual checks all PASS; evidence .work/development/native-workspace-budget-recovery/evidence.json. Task verified; budget_exceeded retained. Final product release gates unchanged/unverified.
- Regression: 6 budget acceptance/recovery tests, 5 execution policy tests and 10 controller tests PASS. Covers completed overrun success/failure, incomplete overrun checkpointing, recovery without agent execution, truncated final-report recovery and non-double-counted reasoning metrics. Existing provider limits, dependencies and historical evidence preserved.
- Continue existing controller to next eligible task; token expenditure for these deterministic acceptance operations does not imply new AI token usage. Full OS/native/physical acceptance remains open.

## Actual repository budget-window recovery — 2026-12-02

- Verified write access at actual repository. Confirmed recorded controller/supervisor were not live before acquiring the existing controller lock. Recovered scenario-runtime-semantics via execution_policy.recover_window; cumulative ceiling permits continuation. Asserted task attempts/usage/policy_usage/report/session and global token counters unchanged. Preserved checkpoint .work/development/scenario-budget-window-recovery/checkpoint.json. No historical reset or duplicate supervisor.
- Reused the previous 18 successful recovery regressions; no source-policy change required. Reran all four mandatory Scenario acceptance commands: scenario-contracts, scenario-regression, native-scenario-runtime, native-qt all PASS. Logs/evidence .work/development/scenario-budget-window-recovery. Task remains IN_PROGRESS because passing checks alone cannot certify unimplemented scope. Resume existing plan with compact context/session and provider/safety limits intact.

## Scenario runtime semantics — 2026-12-02

- [x] **scenario-runtime-semantics — IMPLEMENTED for the approved batch.** The compiler, logical simulator and generated ESP32 sampler use the existing typed Scenario IR. Consecutive samples can now activate an immediate rule on each external pulse, signal edge or timer tick. Timed holds finish before retriggering. A held level still requires clearing after timeout.
- [x] The native Qt Scenario editor exposes named channels from the same project resource definitions as the compiler. A Qt interaction selected `tactile-button.click_count`, saved a change-edge subscription and sampled three edges through PEE. The revision-2 trace advanced the register through 1, 2 and 3. Native guarded state transitions, event injection and scheduled function execution are also covered. Capture: `.work/native-qt/scenario-event-timeline.png`.
- [x] All four required commands passed, 17 tests total. Six related suites passed another 10 tests. Generated C++ parity covers registers, arithmetic, events, arbitration, timeouts, scheduled actions and guarded transitions. The ESP32 build passed for the combined servo, state-machine and named button-channel scenario. Commands, build location and binary hash are in the corresponding IMPLEMENTATION_STATUS.md checkpoint.
- Physical acceptance and Raspberry Pi ARM64 release gates remain **NOT_VERIFIED**. The existing controller owns subsequent batch selection.

## Build, debug and diagnostics — 2026-12-03

- [x] Added native PEE build and diagnostic jobs with bounded tool execution, cancellation, interrupted-job recovery, frozen project and source revisions, and checksummed build outputs. Preserved the existing PlatformIO, dependency-lock and verified deployment paths.
- [x] Added an installed-tool matrix, prepared Arduino CLI DevKit adapter, compilation-database diagnostics, ELF-backed GDB inspection and FX2 acquisition with measured sample metadata and decoder bindings. Host evidence and the remaining acceptance work are recorded in IMPLEMENTATION_STATUS.md.
- [x] The opt-in focus suite passed all six tests with the prepared Windows cache. PlatformIO produced and hashed the ESP32 DevKit artifacts, board GDB inspected the built ELF, and clang-format produced a generated-source preview. Commands, paths and figures are in IMPLEMENTATION_STATUS.md.
- [ ] **build-debug-diagnostics — IN_PROGRESS.** Complete executable clangd/cppcheck and Arduino CLI evidence, additional required toolchain integrations, and physical debug and analyzer runs. Physical flash, acquisition, debug and ARM64 target acceptance remain **NOT_VERIFIED**.

## Digital Logic and FPGA — 2026-12-03

- [x] Added the versioned UPM digital graph, revision-checked PEE editing, combinational truth tables, clocked register evaluation, and generated Verilog, SystemVerilog and VHDL-2008. The native Qt Studio uses the shared SDK and native stdio.
- [x] Added installed-tool simulation and raw VCD provenance, Yosys synthesis, and offline iCE40UP5K SG48 place-and-route and bitstream generation. Tool verification and artifacts are recorded in IMPLEMENTATION_STATUS.md.
- [x] Native Studio deployment preflight checks the selected build through PEE. It records a blocked result bound to the exact project revision, target and bitstream SHA-256. A native Qt smoke run exercised the preflight with the actual Yosys/nextpnr/icepack output. Integrity, project scoping and exact revision invalidation passed.
- [ ] **digital-logic-fpga — BLOCKED on physical deployment.** Resume with a verified electrical board profile, a uniquely identified compatible board and programmer, and an explicit on-device flash readback procedure. Verilator and GTKWave host execution remain unverified. FPGA and ARM64 physical acceptance remain **NOT_VERIFIED**. Commands and artifact paths are in the latest IMPLEMENTATION_STATUS.md checkpoint.

- [x] Documented the iCEBreaker v1.0e candidate, onboard-only pin mapping and explicit serial-bound flash readback procedure in `docs/digital-logic.md`. Verified host IceStorm readback arguments and inventoried five connected Windows USB instances with no matching FPGA programmer.
- [ ] **Deployment remains BLOCKED.** Verify the actual board revision, electrical setup and unique onboard programmer. Capture JEDEC identity and repeatable readback on that board before enabling a write path. Physical acceptance remains **NOT_VERIFIED**.

## Display, GPS and IoT — 2026-12-03

- [x] Reused the UPM/PEE LVGL generator, offline fence and local MQTT adapters. Added native layout controls, RGB565 import and button preview, GPS projection and offline linework, and a TLS provisioning check with broker-enforced authentication.
- [x] All three named checks passed with the prepared host dependencies. The ESP32 LVGL build succeeded and the native Qt, GPS protocol fixture and real Mosquitto checks passed. Commands and source/artifact provenance are in IMPLEMENTATION_STATUS.md.
- [ ] **display-gps-iot — IN_PROGRESS.** Complete device-side provisioning beyond verification of operator-provisioned host credentials, verify against the native Linux gpsd daemon, and verify display/GPS/IoT on hardware. Physical and ARM64 acceptance remain **NOT_VERIFIED**.

## Engineering packages and security — 2026-12-03

- [x] The native Module Store imports offline Ed25519 bundles, activates exact dependency closures, removes explicit installations and rolls back to the previous selection. Immutable versions retain signer identity, target compatibility and file hashes. Signed extensions have per-project permissions and revision-bound PEE results.
- [x] Verified portable Core Engineering publication with the real bundled hardware locks. Executed a signed WebAssembly extension through PEE, checked its limited input and verified rejection of imports and fuel exhaustion. Verified 15 Debian ARM64 binary candidates against the signed Trixie index.
- [x] Recorded host file, license and vulnerability evidence under `docs/evidence/engineering-packages-security/`. The five PlatformIO entries still need upstream vulnerability coverage.
- [ ] **engineering-packages-security — IN_PROGRESS.** Publish the remaining target profile payloads and collect the installed ARM64 release inventory, advisory coverage and profile resource measurements. Physical acceptance remains **NOT_VERIFIED**. See the matching IMPLEMENTATION_STATUS.md checkpoint.

## Engineering package media resumption ? 2026-12-03

- [x] Resolved the combined Debian ARM64 recipes against the pinned signed release. Published a complete IoT Engineering offline edition with 93 real archives and verified its four signed volumes and exact dependency closure in an isolated publisher catalog.
- [x] Added transactional multi-volume import, bounded export and verified file staging. Collected version-specific upstream advisory evidence for all five previously uncovered PlatformIO wrappers and reviewed the four host RECORD findings.
- [ ] **engineering-packages-security ? IN_PROGRESS.** Finish the remaining target profile media, install and exercise it against the actual native release root, expand bundled-component advisory coverage and measure on the Pi. Physical acceptance is **NOT_VERIFIED**. The matching IMPLEMENTATION_STATUS.md checkpoint lists commands and artifacts.

## macOS recovery checkpoint — 2026-12-04

- Python 3.12 setup, Web/Cocoa launch and owned stop, controller recovery tests, native Qt interactions, IPC and package regressions passed on the host. See the [recovery handoff](.development/HANDOFF.md) for commands, evidence paths and scope.
- `recover-baseline` passed on macOS with real KiCad 10.0.8. Evidence is in `.work/development/runs/00004-recover-baseline/evidence.json`. Scenario visual acceptance remains open at 5.34% against 5%. ARM64 target and physical hardware acceptance remain `NOT_VERIFIED`.

## Shared native Studio SDK verification — 2026-12-04

- [x] Batch implementation for Master §§3, 4, 5, 6, 8, 15 and 28 is present. Native Circuit Studio consumes the shared SDK for canonical PEE reads, revisioned writes, event delivery, result invalidation and errors. The five-test Qt SDK run exercises cross-Studio synchronization, local edit retention and process cleanup. See `.work/recovery/board-manager.log`.
- [ ] Current-revision acceptance for `shared-studio-sdk` awaits the required native Qt smoke check. At `29858b5`, native IPC passed all three tests. Qt aborted with a NEON feature detection error under Python 3.12.16, and the same startup failure occurred under Python 3.13.18. Rosetta started Qt, but the available Python 3.9.6 could not import the engine. Docker socket access and the Python download were unavailable. Run the unchanged Qt smoke check on an authorized compatible host and record the log and fresh screenshot. ARM64 release and physical acceptance remain `NOT_VERIFIED`. [Handoff and evidence paths](.development/HANDOFF.md)

## Approved reference to native coverage

Source: the immutable reference engineering contract lists 29 Studio entries. The 30th row tracks the shared Engineering Workspace required by Master §25. The reference contract does not identify a thirtieth Studio by name. Each row remains open until its UI, interaction, engineering and visual evidence is recorded.

| Studio | Existing native or engine coverage / remaining |
| --- | --- |
| Project Manager | Native creation, active-project restore and shared rename / project management reference parity, snapshots and backups |
| Board Manager | PEE catalog, pin inspector, compare and guarded board switch / physical pin layout, allocation styling and visual parity |
| Component Manager | Native ideal component catalog, add/edit/remove through PEE/UPM / broader component library and reference acceptance |
| Wiring Studio | Circuit canvas routing between component pins, plus board and breadboard pin connections / remaining canvas interactions and full reference acceptance |
| Breadboard Studio | Native board, hole placement and circuit analysis through UPM/PEE / full reference interactions and visual evidence |
| Guided Build | Native revision-bound assembly steps, electrical checks and Wiring endpoint inspection / visual and physical acceptance |
| Schematic Studio | Native UPM footprint and pad mapping, PEE KiCad ERC and verified ZIP export / graphical schematic editing, visual parity and installed ARM64 provider acceptance |
| PCB Studio | Native shared mapping, placement, KiCad copper pad outlines, pad snapping and straight track editing, PEE board generation and DRC, verified export and track round trip / full footprint artwork, advanced routing, visual parity and ARM64 provider acceptance |
| Scenario Studio | Native visual editor / visual gate |
| Simulation Studio | Native logical traces / full simulator controls |
| Power Studio | Native SPICE setup, revision-bound source, waveform and provenance export through PEE, real ARM64 solver and installed-image evidence / visual acceptance |
| Digital Logic Studio | Native digital window / complete HDL visual workflow |
| FPGA Studio | Native digital window / complete FPGA workflow |
| Embedded IDE | Source engine / native workbench |
| Build Center | Native engineering jobs / full Build Center |
| Deploy Center | Guarded deployment engine / native workflow |
| Debug Studio | Native debug tools / full Debug Studio |
| Logic Analyzer | Instrument adapters / acquisition UI |
| Diagnostic Center | Engineering validation views / full diagnostics |
| Commissioning Center | Approved contract / native workflow and visual evidence |
| Display Designer | Native display editor / layout and interaction parity |
| GPS Studio | Native GPS editor / map and panel parity |
| IoT Studio | Native communications / complete protocol tools |
| Mechanical Studio | Engineering adapter scope / native interface |
| Manufacturing Studio | Engineering adapter scope / native interface |
| Engineering Package Manager | Native package controls / full package manager |
| Module Store | Native store window / catalog and interaction parity |
| Scenario Store | Scenario packages / native store |
| System Settings | Settings engine / native system settings |
| Engineering Workspace | Native shell and shared SDK / launcher, window and design parity |

## PA.OS product integration — 2026-12-04

- P01: `os/build-arm64-image.sh` delegates to the original PA.OS builder mounted at `/source`. It requires the original payload layout and rejects existing output images. `sh -n os/build-arm64-image.sh` passed. The local invocation rejected macOS as expected. `docker info --format '{{.Architecture}}'` could not connect to the local Docker daemon.
- Existing release integrity: `shasum -a 256 -c SHA256SUMS` matched `PA-OS/release/rpi3bplus/paos-rpi3bplus-arm64.img.xz` (`1c490eeaf6b4e516f225416cb4cfecc0dc4f5f95d2a15b4f3dac54779cff5209`). The `PA-OS/release/paranode-os/paranode-os-arm64.img` digest was `2b7a3294ef7429906bda36cf0928fc2e0ded24fd8468198f2fabc021c7e157d0`, against expected `decdbcd8b1079898a1d8168f843e5db46f90d7719289fa000153082935e60e8b`. The 0.6.1 artifact has failed integrity and is excluded as a build base.
- P02: Tested the existing `engine.storage.database` migration on a temporary SQLite backup of `/Users/parsa/Workspace/PA-OS/.work/projects.sqlite`, opened read-only. Schema 3 advanced to 6, all four IDs and legacy documents matched exactly, and all four IDs appeared in `engineering_projects`. This covers data retention and UPM registration. Full workflow compatibility and migration of the installed appliance are NOT_VERIFIED.
- The storage regression exposed inconsistent save and list timestamps. `engine/server.py` now returns the authoritative revision timestamp after legacy saves. `.venv/bin/python -m unittest discover -s tests -p 'test_storage.py'` passed 6 tests, and the same command with `test_project_core.py` passed 4. `git diff --check` passed.
- Native image packaging, integrated ARM64 assembly and physical acceptance remain open. The ARM64 entry point currently assembles the original PA.OS payload.

### First native ARM64 image build

- Product acceptance criteria P01–P12 are preserved in `docs/PAOS_MASTER_PRODUCT_ACCEPTANCE.md`. Their domain numbers are separate from the integration phase numbers above. Use the existing 30-workspace registry and all eleven native release gates. Proposed weights and performance thresholds are recorded as proposals. No domain is accepted by implementation evidence alone.

| Domain | Evidence required alongside the existing gates |
| --- | --- |
| P01 OS | Released SD bytes, partition check, Pi boot, session, provisioning, expansion and recovery logs |
| P02 Hardware | Device identity, permission and real I/O captures for the listed Pi and ESP32 interfaces |
| P03 UPM | Project IDs, revisions and artifact hashes before and after migration, editing and restore |
| P04 PEE | Actual engine outputs and failure cases tied to the input model revision |
| P05 Desktop | Native startup and interaction captures with reference comparisons from the approved design |
| P06 Studios | Per-workspace visual and functional results for the official coverage matrix above |
| P07 Integration | One real edit traced from UPM revision through affected Studio state and regenerated artifacts |
| P08 Firmware | Build logs and hashes, then identified hardware write, readback and runtime telemetry |
| P09 Resources | Actual Pi boot, CPU, RAM, storage, interaction and IPC measurements with a named workload |
| P10 Reliability | Permission, update, rollback, offline and recovery results with preserved project data |
| P11 Physical | Evidence for all 17 physical acceptance checks on the specified board and SD card |
| P12 Release | Published image, checksums, manifest, installation material and complete acceptance records |

- Linux ARM64 test evidence: all 3 Native IPC checks passed in `paos-desktop-tools:local` using Python 3.13.5. See `.work/arm64-integration/linux-arm64-ipc.log`. The release gate evaluator now hashes large artifacts in bounded chunks. `test_native_release_gates.py` passed both tests.
- Verified the preserved raw PA.OS base at `/Users/parsa/Workspace/PA-OS/.work/desktop/before-finalization.img` with `openssl dgst -sha256`. It matches the original 0.6.1 raw-image release digest `decdbcd8b1079898a1d8168f843e5db46f90d7719289fa000153082935e60e8b`. The ARM64 wrapper verifies that digest again before invoking the original resume build on a working copy. The adjacent, mismatched release image remains excluded.
- The original `prepare-seed.sh` completed on Linux ARM64 using the saved tool archives and compiled the seed firmware. See `.work/arm64-integration/toolchain-seed.log` and `.work/arm64-integration/platformio/paos-offline-lock.json`. The native wheelhouse passed offline hash validation using `os/native-linux-arm64.lock`.
- First integrated engineering image built at `.work/arm64-integration/output/paranode-os-arm64.img.xz`. `sha256sum -c SHA256SUMS` passed (`a21a9e7236f35574711160234280b2021315c2c7d476369d0b82e6b96631c140`). The original PA.OS `verify-image.py` confirmed FAT32/ext4 partition structure and XZ-to-raw equivalence. See `image-integrity.json` beside the image.
- Installed Debian ARM64 rootfs evidence: three IPC tests and one offscreen Qt integration test passed in `native-integration.log`, with `native-integration.png`. Original rootfs, build isolation, runtime, recovery and security checks passed. The runtime check exercised the API and project persistence and produced four compiled firmware binaries with SHA-256 records in `test-runtime.log`.
- QEMU `raspi3b` booted the generated kernel, initramfs and Pi 3 B+ DTB, mounted SD partition 2 and reached the init shell. See `output/boot-qa/boot-emulation.log`. This command bypassed physical firmware, first boot provisioning and systemd. Physical boot, actual Wayland session at login, performance and all Studio acceptance remain NOT_VERIFIED. This image is an engineering milestone and does not authorize release.
- Headless Wayland smoke passed on a disposable copy of the exported ARM64 rootfs. `/usr/local/bin/paos-session`, run as `paos` in a Linux ARM64 chroot with labwc's headless backend, mapped the ParanodE Qt toplevel and kept its `engine.native_ipc` child running. See `output/wayland-session-result.log` and `output/wayland-protocol.log`. User systemd and real Bluetooth/input devices were unavailable in the harness. Physical login, display, and device acceptance remain NOT_VERIFIED. The exported image was preserved.

### Native Breadboard Studio increment

- The workspace launcher opens a native board with explicit strips and rails. Pin placement and removal update the same UPM circuit via revision-checked `ReplaceCircuit`, preserving existing declared nets. Native IPC and HTTP reuse PEE electrical analysis.
- `sh .work/arm64-integration/test-current-native.sh` passed the Qt workflow against the read-only Debian ARM64 rootfs with current sources mounted at `/mnt`. It created a board, connected the HC-SR04 TRIG and LED ANODE through two holes on the same strip, and checked the PEE result on revision 6. See `.work/arm64-integration/breadboard-qt.log`. `test_pee.py` passed 5 tests. Reference parity, physical behavior and packaging of this increment remain open. The previous SD artifact remains intact.

### Native Component Manager increment

- The native launcher opens Component Manager. Its catalog and parameter schemas come from the PEE registry over stdio. The editor creates, updates and removes ideal circuit primitives using the existing revision-checked PEE commands. Removal uses the existing net and breadboard cleanup path.
- `sh .work/arm64-integration/test-current-native.sh` passed against Debian ARM64 with current sources. The test used the graphical editor to add a 330 Ω ideal resistor and the shared SDK to change it to 470 Ω and remove it, observing UPM revisions 7–9. See `.work/arm64-integration/component-manager-qt.log`. The host IPC suite passed 3 tests and PEE suite passed 5. Physical and complete reference acceptance remain NOT_VERIFIED.
- The ARM64 SDK regression passed all 6 tests in `.work/arm64-integration/component-manager-sdk.log`, including project switching, shared edits and narrow-desktop navigation.

### Optimized execution policy checkpoint

- Recorded the optimized execution rules in `docs/PARANODE_UNIFIED_EXECUTION.md`. Both original master directives and all acceptance gates remain authoritative for their product requirements. STM32 Cortex-M reference acceptance remains mandatory. The inspected board catalog and source index did not identify a named STM32 reference project, so its specific board and acceptance evidence remain unverified.
- Built a separate ARM64 milestone image containing Breadboard Studio and Component Manager with `sh .work/arm64-integration/run-components-build.sh`. Its installed rootfs passed three native IPC tests, one expanded Qt workflow and the existing appliance checks, including four firmware builds. Partition verification, XZ-to-raw equality and exported SHA-256 validation passed. Image: `.work/arm64-integration/output-components/paranode-os-arm64.img.xz`, SHA-256 `37074cab5fcb76346ebee8268085550163c74a0fc4360351185ae2ad1be59d60`. Evidence is beside the image. The first verified image remains intact. Physical acceptance of both images is NOT_VERIFIED.

### Native Wiring Studio increment

- Added pin-to-pin net editing to the existing Wiring Studio. Physical component and board pin names come from the PEE registry and breadboard holes from the shared model. Edits use revision-checked `ReplaceCircuit` and retain existing breadboard geometry and placements.
- `sh .work/arm64-integration/test-current-native.sh` passed on Debian ARM64 with the current worktree. The Qt test connected board GND to breadboard rail `ln1`, verified the two existing placements and stale electrical result, and removed the net at revision 11. See `.work/arm64-integration/wiring-qt.log`. Host Native IPC passed all 3 tests. Direct canvas routing, visual parity, image packaging and physical acceptance remain open.
- Added direct component pin selection from the existing Wiring canvas. The second selection saves through the same revision-checked UPM command as the endpoint controls. `sh .work/arm64-integration/test-current-native.sh` passed on Debian ARM64 and verified a connection between HC-SR04 GND and LED Cathode at revision 12. See `.work/arm64-integration/canvas-routing-qt.log`. Full design acceptance and physical behavior remain NOT_VERIFIED. Existing image artifacts were preserved.

### Native Guided Build increment

- PEE now derives ordered breadboard placements and declared wire connections from the current UPM circuit. The assembly result records electrical errors, warnings, project revision and semantic hash. The native Guided Build window steps through the result and opens the selected endpoint in Wiring. No physical verification is inferred from the circuit check.
- `sh .work/arm64-integration/test-current-native.sh` passed on Debian ARM64. The Qt test generated two placement steps and one connection, selected LED Cathode in Wiring from the guide, and confirmed the guide became stale after the net was removed. See `.work/arm64-integration/guided-build-qt.log`. The verified SD images remain unchanged. Commissioning hardware acceptance is open.

### Native Schematic Studio increment — 2026-12-05

- The native window prepares footprint and pad mappings from registered UPM component pins, saves through `ReplacePCBLayout`, and runs revision-bound KiCad ERC through PEE. The ZIP writer verifies all six artifact names, byte lengths and hashes before atomic export, and refuses stale results.
- `sh .work/arm64-integration/test-current-native.sh` passed the Debian ARM64 QML mapping preparation workflow (`schematic-qt.log`). With the locally installed `/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`, `test_native_ipc.py` passed all four tests, including real schematic ERC, artifact integrity and stale revision rejection (`schematic-kicad.log`).
- The ARM64 Qt ZIP check used six actual KiCad output files and verified byte integrity, tamper rejection and stale rejection. See `.work/arm64-integration/schematic-zip-arm64.log` and `verified-schematic.zip`. KiCad itself ran on macOS. The installed ARM64 provider, graphical schematic editing and visual acceptance remain open. Existing verified images were preserved.

### Native PCB Studio increment — 2026-12-05

- PCB Studio uses the same revision-checked footprint mapping as Schematic Studio. The native controls invoke PEE board generation and DRC and display the recorded revision and routing status. The SDK checks the board artifact length and hash before atomic export and rejects stale results.
- The Debian ARM64 Qt workflow (`pcb-qt.log`) verified both workspaces prepare the same mapping from UPM. Host KiCad verified real board export, DRC evidence, connectivity and stale revision invalidation (`pcb-kicad.log`). Debian ARM64 Qt exported actual KiCad bytes and refused stale export (`pcb-export-arm64.log`, `verified-board.kicad_pcb`). The KiCad producer for this evidence ran on macOS. Verified image artifacts remain intact.
- Added a scaled board outline and draggable component placement markers. Coordinates update the same mapping draft and persist through `ReplacePCBLayout`. Studio documents clear their saved draft on the matching PEE acknowledgment. `sh .work/arm64-integration/test-current-native.sh` passed a real drag and save at revision 14 (`pcb-placement-qt.log`). `sh .work/arm64-integration/test-current-sdk.sh` passed 6 tests (`pcb-placement-sdk.log`). The disposable ARM64 KiCad provider installation remains in progress. Physical acceptance remains NOT_VERIFIED.
- PCB Studio can import straight outer-layer tracks from a locally edited KiCad board against the selected export, and clear the linked tracks through PEE. Native IPC reads a bounded regular file and uses the existing KiCad geometry comparison and revision-checked mutation. Five native IPC tests passed with macOS KiCad, including real track import, re-export, rejection of footprint movement and stale revision rejection (`pcb-tracks-kicad.log`). The Debian ARM64 Qt workflow passed with the new controls (`pcb-tracks-qt.log`). The ARM64 KiCad install is still downloading its dependencies. Verified SD images remain intact.
- PCB Studio now renders verified tracks by layer at the board's scale. The preview uses the latest KiCad result and hides tracks on draft edits or semantic invalidation. Five macOS KiCad IPC tests passed and produced the real track fixture (`pcb-track-preview-kicad.log`). `sh .work/arm64-integration/test-pcb-track-preview.sh` verified the exported trace's scale and stale/dirty suppression on Debian ARM64 (`pcb-track-preview-qt.log`). Native track editing and physical acceptance remain open.
- PCB Studio can add a straight track by selecting an existing mapped net, outer layer, width and two endpoints. PEE validates revision, net, layer, integer coordinates, width and board bounds and preserves existing linked tracks. `sh .work/arm64-integration/test-pcb-native-route.sh` passed the two-click edit through live Debian ARM64 IPC (`pcb-native-route-ui.log`). Five host KiCad IPC tests passed, including native track re-export and DRC (`pcb-native-route-kicad.log`). Tracks require KiCad checking after edits. Advanced routing, target provider testing and physical acceptance remain open. The verified SD images were preserved.
- The KiCad worker now records outer-layer copper pad outlines and centers from the reopened board. PCB Studio displays these outlines for a current result and snaps nearby clicks to the closest pad on the active net and layer. Five host KiCad IPC tests passed, checking that actual pad centers match the verified route endpoints (`pcb-pads-kicad.log`). Debian ARM64 Qt snapped a click offset from a real KiCad pad to the exact pad center and persisted it through native IPC (`pcb-pad-snap-qt.log`). The ARM64 KiCad installation is still running. Full footprint artwork and physical acceptance remain open.

### Native Power Studio increment — 2026-12-05

- Native controls configure operating point, DC sweep, AC and transient analyses and read the selected project terminals from PEE. SPICE netlists and real ngspice traces use the existing revision-bound PEE results. No hardware acceptance is inferred from simulation.
- `sh .work/arm64-integration/test-power-studio.sh` passed the Debian ARM64 Qt divider netlist workflow through native IPC (`power-native-workflow.log`). Native IPC ran real ngspice on macOS and measured the expected simulated 2.5 V divider midpoint (`power-native-actual.log`). Nine host tests passed for conversion, parser and real solver operations (`power-ngspice-host.log`). Target solver installation and visual acceptance remain open. Verified images were preserved.
- Verified Debian's ARM64 ngspice 44.2 package against the signed index SHA-256 (`3b9f21b49f68c4c1562371713a5912599e742fe680bd34f4eec5cafbe2be77ee`). In the read-only ARM64 rootfs, `test-power-studio-solver.sh` exercised native Qt and actual solver IPC. The divider produced 2.5 V and displayed an 11-point DC sweep. Netlist and result exports preserved exact bytes and provenance, and stale export was rejected (`power-native-arm64-solver.log`). The ARM64 SPICE suite passed 9 tests (`power-ngspice-arm64.log`). The image installer now selects Debian ngspice and runs the real solver suite during packaging. Physical acceptance remains NOT_VERIFIED.

- Reused Docker Desktop and `paos-desktop-tools:local`. `docker info --format '{{.OSType}}/{{.Architecture}}'` returned `linux/aarch64` and the builder found `/dev/loop0`. The original PA.OS builder created the SD partition filesystems and started Debian Trixie debootstrap with verified repository signatures. Output and build evidence are under `.work/arm64-integration/`.
- `os/build-arm64-image.sh` opts into `os/install-native-rootfs.sh` through the existing PA.OS builder. The hook overlays the existing engineering source, keeps the original appliance engine files for recovery, uses the appliance project path and runtime environment, and launches the existing Qt/QML desktop from labwc. The original rootfs and appliance checks remain in the build. The new gate runs native IPC and Qt tests within ARM64 Debian and saves a screenshot. The original image verifier checks partition structure and compressed/raw equivalence before recording a checksum.
- The native session uses the existing `paos` account and `/home/paos/.local/share/pa-os`. On-device serial discovery, host enforcement and the existing bubblewrap firmware build sandbox remain wired. `test_native_ipc.py` passed 3 tests on the host. `test_engineering_http.py` ran 9 tests with 2 skips. Shell syntax checks and `git diff --check` passed. ARM64 desktop startup, hardware boot, and physical acceptance remain NOT_VERIFIED until their respective evidence is available.

### Integrated ARM64 Power Studio image — 2026-12-05

- Reused the verified PA.OS base and ARM64 Docker builder. The milestone image is `.work/arm64-integration/output-power/paranode-os-arm64.img.xz`. The two-partition structure and compressed/raw equality passed, with SHA-256 recorded in `output-power/SHA256SUMS` and source provenance in `power-build-source.json`. Independent `shasum -a 256 -c SHA256SUMS` returned OK.
- Installed Debian ARM64 Qt and PEE IPC exercised the packaged ngspice solver against the UPM divider, measuring a simulated 2.5 V and displaying an 11-point DC sweep. Exact export and stale rejection passed (`output-power/power-installed-ui.log`). Installed QA ran 15 tests with two KiCad skips (`build-power.log`).
- QEMU direct-kernel boot mounted the image root filesystem and reached an init shell (`output-power/boot-qa/boot-emulation.log`). Raspberry Pi firmware boot and physical hardware acceptance remain NOT_VERIFIED.

### Native Embedded IDE source persistence increment

- Native IPC reads current and historical firmware drafts and saves through the existing revision-checked source store. Canonical UPM project IDs can use the same store as legacy projects. The larger IPC envelope applies only to source saves, preserving the existing draft limits and the default IPC limit.
- Host `test_native_ipc.py` passed all six tests with KiCad and `test_ide.py` passed all five. The native IPC suite on Debian ARM64 ran six tests with two KiCad skips. The new process test verifies a 120 KB draft, history, and stale write rejection. Logs: `.work/arm64-integration/embedded-source-{ipc,ipc-arm64,legacy}.log`. Qt editor integration and STM32 acceptance remain open.

### Native Embedded IDE graphical draft workflow

- The Engineering window opens a native Qt Embedded IDE for adding, editing and removing user source files, saving revisions through PEE, and reading historical revisions. Build controls submit No-Code, Hybrid or Expert jobs through the existing provider. Hybrid and Expert pin the saved source revision.
- `test_native_qt.py` passed on Debian ARM64 using the read-only ARM64 milestone rootfs and current source. The Qt workflow created a file, saved two revisions, opened the first read-only, and returned to the second. The canonical project stayed at revision 14. Evidence: `.work/arm64-integration/embedded-editor-arm64.log`. Build execution from this editor, full workbench acceptance, and the STM32 reference remain open.

### Native Embedded IDE offline Hybrid build

- The native editor built actual ESP32 DevKit firmware from saved source revision 1 through PEE, using the milestone image's seeded Debian ARM64 PlatformIO cache. The opt-in Qt test verifies UPM origin, three binary hashes and ELF hash. Evidence: `sh .work/arm64-integration/test-embedded-build.sh`, `.work/arm64-integration/embedded-build-arm64.log`. The compiler ran as `paos` in a network-isolated Docker test environment. The original SD image was preserved.
- The separate appliance Bubblewrap test failed closed because Docker denied creation of a nested namespace (`embedded-build-sandbox-arm64.log`). Appliance sandbox acceptance, the STM32 reference and physical hardware acceptance remain NOT_VERIFIED.

### Native Embedded IDE generated-source inspection

- The native workbench shows read-only generated files through PEE, scoped to current UPM inputs and the saved source revision where applicable. Hybrid and Expert composition use the existing build provider and installed dependency lock.
- `sh .work/arm64-integration/test-embedded-build.sh` passed on Debian ARM64 (`embedded-inspection-arm64.log`). Qt opened the No-Code output and the Hybrid user file, and the inspected Hybrid composition digest matched the offline compiler's artifact manifest. Expert graphical acceptance, appliance sandbox and STM32 reference acceptance remain open. The verified SD image was preserved.

### Native Embedded IDE Expert scaffold and build

- The editor inserts the existing Hybrid or Expert PEE scaffold into the draft, with duplicate paths refused. Acknowledged source saves mark older source-bound firmware results stale.
- `sh .work/arm64-integration/test-embedded-build.sh` passed on Debian ARM64 (`embedded-expert-arm64.log`). Qt inserted and saved the Expert entrypoint, invalidated the prior Hybrid result, inspected the protected runtime and built real offline ESP32 firmware. Expert source revision 2 matched the build composition digest, and all three binary hashes verified. Full IDE acceptance, appliance sandbox, STM32 and physical hardware remain open.

### Native Embedded IDE revision diff and restore

- Native Qt compares a saved source revision to the latest through the existing PEE source-history diff. Explicit restore submits the historical contents via the revision-checked source mutation and appends a revision. Previous revisions remain available.
- Debian ARM64 Qt passed comparison of the expected added and removed lines and restored revision 1 as revision 3 while preserving revision 2 and UPM revision 14 (`.work/arm64-integration/embedded-diff-arm64.log`). All five host IDE regression tests passed. The verified ARM64 image was preserved.

### Native Embedded IDE source ZIP export

- The native preview exports exact inspected files via atomic save, with project/source provenance and per-file SHA-256. PEE revalidates the preview before export and rejects stale source.
- The Debian ARM64 Qt workflow verified the ZIP entries and hashes and refused export after an external source revision change (`.work/arm64-integration/embedded-export-arm64.log`).

### Native Embedded IDE compiler diagnostics

- The editor shows project-scoped live build output and structured compiler diagnostics from PEE. The Debian ARM64 Qt workflow ran real offline Hybrid and Expert builds, then compiled an invalid Expert draft. It displayed the compiler's line and error, kept the prior build stale and published no new result (`.work/arm64-integration/embedded-diagnostics-arm64.log`).
- The milestone toolchain manifest lists three bundled ESP32 targets. STM32 toolchain, reference-project acceptance and physical hardware were not verified.

### Native Embedded IDE compiler source navigation

- Native jobs record the compiled draft revision and firmware mode. The Qt build output opens mapped user-source diagnostics at the reported line only while the loaded draft and semantic inputs match. Generated and external paths remain in the output.
- The Debian ARM64 Qt workflow compiled a failing Expert draft, jumped from the compiler diagnostic to the exact user-source line and disabled the jump after saving a newer revision (`.work/arm64-integration/embedded-diagnostic-navigation-arm64.log`). Physical hardware and appliance sandbox acceptance remain NOT_VERIFIED.

### Debian ARM64 KiCad provider

- Installed Debian KiCad 9.0.2 and footprints in a disposable overlay of the verified milestone. Reused cached Debian packages and checked host-fetched replacements against the image's signed APT metadata. The real ARM64 reports exposed a v1 format difference. The adapter now accepts missing `ignored_checks` for KiCad 9 v1 while continuing to require all violation groups.
- All six native IPC tests passed against ARM64 KiCad 9.0.2, including real ERC, DRC and PCB track round trip (`.work/arm64-integration/kicad-provider-arm64.log`). All six passed on host KiCad as well. Packaging now installs the provider and enables its checks. The next integrated image and physical acceptance remain open.

### Integrated ARM64 KiCad milestone image

- Built `.work/arm64-integration/output-kicad/paranode-os-arm64.img.xz` with the existing PA.OS builder and verified base. Preserved the prior milestone. Source and cache inputs are hashed in `kicad-build-source.json`. The package manifest records KiCad 9.0.2 and ngspice 44.2. Image partition structure, compressed/raw equality and exported SHA-256 passed (digest `8c58a7eb93401e2da4099b8ae456bcdbb900747ba27261874928d00acefb3168`).
- All 16 installed native tests passed without skips, including Qt startup, IPC, ERC, DRC and SPICE. The existing PA.OS rootfs, build isolation, runtime, security and recovery checks completed successfully. Logs are in `output-kicad/`. Physical Raspberry Pi acceptance remains NOT_VERIFIED.
- QEMU direct-kernel boot used the checksum-matched raw image and its own kernel, initramfs and Pi 3 B+ DTB. It mounted partition 2 and reached the init shell (`output-kicad/boot-qa/boot-emulation.log`). Serial command injection did not complete. A separate read-only ARM64 chroot ran installed KiCad 9.0.2 as `paos` and confirmed the native launcher path (`output-kicad/installed-kicad.log`). Physical firmware boot and automatic Wayland startup remain NOT_VERIFIED.

### Installed native Wayland autostart

- Ran `sh .work/arm64-integration/test-installed-wayland.sh` against a disposable overlay of the checksum-matched KiCad image. As `paos`, the test seeded one UPM project through installed native IPC and launched the installed labwc autostart under headless pixman with networking disabled. The Qt process started its PEE child, and the captured Wayland frame showed the saved project name. Artifacts: `output-kicad/wayland-startup.log`, `output-kicad/paranode-desktop-qa.png`.
- The headless container had no systemd user bus or BlueZ. Its session log preserves the auxiliary applet errors. Physical display, login-time startup under systemd, Bluetooth and Raspberry Pi acceptance remain NOT_VERIFIED.

### Raspberry Pi emulated systemd boot

- Ran `sh .work/arm64-integration/test-kicad-systemd-boot.sh` with the verified KiCad milestone as an immutable backing image and disposable writes in a QEMU overlay. The image's kernel, initramfs and Pi 3 B+ DTB reached the installed systemd graphical target without replacing PID 1.
- The serial log records first-boot provisioning exiting with status 1, followed by greetd skipping its missing provisioning marker and workspace services failing their provisioning dependency. The emulated VC4 drivers also failed to probe. See `output-kicad/boot-qa/systemd-boot.log`. The provisioning error text went to tty1 and was not captured by this serial test. End-to-end login, physical firmware boot and hardware acceptance remain NOT_VERIFIED.

### Emulated first-boot failure diagnosis

- Repeated the QEMU systemd boot using a diagnostic clone whose only rootfs change redirected first-boot output from tty1 to the journal. The installed provisioning process failed at its hardware validation with `RuntimeError: The hardware board revision is unavailable.` The system still reached graphical.target. Evidence: `output-kicad/boot-qa/provisioning-diagnostic.log`.
- The released milestone image and host validation checks were preserved. Provisioning and login on an actual Raspberry Pi 3 B+ remain NOT_VERIFIED.

### Native Schematic and PCB graphical provider checks

- The native Qt test now activates the real Schematic Studio ERC and PCB Studio DRC controls when the KiCad provider is configured. It saves both exports through the native callbacks and checks every schematic bundle member plus the PCB bytes against the PEE artifact hashes.
- Debian ARM64 passed with KiCad from the verified image rootfs, using current Qt source. Evidence: `.work/arm64-integration/output-kicad/kicad-studios-qt.log`. Full Studio visual and physical acceptance remain open.

### Cortex-M toolchain availability

- Debian ARM64 APT metadata provides GCC 14.2 and matching Binutils, but neither executable is on the verified milestone. Recorded the signed-index hashes in `.work/arm64-integration/stm32-toolchain-qa/index.tsv`. CDN and mirror downloads timed out, so the Debian ARM64 compiler test has not run.
- Apple clang on the ARM64 development host compiled a freestanding Cortex-M4 Thumb fixture to an ARM EABI5 ELF object (`stm32-toolchain-qa/host-compiler.log`). This is compiler evidence only. The approved STM32 board/project, PEE build and deployment acceptance remain NOT_VERIFIED.

### Native PCB fabrication ZIP

- PCB Studio now invokes the existing PEE fabrication operation for linked routing and exports its verified result as a local ZIP. Gerber generation explicitly selects the KiCad extension expected by archive validation. ERC, DRC, routing, electrical and stale-result guards remain enforced.
- Debian ARM64 Qt routed the through-hole reference fixture, ran real ERC and DRC, exported the fabrication bundle, verified all artifact hashes and refused stale export after a board change. Evidence: `.work/arm64-integration/output-kicad/kicad-fabrication-qt.log`. This verifies the digital export workflow. Physical acceptance remains NOT_VERIFIED.

### Fabrication archive provenance and surface-mount coverage

- The fabrication ZIP includes `paranode-fabrication.json` with the originating UPM revision, semantic and mapping hashes, provider identity, ERC/DRC report hashes, and each payload's size and hash. The manifest retains the existing physical and manufacturing readiness flags.
- Debian ARM64 Qt passed real ERC, DRC and verified fabrication ZIP export for both through-hole and surface-mount fixtures. Both tests checked manifest provenance and rejected stale export. Logs: `output-kicad/kicad-fabrication-{tht,smd}-manifest-qt.log`. No image rebuild was needed for this source-level test.

### Studio rail at 720p

- The native Studio rail is vertically scrollable with a visible scrollbar when its shortcuts overflow. Keyboard focus scrolls the targeted shortcut into view.
- Debian ARM64 Qt at 1280×720 verified that Power Studio began below the viewport, became reachable by dragging the scrollbar, opened by mouse click, and scrolled into view when given keyboard focus. Evidence: `output-kicad/studio-rail-720p-qt.log`. Test used current source and the existing verified root filesystem.

### Searchable native Studio launcher

- The launcher lists the 18 existing native workspace windows from the shared window registry. It preserves New project and Saved projects. Search filters by title and supports keyboard selection.
- Debian ARM64 Qt at 1280×720 verified the full 18-entry list, the empty result state, and opening Embedded IDE with a case-insensitive query and Enter. See `output-kicad/studio-launcher-720p-qt.log`. This verifies launcher access, with individual Studio acceptance still tracked separately.

### Native Project Manager workspace backup and recovery

- The Project window lists and creates workspace backups via native IPC and restores a selected verified archive into a separate directory under `recovery/`. It reuses the existing storage archive and integrity validator. Backup creation shares the native job lease to avoid racing a firmware job.
- Debian ARM64 Qt created an archive, renamed the live UPM project, restored the prior name and firmware history into a separate copy, and verified the live project retained its new name. Evidence: `output-kicad/workspace-recovery-qt.log`. Host storage suite passed all six tests. The host native job suite ran six tests with one configured-tool skip and confirmed backup is refused during a live lease.

### Open restored workspace in native desktop

- The recovery dialog opens the verified copy in a separate native window using the existing desktop and SDK. The copy uses its own UPM database and PEE process. Closing the copy disposes its bridge and engine process without affecting the live window.
- Debian ARM64 Qt restored a workspace through the recovery dialog, opened it and edited the restored project independently, and confirmed that closing it stopped only its PEE process. The six native Studio SDK tests also passed. Evidence: `output-kicad/workspace-recovery-open-qt.log`, `output-kicad/workspace-recovery-sdk.log`. Tested with the existing verified rootfs and current source.

### Reopen restored workspaces after restart

- The recovery dialog discovers previously restored workspace directories through native IPC. It opens the selected copy by its validated recovery name and ignores link entries.
- Debian ARM64 Qt reopened an edited copy after a full desktop restart, verified the copy retained its edit and the live project retained its own state, and ignored a symlink presented as another restored copy. See `output-kicad/workspace-recovery-reopen-qt.log`. All six host storage tests passed.

### Native Project Manager revision history

- The project window now pages through UPM history and opens a selected revision's model, workspace state and semantic hash read-only over native IPC. Inspection preserves the active revision.
- Debian ARM64 Qt renamed the active project, inspected the original UPM model at revision 1, and verified revision 2 stayed active (`output-kicad/project-history-qt.log`). All five host project core tests passed, including the 50-item page boundary and snapshot equality.

### Restore a project revision from native history

- The history dialog confirms a restore of the inspected UPM model and workspace state. It pins the live revision observed during inspection and invokes the existing PEE RestoreRevision command. Unsaved Studio drafts and a stale inspection prevent restoring from the dialog.
- Debian ARM64 Qt restored the inspected project as a new revision and verified the intervening revision remained readable with its original content. All five host project core tests passed, including stale revision refusal. Evidence: `output-kicad/project-history-restore-qt.log`.

### Integrated ARM64 workspace recovery milestone

- Built `.work/arm64-integration/output-workspace/paranode-os-arm64.img.xz` from the verified original PA.OS base and existing package caches, with the latest workspace recovery, revision history, searchable launcher, and fabrication manifest. The previous milestone was preserved. Input fingerprints are in `workspace-build-source.json`.
- All 22 installed native tests passed, including Studio SDK, recovery reopening after restart, revision restore, real KiCad and SPICE. The original rootfs, runtime, build isolation, security and recovery checks completed. Partition structure, compressed/raw equality and independently checked SHA-256 passed. Compressed SHA-256: `326aaa6fa3be4187e48e450c6ecbfcc2379ac2dab4a50d31885695b5ab29b8a8`.
- QEMU direct-kernel boot mounted the checksum-matched SD root and reached an init shell. In a separate headless ARM64 session, installed labwc autostart launched Qt and its PEE child. Evidence in `output-workspace/`: `native-integration.log`, `image-integrity.json`, `boot-qa/boot-emulation.log`, `wayland-startup.log`. Physical firmware boot, real login-time startup and hardware acceptance remain NOT_VERIFIED.

### Import portable workspace backup

- Native Project Manager imports a local PA.OS workspace ZIP through the existing integrity validator and restores it as an isolated workspace copy.
- Debian ARM64 Qt imported an external archive, verified its saved UPM project, and rejected an invalid ZIP without publishing another copy. All six host storage tests passed. Evidence is in `output-workspace/workspace-import-qt.log`.
- Corrected QML parse errors in EngineeringCanvas and DisplayStudio. Restored the firmware runtime and scenario include from the source hashes recorded for the verified workspace milestone. Offline Hybrid and Expert ESP32 builds passed in `output-workspace/workspace-import-firmware-qt.log`.

### Export portable workspace backup

- Native Project Manager exports a selected recovery archive through native IPC. The storage layer streams the ZIP into a temporary file and publishes it atomically.
- Debian ARM64 Qt verified byte-for-byte export, successful reimport, and rejection of an invalid ZIP. All six host storage tests passed. Evidence: `output-workspace/workspace-export-qt.log`.

### Current-source ARM64 native regression

- Fixed the C++ expression evaluators to use the same bounded integer type as the token count. All 12 host tests across the extended and v3 Scenario runtime suites passed.
- Updated the Scenario test fixtures to use the current desktop helper and searchable launcher. The reference capture can write to a separate directory during read-only ARM64 tests.
- Debian ARM64 native discovery passed 22 tests, including real KiCad and the Scenario reference capture. One Mosquitto test skipped because the executable was unavailable in the image. The separate offline Hybrid and Expert ESP32 workflow passed. Logs: `output-workspace/native-regression-current.log` and `output-workspace/firmware-regression-current.log`.
- The full host discovery attempt encountered missing PySide6 in the selected Python environment and missing Playwright for browser tests. Physical Raspberry Pi and STM32 reference acceptance remain NOT_VERIFIED.

## Web-first migration checkpoint — 2026-12-06

- P00 baseline recorded on `architecture/web-first`. The web-first directive is preserved verbatim in `docs/PARANODE_WEB_FIRST_DIRECTIVE.md`. Git history identifies the initial Angular workspace at `67dd10d` and web recovery at `0c6e00d`. The baseline at `backup/native-architecture` (`1699380`) retains the Qt/QML desktop, Qt Studio SDK, stdio IPC and native rootfs installer. The pre-existing tracked work is recoverable from `.work/web-first/native-working-tree.patch`, SHA-256 `5b4615a9265e9af877c2eaef9c411f74a3ed470ed07e3eb3adf7bd13362ca271`. Reverse application was checked against the existing working tree. The native branch and its ARM64 image evidence remain available.
- The browser keeps the canonical UPM identity and revision. Existing-project compatibility saves with missing or stale revisions fail with HTTP 409. A layout-only revision can advance a browser draft only from the expected base. An external semantic change preserves unsaved browser edits and requires reconciliation. Event batches and their revision are read from the same SQLite snapshot.
- Verification against migration commit `5d20488` with the pre-existing native working-tree overlay. `.venv312/bin/python -m unittest discover -s tests -p test_project_core.py -v` passed 5. `PARANODE_KICAD=/opt/homebrew/bin/kicad-cli PARANODE_NGSPICE=/opt/homebrew/bin/ngspice .venv312/bin/python -m unittest discover -s tests -p test_engineering_http.py -v` passed 10, including real KiCad export and real ngspice execution. `npm run build` passed with the existing initial bundle budget warning. With isolated `PAOS_DATA`, `PAOS_PORT=38834 .venv312/bin/python -m engine.server` and `PAOS_TEST_URL=http://127.0.0.1:38834 node tests/native_workspace.cjs` passed using installed Chrome and a local Playwright installation. The browser check verified rejection of a stale draft after a competing PEE rename, draft retention, and recovery on reload. Logs and Chrome captures are in `.work/web-first/`.
- The browser workflow is still local. Next executable task is to add authenticated, project-authorized event subscriptions to the engineering gateway using the existing PEE event outbox. Then bind native application sessions to approved project revisions and verify interactive KiCad streaming on Linux. The full P00–P14 migration, integrated bootable web-first image, and mandatory acceptance scenario remain open. Physical firmware deployment and serial acceptance are BLOCKED pending actual supported hardware evidence.

## Web-first engineering gateway and native documents — 2026-12-06

- Source checkpoint `5f08f2f` on `architecture/web-first` includes the preceding authenticated outbox gateway and Angular client changes from `b9a6330` and `baadace`. The gateway remains loopback and single-operator. Tickets are scoped to one existing project. Chrome received a competing PEE revision over the WebSocket and preserved its unsaved draft when the stale save returned HTTP 409.
- PCB Studio uses the existing KiCad adapter for board export, schematic generation, ERC, DRC and guarded fabrication. Authenticated managed copies retain the complete generated KiCad files, their hashes, the tool identity and the source revision. Real pcbnew track changes were accepted through PEE on the pinned revision. Unsupported schematic edits and a stale working copy were refused. Export of the accepted revision reproduced the PCB file byte-for-byte. The prepared copy can be discarded independently of revision history.
- Simulation Studio uses the existing revision-bound ngspice controls and waveform rendering. Circuit Studio and the logical Scenario trace remain available. Resolved a recursive firmware-catalog lookup for circuit-only components and an initial Workspace layout write that could race a Studio command. Reused the exact approved Workspace color values from `design/reference/ParanodE-UI-UX/style.css`. Existing visual references remain the authority. Browser captures were made for this checkpoint. Studio-by-Studio matched visual acceptance remains open.
- Verification with configured KiCad and ngspice: `.venv312/bin/python -m unittest discover -s tests -p test_engineering_http.py -v` passed 11 and `-p test_native_ipc.py -v` passed 6. The real pcbnew binding emitted a wxWidgets initialization assertion on macOS while both track round-trips passed. `.venv312/bin/python -m unittest discover -s tests -p test_project_core.py -v` passed 5. `npm run build` passed with the initial bundle warning at 573.06 kB against 500 kB. Chrome/Playwright passed `node tests/native_workspace.cjs` with the operator profile, `node tests/pcb_studio.cjs` with real schematic and rule checks, and `node tests/circuit_studio.cjs` with a computed waveform shown in Simulation Studio. Each browser fixture used its own `PAOS_DATA` and loopback server. Logs and screenshots are in `.work/web-first/`.
- Next executable task: complete the Debian provider setup, then connect the managed working copy to an authenticated noVNC viewport with an isolated Linux display and KiCad process. The initial apt download encountered mirror timeouts. Its HTTPS retry was still downloading at this checkpoint. See `.work/web-first/linux-streaming-provision{,-https}.log`. Interactive KiCad streaming, native GUI project-settings import, broader Studio visual acceptance and physical deployment are pending. Track import continues to reject changed project settings.

## Composite KiCad board document checkpoint — 2026-12-06

- Implementation `41ef811` adds a revision-bound PEE document commit. Native PCB bytes and unchanged companion documents enter the same UPM revision with the shared footprint/pad/net contract, DRC evidence, source revision and tool identity. Accepted PCB geometry remains in KiCad format. PCB export and rule checking use the accepted bytes. The prior track operation is retained for older working copies. The web UI shows that the accepted board owns the physical geometry.
- Real KiCad bindings moved a footprint, added a via and added a copper zone. The engineering HTTP test refused an altered engineering reference, accepted the valid edited board, and verified byte-identical re-export. The gateway now uses configurable copy count, file count, per-file and aggregate copy limits. Existing stale-revision and fabrication guards remain enforced.
- `PARANODE_KICAD=/opt/homebrew/bin/kicad-cli PARANODE_NGSPICE=/opt/homebrew/bin/ngspice .venv312/bin/python -m unittest discover -s tests -p test_engineering_http.py -v` passed 11 and the same command with `-p test_native_ipc.py` passed 6. KiCad's macOS Python binding logged a wxWidgets assertion while both suites passed. `npm run build` passed with the bundle budget warning at 573.79 kB against 500 kB. Evidence: `.work/web-first/kicad-composite-http.log`, `kicad-composite-native-regression.log` and `kicad-composite-angular.log` in that directory.
- Next executable task is the private Linux display/process lifecycle and authenticated noVNC transport, then an interactive KiCad save and reconnect test. The existing Docker build was confirmed live by PID and advancing package downloads in `.work/web-first/linux-streaming-provision-https.log`. Mixed PCB/project saves, imported schematic semantic edits and the full browser/Linux workflow remain open. Only PCB-native edits with unchanged shared connectivity and companion documents have passed this checkpoint.


### P06 Web desktop shell and native-board revision continuity (2026-12-07)

- Continued `architecture/web-first` from `00c42f7`. Angular now mounts the ParanodE desktop directly under its root. The shell uses the approved logo and desktop structure. It provides the Studio rail, applications launcher, taskbar, shared project controls and separate Studio windows. Drag, resize, tile, minimize, maximize, close, and layout persistence use the existing PEE workspace contract.
- Board Manager now presents a dotted board canvas, board catalog and a GPIO inspector sourced from the hardware registry and validated project connections. Scenario Studio has a behavior library, dotted canvas, and inspection and simulation controls backed by the existing PEE scenario path. Breadboard Studio edits canonical conductor geometry and terminal placements through `ReplaceCircuit`. Guided Build displays the existing `guided-build` tool output for that same project.
- The authenticated gateway and noVNC code remain in the existing backend. The Angular development proxy forwards WebSocket upgrades and noVNC modules. The gateway now signals connection close when an HTTP upgrade is rejected. Native board document commits retain their original source revision and can proceed across intervening `SetWorkspace` revisions. A stale expected revision or an intervening engineering command still conflicts. Companion-document changes remain explicitly unsupported by the current board importer.

#### Engineering checks

- `npm run build` passed. The initial bundle was 605.08 kB against the 500 kB warning budget. The workspace component stylesheet was 5.90 kB against the 4 kB warning budget.
- `python -B -m unittest discover -s tests -p test_project_core.py -v` passed all five tests. `python -B -m unittest discover -s tests -p test_engineering_http.py -v` passed all eleven with KiCad 10.0.8 and ngspice 47. The checks exercised authenticated outbox replay and scoping, real ERC and DRC, KiCad board geometry preservation, working-copy rejection paths, and an atomic board artifact commit across a layout-only revision. The Windows tool fixture set KiCad's documented `KICAD_CONFIG_HOME` and `KICAD_DOCUMENTS_HOME` to isolated writable directories.
- `node tests/native_workspace.cjs` passed on Chrome against the authenticated production build. It covered the root shell, multiple windows, sizing and layout persistence, event delivery, stale-draft retention, and a real Breadboard placement appearing in Guided Build. The same browser test passed against the Angular development proxy, including authenticated WebSocket event delivery. `node tests/pcb_studio.cjs` and `node tests/circuit_studio.cjs` passed with real Windows engineering tools. Circuit and Simulation Studio displayed the computed ngspice waveform. The PCB browser run did not enable the Linux display test.

#### Visual checks

- Chrome captures and the six primary side-by-side reference comparisons are in `.work/web-first/workspace-root-20261207/`. Captures use 1912×956 and 1309×818, with an additional launcher capture at 931×698 and functional workspace captures at desktop and mobile sizes. The reference source and screenshots were preserved.
- The primary comparisons used the real PEE Proximity LED fixture named Field Station. Supplemental Display Designer and GPS captures use the registered Smart GPS Display template. Breadboard and Guided Build captures show the canonical placement test. The supplied prototype's exact hardware, Window Manager arrangement, GPS replay and simulation states were not reproduced across the reference set. The shell change is verified. Full visual equivalence and acceptance against all supplied screenshots remain open.

#### Pending acceptance

- This Windows host has no installed Linux distribution or Docker runtime. Real graphical KiCad interaction, save and reconnect through the Debian provider remain unverified. The current source uses Xvfb/x11vnc and an authenticated in-process relay with noVNC. The required TigerVNC/websockify workflow remains open.
- Import and reconciliation of edited companion documents, complete approved Studio visual layouts and interactions, the Web-first OS image workflow, and physical deployment remain open. No mock tool results or physical acceptance claims were used.

### P05 Keyboard navigation and project restoration

- VERIFIED for the focused desktop interaction increment. Ctrl+K opens the searchable launcher, Enter opens the first match, Escape returns focus to the launcher trigger, and Alt+Shift+Page Up or Page Down cycles visible Studio windows. The browser remembers which saved UPM project is active and loads it through the gateway at startup.
- Existing development controller batch 00049 ran the Angular build and authenticated Chromium workspace check. Both passed. Evidence is in `.work/development/runs/00049-web-desktop-interaction/` and browser captures are in `.work/web-first/keyboard-20261207/`. The initial bundle measured 607.70 kB against the still-active 500 kB budget. Complete reference visual parity and shared notifications remain pending.
- P06 graphical KiCad, Linux provider acceptance, and applicable OS/image checks are BLOCKED_LOCAL_ENVIRONMENT. Both Windows optional features are enabled. WSL reports that the WSL2 kernel file is missing and lists no installed distribution. No local Docker or Podman executable was found. No host dependency was installed and the host was not restarted. The existing Linux streaming implementation is preserved.
- Target Raspberry Pi, STM32, and other hardware-dependent acceptance checks remain BLOCKED_PHYSICAL. Continue independent local Studio, PEE, UPM, and KiCad import work.

### P08 KiCad working-copy review

- VERIFIED for authenticated file review. PCB Studio can prepare a copy without starting a Linux display. The review shows tracked files and added KiCad files, distinguishes modified, missing and unreadable entries, and identifies conflicts against the current UPM revision. It leaves unsupported changes in the working copy. PEE still rechecks the copy and current revision at commit.
- Local Windows acceptance passed with installed KiCad 10.0.8 and ngspice 47. The Angular build passed with a 609.31 kB initial bundle warning. Project Core passed 5 tests, PEE passed 5, SPICE passed 9, and the HTTP suite passed 11. Authenticated Chromium prepared and reviewed a real KiCad working copy, identified an edited schematic, verified that rejection left the canonical revision unchanged, and discarded the isolated fixture. Logs are in `.work/web-first/local-engineering-20261207/`.
- Full semantic reconciliation of edited schematic and companion documents remains open. Linux graphical save and reconnect remain BLOCKED_LOCAL_ENVIRONMENT. The Linux streaming source is unchanged.

### P05 Notification Center recovery and verification

- Preserved the existing Notification Center implementation from the working tree at `af2b746`. It retains actual gateway operation feedback and workspace errors by active project for the browser session, includes revision context when available, and restores keyboard focus after closing.
- Repeated `npm run build` and `node tests/native_workspace.cjs` with an isolated authenticated gateway and local Chrome. Both passed. The browser check exercised canonical project changes, cross-window synchronization, revision conflicts, restoration, and Notification Center clearing and focus. Initial bundle was 612.86 kB against the active 500 kB warning budget. Previous controller evidence remains at `.work/development/runs/00052-web-workspace-notifications/`.
- Visual parity remains open. Live Linux KiCad remains BLOCKED_LOCAL_ENVIRONMENT and physical acceptance remains BLOCKED_PHYSICAL.
