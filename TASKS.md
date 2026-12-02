# PA OS persistent task ledger

Goal is active. Read this file and IMPLEMENTATION_STATUS.md at resume. Preserve existing code, artifacts, approvals, tests and architectural decisions. Complete the first IN_PROGRESS task, run its relevant checks, and record evidence before DONE.

Allowed states are TODO, IN_PROGRESS, DONE, FAILED and BLOCKED.

| ID | State | Deliverable / next action |
| --- | --- | --- |
| TRACK-01 | DONE | Persistent goal registered and task ledger established with resume checkpoints. |
| GPS-01 | DONE | Registry, UART settings, RMC/GGA parsing, six GPS Studio states. 64 Python tests, native parser, Chromium and DevKit build passed. |
| GPS-02 | DONE | Named GPS metrics/fix validity use IR/runtime/simulator/scenario selectors. Python, native parser, firmware and Chromium metric/RELEASE tests passed. Legacy speed preserved. |
| GPS-03 | DONE | Geofence settings/inside channel, fix acquired/lost channels, telemetry history/export. Native, Python, browser and firmware checks passed. Replay/movement-distance events tracked in GPS-04. |
| GPS-04 | DONE | Stored telemetry replay with playback/seek/speed and local path; sampled distance, moving/start/stop/interval channels. 80 Python tests, native GPS, Chromium replay and DevKit firmware passed. |
| GPS-03A | DONE | Structured GPS history retained in SQLite schema 3 (10,000 rows), topology-scoped export (1,000 rows), tested backup recovery and Chromium export with an empty real history. |
| DISPLAY-01 | DONE | Adafruit 358 ST7735R brightness, status color and sleep profile. Firmware build and control validation tests passed. |
| DISPLAY-02 | DONE | Text/metric drag widgets, positioning/color/scale/precision, saved screens, binding preview and generated ST7735 rendering. 71 Python tests, Chromium Designer and Smart GPS firmware build passed. |
| HW-01 | DONE | Debounced button and calibrated ADC1 potentiometer profiles, settings and reference template; tests and builds passed. |
| DISPLAY-03A | DONE | Named runtime screen action, bounded integer selection, simulation/RELEASE, all-screen firmware rendering and browser persistence passed. |
| DISPLAY-03B | DONE | Draggable icons, PNG/JPEG/WebP import, monochrome and RGB565 images, pixel preview, validation and static firmware rendering. 75 Python tests, browser and DevKit build passed. |
| DISPLAY-03 | DONE | Standard/bold/compact fonts, guarded fresh live preview, rectangle/line/ellipse/gauge widgets, blank/invert actions and SSD1306 Designer. 82 Python tests, native drawing, Chromium rich/legacy suites and dual-panel DevKit firmware passed. |
| HW-02A | DONE | Button press/release/short/long/double/click count, configurable timing, native test and combined firmware build passed. |
| HW-02 | DONE | Triple/held/latched button channels, guarded SPST/SPDT, PEC11R quadrature/push and dual-ADC1 joystick. Confirmed identity/revision/boot-token reset with output stop and recorded verification. 86 Python, native controls/reset, Chromium and combined DevKit firmware passed; physical acceptance remains external. |
| HW-03 | DONE | SSD1306 QT display, MAX17048 gauge, INA219 current/voltage/power and guarded ADC1 divider. Focused Python/native driver tests and combined DevKit firmware passed; evidence in .work/releases/v0.6/power-monitors. |
| HW-04 | BLOCKED | Deployable MH-CD42, battery and charging profiles require exact board revision, circuit and electrical specifications. |
| IDE-01 | DONE | Generated source inspection, protected drafts, syntax/search/tabs, revision history/diff/recovery, ZIP export. Backend and browser tests passed. |
| IDE-01A | DONE | Clean generated build reuses PlatformIO, no USB required, real clean and unit checks passed. |
| IDE-02 | DONE | Immutable Hybrid/Expert saved-source builds, GCC diagnostics/navigation, clean, explicit flash and source/identity/reboot verification; exact library requests with transitive content locks, offline reuse, backup and portable ZIP. 94 Python tests, native API, real builds/API and new/legacy Chromium passed. Physical flash/reset acceptance remains external. |
| OS-01 | DONE | Debian image preparation, supervised Core/kiosk, toolchain seed checks and BIOS/UEFI QEMU verification scripts; shell syntax checked. Actual boot is OS-02. |
| OS-02 | BLOCKED | Build/boot actual ISO and verify isolated offline Linux compilation and Live persistence. Host lacks Linux kernel/runner and configured CI remote. |
| OS-03 | IN_PROGRESS | First boot, editable network/display/language settings, power controls and experience modes. |
| OS-04 | TODO | SSD installer on disposable disks, repair, recovery, confirmed factory reset and recoverable signed updates. |
| OS-05 | TODO | Complete English/Persian translation and RTL persistence. |
| STORAGE-01 | DONE | WAL migration, atomic writes, single-workspace lock, health, ZIP backup and validated restore. Unit/HTTP/restart checks passed. |
| SECURITY-01 | DONE | Loopback API, image service restrictions and Ed25519 release integrity tools. Tests passed; deployment hardening tracked separately. |
| SECURITY-02 | TODO | Full SBOM/license/vulnerability inventory, update trust enrollment and failure recovery, cross-host build reproducibility. |
| WIRING-01 | DONE | Complete DevKit headers, reconnection/disconnection, catalog placement, rotation, undo/redo, SVG/PDF. Browser regression passed. |
| WIRING-02 | IN_PROGRESS | Verified canonical nets/breadboard conductors, ideal R/C/L/source ngspice analysis, native Circuit Studio and guarded supported net-to-GPIO firmware lowering. Physical resistor/protection models, manual bends/routing, rotation, multi-select and additional buses remain. |
| WIRING-03 | BLOCKED | CAM/S3 physical geometry needs validated exact board maps. Preserve existing logical views. |
| SCENARIO-01 | DONE | WHERE/THEN/RELEASE, Boolean groups, multiple actions, delays and legacy IR compatibility; regression tests passed. |
| SCENARIO-02 | IN_PROGRESS | Existing composition/runtime preserved; autonomous extended-semantics implementation active. Schedules, counters/variables/state, reusable subscenarios and complete node graph remain acceptance requirements. |
| PACKAGES-01 | TODO | Signed board/module packages, dependency solving, offline repository, publishers, sync, coexistence and sandboxed plugins. |
| DEVICE-01 | TODO | Safe actuator tests, device reset, calibrated diagnostics, device health, authenticated transport, OTA/rollback, MQTT/ESP-NOW and multi-board execution. |
| ACCEPT-01 | BLOCKED | Physical Proximity LED/GPS/display/battery acceptance and power-cycle evidence need actual connected boards and circuits. |
| PERF-01 | BLOCKED | ISO size, boot/idle resources and low-memory support require the booted image. Windows build timings are recorded separately. |
| REF-01 | TODO | Smart GPS Display, Battery-Powered Display, Analog Control Panel, Vehicle Telemetry, full Energy/Security projects and Custom Firmware reference. |

## Resume checkpoint

- Workspace relocated: D:/Parsa-File&Doc/ParanodE.OS-Applications/PA-OS. Resume verification: 107 Python tests passed; display rollback retry and stale-timer regressions covered.
- Next task OS-03: first boot, editable network/display/language, power controls and experience modes. IDE-02, HW-02, DISPLAY-03, GPS-04 and HW-03 completed.
- Latest verification: 94 Python tests; native bounded user API/control/reset/GPS/OLED harnesses; Angular (499.32 kB initial); new/legacy IDE Chromium; real Hybrid/Expert/library API builds, diagnostics, clean/export and backup recovery. Evidence under .work/releases/v0.6/ide-modes and prior task folders.
- Production workspace is .work, preview port 8765. The latest backend and bundle are running, and three saved projects were recovered. Use isolated PAOS_DATA directories for tests. Restart production only after checking no active build/deploy or serial session.
- Preserve hardware approval gates and acknowledged deployment. Source and hardware changes require matching runtime.
- Latest evidence and external limitations are in IMPLEMENTATION_STATUS.md. No ISO or physical acceptance is claimed.
