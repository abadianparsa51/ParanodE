# Acceptance report — 2026-11-28

Overall: FAIL — partial acceptance; remaining requirements are listed explicitly below. No backend or firmware integration was introduced. Preferred three-panel Scenario composition, dotted canvas, window shell and brand palette are retained.

## PASS with evidence

| Criterion                                | Evidence                                                                                                                                                                                |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Executable graph engine                  | `node engine.test.cjs`: WHERE branches, THEN/RELEASE, independent node properties, TIMER waiting/completion, EVENT value changes and cycle rejection pass.                              |
| Node-specific properties and execution   | Browser: new independent THEN output edited to 55; preview read `RUNNING · Distance → SG90 55°`. TIMER 1s read WAITING, then ACTIVE.                                                    |
| Shared sensor-to-action flow             | Browser distance 35 -> servo 0; distance 10 -> servo 90. Existing multi-node graph executes.                                                                                            |
| Model anchor alignment / zoom            | Browser DOM measurement at zoom 0.7: first path endpoint to `board:1` anchor distance = 0. Three existing paths retained. This verifies modeled UI anchors, not real PCB accuracy.      |
| Breadboard continuity / short validation | Engine tests verify five-hole groups, separate banks, rails, joined supply and conflicting voltages. Browser joining + / - rails displays `Short circuit ... incompatible power rails`. |
| Circuit undo / redo                      | Browser: short -> Undo -> `No conflicts in the simplified model`; Redo -> short; Undo removes it.                                                                                       |
| Node keyboard movement                   | Browser ArrowRight updates node position to left 359px / top 171px.                                                                                                                     |
| Geographic rule source                   | Browser route at 50% -> GPS geofence -> servo 90; position 0 with radius 20m -> servo 0. Geographic distance function is covered by unit tests.                                         |
| Complete project payload                 | Real download exists as `acceptance-export.json`: version 3, graph nodes and props, board, modules, wires, layout, display text/styles and two Servo angle bindings.                    |
| Restore through Import UI                | Paste exported JSON -> `Complete project restored`; two signal bindings restored and Scenario shows servo 90. Native file route is separately blocked below.                            |
| Reload restoration                       | Browser Save + Reload: 5 saved studio windows reopened; 2 bindings restored.                                                                                                            |
| Panel docking and undo                   | Inspector moved left; Undo restored prior docking. Dock choices left/right/bottom/float, resizing and saved layout are implemented. Full permutation coverage remains incomplete.       |
| Compact viewport smoke check             | 768px viewport: document width 768; Scenario canvas scrolls internally. Full small-screen acceptance remains incomplete.                                                                |
| Syntax / runtime smoke                   | All JS/CJS files passed `node --check`. Last six-studio browser pass returned zero JavaScript errors.                                                                                   |
| Branding                                 | Found existing ParanodE logo PNG in Downloads and reused it as `assets/paranode-master.png`; no new logo design.                                                                        |

## FAIL / incomplete acceptance

- Exact real board SVG front/back geometry and full pinout accuracy: illustrations remain conceptual and exposed-pin lists are partial. Front/back is explicitly labeled illustrative. Not certified against a particular PCB revision.
- Full I2C/SPI/UART electrical modeling: generic signal assignments are functional, but separate SDA/SCL, MOSI/MISO/SCK/CS, TX/RX resource allocation and address/bus conflicts are not fully implemented. Compatibility filtering is limited to modeled capabilities.
- Breadboard is a continuity/power-net model, not a full circuit solver. All component terminal behaviors and power paths are not exhaustively modeled. Generic VCC/GND/SIGNAL anchors remain for modules.
- All controls / every drag-and-drop / every editing operation: not exhaustively passed. Global history and docking were improved and representative operations tested; not a complete operation matrix.
- Responsive quality at all sizes, accurate hardware artwork and every overflow case remain unverified.
- Event/action output conflicts currently resolve by graph traversal order; no explicit priority editor or conflict-resolution UI.

## BLOCKED

- Real 1GB RAM test: host physical memory reported 17,049,010,176 bytes. No 1GB-limited VM/device was tested. No 1GB performance claim is made.
- Automated file-picker upload: extension refuses `setFiles` because file URL permission is disabled; native input reported unavailable geometry. Permission was not changed. JSON paste import was tested successfully instead.

## Reproduce

1. Run `node server.cjs`, open http://localhost:4173.
2. Board Manager -> select ESP32-S3 Super Mini.
3. Module Store -> install required modules, or Wiring -> Load working demo circuit.
4. Scenario -> select a WHERE node, choose distance < 20; adjust sensor 35 / 10.
5. Add independent THEN; edit output value to 55; inspect live result.
6. Wiring -> Breadboard -> connect positive and negative rail anchors -> validate -> Undo / Redo.
7. GPS -> playback 50 -> Use geofence in Scenario; move outside the radius.
8. Display -> add a Servo angle signal widget -> Save -> Export -> Import -> paste exported JSON -> Restore.
9. Save / Reload to verify bindings, windows and project context.

Screenshots: `screenshots/acceptance/` contains all six studios. Earlier QA-REPORT.md describes the prior version; this report supersedes it.
