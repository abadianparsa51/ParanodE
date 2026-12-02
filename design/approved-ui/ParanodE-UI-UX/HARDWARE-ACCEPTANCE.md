# Hardware upgrade acceptance — 2026-11-28

Overall: PARTIAL / FAIL for the full requested acceptance. Existing Workspace, six studios, preferred Scenario composition, logo and black/lime design are retained. Simulation only.

## Remaining failures / blockers

1. BLOCKED — genuine 1GB RAM acceptance: host reports 17,049,010,176 physical bytes, HypervisorPresent=False. Get-VM, VBoxManage and qemu-system-x86_64 were not found. No 1GB VM/device was tested. Browser memory estimates or JS heap limits are not substituted for this requirement.
2. FAIL — exact PCB revision accuracy: front/back SVGs are detailed conceptual views, not manufacturer-verified artwork. DevKit V1 clones, ESP32-CAM variants and ESP32-S3 Super Mini revisions are not uniquely identified. S3 exposed-pin list remains a subset, and flash/PSRAM are marked variant dependent. The UI explicitly labels conceptual wiring and unverified variants.
3. BLOCKED — automated native file chooser test: the browser extension rejects file upload without file-URL permission; native coordinate geometry was unavailable. No permission was changed. Actual browser download and complete JSON-paste Import were tested. Standard file-input code remains available but not certified through the native picker in this environment.
4. NOT FULLY VERIFIED — exhaustive pointer drag/drop, placement, panning, floating-panel and responsive permutation coverage. These controls are implemented, but all combinations have not been passed end to end. Keyboard movement, zoom anchors, routing, deletion, undo, board controls and representative cross-studio flows were exercised.
5. LIMITATION — the electrical model simulates ideal continuity, split rails, supplies, terminal capabilities, resource/address conflicts, LED series-resistor protection and simple LED power paths. It is not a circuit solver or a protocol-timing simulator. Module breakout voltage variants and analog behavior are simplified.

## Evidence

- `node engine.test.cjs` PASS: graph execution, independent properties, WHERE branches, THEN/RELEASE, TIMER, EVENT, cycles and geographic distance.
- `node hardware-model.test.cjs` PASS: 17/30/63-column breadboard identity counts; five-hole groups and isolated banks; split rails; shorts; module-specific terminals; input-only GPIO checks; invalid anchors; shared I2C bus/address conflicts; UART resource conflict; component placement; stable terminal identity during movement; invalid hole placement; priority and conflict blocking.
- All JS/CJS files pass `node --check`.
- Browser sample: 14 wires, LED lamp ON via 220-ohm modeled series resistor, no modeled electrical conflicts.
- Browser half-size breadboard: 360 individually identified holes including rails. Restored full-size board: 756 identified holes including rails.
- Browser continuity probe: adjacent positive-rail holes report CONTINUITY.
- Browser shared rail: 5V and GND connection reports short, supply mismatches and affected anchors; global Undo returns to no modeled electrical conflicts.
- Browser wire routing: selected via keyboard; orthogonal SVG path contains H/V segments. Delete changes 22 paths -> 21; Undo restores 22.
- Browser component keyboard movement + zoom 0.7: measured wire endpoint-to-anchor error 0.
- Browser action resolution: independent THEN priority 10 outputs servo 55 degrees; Block conflicting actions outputs release 0 degrees.
- Browser Board Manager: search CAM, compare three boards, select CAM and toggle back view. GPIO1 shows HC-SR04 TRIG allocation in the shared resource map.
- Browser supply load: 710mA / 500mA shows overload; 710mA / 1000mA clears overload after sample cleanup.
- Real exported JSON inspected: version3, 8 parts, 1 breadboard, 15 wires, priority policy, 4 display widgets. JSON Import UI reports Complete project restored. Restored board has 756 holes and retained routed connections / bindings.
- Six-studio final browser sweep: zero JavaScript errors returned.
- Rendering optimization: electrical topology is cached independently of physical positions; changing positions/zoom updates anchor geometry without rebuilding the union-find topology.

## Files / reproduction

Run `node server.cjs`, then http://localhost:4173.

Wiring -> Load sample circuit -> Add breadboard -> click exact terminal/hole pairs -> Continuity probe. Select a wire with Enter to change color/routing, reconnect or delete. Select part/breadboard heading for properties; drag headings or move parts with arrow keys. Place a component near holes to attach its terminal identities. Lifting away clears those hole assignments.

Board Manager -> search/family filter -> select board -> inspect occupied/reserved/incompatible pins -> compare -> front/back. Scenario -> select action -> set priority -> choose conflict policy. Existing node layout is retained.

Project artifact: `hardware-project.json` (export/restore evidence). Screenshots: `screenshots/hardware-upgrade/` (all six sections). This report supersedes earlier acceptance reports for the upgraded hardware tools.

Capability reference consulted: https://docs.espressif.com/projects/esp-dev-kits/en/latest/esp32/esp32-devkitc/user_guide.html — official ESP32 GPIO/flash-reservation reference, not certification of a DevKit V1 clone or S3 Super Mini physical PCB.
