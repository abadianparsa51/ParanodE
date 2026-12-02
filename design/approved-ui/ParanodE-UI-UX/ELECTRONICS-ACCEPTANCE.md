# Electronics engine acceptance — 2026-11-28

Overall: PARTIAL / FAIL for the complete requested library and co-simulation scope. Implemented a local, bounded linear numerical solver inside the existing Workspace. No backend, firmware or physical-device integration.

## PASS with evidence

- Numerical MNA solver supports ideal R, C, L and independent voltage sources: linear DC, complex AC voltage phasors and fixed-step backward-Euler transients from zero initial stored energy. It does not fabricate unsupported device results.
- `node electronics-solver.test.cjs`: resistor divider, Ohm/KCL consistency, DC power balance, RC transient, RC AC gain/phase at cutoff, RL transient, floating-reference rejection, unsupported-model rejection, invalid timestep/frequency rejection and user-specified power-rating warning all pass.
- Independent numerical reference: RK4 RC integration yields 4.96631026V at 5ms; backward Euler yields 4.96546312V. Difference 0.00084714V. Halving the timestep reduces the error. This is an independent integrator comparison, NOT a SPICE comparison.
- Browser DC divider: 10V source / two 1kΩ resistors -> output 5.00000V.
- Browser RC: 5V, 1kΩ, 1µF, timestep10µs, duration5ms -> 4.96546V and a computed voltage/time trace.
- Browser RC AC: 159.154943Hz -> peak output magnitude3.53553V for 5V peak input.
- Probe selector uses actual shared net groups; source positive terminal is A, negative is B. Same circuit parts, wires and values are editable in Wiring/Engineering. Numerical probe value is exposed as a Scenario signal and Display binding.
- Browser Display binding reads 5.0000V; Save/Reload + Run analysis recalculates 5.00000V.
- Adding another resistor creates an independent instance. Leaving it unconnected -> singular/floating circuit error; no numerical readout is shown.
- Parameter/topology changes invalidate prior numerical readings, or recompute with the explicitly enabled automatic option. Plot data is derived from actual solver samples, downsampled for rendering.
- Existing electronics, footprint, circuit-equivalence, hardware and graph tests pass. All JS/CJS files pass syntax checks.
- Latest browser run returned zero JavaScript errors. Screenshots in screenshots/electronics/.

## Implemented UI

Wiring -> Electronics & instruments opens a dockable Workspace window. Includes resistor-divider and RC experiments, DC/AC/transient selection, numeric analysis controls, voltage probe, DC/transient branch current and power readouts, transient voltage plot, supported-model library and explicit unsupported list. R/C/L/source parameter editors include units, formulas, terminal meaning and ideal-model limitations. Voltage sources expose DC/sine/square/triangle transient waveform selection. Existing boards/sensors/actuators remain present in their original mock simulation.

## FAIL / unsupported scope

- No validated nonlinear semiconductor models: diode, LED, Zener, BJT, MOSFET, photodiode and associated rectification/amplification/regulation models are unsupported by the numerical engine. Prior LED indicator logic is not presented as a validated diode model.
- No numeric models for potentiometer, transformer, 555, op-amps, logic ICs, flip-flops, counters, regulators, comparators, ADC/DAC, motor drivers, shift registers, converters, switch/fuse/relay physics or battery state of charge. Their names are explicitly marked unsupported; no fake installation/simulation controls are provided for those models.
- AC current/power instruments are explicitly unsupported. Voltage phasors are implemented/tested. No complete multimeter resistance mode or logic analyzer/protocol decoder.
- No manufacturer SPICE models or datasheet-certified device parameters. No temperature/saturation/ESR/parasitic/semiconductor rating or thermal model. Power warnings only use explicit user-provided ratings.
- Full analog-to-board/ADC/PWM/device co-simulation is incomplete. Numeric probe values can drive Scenario/Display signals, but mock hardware state is not a physical MCU model.
- Breadboard generation still rejects unknown package footprints (including new C/L/source package variants). Existing topology/footprint validation remains in force; no silent guessed physical layout.
- Numeric editing history/drag coverage and all education views are not exhaustively accepted. Existing shared history/window/canvas interactions are retained; new component parameter input persistence is implemented but not comprehensively undo-tested.

## BLOCKED / not claimed

- ngspice was not installed/found; SciPy was unavailable. No external SPICE reference simulation was run. Analytical and independent RK4 comparisons are the evidence available.
- Genuine1GB RAM validation was not performed. Bounds are120 components,150 unknowns and10000 transient steps; these are safeguards, not proof of1GB suitability.

## Numerical method and source

The solver is project-local JavaScript, not ngspice. Method reference link: https://ngspice.sourceforge.io/docs/ngspice-manual.pdf (verified HTTP200 application/pdf). This link is documentation context, not evidence that manufacturer models or ngspice were executed.

Run `node server.cjs`, visit http://localhost:4173 -> Wiring -> Electronics & instruments -> Load resistor divider / Load RC experiment -> select probe / Run analysis. Restore prior project is provided for sample experiments.
