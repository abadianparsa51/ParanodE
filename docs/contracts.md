# Engineering contracts

## Board profile

A board profile in `engine/boards.json` declares a stable `id`, display `name`, chip, PlatformIO target `pio`, USB mode, flash/PSRAM description, generic rail current budget in mA, PWM channel count, a candidate pin map, and deterministic pin ordering. Each pin map entry is a capability array or an explanation for exclusion. A manually permitted pin is scoped by module and signal mode and requires its own operator confirmation. A board profile does not imply identification of a physically connected commercial board.

Machine-readable board, module, and IR contracts are under `engine/schemas`. The bundled profile loader additionally checks identity, the driver file contract, and capability ranges.

The DevKit V1 30-pin header is oriented from the component side with USB at the bottom. Confirm the markings on your board before wiring. [DOIT 30-pin board pinout drawing](https://www.circuitstate.com/wp-content/uploads/2022/12/ESP32-DevKit-V1-Pinout-r0.1-CIRCUITSTATE-Electronics.pdf)

The diagram uses the ordered headers and aliases in `engine/pinouts.json` independently of signal assignments. Electrical capabilities and exclusion reasons come from the board profile. A project can explicitly open a signal through its `disconnected` list. Open signals have no allocated GPIO and block deployment until reassigned. Reconnection checks the pin's capabilities and ownership and clears approvals when resolved wiring changes. Board rotation and module positions apply only to the diagram.

## Hardware module SDK

The package is a source directory under `engine/modules/<id>`. It contains `manifest.json` and `driver.inc`. The SDK check is `python -m engine.package_sdk`. The shipped package catalog is available offline, and users add these packages through Module Store. Installing arbitrary archives at runtime is not supported by this SDK.

| Manifest field | Contract |
| --- | --- |
| `id`, `version`, `name`, `description` | Directory identity, numeric MAJOR.MINOR.PATCH, and presentation metadata |
| `category`, `interface`, `icon` | Module Store grouping and rendering |
| `voltage`, `current`, `external` | Declared supply voltage, estimated mA, and external supply requirement |
| `board` | Required board ID or null |
| `signals` | Unique upper-case signal identifiers with GPIO mode and voltage |
| `mitigation`, `adapter`, `confirmationKey` | Signal-level wiring requirement, diagram annotation, and optional versioned approval identifier |
| `currentMa`, `rails`, `bom` | Additional GPIO current estimate, explicit power/ground nets, and component quantities |
| `metric`, `action` | Optional capability containing label, unit, inclusive range, and optional initial value |
| `metrics`, `actions` | Named channels using module.channel identities and the existing driver table. Integer actions are checked by the host and runtime parser. Display screen channels require a saved design and use its screen bounds. |
| `settings` | Named integer settings with label, allowed range or choices, default, and C++ constant |
| `reservedUart` | Exclusive UART resource usage. The current GPS profile uses UART1 and leaves the console UART alone. |
| `driver`, `headers`, `reservedPwm` | Bundled driver filename, optional framework headers, and optional exclusive initial PWM channels |

ADC assignments use the per-board ADC1 map and the existing exclusive GPIO allocator. Hardware setting overrides are stored in `hardwareSettings`, validated before firmware generation, and included in the topology revision. Setting changes also invalidate the corresponding electrical approvals. Defaults preserve the topology of projects that already use the same module and wiring.

The composer wraps each driver in its own namespace and provides its assigned pin constants. Supply `void init()` for every driver. A metric driver implements `float read()` and returns NaN for an unavailable sample. An actuator driver implements `void drive(bool enabled, float value)` and `float status()`. Initialise outputs inactive before changing GPIO direction. Validate the profile, add a compile scenario, then complete the physical acceptance checklist before labeling a module bench-tested.

## Scenario IR v1

The compiler emits `{schema, sample_ms, rules}`. Each rule has a one-based `visual_index`, a condition with sensor, comparison and float32 threshold, an action with actuator and float32 value, and `release_ms`. Supported comparisons are `lt` and `gte`. Rules are ordered by their visual index, and the first active rule controls an actuator. Sampling accepts 80–5000 ms, up to 16 rules and up to 600000 ms of hold time. The compiler validates capability types and ranges before lowering to the runtime schedule.

A held rule releases on the first sample at or after its hold time since the last match. Missing readings never match. Logical simulation starts with all commands off and applies input changes at the first applicable sampling tick. The physical firmware evaluates the same ordering and hold predicate using elapsed device time.

## Scenario IR v2

The project still uses schema 1. A rule can store a `composer` with a condition tree, an ordered list of actions, an execution mode, and a release policy. Editing a legacy rule's internal blocks creates this structure from its comparison, action, and inactivity delay. When an enabled rule has a composer, the compiler emits IR v2 for the complete scenario and lowers any legacy rules in that scenario to equivalent inactivity rules. An unedited legacy scenario keeps its original encoding.

The compiler lowers conditions to postfix tokens for `lt`, `gte`, `and`, `or`, and `not`. A missing reading is unknown. Negation preserves unknown, and an expression activates a rule only when it evaluates to true. Expressions are bounded to 15 tokens with at most five levels below the root.

An action starts on the first sample at or after its configured delay and remains eligible until release. Parallel delays are measured from rule activation. Sequential delays are measured from the previous action's scheduled start and accumulate. Each rule supports up to six actions. For a given actuator, the first eligible rule wins and the last eligible action within that rule wins.

Release can occur when WHERE stops matching, after inactivity, after a fixed duration, or when a separate stop condition matches. Fixed duration requires WHERE to clear before the rule can start again. A matching stop condition prevents activation until it clears. Scenarios, timing, and combined serial payloads are bounded before firmware generation.

## Firmware and serial protocol

USB serial runs at 115200 baud with newline-delimited ASCII records. The runtime topology identifies the board/package lock, allocated GPIOs, platform, and runtime source. The scenario revision identifies the lowered plan arguments. Neither identifier is a credential.

| Record | Direction and effect |
| --- | --- |
| `HELLO` | Host requests runtime identity |
| `READY <topology> <revision>` | Board reports the running configuration |
| `WHO` / `DEVICE <id>` | Optional v0.3 exchange for a stable chip identifier. Older runtimes can continue to use the original records. |
| `CONFIG <topology> <revision> <sample_ms> <count> …` | Host supplies up to 16 groups of sensor index, comparison bit, threshold, actuator index, action value, and hold ms |
| `CONFIG <topology> <revision> V2 <sample_ms> <count> …` | Host supplies postfix condition tokens, timed actions, release mode, duration, and optional postfix stop tokens for each rule. This encoding requires the v0.5 runtime. |
| Optional `CAL <count> <sensor-index> <offset> …` in CONFIG | Bounded sensor offsets are part of the acknowledged scenario revision. The simulator and firmware apply them to finite readings and clamp to the profile range. |
| `BENCH <topology> <revision> <nonce>` | Requests a 500 ms LED test on the current scenario and topology. An already active LED or repeat within 3 seconds yields `BENCH-REJECT <nonce>`. `BENCH-ACK <nonce>` reports acceptance. |
| `ACK <revision>` | Runtime accepted a valid plan and, for a new revision, committed it to NVS |
| `ERROR <message>` | Runtime rejected a record or reported a hardware initialization error |
| `VALUE <module> <number|NA>` | Board reports a metric or actuator state. NA clears the previous reading. |
| `JPEG BEGIN`, hex chunks, `JPEG END` | Optional bundled camera frame |

The host treats full upload as incomplete until the expected topology and revision are reported over serial. Configuration-only deployment requires a compatible runtime and an exact revision acknowledgment. Configuration rollback reapplies an earlier verified revision for the same identified device, project, and topology with valid wiring approvals. The identifier is observable over serial and provides identity continuity. The source export contains `scenario.ir.json` and `packages.lock.json` alongside the generated PlatformIO project.
