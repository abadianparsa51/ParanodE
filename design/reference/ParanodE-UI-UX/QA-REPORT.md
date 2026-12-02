# Workspace QA report

Verified through browser interaction:
- Selected ESP32-S3 Super Mini; shared board label and Wiring profile updated.
- Module catalog search and installed state visible in shared project.
- Loaded demo circuit; no modeled electrical conflicts.
- Distance 35 cm -> FALSE -> servo 0 degrees; 10 cm -> TRUE -> servo 90 degrees.
- Added bound servo display widget; saved, reloaded and verified binding restored.
- GPS playback 50% -> inside geofence -> scenario TRUE -> servo 90 degrees.
- Duplicate GPIO assignment -> conflict reported.
- Removed wires -> actuator returned to release state.
- Six studio screenshots saved in screenshots/.

Fixed:
- Display signal widget restoration after reload.
- Required WHERE -> THEN -> RELEASE graph path now gates execution.
- GPS condition no longer overwritten by distance in scenario feedback.
- Removed legacy Scenario observer injecting duplicate ports.
- Added contextual guidance, studio navigation and accessible field labels.

Remaining limitations / incomplete interactions:
- Simulation executes one shared rule; additional visual blocks are not independent executable rules.
- TIMER and EVENT blocks use shared rule settings, not individual node properties.
- Electrical model is nominal: no circuit solver, real bus protocol timing or complete board pin definitions.
- Wiring SVG curves are illustrative, not physically attached to hardware pin coordinates.
- Breadboard is visual; its internal electrical connectivity is not modeled.
- Module compatibility is informational; no complete capability filter.
- GPS map is schematic. Geofence logic uses route percentage 35-75%, independent of displayed radius.
- Hardware illustrations are generic SVGs, not accurate board-specific front/back artwork.
- Drag/drop and undo/redo coverage is partial; no panel docking manager.
- Display persistence currently also uses a dedicated local key; JSON export/import does not fully round-trip this separate key.
- Master logo was not supplied; branding is a text/SVG-style placeholder.
- Full automated regression suite, performance profiling at 1GB RAM and real-device testing are not present.
