این بار باید یک **Master Implementation Prompt** برای توسعه کامل ParanodE OS داشته باشیم؛ نه مجموعه‌ای از پرامپت‌های جداگانه برای نصب ابزارها.

در این پرامپت، هدف نهایی ساخت یک پلتفرم مهندسی یکپارچه است که تمام مراحل طراحی سخت‌افزار، طراحی مدار، برنامه‌نویسی بصری، شبیه‌سازی، طراحی PCB، تولید Firmware، کامپایل، استقرار و عیب‌یابی را از طریق یک مدل مرکزی مدیریت کند.

## **۱. ابزارهایی که باید به ParanodE اضافه شوند**

این ابزارها علاوه بر قابلیت‌های داخلی ParanodE هستند و باید از طریق Adapter به هسته مهندسی متصل شوند.

| ابزار              | کاربرد                                    | زیرسیستم مقصد        |
| ------------------ | ----------------------------------------- | -------------------- |
| KiCad              | طراحی شماتیک و PCB                        | PCB Studio           |
| ngspice            | تحلیل الکتریکی مدار                       | Circuit Engine       |
| libngspice         | اتصال برنامه‌نویسی به موتور SPICE         | Simulation Engine    |
| PlatformIO Core    | مدیریت برد، کتابخانه و Build              | Build Engine         |
| Arduino CLI        | پشتیبانی از اکوسیستم Arduino              | Firmware Engine      |
| ESP-IDF            | توسعه تخصصی ESP32                         | Firmware Engine      |
| GCC                | کامپایل C/C++                             | Build Engine         |
| CMake              | مدیریت فرایند ساخت                        | Build Engine         |
| Ninja              | اجرای فرایند Build                        | Build Engine         |
| esptool            | پروگرام خانواده ESP32                     | Deployment Engine    |
| AVRDUDE            | پروگرام میکروکنترلرهای AVR                | Deployment Engine    |
| OpenOCD            | عیب‌یابی و پروگرام سخت‌افزار              | Debug Studio         |
| GDB                | عیب‌یابی Firmware                         | Debug Studio         |
| pyOCD              | پروگرام و Debug بردهای ARM سازگار         | Deployment Engine    |
| Renode             | شبیه‌سازی سیستم‌های Embedded پشتیبانی‌شده | Simulation Studio    |
| QEMU               | شبیه‌سازی معماری‌های پشتیبانی‌شده         | Simulation Studio    |
| Verilator          | شبیه‌سازی منطق دیجیتال                    | Digital Logic Studio |
| Icarus Verilog     | شبیه‌سازی HDL                             | Digital Logic Studio |
| Yosys              | سنتز مدارهای دیجیتال                      | Digital Logic Studio |
| GTKWave            | تحلیل شکل موج دیجیتال                     | Logic Analyzer       |
| sigrok / libsigrok | ارتباط با ابزارهای اندازه‌گیری سازگار     | Diagnostic Engine    |
| PulseView          | تحلیل سیگنال سخت‌افزاری                   | Logic Analyzer       |
| LVGL               | طراحی رابط گرافیکی Embedded               | Display Studio       |
| Blockly            | زیرساخت برنامه‌نویسی بصری                 | Scenario Studio      |
| clangd             | تکمیل و تحلیل کد                          | IDE                  |
| cppcheck           | تحلیل ایستای کد                           | Validation Engine    |
| clang-format       | استانداردسازی کد                          | IDE                  |
| Mosquitto          | ارتباط MQTT                               | IoT Studio           |
| SQLite             | ذخیره‌سازی محلی                           | Project Core         |
| Git                | نسخه‌بندی پروژه‌ها                        | Project Manager      |
| gpsd               | دریافت GPS از دستگاه‌های سازگار           | GPS Studio           |
| GeographicLib      | محاسبات جغرافیایی                         | GPS Engine           |
| FreeCAD            | طراحی مکانیکی و محفظه محصول               | Mechanical Studio    |
| OpenSCAD           | طراحی پارامتریک قطعات مکانیکی             | Mechanical Studio    |
| OpenPnP            | ارتباط با فرایند مونتاژ PCB سازگار        | Manufacturing Studio |

نصب همه این ابزارها به‌صورت هم‌زمان روی سخت‌افزار یک گیگابایتی مناسب نیست. بنابراین باید یک **Engineering Package Manager** اختصاصی داشته باشیم که ابزارها را بر اساس نیاز پروژه نصب، فعال، مدیریت و به‌روزرسانی کند.

## **۲. پرامپت جامع پیاده‌سازی ParanodE OS**

این پرامپت را به‌عنوان دستور اصلی توسعه به Codex بده. تمام معماری قبلی، رابط کاربری جدید، موتورهای مهندسی، ابزارهای خارجی، الزامات سیستم‌عامل و معیارهای پذیرش در آن لحاظ شده‌اند.

# PARANODE OS — MASTER IMPLEMENTATION DIRECTIVE

## 1. Product Identity

**Product:** ParanodE OS\
**Category:** Embedded Systems Development & Engineering Operating System\
**Developer:** ICSCO\
**Core Engine:** PEE — ParanodE Engineering Engine

**One Project. One Model. One Engine.**

Design. Validate. Simulate. Build. Deploy.

ParanodE must NOT become a Linux distribution containing independent engineering applications. It must become a unified engineering platform where the operating system provides the execution infrastructure.

Implement the complete system, not merely an architecture proposal, installation script, UI prototype, or collection of application launchers.

## 2. Existing Project Integration

Audit the complete existing PA.OS / ParanodE codebase and the new ParanodE-UI-UX project.

- Preserve existing functional capabilities.
- Replace the legacy frontend with the new ParanodE Workspace.
- Preserve the new visual identity, window manager, Studios, drag-and-drop interactions and engineering views.
- Connect every functional UI control to real engineering operations.
- Remove duplicated application logic and incompatible project models.
- Preserve projects, databases, firmware, drivers, configurations and user data.
- Implement lossless schema migrations.
- Back up existing implementations before modifying them.
- Refactor incrementally instead of performing destructive rewrites.

## 3. Mandatory Architecture

Implement a resource-efficient Modular Monolith using:

- Clean Architecture
- Domain-Driven Design
- Ports and Adapters
- Command and Query separation
- Domain Events
- Dependency Injection
- Repository Pattern
- Strategy Pattern
- State Machines
- Observer Pattern
- Command-based Undo/Redo

Keep engineering logic independent of the UI, operating system and external tools.

All semantic project changes must pass through Project Core.

## 4. ParanodE Engineering Engine

Implement and integrate the following subsystems:

| Engine                 | Responsibility                                |
| ---------------------- | --------------------------------------------- |
| Project Core           | Authoritative project lifecycle               |
| Hardware Engine        | Boards, components and pin capabilities       |
| Circuit Engine         | Electrical connectivity and circuit analysis  |
| Validation Engine      | Electrical, logical and resource validation   |
| Scenario Engine        | Event-driven behavioral execution             |
| Simulation Engine      | Electrical and behavioral simulation          |
| Code Generation Engine | Model-to-source transformation                |
| Build Engine           | Compilation and artifact management           |
| Deployment Engine      | Firmware flashing and verification            |
| Runtime Engine         | Target-side execution semantics               |
| Diagnostic Engine      | Runtime and hardware diagnostics              |
| Timing Engine          | Scheduling, timers and concurrency            |
| Communication Engine   | Protocols and device communication            |
| Display Engine         | Embedded graphical interfaces                 |
| GPS Engine             | Positioning and geospatial operations         |
| Digital Logic Engine   | Logic gates, HDL and digital simulation       |
| PCB Engine             | Schematic and PCB integration                 |
| Power Engine           | Power budgets and energy analysis             |
| Component Registry     | Versioned hardware and behavioral definitions |
| Package Engine         | Engineering tools and dependency management   |
| Security Engine        | Trust, permissions and package verification   |

Implement real subsystem contracts, lifecycle management, error handling and automated tests.

## 5. Unified Project Model

Establish a single versioned, UI-independent, authoritative engineering model.

Include:

- Project metadata and revisions.
- Board definitions.
- Component instances with stable identifiers.
- Pin capabilities and electrical properties.
- Circuit nodes, nets and connectivity.
- Breadboard topology.
- Component behavioral models.
- Scenario graphs.
- Events, actions, conditions and state machines.
- Timers, scheduling and execution policies.
- Communication protocols.
- Display layouts.
- GPS data and geofences.
- PCB symbols and footprint mappings.
- Simulation configurations.
- Firmware generation settings.
- Build configurations.
- Deployment targets.
- Diagnostics and test definitions.
- External artifact references.

Separate semantic engineering data from visual Workspace state.

Implement schema validation, transactional updates, migrations, revision history, backups, import/export and complete project restoration.

Every engineering result must reference its originating project revision.

## 6. Cross-Studio Synchronization

All Studios must operate on the same project model.

Implement commands, queries and domain events for:

- Component addition and removal.
- Pin assignment and reconnection.
- Board replacement.
- Circuit topology changes.
- Scenario modification.
- Simulation configuration.
- Firmware generation.
- PCB synchronization.
- Project restoration.

Changing wiring must update all relevant Studios and invalidate affected engineering artifacts.

Scenarios must reference stable component identifiers rather than hardcoded GPIO numbers.

Prevent lost updates, stale results and conflicting project mutations.

## 7. Hardware and Component Registry

Implement a versioned registry containing:

- Microcontroller boards.
- Sensors.
- Actuators.
- Displays.
- Communication modules.
- Integrated circuits.
- Resistors.
- Capacitors.
- Inductors.
- Diodes.
- LEDs.
- Transistors.
- MOSFETs.
- Relays.
- Switches.
- Encoders.
- Motors.
- Power supplies.
- Logic gates.
- Connectors.
- Breadboards.

Every supported component must define applicable:

- Pinout and pin capabilities.
- Operating voltage and current.
- Electrical limits.
- Signal types.
- Behavioral properties.
- Actions and events.
- Timing constraints.
- Simulation models.
- Firmware drivers.
- Schematic symbols.
- PCB footprints.
- Datasheet references.
- Compatibility requirements.

Clearly distinguish verified specifications, estimated values and unsupported behavior.

Prioritize existing ESP32 DevKit V1, ESP32-CAM and ESP32-S3 Super Mini hardware.

Extend support to compatible Arduino, AVR, STM32, RP2040, RP2350, nRF52 and RISC-V targets through verified board-specific adapters.

## 8. Wiring and Circuit Studio

Implement professional engineering capabilities:

- Schematic-style circuit design.
- Pin-to-pin wiring.
- Net-based electrical connectivity.
- Power and ground networks.
- Analog and digital signals.
- GPIO capability validation.
- PWM, ADC, DAC, UART, SPI, I2C, CAN and supported buses.
- Voltage compatibility checks.
- Current and power budget analysis.
- Pull-up and pull-down validation.
- Output contention detection.
- Short-circuit detection.
- Floating input detection.
- Pin reservation conflicts.
- Missing power connections.
- Board-specific electrical restrictions.

Support accurate undo/redo, drag-and-drop, selection, zoom, wire routing, labels and component properties.

Never claim that declared wiring validation proves physical wiring correctness.

## 9. Breadboard Studio

Implement synchronized educational and engineering breadboard views.

Include:

- Accurate terminal-strip connectivity.
- Power rail connectivity and rail breaks.
- DIP and module placement.
- Wire insertion and removal.
- Component orientation.
- Exact pin mapping.
- Electrical continuity.
- Highlighted electrical nets.
- Guided physical assembly.
- Interactive component placement.
- Real-time circuit validation.

Breadboard connectivity must be represented in the shared circuit graph, not merely drawn visually.

## 10. Scenario Studio

Implement a complete visual behavioral programming environment.

Support:

- WHERE / THEN / RELEASE.
- Independent scenario blocks.
- EVENT and TIMER.
- Boolean expressions.
- Nested conditions.
- AND, OR, NOT and XOR.
- State machines.
- Variables and parameters.
- Arithmetic operations.
- Signal comparisons.
- Event subscriptions.
- Edge detection.
- Debouncing.
- Hysteresis.
- Timeouts.
- Scheduling.
- Non-blocking delays.
- Parallel scenarios.
- Priorities.
- Resource arbitration.
- Reusable functions.
- Conflict resolution.

Use a typed intermediate representation for behavioral execution and firmware generation.

Integrate Blockly where appropriate without replacing the existing ParanodE Scenario Studio design.

No independent or incompatible behavioral models.

## 11. Simulation Studio

Implement multiple explicit simulation levels:

- Behavioral simulation.
- Digital logic simulation.
- Electrical circuit simulation.
- Supported microcontroller emulation.
- Firmware-in-the-loop.
- Hardware-in-the-loop.

Integrate:

- ngspice.
- libngspice.
- Renode.
- QEMU.
- Verilator.
- Icarus Verilog.
- GTKWave.

Use each tool only for verified supported capabilities.

Support virtual sensors, actuators, timers, event injection, adjustable environmental inputs, simulation clocks, execution traces, breakpoints, signal charts and result export.

Implement deterministic execution where applicable.

Ensure shared behavioral semantics between Scenario Engine, Simulation Engine and generated firmware.

Never substitute mock results for unsupported electrical or hardware simulation.

## 12. PCB Studio — Native KiCad Integration

Integrate native KiCad into ParanodE OS.

- Install compatible Debian ARM64 KiCad packages, symbols and footprints.
- Add schematic editor, PCB editor, ERC, DRC, BOM and Gerber export.
- Add optional 3D viewer and STEP export.
- Support component placement, board layers, routing and fabrication workflows.
- Integrate native windows with the ParanodE desktop launcher and supported window management.
- Clearly distinguish native GUI operations from browser-accessible operations.
- Build a validated Wiring Studio-to-KiCad adapter.
- Map exact component pins, symbols, footprints and electrical nets.
- Generate supported native KiCad project files.
- Implement controlled import and synchronization.
- Detect external project modifications and synchronization conflicts.
- Preserve PCB-specific geometry in versioned linked artifacts.
- Use supported kicad-cli commands for automated validation and exports.
- Use version-compatible KiCad APIs where available.
- Preserve required licensing and attribution.
- Keep large 3D libraries optional.
- Launch KiCad on demand.

Implement fabrication exports including supported Gerber, drill, BOM and placement files.

Do not silently change electrical connectivity or maintain a second authoritative circuit model.

## 13. Electrical Analysis and Power Studio

Integrate ngspice through a formal circuit simulation adapter.

Support applicable:

- DC operating point analysis.
- DC sweep.
- AC analysis.
- Transient analysis.
- Voltage measurements.
- Current measurements.
- Resistance analysis.
- RC and RL circuits.
- Diode and transistor models.
- MOSFET behavior.
- Analog circuit analysis.
- Power consumption estimation.
- Battery capacity estimation.
- Component power dissipation.
- Voltage regulator analysis.
- Waveform visualization.

Provide explicit SPICE model availability and simulation coverage.

Reject unsupported circuit conversions instead of inventing models or results.

## 14. Digital Logic and FPGA Studio

Implement a shared digital engineering environment.

Support:

- Logic gates.
- Truth tables.
- Boolean expressions.
- Combinational circuits.
- Sequential circuits.
- Flip-flops.
- Counters.
- Registers.
- Multiplexers.
- State machines.
- Clock signals.
- Timing diagrams.
- Verilog and supported SystemVerilog workflows.
- VHDL workflows through GHDL where supported.

Integrate:

- Verilator.
- Icarus Verilog.
- Yosys.
- GHDL.
- GTKWave.
- nextpnr for compatible FPGA targets.

Implement HDL generation, simulation, waveform inspection and supported synthesis workflows.

FPGA deployment must require verified target compatibility.

## 15. Embedded IDE

Implement a professional embedded development environment.

Include:

- No-Code mode.
- Hybrid mode.
- Expert mode.
- C/C++ source editor.
- Generated source inspection.
- Syntax highlighting.
- Autocomplete.
- Diagnostics.
- Symbol navigation.
- Library management.
- Project file explorer.
- Build configuration.
- Terminal.
- Serial monitor.
- Source export.
- Git integration.
- Diff and revision inspection.

Integrate:

- clangd.
- cppcheck.
- clang-format.
- Git.
- Existing CodeMirror infrastructure.

Preserve manual code through explicit extension points and protected source regions.

Do not silently overwrite expert-mode code during generation.

## 16. Firmware and Build Engine

Integrate:

- PlatformIO Core.
- Arduino CLI.
- ESP-IDF.
- GCC cross-compilers.
- CMake.
- Ninja.
- GNU Make.
- avr-gcc.
- arm-none-eabi-gcc.
- Supported RISC-V toolchains.

Implement:

- Model-to-source generation.
- Board-specific firmware templates.
- Driver selection.
- Dependency resolution.
- Build queues.
- Compilation.
- Build cancellation.
- Build logs.
- Incremental compilation.
- Firmware artifact management.
- Binary size analysis.
- Memory usage reporting.
- Reproducible build inputs.
- Offline builds after dependency preparation.
- Artifact integrity verification.

The generated firmware must operate independently of ParanodE OS unless the project explicitly requires an external service.

## 17. Deployment and Debug Studio

Integrate:

- esptool.
- AVRDUDE.
- OpenOCD.
- GDB.
- pyOCD.
- dfu-util.
- Compatible vendor deployment tools.

Implement:

- USB device discovery.
- Serial port management.
- Board identification.
- Exclusive port ownership.
- Firmware flashing.
- Flash verification.
- Bootloader handling.
- Reset operations.
- Serial monitoring.
- Deployment history.
- Debug sessions.
- Breakpoints.
- Register inspection.
- Memory inspection.
- Supported JTAG and SWD workflows.
- Hardware commissioning.

Handle disconnected devices, permission errors, busy ports, incompatible firmware and interrupted operations.

Require confirmation for destructive flash erasure.

## 18. Logic Analyzer and Diagnostics

Integrate:

- sigrok.
- libsigrok.
- PulseView.
- Supported protocol decoders.

Implement:

- Live signal acquisition from compatible hardware.
- Digital waveform visualization.
- UART, SPI and I2C decoding.
- Serial logs.
- Runtime telemetry.
- Event tracing.
- Timing analysis.
- Hardware communication diagnostics.
- Build and deployment diagnostics.
- System resource diagnostics.
- Engineering health reports.

Clearly differentiate measured signals, simulated signals and estimated values.

## 19. Display Designer

Integrate LVGL and supported embedded graphics libraries.

Implement:

- Drag-and-drop display composition.
- Widgets.
- Text.
- Images.
- Icons.
- Buttons.
- Indicators.
- Charts.
- Fonts.
- Themes.
- Display resolution configuration.
- Hardware display drivers.
- Data bindings to project properties.
- Event bindings.
- Interactive preview.
- Firmware generation.

Support existing ST7735 and other verified display controllers.

The display model must participate in the shared project lifecycle and firmware generation.

## 20. GPS and Geospatial Studio

Integrate:

- gpsd.
- GeographicLib.
- PROJ and lightweight geospatial libraries where appropriate.
- Supported offline map rendering.

Implement:

- GPS receiver configuration.
- NMEA parsing.
- Live position.
- Coordinate systems.
- Route recording.
- Route replay.
- Distance calculation.
- Speed and heading.
- Circular geofences.
- Polygon geofences.
- Entry and exit events.
- Offline geofence execution.
- GPS simulation.
- Location-based scenarios.

Support existing NEO-6M GPS modules.

Do not require internet access for coordinate processing or geofence execution.

## 21. Communication and IoT Studio

Integrate:

- Eclipse Mosquitto.
- MQTT client libraries.
- HTTP/HTTPS clients.
- WebSocket libraries.
- Bluetooth/BLE support.
- Supported Modbus libraries.
- Wi-Fi and Ethernet interfaces.

Implement:

- MQTT topic management.
- Publish and subscribe workflows.
- Device provisioning.
- Telemetry.
- Commands.
- Connection monitoring.
- Authentication.
- TLS configuration.
- Offline message queues.
- Reconnection policies.
- Protocol diagnostics.
- Device dashboards.
- Scenario-based network communication.

Avoid storing credentials in plaintext project exports.

## 22. Mechanical and Manufacturing Studio

Integrate optional:

- FreeCAD.
- OpenSCAD.
- OpenPnP.
- Compatible Gerber viewers.

Implement:

- PCB enclosure workflows.
- STEP import/export.
- Board dimension synchronization.
- Mounting-hole references.
- Mechanical clearance inspection.
- Parametric enclosure generation.
- STL export.
- BOM management.
- Manufacturing package generation.
- Assembly documentation.
- Supported pick-and-place workflows.

Heavy CAD applications must be optional or use an explicitly configured compatible engineering host.

Do not claim manufacturing machine compatibility without hardware verification.

## 23. Engineering Package Manager

Implement a native ParanodE package management layer over verified package sources.

Support:

- Board packages.
- Component packages.
- Driver packages.
- Firmware toolchains.
- External engineering engines.
- Scenario packages.
- Simulation models.
- Offline package bundles.

Every package must declare:

- Identifier and version.
- Architecture compatibility.
- Dependencies.
- Resource requirements.
- Supported capabilities.
- Installation status.
- License.
- Integrity hash.
- Source.
- Trust and signature information.

Implement installation, removal, updates, rollback, dependency checks and compatibility validation.

Do not install every engineering application by default.

Create installation profiles:

- Core Engineering.
- Embedded Development.
- PCB Engineering.
- Digital Logic.
- IoT Engineering.
- Mechanical Engineering.
- Advanced Simulation.
- Full Workstation.

Verify actual package availability for each target architecture.

## 24. Module and Scenario Marketplace

Implement an extensible local and optional online registry for:

- Components.
- Boards.
- Drivers.
- Scenarios.
- Project templates.
- Display templates.
- Simulation models.
- Engineering extensions.

Support signed packages, manifests, compatibility checks, versioning, local installation, import/export and safe rollback.

Require explicit permissions for executable extensions.

Core engineering workflows must remain available offline.

## 25. Operating System Integration

Maintain Debian ARM64 as the initial execution platform.

Preserve and complete:

- Desktop mode.
- Kiosk mode.
- Headless mode.
- Native application launching.
- Workspace window management.
- Network configuration.
- USB device permissions.
- Storage management.
- System settings.
- First-run setup.
- Project backup and restore.
- Recovery mode.
- Factory reset.
- Signed updates.
- Installation and boot workflows.

Do not expose unwanted platform branding in the ParanodE user interface.

Preserve legally required third-party notices and attribution.

The engineering engine must remain portable to supported development hosts.

## 26. Performance and Resource Management

Primary physical acceptance target:

- Raspberry Pi 3 Model B+.
- ARM64.
- 1 GB RAM.
- 32 GB microSD.
- Wi-Fi connectivity.
- No mandatory Ethernet.
- No mandatory internet dependency for prepared core workflows.

Implement:

- Lazy loading.
- On-demand external applications.
- Background job limits.
- Memory-aware scheduling.
- Process timeouts.
- Build concurrency limits.
- Resource monitoring.
- Optional heavy packages.
- Cache management.
- Temporary-file cleanup.
- Storage quota checks.
- Graceful operation cancellation.

Benchmark every engineering profile.

Heavy tools that cannot run reliably on the target must support a verified optional compatible host workflow or report BLOCKED.

Never misrepresent workstation-level capabilities as physically verified on the 1 GB target.

## 27. Security and Reliability

Implement:

- Least-privilege execution.
- Secure USB permissions.
- Input validation.
- Safe subprocess invocation.
- Package integrity verification.
- Signed releases.
- Credential protection.
- Dependency verification.
- Extension isolation.
- Safe project imports.
- Restricted filesystem access.
- Recovery from interrupted operations.
- Audit logs.
- Backup integrity checks.
- Transactional project updates.

Never expose unrestricted shell execution through browser-accessible APIs.

Keep local-only access as the default. Require explicit configuration, authentication and authorization for network access.

## 28. Mandatory Architecture Rules

- ARCH-001: One authoritative project model.
- ARCH-002: Cross-Studio synchronization.
- ARCH-003: Stable component references.
- ARCH-004: Shared behavioral semantics.
- ARCH-005: Critical validation blocks deployment.
- ARCH-006: Typed component contracts.
- ARCH-007: Board changes trigger revalidation.
- ARCH-008: UI-independent engineering engine.
- ARCH-009: Complete project recovery.
- ARCH-010: Offline core engineering.
- ARCH-011: Independently executable firmware.
- ARCH-012: External tools use adapters.
- ARCH-013: Project Core owns semantic mutations.
- ARCH-014: Versioned project revisions.
- ARCH-015: Backward-compatible migrations.
- ARCH-016: Revision-bound engineering artifacts.
- ARCH-017: Stale result invalidation.
- ARCH-018: Visual and semantic state separation.
- ARCH-019: External tools cannot own the authoritative model.
- ARCH-020: Independently testable engines.
- ARCH-021: Measured and simulated data separation.
- ARCH-022: Reproducible engineering inputs.
- ARCH-023: Explicit capability contracts.
- ARCH-024: Hardware resource awareness.
- ARCH-025: Unsupported operations fail explicitly.
- ARCH-026: No silent electrical changes.
- ARCH-027: No fabricated engineering results.
- ARCH-028: No destructive migrations.
- ARCH-029: No disconnected or decorative functional controls.
- ARCH-030: Every claimed capability requires acceptance evidence.

## 29. Implementation Order

Execute all phases in dependency order:

1. Repository audit and architecture gap analysis.
2. Backup, migration and compatibility strategy.
3. Unified Project Model and Project Core.
4. Hardware and Component Registry.
5. Circuit graph and electrical validation.
6. Cross-Studio synchronization.
7. New Workspace integration.
8. Scenario Engine and behavioral representation.
9. Simulation Engine.
10. Code Generation Engine.
11. Build and Deployment Engine.
12. Diagnostics and commissioning.
13. KiCad and ngspice integration.
14. Embedded IDE and debugging tools.
15. Digital Logic and FPGA integration.
16. Display, GPS and IoT integration.
17. Mechanical and Manufacturing integration.
18. Engineering Package Manager.
19. Marketplace and extension infrastructure.
20. Security, optimization and regression testing.
21. OS integration, image rebuilding and release signing.
22. Physical acceptance testing.

Continue implementation through all non-blocked phases.

Do not stop after producing a plan, architecture document or partial UI.

Persist progress and checkpoint each completed phase. Resume without reimplementing previously verified work.

## 30. Mandatory Acceptance Tests

Implement automated unit, integration, regression and end-to-end tests.

At minimum, verify:

- Create, save, reopen and restore complete projects.
- Migrate existing PA.OS projects without data loss.
- Synchronize Wiring Studio, Breadboard and Scenario Studio.
- Change board and revalidate the complete project.
- Change GPIO assignment without changing scenario semantics.
- Execute independent scenario blocks.
- Verify timing, release, priority and concurrency behavior.
- Simulate ESP32 with PIR and SG90 behavioral models.
- Validate missing power connections and electrical incompatibilities.
- Verify breadboard continuity.
- Generate equivalent firmware from scenario semantics.
- Compile real firmware for supported existing ESP32 boards.
- Flash physically connected supported hardware.
- Verify serial communication and commissioning.
- Export a valid KiCad schematic.
- Verify exact pin and net mappings.
- Detect external KiCad synchronization conflicts.
- Execute supported ERC and DRC operations.
- Generate valid fabrication artifacts from a completed PCB.
- Simulate verified electrical reference circuits using ngspice.
- Verify digital logic against known truth tables.
- Generate and inspect HDL waveforms.
- Verify display generation.
- Verify GPS polygon and circular geofence behavior.
- Verify local MQTT communication.
- Verify offline package installation.
- Verify cancellation and interrupted-job recovery.
- Verify package signatures and invalid-package rejection.
- Verify resource limits and graceful failure.
- Verify Desktop, Kiosk and Headless operation.
- Verify project backup and restoration.
- Verify the signed bootable OS image.
- Perform physical acceptance on the target hardware.

Hardware-dependent tests must remain BLOCKED when hardware is unavailable.

Do not mark simulated, mocked or merely compiled hardware operations as physically passed.

## 31. Required Deliverables

Produce:

- Complete integrated source code.
- Functional ParanodE Workspace.
- ParanodE Engineering Engine.
- Versioned Unified Project Model schema.
- Engineering adapter implementations.
- Component and board registries.
- Engineering Package Manager.
- Supported hardware matrix.
- Supported tool and capability matrix.
- Architecture documentation.
- API and adapter documentation.
- Migration documentation.
- Developer guide.
- User guide.
- Installation guide.
- Offline engineering guide.
- Security and licensing documentation.
- Automated test suites.
- Acceptance test reports.
- Resource benchmark reports.
- Software Bill of Materials.
- Signed ARM64 bootable OS image.
- SHA256 checksums.
- Release notes.
- Recovery documentation.

## 32. Execution Directive

Execute the complete implementation directly.

Do not merely describe how it could be implemented.

Use compatible and maintained external engineering tools. Verify versions, licenses, supported APIs, ARM64 compatibility and package availability before integration.

Keep all existing verified functionality operational.

Do not introduce unnecessary duplicate engines, servers, dependencies or authoritative models.

Implement actual engineering functionality before marking UI features complete.

Run tests continuously, fix failures and preserve evidence.

Where a genuine dependency or physical hardware limitation prevents completion, document the exact blocker and continue all independent work.

Report each capability as:

- PASS — verified with evidence.
- FAIL — implemented but acceptance failed.
- BLOCKED — prevented by a documented dependency.
- NOT IMPLEMENTED — missing actual functionality.

Never claim complete implementation without passing the required acceptance gates.

Minimize unnecessary token consumption, repeated repository scans, verbose explanations and redundant code generation.

Final output must include implementation status, changed files, test evidence, resource benchmarks, unresolved blockers and release artifact paths.

**ParanodE OS**

**One Project. One Model. One Engine.**

**Powered by ParanodE Engineering Engine.**

**Developed by ICSCO.**

## **۳. ساختار نهایی محصول**

# **ParanodE OS**

Embedded Systems Development & Engineering Operating System

Wiring

Breadboard

Scenario

Simulation

PCB

Power

Digital Logic

Embedded IDE

Debug

Logic Analyzer

Display

GPS

IoT

Mechanical

Manufacturing

Deploy

Package Manager

Marketplace

Engineering API · Commands · Queries · Events

# **PEE**

ParanodE Engineering Engine

**Unified Project Model**

Single Source of Truth

Project

Hardware

Circuit

Validation

Scenario

Simulation

CodeGen

Build

Deployment

Runtime

Diagnostics

Timing

Communication

Display

GPS

Digital Logic

PCB

Power

Registry

Packages

Security

External Engineering Adapters

KiCad

ngspice

PlatformIO

ESP-IDF

Arduino

GCC

OpenOCD

GDB

Renode

QEMU

Verilator

Yosys

LVGL

Blockly

sigrok

FreeCAD

OpenSCAD

Mosquitto

OpenPnP

Git

### **Operating System Infrastructure**

Linux · ARM64 · USB · Network · Security · Storage

**Physical Engineering Hardware**

MCU · FPGA · Sensors · Actuators · Instruments

One Project. One Model. One Engine.

Developed by ICSCO

## **۴. سیاست نصب ابزارها**

برای اینکه ParanodE بتواند هم روی سخت‌افزار فعلی و هم در آینده روی سخت‌افزارهای قدرتمندتر اجرا شود، این پروفایل‌ها در پرامپت در نظر گرفته شده‌اند.

| Engineering Profile    | ابزارهای اصلی             | وضعیت نصب           |
| ---------------------- | ------------------------- | ------------------- |
| Core Engineering       | PEE، SQLite، Registry     | پیش‌فرض             |
| Embedded Development   | PlatformIO، GCC، esptool  | پیش‌فرض             |
| PCB Engineering        | KiCad، ngspice            | انتخابی             |
| Digital Logic          | Verilator، Yosys، GTKWave | انتخابی             |
| Advanced Simulation    | Renode، QEMU              | انتخابی             |
| IoT Engineering        | MQTT، Mosquitto           | انتخابی             |
| Mechanical Engineering | FreeCAD، OpenSCAD         | انتخابی             |
| Full Workstation       | تمام ابزارهای سازگار      | سخت‌افزار قدرتمندتر |

این تفکیک ضروری است؛ برای مثال، خود KiCad حداقل یک گیگابایت RAM نیاز دارد و بیش از دو گیگابایت برای آن توصیه شده است.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://www.kicad.org\&sz=32)

KiCad

&#x20;همچنین پشتیبانی Renode از خانواده ESP32 در حال توسعه است و نباید شبیه‌سازی کامل تمام مدل‌های ESP32 را از پیش تضمین کنیم.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://antmicro.com\&sz=32)

antmicro.com



## **۵. معیار واقعی تکمیل ParanodE**

ParanodE زمانی به هدف معماری خود رسیده است که کاربر بتواند این چرخه را بدون بازتعریف دستی پروژه در ابزارهای مختلف طی کند:

1. **Design**

   انتخاب برد، قطعات و طراحی اتصالات
2. **Validate**

   اعتبارسنجی الکتریکی و منطقی
3. **Program**

   تعریف رفتار سیستم
4. **Simulate**

   شبیه‌سازی مدار و رفتار
5. **PCB**

   طراحی برد الکترونیکی اختصاصی
6. **Generate**

   تولید Firmware از مدل مشترک
7. **Build**

   کامپایل و اعتبارسنجی خروجی
8. **Deploy**

   پروگرام دستگاه واقعی
9. **Diagnose**

   اندازه‌گیری و عیب‌یابی
10. **Manufacture**

    آماده‌سازی فایل‌های تولید محصول

**این پرامپت از این لحظه می‌تواند مبنای اصلی توسعه ParanodE باشد.** ابزارهای جدیدی مانند FPGA Studio، Mechanical Studio، Manufacturing Studio و Power Studio پیشنهاد توسعه‌ای من هستند. سازگاری تک‌تک ابزارها با ARM64 و سخت‌افزار یک گیگابایتی هنوز تأیید عملی نشده و به همین دلیل، بررسی سازگاری و آزمون پذیرش واقعی را به‌عنوان الزامات اجباری در پرامپت قرار داده‌ام.