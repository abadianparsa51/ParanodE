# Implementation status and backlog

| Area | Implemented or verified | Remaining |
| --- | --- | --- |
| Foundation | Local Angular and Python workspace, SQLite projects and snapshots, profile SDK checks, versioned locks | Signed package ecosystem, sandboxed third-party installation, custom commercial board provisioning |
| Hardware intelligence | GPIO matching and manual locks, wiring diagram, rail estimate, wiring confirmations, report and BOM | Physical pin placement, multi-rail current models, bus/address sharing, breadboard editing and measured calibration |
| Scenario | Typed IR v1, visual rules, temporal priority and hold, logical simulation trace | Graph and block editing, state machines, variables, scheduling, assistant, and distributed scenarios |
| Firmware | Real PlatformIO build, selective bundled drivers, content-addressed image storage and downloadable build manifests | Full build cache, reproducible toolchain lock, full SBOM, ESP-IDF adapter, dependency and license audit |
| Deployment | USB serial build/upload/reset/verification implementation, exact runtime acknowledgment, NVS updates, and live serial monitor | Physical Proximity LED acceptance, per-device history, atomic rollback, richer diagnostics, OTA and device authentication |
| OS | Debian amd64 Live image recipe and Kiosk launcher | ISO build and boot evidence, installer/recovery, update and factory reset, security hardening, availability benchmarks |
| Reference projects | Proximity LED, Smart Radar and existing single-board templates | Energy Controller scheduling/override, Distributed Security, and Vehicle Telemetry acceptance projects |
| Workspace and documentation | Responsive English workspace, source and engineering JSON exports, acceptance protocol, development benchmarks, and CI workflow | Persian/RTL, theme and experience modes, wiring SVG/PDF export, documentation center, and hosted CI run |

Next acceptance gate is a physical Proximity LED run using a USB-connected ESP32 and an appropriate low-voltage circuit. Then verify the Debian ISO on a Linux build host, add device and deployment history, and expand the package and scenario contracts after measured acceptance. This sequence retains the current serial and build path while incrementally increasing supported hardware.
