# Expert IDE

Open **Expert IDE** from a PA OS project to inspect the current generated firmware and work on separate source drafts.

## Generated sources

The inspector displays `src/main.cpp`, `platformio.ini`, `scenario.ir.json` and `packages.lock.json` from the same project validation and source composition used by PA OS builds. The generated ZIP contains the exact inspected text. Its composition SHA-256 matches the corresponding build manifest. Generate source again after changing the electronics or scenario.

## User drafts

Save the PA OS project before creating files. Save user files under `user/`. The editor accepts C, C++, headers, JSON and INI text. With each save, PA OS records the full file set as a new draft revision. Rename and delete appear as changes in the next revision. Select a saved revision to review its diff or recover its file set as a new revision. A concurrent save requires you to reload the current revision before saving your edits.

User drafts and their revision history live in the project database and are included in workspace backups. You can download the current draft separately as a ZIP. [Workspace recovery](storage.md)

## Build and deployment

Select No-Code, Hybrid or Expert. No-Code keeps the generated workflow. Hybrid adds saved C/C++ translation units and optional paosUserSetup()/paosUserLoop() hooks. Expert requires user/main.cpp with Arduino setup()/loop(); its scaffold calls paosBegin()/paosPoll() to keep hardware initialization, telemetry, serial configuration and verification running. Expert disables No-Code scenarios. Switching modes never deletes user files; Hybrid rejects an Expert user/main.cpp instead of silently ignoring it.

Save the project and source revision before compiling. Builds freeze that revision, use the protected board/PlatformIO configuration and record mode, project/source revision, composition hash and independent source identity. Clean uses the same source workspace. Real GCC errors/warnings include clickable file/line locations. JSON/INI drafts outside the dependency declaration are excluded from compilation and listed in the job log.

The public header paos-runtime.h provides paosValue(module), paosSet(module,value) and paosRelease(module). These helpers use registered channels and enforce finite, bounded and integer action values. Hybrid user overrides take precedence until released; Expert outputs are controlled by the user API. Direct Arduino code is user-authored behavior; declared wiring checks and these API bounds do not establish its physical electrical safety.

Flash saved source requires wiring approvals, a selected port and explicit review confirmation. PA OS compiles the frozen source, flashes it and requires matching SOURCE mode/identity, topology/scenario revisions and hardware identity before recording verification. Reset source runtime also checks device identity, acknowledgment and a changed boot token. Source changes require explicit build/flash; No-Code Apply and rollback do not overwrite a reported custom runtime. Missing/incorrect handshakes are failures, never inferred successes. Physical acceptance is recorded separately.

## Pinned libraries and recovery

Add owner/library and an exact semantic version in Pinned libraries. The saved user/dependencies.json contains a libraries array of name/version objects. URLs, version ranges and injected PlatformIO settings are rejected. PlatformIO resolves transitive packages once; PA OS records registry identities, versions and the full file-content lock. Host build scripts are rejected before compilation. Later builds verify and reuse the immutable tree; changing requests creates a distinct cache. Removing a dependency changes the saved declaration without deleting historical cached content.

Compile first to resolve a new dependency set. Clean/reset and source inspection use existing locks. Workspace backups preserve locked library content alongside draft history; restore verifies the archive and library content before reuse. Export generated ZIP in a custom mode includes the exact runtime/user files, header, PlatformIO configuration, library lock and vendored library tree for portable builds. Export saved extensions remains the separate raw draft/history workflow.
