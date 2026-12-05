# Footprint layout PASS / FAIL report

Sample: 3.3V -> 220-ohm resistor -> 5mm radial LED -> GND. One shared project, unchanged visual identity. Previous project is backed up by the explicit sample-load operation; Restore pre-test project is available.

PASS — selected package profiles: 2.54mm breadboard grid; LED lead pitch 2.54mm with 5x5mm body; axial resistor leads formed to 7.62mm with 6.3x2.5mm body; 0.5mm body clearance. Dimensions are explicit nominal simulation profiles, not certification of arbitrary purchased components.
PASS — generator checks pitch, usable hole area, body bounds, pairwise body collisions and board capacity. Missing footprints are rejected with a correction message; source remains unchanged. Controller is kept external and breadboards positioned beside it.
PASS — automated footprint-layout.test.cjs: valid geometry, pitch mismatch rejection, forced body overlap rejection, unknown package rejection, small-board rejection, source immutability and circuit equivalence.
PASS — circuit-views, hardware-model and engine suites; all JS/CJS syntax checks.
PASS — Engineering: source sample has three nets; generated sample preserves endpoint connectivity and component values.
PASS — Breadboard browser: two mounted package bodies, three jumpers; PASS pitch/body/clearance status. LED state read `led-lamp on`.
PASS — Guided Build: placement instructions identify each part, package and exact holes; all three wire steps reached Assembly 3/3. Circuit status remains PASS.
PASS — Save / Reload: Resistor and LED restored, two package bodies retained. Final explicit Validate equivalence returned PASS for connections and values.
PASS — final browser sweep returned no new JavaScript errors.

Fixed during QA:

- Generate button rebound to physical-footprint generator instead of old jumper-only generator.
- Lift operation now clears physical placement metadata as well as hole assignments.
- Square hole-grid spacing restored for consistent geometric rendering.
- Navigation hides the outgoing auxiliary view so the destination and Save controls are reachable.
- Controller / Breadboard default visual overlap removed.
- Screenshots captured using the current tab screenshot API after native capture showed stale/obstructed content.

FAIL / scope limits:

- Universal real-package support is not complete: sensor/servo/breakout variants without specified dimensions and pitch are refused. No guessed physical footprint is generated.
- Package tolerances, lead forming limits, actual manufacturer variant verification, 3D heights, wire-body collision and arbitrary rotated footprints are not covered. The sample is a simulation using the stated package profiles.
- Collision/pitch rejection is unit-tested. Every possible pointer drag and package combination has not been tested in browser.

Evidence screenshots: screenshots/footprints/engineering.jpg, breadboard.jpg, guided-build.jpg.
Run: node server.cjs -> http://localhost:4173 -> Wiring -> Load LED + resistor test circuit -> Generate layout -> Engineering / Breadboard / Guided Build -> Validate equivalence -> Save / Reload.
