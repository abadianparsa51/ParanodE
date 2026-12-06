# Project Core and PEE application boundary

The approved scope is tracked in MASTER_IMPLEMENTATION_CHECKLIST.md. The contracts here describe implemented operations, not completion of the full engineering model.

## Ownership and migration

`engineering_projects` is the current revisioned semantic model and separate Workspace document. `engineering_revisions` preserves immutable snapshots, and `engineering_events` is the transactional event outbox. The legacy `projects` table is a compatibility projection for existing firmware/scenario code and APIs. Saves and PEE commands publish both within one SQLite transaction. Existing rows migrate through storage schema 5 without deleting original data. Incomplete historical drafts are preserved in `extensions.unconverted_legacy`, marked for review and refused by executable engineering adapters.

The initial versioned schema is `engine/schemas/unified-project-v1.json`. Hardware, circuit and behavior still use the existing single-profile firmware adapter; typed multi-instance/circuit expansion and new Workspace integration remain unfinished. Unsupported repeated module profiles fail explicitly rather than compiling incorrect instance mappings. Unknown engineering fields are retained; legacy command conversion preserves nets, breadboard definitions and existing component identities.

## Commands and queries

GET `/api/engineering/projects/{id}` returns id, revision, semantic_hash, model and workspace. GET `/events?after={cursor}` returns ordered revision events and the next cursor. Read batches are bounded to 1,000 events. GET `/results/{result_id}` reports the originating revision, semantic hash, evidence and whether its semantic inputs have changed.

POST `/commands` accepts exactly `expected_revision`, `command`, `arguments`. Supported commands are RenameProject, SetWorkspace, ReplaceBoard, AddComponent, RemoveComponent, ReconnectPin, ReplaceScenario, ReplaceDisplayDesigns, SetSimulationConfiguration and RestoreRevision. The dispatcher has no shell/tool execution escape. Unknown commands and arguments fail. Board changes clear wiring/approvals and relock package selection; reconnection uses existing GPIO/electrical checks. Removing a component keeps now-broken scenario references visible for explicit repair. Critical validation still blocks firmware deployment.

POST `/validate` accepts expected_revision and empty arguments. POST `/simulate` accepts expected_revision and arguments containing duration/inputs, using the existing deterministic behavioral simulator. Results are recorded against a real originating revision, and rejected with HTTP 409 if semantic inputs change during execution. Workspace-only changes preserve validity, while semantic changes mark earlier results stale. No electrical/MCU emulation result is fabricated by the behavioral endpoint.

Legacy GET `/api/projects` reads the canonical projection and includes expected_revision; save responses return its new revision. The Angular client preserves that token even when edits arrive during autosave. Stale token writes return HTTP 409, keeping local edits rather than overwriting another Studio's work. Existing projects require the token on compatibility saves. A missing token returns HTTP 409. New project imports can omit the token when creating a new identity. A Workspace-only update can advance the browser draft token when the draft is based on the revision preceding that update.

## Evidence

Focused tests cover lossless existing templates, unknown field preservation, visual/semantic separation, optimistic conflicts, transactional compatibility writes, restoring revisions, GPIO changes without behavioral changes, preserved circuit sections, real HTTP commands and simulation, event cursors, and stale-result invalidation. Tests do not establish physical wiring, flashing, ARM64 execution or external tool acceptance.


## Native Workspace batch (2026-12-02)

The Angular application hosts existing engineering views as an in-process template in the native Workspace. Circuit Studio and the project inspector are native components using `StudioClient`; there is no iframe or second simulation model. Existing Studio handlers, PEE/UPM compatibility operations, electrical review and deployment checks remain authoritative.

Window open/close, minimize/restore, maximize, cascade and drag positions are persisted by `SetWorkspace` in `workspace.nativeWindows`. Unknown Workspace keys/window records survive writes. Layout changes advance the optimistic revision without changing the semantic hash. The parent updates only its revision token for visual commits, preserving local drafts and undo history. Circuit Studio can adopt a visual-only revision without replacing pending parameter edits. Semantic conflicts still require reconciliation. External layout events synchronize through SDK subscriptions; subscriptions are disposed with their host.

Pending Circuit parameter edits block closing that window; pending existing-Studio edits block destructive window changes. Existing views remain available through the navigation and native taskbar. Unsupported engineering operations retain their existing explicit failures. This batch does not certify target memory use, Linux installation or physical acceptance.

Functional acceptance: `python -m unittest discover -s tests -p test_workspace_native.py` after `npm run build`. The test uses an isolated temporary database and real HTTP service and Chromium, requires Playwright (`PAOS_PLAYWRIGHT` may point to an existing installation) and a browser (`PAOS_BROWSER` may specify its executable), and never skips missing prerequisites. Evidence is recorded in the implementation checkpoint.

### Local authenticated project events

The loopback gateway uses the existing PEE outbox for both HTTP polling and WebSocket subscriptions. Set `PAOS_GATEWAY_TOKEN` before starting the gateway to enable the local single-operator profile. The browser authenticates as `operator` through HTTP Basic and requests a short-lived WebSocket ticket scoped to an existing project. The event stream checks the exact loopback origin and project ticket. The operator profile can access the projects in that workspace. The browser uses the last delivered cursor when reconnecting. Configurations without operator authentication use loopback HTTP polling.

### Managed KiCad working copies

`POST /api/engineering/projects/{id}/pcb-schematic` generates native KiCad project documents and runs ERC at the requested project revision. The existing `pcb-drc`, `pcb-export` and `pcb-fabrication` operations use the same adapter and revision checks. Fabrication requires linked routing and clear electrical, ERC and DRC checks.

With operator authentication, `POST /api/engineering/projects/{id}/native-working-copies` accepts `expected_revision` and the schematic `result_id`. The gateway verifies the source revision and hashes before publishing the private working directory. The manifest records the PEE result, project, source revision, semantic hash, tool identity and native file hashes.

`POST /api/engineering/projects/{id}/native-working-copies/{copy}/commit` accepts `expected_revision` and passes supported PCB track edits to the existing PEE synchronization command. The working copy must still target the current project revision. Edits to the schematic, project settings or additional managed documents fail explicitly. A successful commit retains the exact accepted PCB bytes in the UPM artifact, and the KiCad adapter serves those bytes for export and rule checks. `POST /api/engineering/projects/{id}/native-working-copies/{copy}/discard` with an empty JSON object removes the private copy. Previously accepted revisions retain their artifacts.

This checkpoint exposes the managed artifact workflow. The Linux display process and browser streaming provider are pending.

### Composite KiCad board revisions

`POST /api/engineering/projects/{id}/native-working-copies/{copy}/commit-documents` accepts a saved board through PEE at its pinned revision. KiCad opens both the verified baseline and edited board. The adapter compares component references, footprint library identities, pad numbers and net assignments, and copper net membership. Geometry is retained in the original PCB bytes, including placement, layers, tracks, vias, zones, outlines and KiCad-specific properties. The new UPM revision records the native board, unchanged companion documents, connectivity contract, DRC evidence and tool provenance together. DRC violations remain visible in an editable project and block fabrication under the existing checks.

PCB exports and DRC use the accepted native board when its shared mapping still matches. The companion schematic, project settings, symbol library, library tables and netlist remain versioned as a bundle. This import path currently rejects edits to companion documents. KiCad can write project settings during a normal save, so classifying and validating those updates is part of graphical workflow acceptance. The track-only API remains available for legacy working copies.

The gateway reads positive integer limits at startup. `PAOS_NATIVE_MAX_COPIES` defaults to 32, `PAOS_NATIVE_MAX_FILES` to 256, `PAOS_NATIVE_MAX_FILE_BYTES` to 64 MiB, and `PAOS_NATIVE_MAX_COPY_BYTES` to 256 MiB. Configure these for the deployment's storage and process budget. The per-file limit also bounds KiCad artifact reads and exports.
