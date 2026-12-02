# Mandatory native architecture and design audit

The authoritative reference is http://localhost:4173/ and sibling `../ParanodE-UI-UX`. Source and server were reachable on 2026-12-02. Preserved once under `design/reference`: full 84-file source/assets/screenshot ZIP, SHA256 inventory, existing reference screenshots, served HTML and extracted design tokens. Existing screenshots are reference artifacts, not new native screenshots.

The approved identity, lime #b5ff00, background #080808, panel #111310, line #2b3028, muted #8c9586, typography, launcher, desktop/window lifecycle, Studio panels, canvas/grid, inspectors, icons, dialogs, menus and drag interactions must be reproduced through shared Qt/QML components. No independent redesign is authorized. All 30 Studios must share native design tokens/components and PEE/UPM bindings. The preserved HTML/JS is migration reference only.

| Requirement | Status | Concrete evidence / missing acceptance |
| --- | --- | --- |
| Direct ARM64 boot | BLOCKED | No target boot evidence. `os/build-image.sh` currently requests amd64, not ARM64. |
| Native Qt/QML desktop | PARTIAL | Actual host Qt/QML shell in `native/qml`, QProcess SDK/PEE controls and graphical test; full design/Studio/target acceptance pending. |
| Preserve original design | PARTIAL | Reference source/screenshots/tokens preserved; web window migration exists. Native visual/layout/interaction comparisons absent. |
| All 30 integrated Studios | PARTIAL | Existing web engineering workflows and native-engine adapters; no accepted 30-Studio Qt/QML integration. |
| One UPM | VERIFIED | `engine/project_core.py`, schema/revisions/transactional repository; `tests/test_project_core.py` and cross-Studio HTTP tests. Verification is model implementation, not target boot. |
| One PEE | VERIFIED | `engine/pee.py` command/result boundary reused by existing workflows; focused PEE and HTTP tests passed. |
| Shared native Studio SDK | PARTIAL | `native/studio_sdk.py` binds real Qt controls to independent PEE stdio IPC; full Studio contract coverage pending. |
| Real engines/hardware interfaces | PARTIAL | Actual ngspice/KiCad execution and firmware generation/compiler evidence; full engine integration and physical acceptance incomplete. |
| Browser/server-free desktop | PARTIAL | Actual `python -m native.app` host launch starts PEE stdio process without HTTP/browser. Target runtime/OS acceptance pending. |
| Bootable/installable OS image | BLOCKED | Existing live-build script is amd64 migration infrastructure; no accepted ARM64 image, installation or signed release evidence. |
| 1 GB RAM / 32 GB target | BLOCKED | No booted target measurements. Desktop tests and ESP32 RAM figures do not establish OS resource compliance. |

Mandatory release gates are enumerated in `tools/native_release_gates.py`. Controller batch completion cannot announce release acceptance without all eleven evidence-backed gates. Evidence entries require VERIFIED, an actual verification command and hash-matching local artifacts. Missing evidence fails closed. Artifacts/commands require reviewer assessment; hashes alone do not prove semantic acceptance.

Required native acceptance includes reference/native screenshots, visual regression and layout comparisons, interactions/window management, functional engineering controls through PEE/UPM, direct target boot/install, browser-free process/dependency inspection and measured target resources. Until actually executed these gates remain NOT_VERIFIED. Preserve all working engines, data, existing checkpoints and migration tests. Continue the existing roadmap; do not spawn another controller or treat web test success as final desktop acceptance.
