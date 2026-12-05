# Three synchronized Wiring views — acceptance

Local URL: http://localhost:4173

PASS: Engineering direct-wire editing and draggable terminal-to-terminal connections use the same `sim.workbench` as the Breadboard editor. Guided Build derives its steps from those exact wires. There is no second editable circuit/project. The validation reference stores only a normalized circuit signature (terminal partition, board and component values).

PASS: Generated routing is accepted atomically only after source/generated circuit signatures match. Tests verify source immutability, changed-wire detection, changed-resistor detection, capacity rejection and short rejection. `node circuit-views.test.cjs` passes.

PASS browser: Generate layout -> equivalence PASS. Engineering board1-to-board2 edit -> FAIL; Undo -> PASS. Guided Build -> Assembly 1/44, Next -> Assembly 2/44. Reload -> one Guided Build window, saved baseline still matches. Latest run -> PASS connections and component values; zero new JavaScript errors.

PASS: Existing graph and hardware-model suites also pass. All edited scripts pass syntax checks. Scenario design and other Studio bindings are retained.

PASS: Views use the existing Workspace window styling, dragging, CSS resizing, minimize/maximize/close, taskbar and left docking. View layouts are saved with the project. Engineering endpoint buttons focus their exact pins/holes in the editable wiring canvas. Manual topology changes are never silently accepted into the source reference; explicit acceptance asks for confirmation.

Limits / not fully accepted:

- Generated layouts use breakout-terminal jumpers and isolated breadboard net groups; package-specific lead pitch, body collision avoidance, wire-length minimization and manufacturing assembly constraints are not solved. These are simulation layouts, not verified physical wiring diagrams.
- Capacity and corrupt/shorted-source failures are implemented/tested; exhaustive physical impossibility detection is not claimed.
- Engineering has editable net groups/direct terminal wiring; detailed component dragging remains in the shared wiring/Breadboard canvas reached from endpoint highlights.
- Every pointer/drag/docking/viewport permutation has not been exhaustively tested. Existing zoom/pan, component movement, wire routing/reconnection and Undo/Redo are reused.

Screenshots: screenshots/circuit-views/engineering.jpg, breadboard.jpg, guided-build.jpg.
