# Shared circuit graph and registry contracts

The circuit engine analyzes the versioned Project Core model. It does not own another project database. `circuit.nets` references stable component identities and registered pin names; `$board` identifies the selected board. `ReplaceCircuit` changes nets and explicit breadboard conductors transactionally, clears approvals, updates the compatibility projection and invalidates prior semantic results.

## Registry and coverage

GET `/api/engineering/registry` exposes adapted bundled board/module contracts plus ideal R/C/L/DC-source primitives. Bundled data is labelled declared, not physically verified. Missing direction or absolute/current/timing limits remain unknown/incomplete and produce coverage warnings. Nominal values do not become fabricated datasheet guarantees. Existing board/driver GPIO guards remain in the legacy validator.

AddCircuitComponent accepts a unique id, registered circuit-only ideal profile and explicit parameters. Ideal resistors use resistance in ohms, capacitors capacitance in farads, inductors inductance in henries and DC sources voltage in volts. Numerical bounds prevent invalid/nonfinite computational inputs; they do not represent a manufacturer's physical part ratings. Multiple instances keep separate identities and parameters through legacy save/export. RemoveCircuitComponent removes only that instance and its pin placements/net references. No transistor, diode or MCU electrical model is invented.

POST `/api/engineering/projects/{id}/circuit` accepts expected_revision and empty arguments, records real graph-validation evidence and reports its source revision/hash. It checks declared active-output contention, driven voltage against registered input limits, supply-to-ground shorts, missing module ground references, missing supply connections, floating inputs and unknown/unverified pin coverage. Open-drain pull-ups remain unverified unless the registry explicitly defines one. This is connectivity/declared-limit checking, not SPICE or physical measurement.

## Breadboards

A breadboard declaration contains id, rows, strips, rails and placements. Each strip lists the letters that are electrically continuous within each numbered row. Different strips and rows are isolated. Each rail entry explicitly lists the holes within one continuous segment; rail breaks remain isolated unless wired. Exact physical board geometry must be checked before assembly.

A placement maps one registered component pin to one existing hole. Duplicate pin/hole occupancy is rejected. Only wire nets, declared breadboard conductors and placements merge equipotential nodes; resistor/capacitor/inductor terminals never become a short merely because they share a package. Layout, orientation artwork and route bends cannot alter these semantic connections.

## Firmware boundary

Native nets and breadboards are preserved in `engineeringCircuit`, and stable native instances in `engineeringComponents`, when exporting to legacy consumers. The legacy firmware adapter explicitly refuses native circuit connectivity until a verified net-to-GPIO lowering adapter exists. A native circuit can never silently fall back to unrelated legacy automatic wiring. Circuit-only parts are rejected by the current firmware adapter. Clearing the native graph through an explicit command restores the legacy route only when no other incompatible components remain.

## Acceptance

Automated graph tests cover terminal strips, centre gaps, row isolation, split rails, passive isolation, duplicate occupancy, unknown endpoints, shorts, voltage mismatches, output contention and floating inputs. HTTP tests verify registry coverage, transactional graph persistence, revision-bound electrical results, native-instance round trips and firmware rejection. Physical breadboard assembly, ngspice execution and circuit-to-firmware lowering remain separate pending acceptance gates.
