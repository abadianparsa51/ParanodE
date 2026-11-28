# PA OS implementation status

## OS-03 in progress

- Added durable revision-checked language/experience/first-boot preferences, a peer-authenticated Unix system controller, real NetworkManager IPv4/Wi-Fi operations with failure rollback and no passwords in subprocess arguments, observed display mode trials with timeout/restart rollback and confirmed persistence, and guarded power requests. Core keeps its existing non-root/loopback/systemd restrictions. Display commands drop to the kiosk user.
- System Manager UI and mode-aware startup/navigation are implemented; System Manager now loads on demand. The Debian image includes the root-owned service, python3-dbus/wlr-randr and a persistence mapping for confirmed display state.
- Eleven focused Python tests and Angular (490.38 kB initial) passed. New HTTP/browser checks and existing System Manager regressions are pending. Real Linux Unix-peer/D-Bus/Cage/power/boot acceptance remains blocked by OS-02; no OS action has run on the Windows host.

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
