# Architecture

PA OS is a local modular monolith. Angular edits the project model and reads declared connections, simulation results, build state, and live serial records from the loopback API. Project files and revision snapshots are persisted in SQLite. Device firmware runs independently after a verified deployment.

| Boundary | Input | Output |
| --- | --- | --- |
| Hardware registry | Bundled board and module profiles | Validated profile index and stable identifiers |
| Electrical validation and allocation | Project hardware selection, declared constraints, pinned connections | GPIO assignments, connections, estimated rail load, bill of materials, and deployment guards |
| Scenario compiler | Project rules and installed capabilities | Typed Scenario IR v1 or rule diagnostics indexed to the visual editor |
| Logical simulator | Typed plan, timestamped inputs, horizon | Sampled input changes, activated rules, and expected actuator commands |
| Firmware composer | Locked profiles, allocated GPIOs, typed plan | Generated source, PlatformIO configuration, topology and scenario revisions |
| Build and artifact store | Composed firmware and target toolchain | Real ESP32 images and a build manifest with SHA-256 checksums |
| Serial integration | Selected USB serial port | Deployment verification and physical-device telemetry |
| Debian Live packaging | Application bundle, host dependencies, and pinned firmware platform | Kiosk image build inputs |

The connection list is the input to the wiring diagram, report, and firmware pin constants. The compiler owns threshold ranges, comparison types, rule ordering, and timing limits. The simulator and firmware composer consume the same typed plan. Device telemetry enters exclusively through the serial integration.

Workspace layout is stored in the project and hashed separately. Topology identifies the package lock, GPIO assignments, platform, and runtime source. Scenario identifies the ordered execution plan with calibration. Firmware identity is the SHA-256 of the built binary. Visual moves never send a device command.

## Decisions

| ADR | Decision | Consequence |
| --- | --- | --- |
| 001 | Keep Angular, Python, and SQLite in one local application | Retains the previous USB integration and avoids a second host runtime. Move service responsibilities behind the existing contracts before reconsidering ASP.NET. |
| 002 | Retain Debian Live, greetd, Cage, and Chromium | Debian's firmware and USB integration fit this development stage. Buildroot and Alpine remain candidates once deployment toolchains and offline image size can be measured. |
| 003 | Retain the pinned PlatformIO + Arduino ESP32 adapter | Keeps previously compiled drivers usable and allows real cross-compilation now. ESP-IDF can be added as a separate composer and deployment target. |
| 004 | Keep schema-1 project files and add an optional package lock | Existing projects open. A changed locked package blocks build and deploy until the operator reviews and relocks it. |
| 005 | Run logical simulation in the core | The simulator can consume the same plan without a browser-specific implementation. Physical timing, ultrasonic physics, electrical conditions and radio propagation remain outside the model. |

## Storage and migrations

The original `projects` table keeps the current JSON document and modification timestamp. The additive migration creates `project_revisions` and its lookup index. When a legacy project is first changed, the previous document is captured alongside the new revision. Consecutive identical saves do not create duplicate revisions. Restoring from the UI clears wiring approvals and saves the restored document as the current project. History is available at `GET /api/projects/{id}/history`; responses include up to 30 latest snapshots.

Build binaries are written under `artifacts/<sha256>.bin`. A per-job manifest maps filenames to bytes and hashes and records the selected board, package lock, platform, and composition hash. The application verifies the downloaded app image against the manifest. Older UUID-addressed binary downloads still work. Package download caching remains PlatformIO's responsibility. Full build input cache and byte-for-byte reproducibility across hosts are not verified.

The most recent job record survives service restarts. An interrupted deployment is reported as failed because no runtime verification was recorded.

## Security boundary

The API binds to IPv4 loopback and checks the host and origin. Changing a board requires a deliberate deployment action and declared wiring approvals. These approvals are human attestations. They are not physical measurements, and compilation alone provides no deployment authorization. The firmware parser checks topology, input types, and capability bounds before committing configuration to NVS.

Only bundled driver code is included. There are no package install scripts, remote credentials, or cloud calls in the project workflow. A SHA-256 package lock detects drift and artifact corruption. It does not authenticate a publisher. Signed third-party packages, process sandboxing, encrypted device transport, secure-boot enrollment, and privilege separation require separate work.
