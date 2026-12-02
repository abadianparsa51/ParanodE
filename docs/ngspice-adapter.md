# ngspice electrical analysis adapter

The shared Project Core circuit graph is the only connectivity source. The adapter converts registered ideal resistors, capacitors, inductors and independent DC/AC voltage sources. It rejects sensors, MCUs, transistors, custom SPICE text and all missing model adapters. User identifiers become metadata; generated SPICE element/node names are numeric, so project names cannot inject SPICE directives or host commands.

## Operations

POST `/api/engineering/projects/{id}/spice-netlist` generates bounded source without claiming simulation. POST `/spice` runs the real configured console executable and records parsed results with originating project revision, semantic hash, generated netlist SHA256, exact node/instance maps, observed executable version/hash, run log and elapsed time. Both accept expected_revision and arguments containing analysis. Stale revision requests and results from inputs changed during execution are rejected.

Analysis fields:

- op: type and reference terminal.
- dc: type, reference, source instance id, start, stop and step.
- ac: type, reference, start/stop frequencies in Hz, points and spacing (lin/dec/oct); at least one source must explicitly declare ac_voltage.
- tran: type, reference, step/stop seconds and initial_conditions (a list of terminal/voltage pairs). Explicit initial conditions select UIC; an empty list uses the solver operating point.

Reference is an explicit registered terminal: its existing net becomes node 0. No separate grounds are silently merged. Only supported ideal primitive instances are converted, and all pins retain their exact shared graph connectivity. SetCircuitComponentParameters changes values without removing/recreating a stable component or rewiring its nets.

## Execution controls

Install a verified ngspice console on the execution host, then set the operator environment variable PARANODE_NGSPICE to its absolute executable path, or provide ngspice/ngspice_con on PATH. The browser cannot select executables, filenames, scripts or netlist text. The adapter identifies/hash-records the actual binary, runs without user/local spiceinit, uses private temporary files, one concurrent engine slot, one OpenMP thread, a 20-second deadline and a 32 MiB output quota. Parsing accepts finite real/complex ASCII vectors, at most 512 vectors/100,000 points/250,000 numeric values. Incomplete/ambiguous results fail explicitly. Cancellation releases the engine slot and terminates an active process; user-facing asynchronous cancellation remains pending job-manager integration.

GET `/api/engineering/tools` reports actual availability/version or an explicit blocker. Missing ngspice does not cause fabricated or substitute solver results. No SPICE process changes firmware, deployment, GPIO or the physical device.

## Verified evidence

Windows x64 ngspice 47 was downloaded through the official project release links and executed. The observed archive SHA256 and binary hash/version are retained under `.work/releases/master/ngspice-47/evidence.json`; the release license notices are preserved alongside it. The download's hash is an observed content identity, not a publisher signature. The official license document describes its mixed source licensing; consult the included COPYING rather than assuming every bundled file has one license.

Real tests compare divider operating voltage/current, DC sweep gain, resistive AC and complex RC response, and RC transient time constant with analytical values. Real HTTP tests prove source-revision recording, parameter editing, recomputation and stale-result invalidation. The full suite with PARANODE_NGSPICE configured passed 134 tests. Evidence includes generated sources, raw solver output, logs, node maps and input/result hashes. No ARM64/Raspberry Pi, libngspice shared-library, nonlinear semiconductor, MCU electrical-model or physical acceptance is claimed.

Primary references: [ngspice official downloads](https://ngspice.sourceforge.io/download.html), [ngspice release 47](https://sourceforge.net/projects/ngspice/files/ng-spice-rework/47/), [manuals](https://ngspice.sourceforge.io/docs.html). The implemented command flags were also verified against this binary's actual --help output.
