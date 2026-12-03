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

## Native build, debug and analyzer jobs

The native Engineering window submits build and diagnostic jobs through the Studio SDK and PEE stdio IPC. Jobs use the saved UPM project revision and semantic hash. Hybrid and Expert requests also identify the exact saved draft revision. PlatformIO and existing package locks remain the firmware path for all supported boards. Native jobs use one worker per workspace and one PlatformIO compile job. The journal recovers a stopped worker as interrupted after checking its OS lock and uses a fresh build cache for the next run. Cancellation before publication stops the tool process and leaves no accepted build result. The legacy HTTP service also supports cancelling compile and clean jobs. Its validated deployment and serial verification flow remains separate.

| Native operation | Input and evidence |
| --- | --- |
| `build`, `clean` | Saved project revision and optional mode and draft revision. Build returns tool packages, compiler RAM and flash figures, composition hash, and checksums for firmware, bootloader, partitions and ELF symbols. |
| `arduino-build` | Generated ESP32 DevKit source, Arduino CLI and prepared ESP32 core 2.0.17. This profile needs a host build verification. |
| `clangd`, `cppcheck` | A composed C/C++ translation unit such as `src/main.cpp`. Both require the PlatformIO compilation database for that file. The result includes the analyzer exit code and extracted diagnostics. clangd is invoked in check mode. |
| `clang-format` | A composed C/C++ translation unit. Returns a bounded format preview. Saving edits uses the existing versioned draft path. |
| `toolCapabilities`, `tool-probe` | The matrix distinguishes tools found on the active host and implemented adapters. The probe executes a version command from the allowlist. |
| `debug-symbol` | An accepted native build artifact and C/C++ symbol. GDB loads a checked copy of the exact ELF linked to the saved revision. |
| `debug-inspect` | Confirmed wiring, accepted ELF, a loopback GDB server on the operator-configured `PAOS_DEBUG_PORT`, a readable address and 1–64 bytes. A Python-enabled compatible GDB checks the target text section before applying an optional hardware breakpoint or reading registers and memory. Debug may halt or resume the target. An interrupted connection may require intervention at the probe. |
| `instrument-scan`, `instrument-capture` | Attached FX2 analyzer, USB bus.address from the scan, supported sample rate and at most 200,000 samples. Capture requires confirming voltage limits, common ground and circuit wiring. The SRZIP capture contains measured samples. The result records the actual rate, count, eight-channel preview and edge counts. Optional UART, SPI or I2C decoder annotations are indexed by sample. |

Submit asynchronous operations with `jobStart` and an operation-specific `arguments` map. Poll `jobStatus` for the project, retrieve the accepted evidence with `jobResult`, and cancel a running build with `jobCancel`. Connected debug and acquisition require physical verification. The existing ESP32 profiles use JTAG. SWD and other toolchains require compatible profiles and executable verification.

Adapter references [PlatformIO compilation database](https://docs.platformio.org/en/latest/integration/compile_commands.html), [clangd compiler configuration](https://clangd.llvm.org/guides/system-headers), [Arduino CLI compile](https://arduino.github.io/arduino-cli/latest/commands/arduino-cli_compile/), [sigrok CLI](https://www.sigrok.org/wiki/Sigrok-cli), [SRZIP v2 format](https://sigrok.org/wiki/File_format:Sigrok/v2).
