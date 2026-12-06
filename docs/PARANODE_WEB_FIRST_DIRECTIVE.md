# ParanodE OS
## Web-first Architecture Migration — Master Engineering Directive

### 1. Authority

This directive supersedes previous architectural requirements that mandate a Qt/QML-only, native-only, or non-browser-based user interface.

Preserve all previously approved engineering capabilities, product requirements, engineering workflows, and acceptance criteria unless explicitly superseded by this directive.

Do not restart the project from scratch.

### 2. Product Identity

- Product: ParanodE OS
- Developer: ICSCO
- Creator: Parsa Abadian
- Core: PEE — ParanodE Engineering Engine
- Category: Web-first Embedded Systems Development & Engineering Operating System

**One Project. One Model. One Engine. One OS.**

### 3. Architectural Definition

ParanodE shall provide a unified web-based engineering workspace backed by a centralized native engineering runtime, a composite Unified Project Model, and managed native engineering applications.

All user-facing interactions shall be accessible through the web workspace.

Native engineering computation, operating system services, hardware access, and third-party applications shall remain native where technically appropriate.

The browser shall never become the authoritative owner of engineering project state.

### 4. Repository Preservation

Use the existing ParanodE repository.

Before implementation:

- Inspect the complete repository and Git history.
- Identify the previous working web-based PA.OS implementation.
- Identify the existing PEE, UPM, firmware, KiCad, simulation, hardware and system services.
- Identify all Qt/QML dependencies.
- Preserve current implementation evidence, working functionality and project compatibility.
- Establish a recoverable native architecture baseline.
- Perform migration on the architecture/web-first branch.

Do not perform destructive Git operations.

Do not discard functioning native engineering components.

### 5. Web Engineering Workspace

Recover and extend the approved previous web-based workspace.

Use Angular and TypeScript as the proposed primary presentation technology, subject to repository verification.

Preserve the complete approved workspace design and all engineering studios.

Implement:

- Integrated desktop-style workspace
- Multi-window and tab management
- Project lifecycle management
- Autosave and close confirmation
- Dockable engineering panels
- Drag-and-drop engineering interfaces
- Canvas, SVG and WebGL rendering where appropriate
- Real-time engineering synchronization
- Native application windows
- Responsive remote access
- Offline local operation

All custom ParanodE user interfaces shall be web-first.

### 6. ParanodE Engineering Engine

Preserve and evolve the existing PEE implementation.

PEE shall be independent of Angular, Qt, QML and all presentation frameworks.

PEE shall remain responsible for:

- Project lifecycle
- Engineering commands
- Unified project state
- Validation
- Revision management
- Engineering identity
- Dependency tracking
- Artifact management
- Conflict resolution
- Engineering events
- Native application sessions
- Simulation execution
- Firmware generation
- Compilation
- Hardware integration
- Deployment

No presentation layer may bypass PEE to modify authoritative project state.

### 7. Composite Unified Project Model

Implement or evolve UPM as a composite, version-controlled engineering model.

UPM shall manage:

- Project identity
- Hardware definitions
- Components and stable identifiers
- Pins and electrical connections
- Electrical networks
- Wiring
- Schematics
- PCB references
- Scenarios
- Simulation configurations
- Firmware configurations
- Display definitions
- GPS configurations
- Deployment configurations
- Managed native artifacts

Preserve specialized native file formats.

Do not require complete serialization of all KiCad internal PCB geometry into a generic JSON model.

The authoritative project revision shall identify the exact accepted versions of all associated artifacts.

### 8. Mandatory Engineering Invariants

Enforce these requirements at implementation level:

1. Single Source of Truth
2. Project Revision
3. Native Adapter Contract
4. Import Validation
5. Conflict Detection
6. Artifact Management
7. Event Bus
8. Process Isolation
9. Atomic Commit
10. Stable Engineering Identity
11. Dependency Tracking
12. Tool Version Management

Every engineering mutation must pass through PEE.

Reject incompatible or stale revisions.

Never silently overwrite conflicting engineering changes.

Preserve complete project recovery and rollback.

### 9. Engineering Gateway

Provide a unified engineering communication gateway.

Implement:

- REST API
- WebSocket event channels
- Authentication
- Project authorization
- Revision-bound engineering commands
- Job management
- Session management
- Cancellation
- Error propagation
- Native streaming authorization

Reuse and extend existing interfaces where possible.

### 10. Native Application Streaming

Implement real native application streaming within the web workspace.

Preferred initial implementation:

- noVNC
- websockify
- Isolated virtual X11 display
- Xvnc or Xvfb with a compatible VNC server
- Managed window environment
- Authenticated streaming gateway

The streaming infrastructure must be replaceable without modifying PEE or UPM.

Native applications must execute as real Linux processes.

Do not simulate native applications using screenshots, mock interfaces or static previews.

Provide:

- Session creation
- Session isolation
- Keyboard and mouse interaction
- Dynamic display resizing
- Native dialog handling
- Reconnection
- Crash recovery
- Graceful shutdown
- Authorized file exchange
- Revision-bound working directories

Do not expose unrestricted VNC ports or arbitrary process execution to browsers.

Separate presentation streaming from engineering data integration.

### 11. KiCad Engineering Integration

Preserve KiCad within the operating system.

Implement a dedicated KiCad Adapter.

Support real native KiCad applications through browser-integrated streaming.

Integrate:

- Schematic Editor
- PCB Editor
- Footprint management
- Symbol libraries
- PCB layer management
- Routing
- Electrical Rules Check
- Design Rules Check
- Netlist generation
- BOM export
- Gerber export
- Drill files
- Supported 3D visualization

Use the installed KiCad version's supported IPC API, official bindings, CLI capabilities and native document formats.

Determine capabilities through actual version inspection.

Do not assume unsupported APIs exist.

Do not rewrite the complete KiCad editor in Angular.

Native sessions shall operate on isolated working copies of accepted project revisions.

Import changes through PEE validation and conflict detection.

Preserve native document fidelity.

Reject unsupported mappings rather than silently dropping engineering data.

### 12. Native Simulation Engine

Implement real circuit simulation through ngspice.

Use the native shared library interface inside an isolated simulation worker.

Implement:

- UPM-derived SPICE netlists
- Component simulation models
- DC analysis
- AC analysis
- Transient analysis
- Parameter sweeps
- Voltage and current probes
- Result streaming
- Cancellation
- Engineering reports
- Revision-bound simulation artifacts

Render simulation controls and results through the web workspace.

Keep circuit simulation, scenario execution and microcontroller simulation as distinct but coordinated engineering domains.

Never represent mathematical mockups as real simulator execution.

### 13. Native Engineering Adapter Framework

Define a standardized adapter architecture for:

- KiCad
- ngspice
- PlatformIO
- GCC
- esptool
- Serial communication
- USB
- GPIO
- Hardware discovery
- Linux system services

Adapters must not directly modify authoritative project state.

All results and proposed engineering changes shall be returned to PEE.

### 14. Engineering Studio Preservation

Preserve and complete all previously approved studios, stores, engineering tools and system-management capabilities.

Every studio shall consume the same authoritative project context.

Do not maintain disconnected project models.

Changes in one studio must propagate to affected studios through PEE events.

Invalidate dependent engineering results when relevant project inputs change.

### 15. Operating System Integration

Maintain ParanodE as an independently installable Linux-based engineering operating system.

Provide:

- Native engineering services
- Integrated web workspace
- Local browser desktop mode
- Remote browser access
- Headless operation
- Native application streaming
- Offline runtime
- Automatic service initialization
- Project persistence
- System diagnostics
- Recovery services
- Approved ParanodE branding

The web workspace shall be the primary user-facing environment.

### 16. Development Hardware Policy

Remove Raspberry Pi 3 B+ resource constraints from the initial engineering implementation and feature acceptance baseline.

Do not remove, simplify or disable engineering capabilities solely to meet historical RAM, CPU or image-size targets.

Use an adequately provisioned Linux development environment.

Preserve architectural portability.

Evaluate constrained hardware compatibility and performance optimization separately after functional acceptance.

### 17. Migration Safety

Do not delete the existing Qt/QML workspace until equivalent web functionality has passed integrated acceptance.

Reuse functioning engineering services, adapters, project models, tests and build infrastructure.

Do not introduce a second authoritative project engine.

Do not create duplicate UPM implementations.

Do not perform unnecessary repository restructuring.

### 18. Mandatory Acceptance Scenario

Create and execute a real integrated engineering project demonstrating:

1. Project creation through the web workspace.
2. Hardware and component selection.
3. Electrical and wiring design.
4. Generation of managed KiCad documents.
5. Opening real KiCad inside the browser.
6. Interactive PCB editing.
7. Native document save and import.
8. Electrical and design-rule validation.
9. Revision-controlled commit.
10. Real ngspice circuit simulation.
11. Scenario engineering.
12. Real firmware compilation.
13. Firmware deployment to supported physical hardware.
14. Serial monitoring.
15. Cross-studio synchronization.
16. Project shutdown and restoration.
17. Conflict rejection and recovery.
18. Native application crash isolation.

Use physical hardware evidence wherever required.

Mark unavailable physical tests as BLOCKED, never PASS.

### 19. Development Execution Control

Execute implementation through phases P00–P14.

Maintain persistent development checkpoints, phase evidence, test results and continuation instructions.

At the end of each phase:

- Run relevant tests.
- Record implementation changes.
- Record failures and blockers.
- Update the authoritative development status.
- Create a recoverable checkpoint.
- Identify the exact next engineering task.

Reuse existing development-controller infrastructure where applicable.

Do not report completion based solely on documentation, mockups or unit tests.

### 20. Final Delivery

Deliver a bootable, installable ParanodE OS image containing the real integrated web-first engineering workspace.

Include:

- Installation guide
- Architecture documentation
- Engineering adapter documentation
- Test evidence
- Physical acceptance evidence
- Checksums
- Known limitations
- Recovery instructions
- Complete reproducible build instructions

Completion requires real engineering functionality, not merely a visually complete interface.

**One Project. One Model. One Engine. One OS.**