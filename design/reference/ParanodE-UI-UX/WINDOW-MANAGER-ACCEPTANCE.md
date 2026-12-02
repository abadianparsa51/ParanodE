# Window manager acceptance — 2026-12-01

Implementation: one coordinator shared by all Studios; existing project and simulation model retained. Auto Save defaults to 30 seconds; configurable 2–3600 seconds. Save/Save All commit the whole shared project. Save As keeps named local copies. Existing Export remains the portable file backup path.

## Observed browser tests (Edge, localhost:4173)

| Result | Test | Evidence |
|---|---|---|
| PASS | Cancel dirty Close All | All 6 windows remained open |
| PASS | Save failure blocks Close All | Injected QuotaExceededError; 6 windows remained, SAVE FAILED displayed; fault removed and Save All succeeded |
| PASS | Auto Save before Close All | Windows closed without confirmation only after save |
| PASS | Closed visibility survives reload | 0 windows after reload; Restore All reopened them |
| PASS | Manual individual close / Don’t Save | Scenario removed; shared project remained dirty |
| PASS | Recovery of unsaved project | Recovery prompt in second tab; 7/7 display widgets restored |
| PASS | Save As | Internal dialog saved project name Field Station — Window QA |
| PASS | Timed Auto Save | 2-second interval saved minimized layout; final setting returned to 30 seconds |
| PASS | Unique windows | Opening Scenario twice produced one w3 |
| PASS | Maximize / restore | max class added then removed by titlebar control |
| PASS | Taskbar context / snap | Menu exposed restore/minimize/maximize/snap/save/close; Snap right set left=50%, width=50% |
| PASS | Tile / cascade / Show Desktop | Tile set two 50% columns; desktop hid all; return restored visibility; cascade positions survived reload |
| PASS | Final browser JavaScript errors | No errors in final run after fixing detached Display layer observer |

## Automated regression

PASS: window-storage.test.cjs (verified writes, quota preservation, corrupt newest snapshot fallback), engine.test.cjs, hardware-model.test.cjs, circuit-views.test.cjs, footprint-layout.test.cjs, electronics-solver.test.cjs. JavaScript syntax checks passed.

The save-failure window test above was performed against the real browser coordinator; the storage unit test only tests the storage adapter.

## Remaining limits / unverified

- BLOCKED: genuine sudden power loss and OS/browser process termination were not performed. Recovery was tested by opening the newer journal in a fresh tab. Browser storage cannot guarantee durability after disk loss, cleared site data or OS failure; export independent backups.
- NOT VERIFIED: every keyboard chord against Windows/browser reserved shortcuts; precise pointer drag/resize gestures and every docking permutation. Existing gesture implementation is retained; serialized positions/sizes/panels are supported.
- LIMIT: Don’t Save closes views and retains shared edits unsaved, as stated in the dialog; it does not discard shared project data belonging to other Studios.
- LIMIT: concurrent editing of the same project in multiple tabs has no merge/locking guarantee. Use a single Workspace tab.
- Save As stores named copies in browser storage, not a native filesystem Save As dialog.

Screenshot: screenshots/window-manager/workspace.jpg
