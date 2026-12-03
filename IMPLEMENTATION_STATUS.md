# PA OS implementation status

## Actual ngspice 47 analysis

- Strict shared-model SPICE conversion and bounded real console execution are integrated with revision-bound source/run/results endpoints. Supported ideal R/C/L and independent DC/AC sources retain exact node/instance mapping; unsupported models fail explicitly.
- 134 Python tests passed with real ngspice configured, including analytical operating-point/DC/AC/RC-transient comparisons and HTTP source revisions, parameter recomputation and stale-result invalidation. Evidence and license/source/hash metadata: .work/releases/master/ngspice-47. No libngspice, KiCad, ARM64 or physical acceptance claimed. See docs/ngspice-adapter.md.


## Shared circuit/registry integration

- Declared net/breadboard graph and registry contracts now participate in canonical commands and revision-bound electrical-validation results. Ideal R/C/L/DC-source instances have stable identities and explicit nonphysical model coverage. Legacy saves preserve modern Studio/Workspace data and cannot silently drop native circuits. Native circuits are explicitly refused by the existing firmware adapter pending verified pin lowering.
- Full suite: 124 Python tests passed. Circuit connectivity, rail breaks, passive isolation, electrical guards, HTTP persistence/results and legacy round trips are covered. Tool discovery found no ngspice/kicad-cli on PATH; no actual SPICE, PCB, ARM64 or physical acceptance claimed. See docs/circuit-engine.md and MASTER_IMPLEMENTATION_CHECKLIST.md.


## PEE commands and revision-bound results

- Canonical read queries, optimistic legacy/Angular save tokens, typed command dispatch, transactional projection/history/events, real validation/behavioral-simulation results and stale-result rejection are integrated. Event reads accept bounded progression cursors; Workspace-only changes retain semantic validity.
- Full suite: 118 Python tests passed; Angular production build passed. Model schema and API/migration evidence are in docs/project-core.md and MASTER_IMPLEMENTATION_CHECKLIST.md. Full PEE, typed circuit model, new Workspace and external adapters remain unfinished.

## ParanodE master directive active

See MASTER_IMPLEMENTATION_CHECKLIST.md and docs/PARANODE_MASTER_DIRECTIVE.md for the full approved scope. Source/SQLite backups created before master changes. Initial Project Core and storage schema 4 now preserve legacy data and record semantic revisions/events separately from Workspace state. Legacy saves pass through the core transaction. Full Python suite: 110 passed. Core API/new Workspace/complete contracts and external adapters remain unfinished; no complete subsystem or ARM64 acceptance claimed.


## OS-03 in progress

- Added durable revision-checked language/experience/first-boot preferences, a peer-authenticated Unix system controller, real NetworkManager IPv4/Wi-Fi operations with failure rollback and no passwords in subprocess arguments, observed display mode trials with timeout/restart rollback and confirmed persistence, and guarded power requests. Core keeps its existing non-root/loopback/systemd restrictions. Display commands drop to the kiosk user.
- System Manager UI and mode-aware startup/navigation are implemented; System Manager now loads on demand. The Debian image includes the root-owned service, python3-dbus/wlr-randr and a persistence mapping for confirmed display state.
- Resume 2026-12-01: workspace moved to D:/Parsa-File&Doc/ParanodE.OS-Applications/PA-OS. Thirteen focused system-setting tests and the full 107-test Python suite passed. Display rollback now retries after temporary compositor disconnection; a stale expiry callback cannot revert a later trial. Prior Chromium first-boot/preferences and labelled host-control fixtures passed; existing System Manager regressions and current Angular/browser revalidation remain pending. Real Linux Unix-peer/D-Bus/Cage/power/boot acceptance remains blocked by OS-02; no OS action has run on the Windows host.

## IDE-02 completed

- Hybrid compiles saved user hooks alongside generated scenarios. Expert compiles user/main.cpp and protected paosBegin()/paosPoll() services with No-Code scenarios disabled. The public module API rejects unknown channels, unavailable reads, nonfinite/out-of-range values and fractional integer actions. Draft text/INI cannot replace protected PlatformIO settings.
- Builds freeze the current saved revision and record project ID, mode, source revision, independent source identity and actual composition hash in manifests. Serial SOURCE metadata precedes READY. No-Code accepts legacy No-Code runtimes but rejects reported custom sources; custom flash/reset requires the exact mode/source identity and matching revisions, plus hardware identity. Custom actions do not silently apply No-Code configurations. Custom deployment history is excluded from No-Code rollback selection.
- GCC diagnostics retain actual paths/line/column and navigate the editor. Library requests require owner/name and exact versions. Registry resolution freezes transitive package metadata and file hashes, rejects host build scripts/path escapes and stages the verified tree. Immutable cache readers can inspect during builds without taking writer locks. Content locks survive validated workspace backup/restore and reuse without launching package installation. Source ZIP exports contain the actual protected/user files and vendored libraries.
- 94 Python tests, native production user API, Angular (499.32 kB initial), real Hybrid/Expert/library PlatformIO/API jobs, artifact/source hashes, real compiler failure diagnostics, clean, vendored ZIP, and new/legacy Chromium passed. Native/mocked serial tests cover bounded I/O, source mismatches, hardware identity failures and reset gates. The legacy mobile layout regression was fixed by wrapping long source identities. Evidence, manifests, binaries and a complete Expert source ZIP are under .work/releases/v0.6/ide-modes.
- Physical flash/reset remains part of ACCEPT-01; no hardware success is claimed. OS-03 is active. WSL is present but reports no installed Linux distributions; ISO/boot prerequisites remain unavailable. Isolated verification service uses C:/Temp/paos-ide-api-data-20261125 on port 8830; production backend has not restarted.

## HW-02 completed

- Shared production button sampler adds triple press, held milliseconds and latched toggle state. Guarded passive SPST, centre-off SPDT (both contacts active is unavailable), Bourns PEC11R-4215F-S0024 quadrature/push, and calibrated dual-ADC1 joystick profiles reuse the existing catalog, allocation, settings, named channels and compiler/simulator. Encoder filters stable transitions, cancels bounce and invalid jumps, saturates at +/-1000; counts reset on boot.
- Confirmed device reset requires approved wiring, exact device/topology/scenario identity, a reset-capable runtime and no concurrent firmware/backup job. Firmware rejects reset during a bench pulse, stops outputs and flushes a nonce acknowledgment before restart. Host verifies the same identity/revisions and a changed boot token, records success/failure and never compiles or flashes during reset. Manual EN/RESET guidance preserves board-specific electrical requirements.
- 86 Python tests passed, including mocked serial success, wrong identity, missing acknowledgment and unchanged boot-token rejection. Native production control/button/reset harnesses, Chromium calibration/channel/disconnected-reset checks, Angular and combined DevKit firmware passed: 41,444 bytes RAM, 305,297 bytes application flash. Binary/hash: .work/releases/v0.6/controls. Actual hardware reset and calibration acceptance remain blocked.
- IDE-02 is active. Isolated verification data C:/Temp/paos-controls-data-20261125 on port 8830; production backend remains untouched.

## DISPLAY-03 completed

- Designer supports standard 5x7, bold 6x7 and compact 3x5 glyphs, bounded line/rectangle/ellipse widgets and sensor gauge bars. Shared glyph/drawing code drives ST7735R and SSD1306 QT; each panel has its own bounded geometry, screen selection and transport. OLED maps colors to monochrome by luminance.
- Blank and invert are integer actuator channels with RELEASE restoration. Live preview polls topology/scenario-matched serial samples, rejects readings older than 3.5 seconds and clears on mismatch, disconnect, project edits or service failure.
- 82 Python tests, native production OLED/font/shape/action harness, Angular (497.40 kB initial payload), Chromium rich-display and legacy Designer/screen/image suites passed. Drag tests scroll the expanded controls before targeting the canvas. Combined TFT/OLED/INA219 DevKit firmware passed: 41,884 bytes RAM, 327,781 bytes application flash; binary/hash in .work/releases/v0.6/rich-displays. Live UI tests use labelled response fixtures; physical display and serial acceptance remain blocked.
- HW-02 is active. Verification service remains isolated on port 8830; production backend has not restarted.

## GPS-04 completed

- Recorded topology-scoped telemetry replays in GPS Studio with play/pause/restart, speed selection, seeking and local path projection. Invalid fixes, stale gaps, device/revision changes and implausible position jumps split the route; replay does not send hardware commands.
- Runtime named channels expose moving, movement started/stopped, sampled accumulated distance and distance interval events with bounded thresholds. Distance ignores noise and implausible jumps and never bridges stale fixes. Counters reset on runtime reboot and cap at 1,000,000 m.
- 80 Python tests, native production GPS harness, Chromium HTTP/path/seek/playback/event checks and Angular passed. Smart GPS DevKit firmware passed with 41,064 bytes static RAM and 319,713 bytes application flash; hash/binary in .work/releases/v0.6/gps-replay. No physical acceptance claimed.
- Active verification server uses isolated C:/Temp/paos-gps-replay-data-20261125 on port 8830. Production .work service untouched.

## HW-03 completed

- Added guarded INA219, MAX17048, ADC1 divider and SSD1306 QT profiles through the existing catalog/compiler/scenario path. Resistor tolerances constrain worst-case ADC input to 3.0 V; setting changes invalidate approvals. OLED supports contrast, status pattern and sleep on release.
- Three focused Python tests, native MSVC production-driver harness (signed current, missing/invalid I2C, gauge startup/recovery and OLED release/recovery), and combined DevKit firmware passed: 40,596 bytes static RAM, 319,149 bytes application flash. Binary/hash evidence: .work/releases/v0.6/power-monitors. Physical acceptance remains blocked.
- GPS-04 is next. No production service restart or physical deployment performed.

## Display image widgets

- Display Designer now supports draggable static battery/location icons and image import from PNG, JPEG and WebP. Images are resized to at most 64 × 64 and encoded as monochrome masks or RGB565 color. Transparency is flattened to the selected background. The validator bounds dimensions, placement, data encoding and total image storage to 8 KiB per project.
- The device renders image arrays from firmware and the editor previews the same pixel values. Static icons carry no battery measurement. The Designer loads on demand, reducing the initial Angular payload to 489.68 kB, with a 13.95 kB lazy Designer chunk.
- 75 Python tests, the SDK check, Angular and Chromium image import/icon drag/persistence tests passed. The RGB565 Smart GPS image firmware compiled with 40,764 bytes static RAM and 311,413 bytes application flash. Image and two-screen binaries plus checksums are retained under .work/releases/v0.6/display-widgets. Physical display acceptance remains blocked.

## Runtime display screen selection

- Show TFT screen is a named actuator channel available when a display design exists. Its value is validated against the saved screens and is restricted to an integer in both compiler and serial parser. Scenario actions select screen names; multiple active rules use the existing priority semantics. RELEASE returns to the default when no other rule supplies a selection.
- The simulator includes screen commands and release, and the renderer includes all saved screens. The two-screen GPS/button firmware compiled with 41,180 bytes static RAM and 312,873 bytes application flash. 74 Python tests, Angular and Chromium screen-action persistence/simulation tests passed.

## Latest verified checkpoint

- 73 Python tests passed. Native GPS/parser/geofence/fix-event assertions and button debounce/press/release/short/double/long-event assertions passed against the production driver source.
- Smart GPS Display with GPS, TFT, tactile input and potentiometer compiled through the application API. The combined build reported 41,284 bytes static RAM and 318,441 bytes application flash. Explicit Clean generated build used the same PlatformIO workspace and completed in 0.92 seconds without a serial device.
- Chromium verified named GPS conditions and RELEASE, Designer drag/binding/multiple-screen persistence and generated source, and IDE edit/history/conflict recovery. Designer and IDE passed in an isolated workspace. A concurrent Designer test initially saw the deliberately running API compile job in another test context; rerunning on a separate workspace passed.
- Button channels include press, release, short, long, double and click-count events with configurable long-press and multi-click windows. Events persist until sampled and are consumed once. Repeated occurrences of the same Boolean event before sampling coalesce. Physical behavior remains unverified.

## Display Designer and GPS event channels

- Display Designer stores up to four screens with text and sensor/GPS widgets, color, pixel positions, font scale and decimal precision. Native drag, keyboard-editable fields, autosave and undo/redo use the existing project model. The device renders the selected screen from runtime readings with an inline 5 × 7 uppercase font. Unavailable readings appear as ?. The preview identifies bindings.
- Smart GPS Display carries its design in the project template. The generated ST7735 firmware compiled with 40,644 bytes of static RAM and 310,713 bytes of application flash. 71 Python tests, Angular and Chromium Designer passed, including drag, sensor binding, screen persistence, validation and generated source.
- GPS geofence settings and fix-acquired/lost event channels use the existing named-channel path. Native assertions cover inside/outside geofence and fix transitions. Physical display/GPS acceptance remains unverified. Runtime screen-switch actions, graphics, additional fonts, replay and broader GPS events remain open.

## Active persistent goal

The active goal covers the remaining product backlog. TASKS.md records DONE, IN_PROGRESS, TODO, FAILED and BLOCKED states and a resume checkpoint. Resume from the first unfinished task and preserve completed evidence.

## Named GPS metrics and history

- Latitude, longitude, altitude, heading, satellites, HDOP, quality, fix validity and UTC seconds are named sensor channels in the existing runtime driver table. Existing speed sources retain their identity. Channels are selectable in WHERE and RELEASE conditions and in the simulator and are visible in generated IDE source. Missing/stale fixes remain unavailable. GPS negative-one coordinates and altitude are preserved.
- Native parser/metric assertions, DevKit firmware compilation, 67 Python tests and Chromium scenario/RELEASE/simulation integration passed for named metrics.
- SQLite schema 3 records up to 10,000 runtime GPS observations with device/topology/revision identity. GPS Studio exports up to 1,000 recent observations scoped to the current topology. History persists in workspace backups. The suite with backup/restore coverage passed 68 tests. Angular and both GPS Chromium suites passed, including empty real-history export.

## GPS Studio integration

- NEO-6M / NEO-6MV2 is selectable in Module Store under the existing neo-6m identity. Adding it opens GPS Studio and autosaves. UART allocation, baud settings and electrical approvals use the existing engines.
- GPS Studio consumes validated structured serial observations from the matching runtime. The firmware decodes checksummed GP/GN RMC and GGA for coordinates, altitude, speed, heading, receiver UTC time, satellites, HDOP and fix quality. Stale and invalid fixes clear position values. The UI distinguishes Module Missing, Module Installed, Disconnected, Waiting for Fix, Valid Fix and Invalid Data.
- 64 Python tests, the native production-parser harness, Chromium GPS integration and Angular production build passed. DevKit firmware compiled with the extended parser. Hardware reception remains unverified.
- GPS speed already participates in WHERE, stop conditions in RELEASE, simulation and generated IDE source. Additional GPS metric selectors/events, display bindings and Display Designer remain open. No physical GPS deployment was performed.

## v0.6 OS foundation

- The Debian Live build prepares a branded hybrid amd64 image with BIOS and UEFI entries, temporary and recovery sessions, systemd Core supervision and readiness checks, the existing Cage and Chromium kiosk, and non-root USB serial access. NetworkManager runs in the image. The build collects the image checksum, boot catalog, package inventories and test evidence. The QEMU acceptance script uses a disposable persistence disk and boots with the guest network adapter disabled.
- The image bundles Python wheels, the pinned PlatformIO platform, its compiler and uploader packages, and board and module profiles. A seed manifest checks package versions, required files and board definitions before offline compilation. Image verification compiles the supported targets in an isolated network namespace using an unprivileged cache linked to the seed. The live Core unit restricts its IP access to loopback.
- Workspace storage migrates the existing SQLite database transactionally and preserves project revisions, package locks, device history and IDE drafts. The service uses WAL and durable file replacement. System Manager shows live host, network, USB and storage status, scoped logs, and supports ZIP backup. The restore CLI validates archives and restores into a new workspace directory.
- OS release tooling signs and verifies artifact manifests with separately enrolled Ed25519 keys. It checks each artifact against the signed size and SHA-256.

## Hardware expansion and Expert IDE

- Four new profiles reuse the existing validator, pin selection, compiler, simulator and deployment path. NEO-6M exposes valid RMC ground speed over configurable receive-only UART. A tactile button exposes debounced state, a linear 10 kΩ knob exposes calibrated position on ADC1, and the Adafruit 358 ST7735R exposes backlight brightness with a configurable solid status screen and controller sleep on release. The Button and Knob LED reference project exercises both controls.
- Expert IDE inspects generated C++, PlatformIO configuration and IR. User draft files have independent revisions, stale-write protection, history and recovery. Draft export preserves custom files. Compilation and deployment continue to use validated generated source.

## v0.6 acceptance blockers and remaining gaps

## v0.6 verified development evidence

- 61 Python tests and the production Angular build passed. Chromium verified the existing rule/wiring regressions, System Manager, editable IDE drafts and conflict recovery, and module settings with ADC1 assignment restrictions.
- Firmware built for DevKit, CAM and S3 from the seeded Windows cache with unreachable HTTP/HTTPS proxies. This verifies local cached builds on Windows. Network-isolated Linux verification remains pending the image build.
- The combined DevKit GPS/TFT/button/potentiometer/LED image is 311,344 bytes, SHA-256 `d82efe9df858092f99e196b8cf51194b4703c31a6a8202064dce87fc18fc1216`. The application API compiled it and the downloaded image matched the stored manifest. It is under `.work/releases/v0.6/hardware-expansion`.
- The preview on port 8765 serves the production bundle and recovered its three existing projects. A separate workspace passed process-restart recovery and backup/restore checks. ISO boot and physical-device acceptance remain unverified.

## Pending acceptance

- The local host has no Debian runner, WSL2 kernel, configured CI remote, or supported ESP32 serial device. ISO generation, BIOS/UEFI boot, Linux offline acceptance, Live USB persistence and actual device measurements or flash acceptance remain blocked. OS resource targets are unmeasured.
- Disk installation and repair, applied OS updates and rollback, first-boot setup, editable system settings, Persian and RTL, and automated factory reset remain open.
- GPS positions, geofencing and logging, Display Designer and additional panels, confirmed battery and charger revisions, richer button gestures and resets, other rotary controls, custom IDE compilation/deployment, and the remaining hardware reference projects are open.

## Delivered in v0.5

- Scenario Studio supports nested WHERE comparisons and Boolean groups, ordered THEN actions with independent or cumulative delays, and RELEASE on false, after inactivity, after a fixed duration, or on a separate condition. The toolbox supports drag-and-drop and the editor provides keyboard controls, rule copy/paste, undo/redo, and autosave.
- The compiler emits IR v2 for compound rules. The simulator and generated firmware use the lowered conditions, schedule, release behavior and priority. Legacy projects retain their original wire format and inactivity semantics. The deployment handshake requires the matching runtime topology.
- Wiring Studio renders all 30 DevKit V1 pins from the board's physical map. Both headers support validated reconnection and the assignment editor supports explicit disconnection. Modules can be dragged from the catalog and placed on either side. Board rotation, zoom, layout persistence, and full-board SVG and print output apply to the connection diagram.
- Deploy Center shows the desired revisions and the revisions reported by the selected board when a serial session identifies it.

## v0.5 evidence

- 33 Python tests passed, including compound condition and timing semantics, legacy wire format, deployment gating for disconnected signals, and end-to-end validation and firmware generation.
- The two Chromium suites passed. The v0.5 suite dragged and reordered conditions, added a relay action and delay, changed release, rejected an incompatible drop, rewired both headers, disconnected and reconnected a signal, placed a catalog module, and checked undo/redo and exports. The SVG contains 15 pins on each header. Text extracted from the printed PDF contains all 30 labels on the diagram page.
- The saved scenario and rotated diagram were recovered after restarting the acceptance service. The local preview on port 8765 was upgraded and recovered its three existing projects.
- PlatformIO built DevKit firmware with compound conditions, LED and relay actions. It also built the legacy ESP32-CAM scenario and a calibrated ESP32-S3 scenario. The S3 build used a shortened PlatformIO cache path.
- Two clean Proximity LED firmware builds on this Windows host produced 291,360 bytes with matching SHA-256 `a3996903dffce92f0ccd64c3a20b1d4d2bbdc695ed18f904c7b60748b1c79591`.

## Delivered in v0.4

- **Commissioning** links the board, module, wiring, simulation, deployment and serial steps. It distinguishes missing ports, handshake/revision mismatches, stale or invalid readings, and common deployment failure stages. Evidence export preserves serial observations and hashes.
- Configurable sensor offsets flow through the typed plan, simulator, and acknowledged runtime configuration. The explicit LED pulse is bounded by the firmware loop and requires wiring approvals plus a connected runtime with matching revisions. The host reports the board's acknowledgment separately from the operator's observation.
- Angular CDK rule dragging persists stable identities and priority. The capability toolbox uses installed sensors and actions. Keyboard priority controls, duplication, disabling, and undo/redo share the existing project model.
- Wiring Studio supports validated DevKit header reconnection and snap-to-grid module movement. Layout-only changes persist separately from topology and scenario content. Deployment displays the last matching compiled image hash. Rewiring clears approvals when resolved GPIOs change.
- Firmware builds remap the local GCC debug path. A dispatch-only Debian build workflow publishes the ISO, checksum and boot catalog when a runner is available.

## v0.4 evidence

- 28 Python tests passed. Chromium verified rule drag and persistence, actual GPIO reconnection, review invalidation, SVG module movement, layout/topology isolation, and undo/redo. The no-device commissioning path gates the LED pulse.
- ESP32-CAM and calibrated ESP32-S3 application builds passed. The S3 toolchain needed a short PlatformIO cache path on this Windows host to fit the GCC subprocess limit.
- Two independent clean DevKit Proximity LED builds on this Windows host produced **290,432 bytes** with SHA-256 `6d40f402a63695d6369ad6290c02017d971f26bfa9a60ad0bbf3e35ccfa2073b`. The previous 63 differing bytes were in the embedded ELF SHA-256 at offsets 176–207 and the final 32-byte image digest, with one matching digest byte. GCC debug path normalization removed that difference on this host. Cross-host reproducibility remains unverified.

## Delivered in v0.3

- Wiring shows the 30-pin DevKit V1 header, per-rail estimates and declared limits, shared I²C nets and address conflicts. BH1750 and ADXL345 compile together. Wiring Studio exports standalone SVG and provides a browser print layout for Save as PDF.
- Device history persists identified runtimes and deployment attempts in SQLite. Configuration updates and rollback require the compatible topology and acknowledgment. Apply requires a compatible runtime. Flash is a distinct action.
- Signed scenario packages install offline with an explicitly enrolled Ed25519 key. Package versions coexist. Imports verify signatures and hardware locks and require fresh wiring approvals.
- Firmware builds reuse the existing SCons workspace and record resolved PlatformIO package versions alongside artifact hashes. The CycloneDX export marks coverage incomplete.
- The scenario node view edits the same rules and can change their priorities. Light and dark themes persist locally.

## Blocked

- Physical Proximity LED acceptance, serial rollback, and BH1750/ADXL345 measurements require a supported USB-connected board and bench circuit. The host exposes only Intel AMT SOL, which PA OS excludes.
- Debian ISO build and boot require a Debian amd64 build runner. This host has no installed Linux environment or WSL2 kernel.

## Historical v0.3 verification

- 22 Python tests passed, including Ed25519 tampering, unacknowledged deployment, GPIO and I²C conflicts, rollback selection, rail guards, and SBOM metadata. The HTTP SBOM export returned the compiled image's manifest hash.
- The browser exercised signed scenario install, node view, persisted theme, standalone SVG, PDF print output, and the power guard.
- PlatformIO built Proximity LED and a project with BH1750 and ADXL345 on the same bus. In one local service run, the clean Proximity LED build took 17.33 s and a repeated cached build took 3.97 s.
- Cached rebuilds returned the same application SHA-256. Two clean compilations of the same project in separate directories returned different SHA-256 values and differed in 63 bytes. Byte-for-byte clean-build reproducibility is unresolved.
- Existing runtimes remain readable through the original serial records. Installing the v0.3 runtime and chip identity extension requires an explicit firmware flash.

## Remaining gaps

- The ESP32-CAM and ESP32-S3 retain their logical diagrams pending verified physical maps. Breadboard placement, freely editable wire bends, component rotation, multi-selection, and additional bus/peripheral models remain open.
- Signed board/module distribution, repository sync, package dependency solving, and sandboxed plugins.
- Full node-graph editing, clock schedules, device state, variables, counters, manual release, display and messaging actions, digital twins, and distributed execution.
- Complete SBOM/license audit, cross-host reproducibility, and ESP-IDF adapter.
- OTA, authenticated transport, device commissioning, fleet health and MQTT/ESP-NOW.
- Linux installation, recovery, updates, factory reset, and measured OS performance.
- Persian/RTL, experience modes, an in-app documentation center, and the unfinished Energy Controller, Distributed Security, and Vehicle Telemetry reference projects.
- Direct device reset, additional actuator bench tests, and physical calibration verification.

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

- **native-workspace IMPLEMENTED for the bounded Qt/QML acceptance.** Recovered prior native source and verified it directly. Clicking a Studio now saves its foreground order in project-specific Workspace settings. The new `tests/test_native_workspace_layout.py` opens two native windows, raises one by titlebar click and checks foreground after reloading the Workspace while the PEE revision stays at 1.
- With `.venv/Scripts/python.exe`, PySide6 6.8.3 and `QT_QUICK_CONTROLS_STYLE=Basic`, `-m unittest discover -s tests -p <file>` passed for `test_native_ipc.py` (3), `test_native_qt.py` (1), `test_native_reference_capture.py` (1), `test_native_studio_sdk.py` (3) and `test_native_workspace_layout.py` (1). Logs are in `.work/native-qt/<file>.rerun.log`. The unchanged reference capture test exercises launch, minimize/restore, maximize, block drag, draft close guard, save, reopen and revision-bound PEE validation and simulation.
- With the same interpreter, `tools/native_visual_check.py design/reference/screenshots/scenario-studio.jpg .work/native-qt/scenario-studio.png` exited 0 with **4.88%** mismatch at 1912×956. Log `.work/native-qt/native-visual.rerun.log`. Capture SHA-256 `ccd1771e05ef9055d2eae192fe8cf4e98b1c7bb89601c7af37c056362af9ea64`. Reference SHA-256 `02e2bea5f88cd781ac3789ad270db84d56cf4af81dd829788dff8e8174e84f99`. Side-by-side inspection confirmed the shell, graph and sidebar placement. Visible differences include the simulation inspector and controls for Studios still awaiting native integration.
- No controller was launched and its checks were preserved. Earlier Angular/Chromium evidence remains migration evidence. Full native desktop acceptance, Linux ARM64 target measurements and physical verification remain open. Physical acceptance remains **NOT_VERIFIED**.

## Budget-independent engineering acceptance recovery — 2026-12-02

- Inspected execution_policy.exhausted before changing control flow: input_tokens includes cached input; policy separately caps total input, uncached input=input-cached, and output. Existing thresholds unchanged. Reasoning remains a separate reported subset and is never added to output totals.
- Completed agent turns are no longer killed upon receiving over-budget usage. Reports/checkpoints/attempt metrics and agent-result.json persist before budget decisions. Implemented tasks always run mandatory acceptance despite overruns; only passing all checks verifies work. budget_exceeded is independent metadata. Incomplete over-budget work remains checkpointed and blocked from more AI by existing policy.
- Recovered the completed native-workspace report from the existing 00018 JSONL final message (original exit1/report truncation preserved as provenance). No AI implementation repeated. Actual required native-ipc, native-qt, native-reference-capture and native-visual checks all PASS; evidence .work/development/native-workspace-budget-recovery/evidence.json. Task verified; budget_exceeded retained. Final product release gates unchanged/unverified.
- Regression: 6 budget acceptance/recovery tests, 5 execution policy tests and 10 controller tests PASS. Covers completed overrun success/failure, incomplete overrun checkpointing, recovery without agent execution, truncated final-report recovery and non-double-counted reasoning metrics. Existing provider limits, dependencies and historical evidence preserved.
- Continue existing controller to next eligible task; token expenditure for these deterministic acceptance operations does not imply new AI token usage. Full OS/native/physical acceptance remains open.

## Actual repository budget-window recovery — 2026-12-02

- Verified write access at actual repository. Confirmed recorded controller/supervisor were not live before acquiring the existing controller lock. Recovered scenario-runtime-semantics via execution_policy.recover_window; cumulative ceiling permits continuation. Asserted task attempts/usage/policy_usage/report/session and global token counters unchanged. Preserved checkpoint .work/development/scenario-budget-window-recovery/checkpoint.json. No historical reset or duplicate supervisor.
- Reused the previous 18 successful recovery regressions; no source-policy change required. Reran all four mandatory Scenario acceptance commands: scenario-contracts, scenario-regression, native-scenario-runtime, native-qt all PASS. Logs/evidence .work/development/scenario-budget-window-recovery. Task remains IN_PROGRESS because passing checks alone cannot certify unimplemented scope. Resume existing plan with compact context/session and provider/safety limits intact.

## Scenario runtime semantics acceptance — 2026-12-02

**IMPLEMENTED** for `scenario-runtime-semantics`. The current checkout already contained the typed V3 compiler, guarded transitions, functions, scheduling and arbitration. This batch closed the consecutive-pulse activation gap in Python and generated C++ and exposed installed named sensor and actuator channels through the native SDK. The engine derives these channels from the same snapshot and resource expansion used for compilation. Studio edits continue through the PEE revision-checked Scenario command.

The sample is the unit of event delivery. Multiple injections of one event during a sample coalesce. A new matching pulse on the next sample starts an immediate rule again. A pulse coincident with an expiring timed hold can start the next activation. A continuous level times out and waits for clear. The host regression compares six samples against explicit register counts and active rules in both the simulator and compiled generated C++.

All commands below used `.venv/Scripts/python.exe -m unittest discover -s tests -p <file>`; Qt ran with `QT_QUICK_CONTROLS_STYLE=Basic`.

| Suite | Passed | Evidence |
| --- | ---: | --- |
| `test_scenario_extended.py` | 4 | Compound and legacy execution, XOR including missing readings |
| `test_project.py` | 4 | Project regression |
| `test_scenario_runtime_v3.py` | 8 | Typed arithmetic and functions, events and filters, state, timeouts, five arbitration policies and transactional C++ configuration |
| `test_native_qt.py` | 1 | Host Qt Workspace and PEE integration |
| `test_scenario_generated_timeline.py` | 1 | Generated CONFIG and sampler, ordered guarded transitions, external events, scheduled function output, clock rollover |
| `test_scenario_pulse_activation.py` | 1 | Adjacent pulses, coalescing, held level and expiry boundary in generated C++ and simulation |
| `test_native_scenario_timeline.py` | 1 | Native transition editing, persistence and revision-bound simulation |
| `test_native_scenario_channels.py` | 1 | Native signal and edge selection, canonical save and three consecutive named-channel events |
| `test_native_ipc.py` | 3 | IPC, revision conflict and invalid-input handling |
| `test_native_studio_sdk.py` | 3 | Shared SDK and real Qt controls |

Qt capture: `.work/native-qt/scenario-event-timeline.png`, SHA-256 `b8251a39f07459fc3acc8b1592bc09a21eceb4ad591d57a4d8f22de273aa1ad7`. The new native channel test checked the project revision and semantic hash on the returned simulation trace.

Generated ESP32 evidence used `engine.project.write_firmware` on `tests/scenario_timeline_fixture.py`'s project with the named button change-edge counter. Build command: `.venv/Scripts/python.exe -m platformio run -d %TEMP%/paranode-scenario-esp32-g8er7euv -e paos`. The first build could not lock the shared platform directory. A temporary private copy of the installed toolchain built successfully. Build log: `%TEMP%/paranode-scenario-esp32-g8er7euv/build-private-cache.log`. Static RAM 40,808 / 327,680 bytes, flash 307,969 / 1,310,720 bytes. Source identity `9c61287fad8234ca8be2b9175357564cceaee8dbdc0061b5d748aa7f0594487c`, CONFIG revision `2ad3bbaff5b4430e`. Binary: `%TEMP%/paranode-scenario-esp32-g8er7euv/.pio/build/paos/firmware.bin`, SHA-256 `c44247477238263e1ce2339dec84a89f4b2b1ef61cea42ccac59cb9adf991312`.

Physical acceptance, on-device runtime memory and Raspberry Pi ARM64 release gates remain **NOT_VERIFIED**.

## Build, debug and diagnostics checkpoint — 2026-12-03

**build-debug-diagnostics — IN_PROGRESS.** Native jobs run through PEE stdio and the Qt Studio SDK. The workspace lock gates recovery, stale revisions fail publication, and a cancelled compilation publishes no accepted result. The build reuses PlatformIO and the existing content-locked library cache. The existing migration service keeps its hardware verification and adds cancellation for compile and clean jobs.

Evidence is under `.work/development/build-debug-diagnostics`.

- `.venv/Scripts/python.exe -m unittest discover -s tests -p test_build_debug_adapters.py` passed five focused tests with the opt-in installed-tool build skipped in the baseline run. `build-debug-fast.log` records policy and argument rejection, bounded cancellation and timeout, live lock versus interrupted journal recovery, and SRZIP sample parsing. That parser fixture is software evidence.
- The same unittest command with `test_ide_modes.py` passed eight tests. `test_deployment.py` passed five, `test_native_ipc.py` passed three, `test_native_studio_sdk.py` passed three and `test_native_qt.py` passed one. Logs are `ide.log`, `deploy.log`, `ipc.log`, `sdk.log` and `qt.log`.
- `tool-matrix.json` contains actual native PEE version probes for PlatformIO, Xtensa GCC, board GDB, clang-format, CMake and Ninja. clangd, cppcheck and sigrok-cli failed discovery on this host. CMake and Ninja evidence is tool discovery. The first native build timed out while preparing packages. A second run reproduced a Windows GCC CreateProcess failure with a long private cache path. The opt-in logs preserve these outcomes.
- The successful opt-in command was `.venv/Scripts/python.exe -m unittest discover -s tests -p test_build_debug_adapters.py` with `PLATFORMIO_CORE_DIR=%TEMP%/pb6074`, `PLATFORMIO_PLATFORMS_DIR=%TEMP%/pb6074/platforms`, `PLATFORMIO_PACKAGES_DIR=%TEMP%/pb6074/packages`, `PAOS_FORMAT_DIAGNOSTICS=1`, LLVM's x64 bin on PATH and `PAOS_BUILD_DIAGNOSTICS_EVIDENCE=.work/development/build-debug-diagnostics/native-build-short-cache.json`. All six tests passed in 63.783 seconds. The command used a short private copy of installed packages. The separate `PAOS_OFFLINE=1` attempt against a historical seed failed preflight and does not establish offline isolation for this run.
- PlatformIO 6.1.18 compiled UPM revision 1. Static RAM was 40,016 of 327,680 bytes and flash was 295,389 of 1,310,720 bytes. The manifest `artifacts/6de4d946cf8847d79be9f767a302bd15.json` records source identity `d728c089610c0e5de4c390da3721d4dfca841811594b7f5a2309f621fc6cd394`. The firmware SHA-256 is `91e9b4f9805cc04f8d0ece07683a6c3c7c7f9abf1e69967d3cec2fa6ba98bb6d`. Board GDB found `setup()` at `0x400d370c` in the checked ELF. clang-format exited successfully and returned a formatted source preview. See `build-debug-short-cache.log` and `native-build-short-cache.json`.
- The prepared Arduino CLI DevKit profile, clangd and cppcheck check-mode adapters, GDB JTAG inspection and FX2/sigrok acquisition require further execution evidence. The remaining alternate firmware paths include ESP-IDF, AVR/ARM/RISC-V and CMake/Ninja/Make project adapters. SWD needs a compatible board, debug server and probe. Physical flash, acquisition, debug and Raspberry Pi ARM64 release gates remain **NOT_VERIFIED**.

## Digital Logic and FPGA checkpoint — 2026-12-03

**digital-logic-fpga — IN_PROGRESS.** A revisioned UPM graph now drives digital truth tables, positive-edge register evaluation and three generated HDL formats. The native Qt Studio provides a structured design editor, job controls, a VCD timing view and checked artifact export. PEE stores actual simulator results with the project revision and semantic hash, typed stimulus, source, testbench, raw VCD, tool identity, and SHA-256 hashes. The offline device target is iCE40UP5K SG48. See docs/digital-logic.md.

- `.venv/Scripts/python.exe -m unittest discover -s tests -p test_digital_logic.py` passed six tests, including a Qt launcher, save, truth-table and HDL export flow and preservation through the legacy save adapter.
- GHDL 6.1.0 produced the expected two-bit VHDL counter waveform and published a native job result with the originating revision and hash. Targeted command `.venv/Scripts/python.exe -m unittest discover -s tests -p test_hdl_adapters.py -k ghdl -v` passed. The official GHDL archive SHA-256 is `5994c672e7a20a0e04ce013eedf4aaab3357f6cb544c5424c0b29cd01dec56dd`.
- Existing focused regressions passed in `test_project_core.py` (4), `test_native_ipc.py` (3), `test_native_studio_sdk.py` (3), `test_native_qt.py` (1), `test_native_workspace_layout.py` (1) and `test_deployment.py` (5). Qt ran with the offscreen platform and Basic controls.
- FPGA deployment requires explicit confirmation, exact current revision, matching target and bitstream hash. Programming is blocked until a supported electrical board profile, unique live target identity and explicit flash readback are verified together. FPGA and Raspberry Pi ARM64 physical acceptance remain **NOT_VERIFIED**.

### Digital Logic and FPGA resumption — 2026-12-03

**digital-logic-fpga — BLOCKED on physical deployment.** Resumed from the timed-out worker's existing host artifacts. Native Qt now offers a read-only deployment check on the selected FPGA build. PEE scopes the result to the owning project and records the exact source revision, target, build ID and bitstream SHA-256. A later revision invalidates the check even if the semantic hash stays the same. A confirmed programming request fails closed when the board compatibility and flash readback contract are unavailable.

- `.venv/Scripts/python.exe -m unittest discover -s tests -p test_digital_logic.py` passed 6 tests with `QT_QPA_PLATFORM=offscreen` and `QT_QUICK_CONTROLS_STYLE=Basic`. The same discovery command with `test_native_studio_sdk.py` and `test_native_qt.py` passed 3 and 1 tests.
- `.venv/Scripts/python.exe -m unittest discover -s tests -p test_hdl_adapters.py -v` passed 8 tests with 1 skip after adding `%TEMP%/paos-hdl-host/ucrt64/bin` to PATH. Icarus ran both Verilog and SystemVerilog, GHDL ran VHDL-2008, Yosys produced the generic netlist, and Yosys/nextpnr/IceStorm produced an offline iCE40 bitstream. Verilator was unavailable. GTKWave launch remained unverified.
- The same discovery command with `test_fpga_deployment_preflight.py`, `test_pee.py`, and `test_native_ipc.py` passed 1, 5 and 3 tests. The new IPC regression verifies artifact binding, cross-project rejection, exact-revision invalidation, and refusal to program. A separate `.venv/Scripts/python.exe -` Qt smoke test through the real stdio worker built the counter, invoked **Check FPGA deployment**, and observed the blocker in the Studio. It also checked a wrong hash, a confirmed programming request, and invalidation on a workspace-only revision change.
- Prior raw VCDs with SHA-256 `5d37b4a2cc47023618939263c8ae8c7ba4e82eecf82ee6634176a879949b06bf` (Icarus) and `a9e3a0203fbe053571abe9cc1dc7f26e11e26d25a38b76ce0aed551315bee3f4` (GHDL) are under `%TEMP%/paos-hdl-host/evidence/{icarus,ghdl}/vcd`. The corresponding manifests provide source, testbench, stimulus and tool provenance. The native Qt run reproduced the prior 104,090-byte offline bitstream SHA-256 `a24a0028cc20ebcf899ed9037604ee23f77e9105f9c5d9bbdd531cd42cc9c48e`. Prior bitstream and manifest are under `%TEMP%/paos-hdl-host/evidence/ice40-up5k/`. Prior tool execution output and hashes are also recorded in `.work/development/runs/00039-digital-logic-fpga/events.jsonl`, items 77–79.
- `pnputil /enum-devices /connected` showed no identified FPGA programmer. Next action is to establish a verified electrical board profile, unique live board and programmer identity, and an explicit flash readback procedure before implementing and exercising a write path. FPGA and Raspberry Pi ARM64 physical acceptance remain **NOT_VERIFIED**.

### FPGA board and readback follow-up — 2026-12-03

**digital-logic-fpga — BLOCKED on physical deployment.** Documented the iCEBreaker v1.0e as a candidate for the existing iCE40UP5K SG48 target. `docs/digital-logic.md` records the onboard acceptance pin mapping, USB serial and board correlation, JEDEC check, erase-range backup and independent exact-length readback. The cited schematic and reference constraints support bench preparation. Board compatibility still requires live evidence.

- `pnputil /enum-devices /connected /ids` exited 0. Five USB instance entries were present and none matched `VID_0403`, `iCEBreaker`, `FT2232` or `FPGA`. The Windows CIM device query returned Access Denied. PnPUtil provided the read-only inventory without elevation.
- `%TEMP%/paos-hdl-host/ucrt64/bin/iceprog.exe --help` exited 0 and confirmed serial selection, interface selection, offset and exact-length readback. `Get-FileHash` returned SHA-256 `db42b46f97e6c7228a7d01347dd4f8d70065bb6847f1defebcbc941d87d196a1` for that executable. This is a host capability check.
- Next action is to connect and inspect a compatible board, verify electrical setup and correlate a uniquely enumerated USB serial with that board, then confirm JEDEC identity and repeatable flash reads before implementing and exercising the guarded write path. FPGA and Raspberry Pi ARM64 physical acceptance remain **NOT_VERIFIED**. Previous software checks remain recorded above.

## Display, GPS and local IoT checkpoint — 2026-12-03

**display-gps-iot — IN_PROGRESS.** Finished the previously interrupted LVGL host build and exercised the existing engines through native PEE stdio. Display Designer now supports adding and inspecting widgets, importing images, selecting LVGL settings and exercising button navigation in preview. The generated button edge handler runs independently of the 250 ms redraw throttle. GPS Studio can show offline project linework, evaluate circles and polygons, and invoke GeographicLib and PROJ. Map edits retain gpsd route history and capture provenance. MQTT provisioning validation checks authenticated TLS and explicit anonymous rejection. Project configuration and the provisioning result contain aliases and public settings.

- Set `PYTHONPATH=.work/development/display-gps-iot/deps`, `PAOS_TEST_MOSQUITTO` to `.work/development/display-gps-iot/mosquitto/ucrt64/bin/mosquitto.exe`, and added `%TEMP%/paos-hdl-host/ucrt64/bin` to PATH for broker dependencies. `.venv/Scripts/python.exe -m unittest discover -s tests -p <file> -v` passed `test_gps_polygon.py` (4, including GeographicLib and PROJ), `test_mqtt_integration.py` (3, including real TLS and outage recovery), and `test_display_lvgl.py` (2). The same command passed `test_gps_replay.py` (2), `test_gps_history.py` (1), `test_display_rich.py` (2), `test_pee.py` (5) and `test_native_ipc.py` (3).
- With `QT_QPA_PLATFORM=offscreen` and `QT_QUICK_CONTROLS_STYLE=Basic`, `test_native_studio_sdk.py` passed 3 tests and `test_native_display_gps_iot.py` passed 4. The latter exercises native widget creation/save/navigation and RGB565 conversion, a loopback gpsd protocol fixture with source filtering and revisioned history, a circle across the antimeridian and actual Mosquitto provisioning with both authenticated-only and anonymous listeners. Final rerun log for these and the three named suites: `%TEMP%/paranode-display-gps-iot-checks.log`.
- Regenerated the combined LVGL and polygon fixture using `engine.project.write_firmware`. `.venv/Scripts/python.exe -m platformio run -d %TEMP%/plvgl-2e68c -e paos -j 4` passed with preinstalled toolchain directories under `%TEMP%/pb6074` and the exact LVGL 9.2.2 archive vendored locally for this build. Archive SHA-256 `129b4e00e06639fa79d7e8a6cab3c1ecce2445b1a246652ccd34f22e7b17ad6f`. Build log `%TEMP%/paranode-lvgl-final-build.log`. Static RAM 111,000 / 327,680 bytes, flash 546,033 / 1,310,720 bytes. Source identity `00e15954dc6561abb2caaa33e07bf7eff78c82c998e9b18df96575f6ef3d733a`. Binary `%TEMP%/plvgl-2e68c/.pio/build/paos/firmware.bin`, SHA-256 `38391c47e256856323f04a97ab82d62c58acdd8da864c2c424049fd6b82eac5d`.

The host workflow is documented in `docs/display-gps-iot.md`. Broker account creation and credential rotation are operator actions. Device-side credential installation and live Linux gpsd daemon acceptance remain open. No controller was launched. Physical display, receiver, device and Raspberry Pi ARM64 acceptance remain **NOT_VERIFIED**.

## Engineering packages and security — 2026-12-03

**engineering-packages-security — IN_PROGRESS.** The Qt Module Store and local publisher CLI share the signed catalog used by native PEE. The operator enrolls package keys separately from OS and Scenario signers. SQLite transactions bind active roots and dependencies to one generation. Extension grants bind the project and signed envelope. Removing or replacing a package withdraws its grants. Queries and the optional fuel-limited Wasmtime worker receive only granted project fields. PEE records results against the source revision and semantic hash.

- Ran `.venv/Scripts/python -m unittest discover -s tests -p test_engineering_packages.py` with `PYTHONPATH=%TEMP%/paranode-engineering-packages-20261203/wasm`, containing Wasmtime 51.0.0. All six tests passed. Real signatures, source lock equality after offline export/import, target and integrity rejection, dependency conflicts, rollback, scoped grants, portable bytecode execution, denied imports and fuel exhaustion were exercised.
- Ran `.venv/Scripts/python -m unittest discover -s tests -p test_security_inventory.py`. Three tests passed. The same discovery command passed test_native_ipc.py (3) and test_native_qt.py (1, Qt offscreen with Basic controls).
- Ran `.venv/Scripts/python -m engine.security_inventory --data "$batchTemp/evidence-workspace" --cache "$batchTemp/advisories" --output "$batchTemp/host-inventory.json" --refresh --platformio-root "$env:TEMP/pb6074"` with `$batchTemp` set to `%TEMP%/paranode-engineering-packages-20261203`. Retained report at `docs/evidence/engineering-packages-security/host-inventory.json`. All 27 installed Python distributions returned exact-version PyPI advisory responses. Pip 21.2.3 had 14 advisory records, setuptools 57.4.0 had 9 and Starlette 0.46.2 had 14. These counts can include aliases. Four installed files differed from their RECORD hashes. The report names each file. All 32 entries had a license declaration, classifier or license file. The report hashes the actual five PlatformIO package trees. Their upstream vulnerability coverage is open.
- Ran `.venv/Scripts/python -m engine.package_sources --inrelease "$batchTemp/InRelease" --index "$batchTemp/Packages-arm64.xz" --keyring "$batchTemp/debian.gpg" --gpgv "C:/Program Files/Git/usr/bin/gpgv.exe" --arch arm64 --output docs/evidence/engineering-packages-security/debian-arm64.json`. gpgv verified three signatures including the pinned Debian 13 stable release key. The signed SHA-256 and length matched the ARM64 index. The resulting 15 candidate records include package versions, archive paths and checksums for the eight profile recipes. This evidence covers repository availability.
- Next acceptance work requires complete vendor payloads and dependency closures for the seven profiles beyond Core Engineering. Collect the installed native release filesystem and upstream advisory evidence, review the host findings and measure profile execution on the Pi. No installed ARM64 ParanodE root filesystem was present among the release artifacts. Physical acceptance remains **NOT_VERIFIED**.

## Engineering package media and upstream inventory ? 2026-12-03

**engineering-packages-security ? IN_PROGRESS.** The signed Debian 13.8 ARM64 index resolves all 15 binary roots together to 527 compatible binaries totaling 679,295,100 archive bytes. The publisher accounts for Essential, Pre-Depends, Depends, virtual providers, alternative/versioned relationships, Breaks and Conflicts. The native catalog accepts separately signed volumes within its existing size limits. A local operator can import the set transactionally, export a selected closure, and stage its verified files into a fresh directory. Staging never invokes a package maintainer script. Development evidence uses disposable signing keys and segregated scratch catalogs.

- Publisher dependencies were installed into `$batch/publisher` with `.venv/Scripts/python -m pip install --only-binary=:all: --target "$batch/publisher" python-debian==1.1.1 python-sat==1.9.dev25`. Here `$batch` is `$env:TEMP/paranode-engineering-packages-20261203`. Set PYTHONPATH to that publisher directory for Debian preparation. Shared CLI arguments for the two Debian commands below were `--arch arm64 --inrelease "$batch/InRelease" --index "$batch/Packages-arm64.xz" --keyring "$batch/debian.gpg" --gpgv "C:/Program Files/Git/usr/bin/gpgv.exe" --cache "$batch/debs"`.
- Ran `.venv/Scripts/python -m engine.debian_profiles` with those arguments, `--fetch --output "$batch/arm64-closure.json"`. A mirror read timed out for libclang1-19. Verified downloads survive retry. At this checkpoint the content-addressed cache contained 501 completed archives. The complete **dependency plan** is `docs/evidence/engineering-packages-security/arm64-dependency-plan.json`.
- Ran `.venv/Scripts/python -m engine.profile_media` with the shared arguments and `--profile iot-engineering --key <temporary-test-key> --version 13.8.2 --output "$batch/iot-arm64-media"`. Ran `.venv/Scripts/python -m engine.package_manager inspect-media "$batch/iot-arm64-media" --target linux-arm64 --public-key docs/evidence/engineering-packages-security/iot-review-public.pem`. Cross-target inspection imported and verified all four volumes, resolving Core and IoT Engineering with 93 Debian binaries (35,144,088 archive bytes). Volume hashes and signer are in `iot-arm64-media.json` in the same evidence directory. The earlier `--available-only --platformio-cache "$batch/platformio-media"` edition at `$batch/arm64-media-checkpoint` verified 18 volumes and withheld every incomplete profile. See `arm64-media-checkpoint.json`.
- `.venv/Scripts/python -m engine.platformio_archives --cache "$batch/platformio-media" --download-cache "$env:USERPROFILE/.platformio/.cache/downloads"` verified four architecture-independent archives. All three native compiler archive requests returned HTTP 403. The expected upstream hashes, versions and target declarations are in `platformio-arm64-archives.json`. The Embedded and Full Workstation profiles require those payloads and a verified target Python wheelhouse.
- Ran `.venv/Scripts/python -m engine.profile_inventory --lock "$batch/arm64-plan.json" --cache "$batch/debs" --available-only --refresh --advisory-snapshot "$batch/osv-source-versions.json" --output docs/evidence/engineering-packages-security/debian-archive-inventory.json`. The observed subset had 440 archive records, 440 copyright hashes and 440 exact-source-version advisory responses. The report lists omitted archives. A subsequent run used the supplemented response cache as more verified payloads arrived.
- `platformio-advisories.json` binds five observed host package trees to PyPI or commit-scoped OSV responses. esptool 4.5.1 returned GHSA-3f38-96qm-r3fw. The compiler source query covers its crosstool-NG recipe. Bundled tools and libraries still require individual coverage. In `host-record-review.json` both launcher script bodies matched upstream after the first line, and both installed Python sources behind the changed bytecode matched the hash-verified wheel. The prior advisory findings and bytecode differences remain recorded.
- `.venv/Scripts/python -m unittest discover -s tests -p <file> -v` passed test_engineering_packages.py (6), test_security_inventory.py (3), and test_profile_media.py (3), with PYTHONPATH containing `$batch/publisher` and `$batch/wasm`. The new regressions cover conflict and provider resolution, archive corruption, transactional rollback across volumes and verified staging.

Next action is to finish the verified archive cache, publish remaining complete closures with the same CLI and obtain the missing PlatformIO ARM64 payloads from an authorized source. Verify the installed target release inventory, offline installation, rollback and tool execution on Linux ARM64. Measure each profile on the Pi 3 B+. Physical acceptance remains **NOT_VERIFIED**.
The supplemented inventory finished with 440 verified archives, 440 resolved copyright hashes and 440 version-specific advisory responses. Of these, 180 returned advisory IDs. The last cache observation contained 501 of 527 Debian archives. The IoT edition remains the fully verified target profile publication from this run.
