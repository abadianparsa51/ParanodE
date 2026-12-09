"""PEE application boundary: transactional commands, queries and revision-bound results."""

from copy import deepcopy
from dataclasses import asdict
import json
import time
import uuid

from . import (
    project_core as core,
    circuit,
    component_registry,
    digital_logic,
    display,
    geospatial,
    gps,
    gpsd,
    hdl,
    hdl_adapters,
    mqtt_local,
)


def migrate(db):
    db.execute(
        """CREATE TABLE IF NOT EXISTS engineering_results(
        id TEXT PRIMARY KEY, project_id TEXT NOT NULL, revision INTEGER NOT NULL,
        semantic_hash TEXT NOT NULL, kind TEXT NOT NULL, evidence TEXT NOT NULL, created_ms INTEGER NOT NULL)"""
    )


class EngineeringEngine:
    def __init__(self, db, validator, reconnect, boards, modules):
        self.db = db
        self.projects = core.ProjectRepository(db)
        self.validator, self.reconnect = validator, reconnect
        self.boards, self.modules = boards, modules
        self.registry = component_registry.contracts(boards, modules)

    def snapshot(self, identifier):
        return asdict(self.projects.get(identifier))

    def create_project(self, name):
        from .project import new_project

        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError("Enter a project name of 1–80 characters.")
        draft = new_project()
        draft["name"] = name.strip()
        return asdict(
            self.projects.commit(
                uuid.uuid4().hex, 0, core.from_legacy(draft), {}, "CreateProject"
            )
        )

    def projection(self, snapshot):
        if "unconverted_legacy" in snapshot.model["extensions"]:
            raise ValueError(
                "This recovered draft requires a reviewed model conversion before engineering operations."
            )
        profiles = [
            c["profile"] for c in snapshot.model["hardware"].get("components", [])
        ]
        firmware_profiles = [profile for profile in profiles if profile in self.modules]
        if len(firmware_profiles) != len(set(firmware_profiles)):
            raise ValueError(
                "The current firmware adapter cannot lower repeated component profiles."
            )
        return core.to_legacy(snapshot.model, snapshot.workspace)

    def command(self, identifier, request):
        if not isinstance(request, dict) or set(request) != {
            "expected_revision",
            "command",
            "arguments",
        }:
            raise ValueError(
                "Commands require expected_revision, command and arguments."
            )
        if (
            type(request["expected_revision"]) is not int
            or request["expected_revision"] < 1
        ):
            raise ValueError("Choose the current project revision.")
        name, args = request["command"], request["arguments"]
        if not isinstance(name, str) or not isinstance(args, dict):
            raise ValueError("Invalid engineering command.")
        before = self.projects.get(identifier)
        if before.revision != request["expected_revision"]:
            raise core.Conflict(
                "Project revision changed; reload before applying this command."
            )
        if name == "RestoreRevision":
            if (
                set(args) != {"revision"}
                or type(args["revision"]) is not int
                or not 1 <= args["revision"] < 2**63
            ):
                raise ValueError("Choose a saved project revision.")
            snapshot = self.projects.restore(
                identifier, before.revision, args["revision"]
            )
        else:
            model, workspace = deepcopy(before.model), deepcopy(before.workspace)
            if name == "RenameProject":
                self.fields(args, {"name"})
                if (
                    not isinstance(args["name"], str)
                    or not 1 <= len(args["name"].strip()) <= 80
                ):
                    raise ValueError("Project name must be 1–80 characters.")
                model["metadata"]["name"] = args["name"].strip()
            elif name == "SetWorkspace":
                self.fields(args, {"workspace"})
                if not isinstance(args["workspace"], dict):
                    raise ValueError("Workspace state must be an object.")
                workspace = deepcopy(args["workspace"])
            elif name == "ReplaceDigitalDesign":
                self.fields(args, {"design"})
                model["digital"] = deepcopy(args["design"])
            elif name == "ConfigureGPS":
                self.fields(args, {"configuration"})
                geospatial.validate(args["configuration"])
                if "polygon" in args["configuration"] and not any(
                    part["profile"] == "neo-6m"
                    for part in model["hardware"]["components"]
                ):
                    raise ValueError(
                        "Install NEO-6M before configuring a firmware geofence polygon."
                    )
                model["gps"] = deepcopy(args["configuration"])
            elif name == "ConfigureMQTT":
                self.fields(args, {"configuration"})
                mqtt_local.validate(args["configuration"])
                model["communication"] = deepcopy(args["configuration"])
            elif name == "ReplacePCBLayout":
                self.fields(args, {"layout"})
                if "kicad_project" in model["artifacts"] and model["pcb"] != args["layout"]:
                    raise core.Conflict("Reconcile the accepted KiCad document before replacing its shared mapping.")
                from . import kicad_adapter

                kicad_adapter.validate(model, self.registry, args["layout"])
                model["pcb"] = deepcopy(args["layout"])
            elif name == "CommitKiCadDocument":
                from . import kicad_adapter

                self.fields(args, {"base_result_id", "board_content"})
                base = self.result(identifier, args["base_result_id"])
                if base["stale"] or (
                    base["revision"] != before.revision
                    and not self.projects.workspace_only_since(before, base["revision"])
                ):
                    raise core.Conflict("Generate KiCad documents for the current engineering inputs.")
                if base["kind"] != "pcb" or base["evidence"].get("scope") != "kicad-schematic-erc":
                    raise ValueError("Choose a revision-bound KiCad project export.")
                accepted = kicad_adapter.accept_native_document(
                    model, self.registry, base["evidence"], args["board_content"]
                )
                model["artifacts"]["kicad_project"] = {
                    **accepted, "base_result_id": base["id"], "base_revision": base["revision"],
                }
                model["artifacts"].pop("kicad_routing", None)
            elif name in ("SynchronizeKiCadTracks", "AddKiCadTrack"):
                if "kicad_project" in model["artifacts"]:
                    raise ValueError("Use the native KiCad working copy to edit this board.")
                self.fields(
                    args,
                    {
                        "base_result_id",
                        (
                            "board_content"
                            if name == "SynchronizeKiCadTracks"
                            else "track"
                        ),
                    },
                )
                from . import kicad_adapter

                if not isinstance(args["base_result_id"], str):
                    raise ValueError("Choose an existing PCB export result.")
                base = self.result(identifier, args["base_result_id"])
                if base["stale"]:
                    raise core.Conflict(
                        "KiCad export is stale. Export the current revision before editing."
                    )
                if base["kind"] != "pcb" or "mapping_sha256" not in base["evidence"]:
                    raise ValueError(
                        "Choose a compatible KiCad board export as the synchronization base."
                    )
                if name == "SynchronizeKiCadTracks":
                    linked = kicad_adapter.synchronize(
                        model, self.registry, base["evidence"], args["board_content"]
                    )
                else:
                    linked = kicad_adapter.append_track(
                        model, self.registry, base["evidence"], args["track"]
                    )
                model["artifacts"]["kicad_routing"] = {
                    **linked,
                    "base_result_id": base["id"],
                    "base_revision": base["revision"],
                }
            elif name == "ClearKiCadTracks":
                if "kicad_project" in model["artifacts"]:
                    raise ValueError("Use the native KiCad working copy to edit this board.")
                self.fields(args, set())
                model["artifacts"].pop("kicad_routing", None)
            elif name == "AddCircuitComponent":
                self.fields(args, {"id", "profile", "parameters"})
                identity, profile = args["id"], args["profile"]
                if (
                    not isinstance(identity, str)
                    or not identity
                    or len(identity) > 64
                    or identity == "$board"
                    or any(
                        item["id"] == identity
                        for item in model["hardware"]["components"]
                    )
                ):
                    raise ValueError(
                        "Choose a unique stable circuit component identity."
                    )
                if (
                    not isinstance(profile, str)
                    or profile not in self.registry
                    or self.registry[profile].get("electrical_model")
                    != "ideal-primitive"
                ):
                    raise ValueError(
                        "Choose a registered circuit-only ideal primitive."
                    )
                model["hardware"]["components"].append(
                    {
                        "id": identity,
                        "profile": profile,
                        "parameters": deepcopy(args["parameters"]),
                    }
                )
                circuit.analyze(component_registry.with_board(model), self.registry)
                model["circuit"]["confirmations"] = []
            elif name == "SetCircuitComponentParameters":
                self.fields(args, {"id", "parameters"})
                component = next(
                    (
                        item
                        for item in model["hardware"]["components"]
                        if item["id"] == args["id"]
                    ),
                    None,
                )
                if (
                    component is None
                    or self.registry.get(component["profile"], {}).get(
                        "electrical_model"
                    )
                    != "ideal-primitive"
                ):
                    raise ValueError(
                        "Choose an installed circuit-only ideal primitive."
                    )
                component["parameters"] = deepcopy(args["parameters"])
                circuit.analyze(component_registry.with_board(model), self.registry)
                model["circuit"]["confirmations"] = []
            elif name == "RemoveCircuitComponent":
                self.fields(args, {"id"})
                component = next(
                    (
                        item
                        for item in model["hardware"]["components"]
                        if item["id"] == args["id"]
                    ),
                    None,
                )
                if component is None or component["profile"] in self.modules:
                    raise ValueError("Choose an installed circuit-only component.")
                model["hardware"]["components"].remove(component)
                for wire in model["circuit"].get("nets", []):
                    wire["terminals"] = [
                        end
                        for end in wire["terminals"]
                        if end["component"] != args["id"]
                    ]
                model["circuit"]["nets"] = [
                    wire
                    for wire in model["circuit"].get("nets", [])
                    if len(wire["terminals"]) >= 2
                ]
                for board in model["circuit"].get("breadboards", []):
                    board["placements"] = [
                        placement
                        for placement in board["placements"]
                        if placement["terminal"]["component"] != args["id"]
                    ]
                model["circuit"]["confirmations"] = []
            elif name == "ReplaceCircuit":
                self.fields(args, {"nets", "breadboards"})
                candidate = deepcopy(model)
                candidate["circuit"].update(deepcopy(args))
                circuit.analyze(component_registry.with_board(candidate), self.registry)
                model = candidate
                model["circuit"]["confirmations"] = []
            else:
                legacy = self.projection(before)
                # if name == "ReplaceBoard":
                    # self.fields(args, {"board"})
                    # if (
                    #     not isinstance(args["board"], str)
                    #     or args["board"] not in self.boards
                    # ):
                    #     raise ValueError("Choose a registered board profile.")
                    # legacy.update(
                    #     board=args["board"],
                    #     wiring={},
                    #     disconnected=[],
                    #     confirmations=[],
                    #     packageLock=None,
                    # )
                if name == "ReplaceBoard":
                    self.fields(args, {"board"})

                    new_board = args["board"]

                    if (
                        not isinstance(new_board, str)
                        or new_board not in self.boards
                    ):
                        raise ValueError("Choose a registered board profile.")

                    if model["hardware"]["board"] != new_board:

                        # Remove connections belonging to the previous board.
                        for net in model["circuit"].get("nets", []):
                            net["terminals"] = [
                                terminal
                                for terminal in net["terminals"]
                                if terminal["component"] != "$board"
                            ]

                        # Preserve valid module-to-module connections.
                        model["circuit"]["nets"] = [
                            net
                            for net in model["circuit"].get("nets", [])
                            if len(net["terminals"]) >= 2
                        ]

                        # Preserve breadboards but remove old board placements.
                        for breadboard in model["circuit"].get(
                            "breadboards", []
                        ):
                            breadboard["placements"] = [
                                placement
                                for placement in breadboard["placements"]
                                if placement["terminal"]["component"] != "$board"
                            ]

                        # Invalidate board-specific configuration.
                        legacy.update(
                            board=new_board,
                            wiring={},
                            disconnected=[],
                            confirmations=[],
                            packageLock=None,
                        )  
                elif name == "AddComponent":
                    self.fields(args, {"profile"})
                    profile = args["profile"]
                    if not isinstance(profile, str) or profile not in self.modules:
                        raise ValueError("Choose a registered component profile.")
                    if profile in legacy["modules"]:
                        raise ValueError(
                            "Repeated instances require a compatible multi-instance firmware adapter."
                        )
                    legacy["modules"].append(profile)
                    legacy.update(confirmations=[], packageLock=None)
                elif name == "RemoveComponent":
                    self.fields(args, {"component_id"})
                    component = next(
                        (
                            c
                            for c in model["hardware"]["components"]
                            if c["id"] == args["component_id"]
                        ),
                        None,
                    )
                    if not component:
                        raise ValueError("Choose an installed component identity.")
                    profile = component["profile"]
                    if profile not in self.modules:
                        raise ValueError(
                            "Use RemoveCircuitComponent for a circuit-only instance."
                        )
                    legacy["modules"].remove(profile)
                    legacy["wiring"] = {
                        key: value
                        for key, value in legacy.get("wiring", {}).items()
                        if not key.startswith(profile + ".")
                    }
                    legacy["disconnected"] = [
                        key
                        for key in legacy.get("disconnected", [])
                        if not key.startswith(profile + ".")
                    ]
                    for field in ("hardwareSettings", "displayDesigns", "calibration"):
                        if isinstance(legacy.get(field), dict):
                            legacy[field] = {
                                key: value
                                for key, value in legacy[field].items()
                                if key != profile and not key.startswith(profile + ".")
                            }
                    # Rules remain visible and invalid until explicitly repaired, never silently deleted.
                    legacy.update(confirmations=[], packageLock=None)
                elif name == "ReconnectPin":
                    self.fields(args, {"signal", "gpio", "disconnect"})
                    legacy = {
                        **legacy,
                        **{
                            key: value
                            for key, value in self.reconnect(
                                legacy, args["signal"], args["gpio"], args["disconnect"]
                            ).items()
                            if key != "validation"
                        },
                    }
                elif name == "ReplaceScenario":
                    self.fields(args, {"rules", "interval"})
                    if not isinstance(args["rules"], list):
                        raise ValueError("Scenario rules must be a list.")
                    legacy.update(
                        rules=deepcopy(args["rules"]), interval=args["interval"]
                    )
                elif name == "ReplaceDisplayDesigns":
                    self.fields(args, {"designs"})
                    if not isinstance(args["designs"], dict):
                        raise ValueError("Display designs must be an object.")
                    legacy["displayDesigns"] = deepcopy(args["designs"])
                    display.validate(legacy, self.modules)
                elif name == "SetSimulationConfiguration":
                    self.fields(args, {"configuration"})
                    if not isinstance(args["configuration"], dict):
                        raise ValueError("Simulation configuration must be an object.")
                    model["simulation"] = deepcopy(args["configuration"])
                else:
                    raise ValueError("Unsupported Project Core command.")
                if name != "SetSimulationConfiguration":
                    if "engineeringComponents" in legacy:
                        remaining = deepcopy(before.model["hardware"]["components"])
                        selected = []
                        for profile in legacy["modules"]:
                            item = next(
                                (
                                    item
                                    for item in remaining
                                    if item["profile"] == profile
                                ),
                                None,
                            )
                            if item is not None:
                                remaining.remove(item)
                            selected.append(
                                item
                                if item is not None
                                else {"id": profile, "profile": profile}
                            )
                        legacy["engineeringComponents"] = selected
                    converted = core.from_legacy(legacy)
                    # Preserve sections not owned by the legacy adapter.
                    for section in ("hardware", "circuit", "behavior"):
                        changes = dict(converted[section])
                        if section == "circuit":
                            changes.pop("nets", None)
                            changes.pop("breadboards", None)
                        if section == "hardware":
                            circuit_parts = [
                                deepcopy(item)
                                for item in model["hardware"].get("components", [])
                                if item["profile"] not in self.modules
                            ]
                            identities = {
                                item["profile"]: item["id"]
                                for item in model["hardware"].get("components", [])
                            }
                            for item in changes["components"]:
                                item["id"] = identities.get(item["profile"], item["id"])
                            changes["components"] = [
                                item
                                for item in changes["components"]
                                if item["profile"] in self.modules
                            ] + circuit_parts
                        model[section] = {**model[section], **changes}
                    model["display"] = converted["display"]
                    model["extensions"] = {
                        **model["extensions"],
                        "legacy": converted["extensions"]["legacy"],
                    }
            core.validate(model)
            snapshot = self.projects.commit(
                identifier, before.revision, model, workspace, name
            )
        projection = self.projection(snapshot)
        checks = self.validator(projection)
        self._publish_projection(snapshot, projection)
        return {**asdict(snapshot), "validation": checks}

    @staticmethod
    def fields(args, expected):
        if set(args) != expected:
            raise ValueError("Unexpected or missing engineering command arguments.")

    def _publish_projection(self, snapshot, projection):
        updated = time.time_ns() // 1000000
        self.db.execute(
            "UPDATE projects SET document=?,updated=? WHERE id=?",
            (core.encoded(projection), updated, snapshot.id),
        )
        self.db.execute(
            "INSERT INTO project_revisions(project_id,document,saved) VALUES(?,?,?)",
            (snapshot.id, core.encoded(projection), updated),
        )

    def tool_evidence(self, snapshot, operation, arguments):
        if operation.startswith("gps-"):
            return "gps", self.gps_evidence(snapshot, operation, arguments)
        if operation.startswith("mqtt-"):
            return "communication", self.mqtt_evidence(snapshot, operation, arguments)
        if operation == "circuit":
            self.fields(arguments, set())
            return "electrical", circuit.analyze(
                component_registry.with_board(snapshot.model), self.registry
            )
        if operation == "guided-build":
            self.fields(arguments, set())
            topology = snapshot.model["circuit"]
            electrical = circuit.analyze(
                component_registry.with_board(snapshot.model), self.registry
            )
            steps = [
                {
                    "action": "place",
                    "start": placement["terminal"],
                    "end": {"component": board["id"], "pin": placement["hole"]},
                }
                for board in topology.get("breadboards", [])
                for placement in board["placements"]
            ]
            steps.extend(
                {
                    "action": "connect",
                    "net": net["id"],
                    "start": net["terminals"][0],
                    "end": endpoint,
                }
                for net in topology.get("nets", [])
                for endpoint in net["terminals"][1:]
            )
            return "assembly", {
                "steps": steps,
                "errors": electrical["errors"],
                "warnings": electrical["warnings"],
                "physical_verified": False,
            }
        if operation in ("digital-truth-table", "digital-evaluate", "digital-source"):
            if "digital" not in snapshot.model:
                raise ValueError("Save a digital design before running this operation.")
            design = digital_logic.validate(snapshot.model["digital"])
            if operation == "digital-truth-table":
                self.fields(arguments, set())
                evidence = digital_logic.truth_table(design)
            elif operation == "digital-source":
                self.fields(arguments, {"language"})
                evidence = hdl.generate(design, arguments["language"])
            else:
                self.fields(arguments, {"events", "duration_ns"})
                frames = digital_logic.stimulus(
                    design, arguments["events"], arguments["duration_ns"]
                )
                evidence = {
                    "signal_origin": "simulated",
                    "backend": "logic-model",
                    "samples": digital_logic.simulate(design, frames),
                }
            return "digital", {**evidence, "scope": operation, "arguments": arguments}
        if operation in ("fpga-deployment-preflight", "fpga-deploy"):
            fields = {"result_id", "target", "bitstream_sha256"}
            self.fields(
                arguments,
                fields | {"confirmed"} if operation == "fpga-deploy" else fields,
            )
            if not isinstance(arguments["result_id"], str):
                raise ValueError("Choose a saved FPGA bitstream result.")
            build = self.result(snapshot.id, arguments["result_id"])
            if operation == "fpga-deploy":
                return "deployment", hdl_adapters.deployment_gate(
                    build, arguments, snapshot
                )
            return "deployment", hdl_adapters.deployment_preflight(
                build, arguments, snapshot
            )
        if operation in ("spice", "spice-netlist"):
            from . import spice, ngspice_adapter

            allowed = (
                ({"analysis"}, {"analysis", "backend"})
                if operation == "spice"
                else ({"analysis"},)
            )
            if set(arguments) not in allowed:
                raise ValueError(
                    "SPICE operations require a typed analysis configuration."
                )
            evidence = {
                **spice.generate(snapshot.model, self.registry, arguments["analysis"]),
                "scope": "spice-source-generation",
            }
            if operation == "spice":
                executed = ngspice_adapter.execute(
                    evidence["netlist"], backend=arguments.get("backend", "console")
                )
                evidence.update(
                    scope="electrical-simulation",
                    tool=executed["tool"],
                    log=executed["log"],
                    elapsed_seconds=executed["elapsed_seconds"],
                    result=spice.parse_ascii(executed["raw"]),
                )
            return "electrical", evidence
        if operation in ("pcb-export", "pcb-drc", "pcb-schematic", "pcb-fabrication"):
            from . import kicad_adapter

            self.fields(arguments, set())
            mode = {"pcb-schematic": "schematic", "pcb-fabrication": "fabrication"}.get(
                operation
            )
            return "pcb", kicad_adapter.execute(
                snapshot.model,
                self.registry,
                run_drc=operation == "pcb-drc",
                operation=mode,
            )
        raise ValueError("Unsupported engineering tool operation.")

    def mqtt_evidence(self, snapshot, operation, arguments):
        config = snapshot.model.get("communication", {})
        if operation == "mqtt-outbox":
            self.fields(arguments, set())
            rows = self.db.execute(
                "SELECT id, revision, semantic_hash, topic, retry_ms, attempts FROM mqtt_outbox "
                "WHERE project_id=? ORDER BY created_ms, id",
                (snapshot.id,),
            )
            messages = [
                {**dict(row), "stale": row["semantic_hash"] != snapshot.semantic_hash}
                for row in rows
            ]
            return {"scope": operation, "messages": messages}
        if operation in ("mqtt-discard", "mqtt-retry", "mqtt-queue"):
            if not self.db.in_transaction:
                self.db.execute("BEGIN IMMEDIATE")
            if self.projects.get(snapshot.id).revision != snapshot.revision:
                raise core.Conflict("Project revision changed before MQTT execution.")
        if operation == "mqtt-discard":
            self.fields(arguments, {"id"})
            if not isinstance(arguments["id"], str):
                raise ValueError("Select an existing MQTT outbox entry.")
            count = self.db.execute(
                "DELETE FROM mqtt_outbox WHERE project_id=? AND id=?",
                (snapshot.id, arguments["id"]),
            ).rowcount
            if not count:
                raise ValueError("Select an existing MQTT outbox entry.")
            return {"scope": operation, "state": "discarded", "id": arguments["id"]}
        if not config:
            raise ValueError("Configure a local MQTT broker first.")
        if operation == "mqtt-queue":
            self.fields(arguments, {"topic", "payload"})
            name = mqtt_local.topic(arguments["topic"])
            if name not in config["publish"]:
                raise ValueError(
                    "Authorize this outbound topic in the MQTT configuration."
                )
            result = mqtt_local.enqueue(self.db, snapshot, name, arguments["payload"])
        elif operation == "mqtt-retry":
            self.fields(arguments, {"id"})
            if not isinstance(arguments["id"], str):
                raise ValueError("Select an existing MQTT outbox entry.")
            result = mqtt_local.retry(self.db, snapshot, config, arguments["id"])
        elif operation == "mqtt-receive":
            self.fields(arguments, {"topic"})
            name = mqtt_local.topic(arguments["topic"])
            if name not in config["subscribe"]:
                raise ValueError(
                    "Authorize this inbound topic in the MQTT configuration."
                )
            result = mqtt_local.exchange(config, "receive", name=name)
        elif operation == "mqtt-status":
            self.fields(arguments, set())
            result = mqtt_local.exchange(config, "status")
        elif operation == "mqtt-provision":
            self.fields(arguments, set())
            result = mqtt_local.provision(config)
        else:
            raise ValueError("Unsupported MQTT operation.")
        return {"scope": operation, **result}

    def gps_evidence(self, snapshot, operation, arguments):
        config = snapshot.model["gps"]
        settings = snapshot.model["hardware"]["settings"].get("neo-6m", {})
        vertices = (
            geospatial.polygon(config["polygon"]) if "polygon" in config else None
        )
        circle = None
        if settings.get("geofenceEnabled"):
            centre = {
                "latitude": settings.get("geofenceLatitude", 0) / 1e6,
                "longitude": settings.get("geofenceLongitude", 0) / 1e6,
            }
            radius = settings.get(
                "geofenceRadius",
                self.modules["neo-6m"]["settings"]["geofenceRadius"]["default"],
            )
            circle = centre, radius
        # Cartography is presentation data. Changing it must retain receiver history.
        receiver = config.get("gpsd_device")
        acquisition = {
            key: config[key] for key in ("gpsd_device", "polygon") if key in config
        }
        topology = f"gpsd:{snapshot.id}:{core.digest(acquisition)}"
        if operation == "gps-live":
            self.fields(arguments, set())
            source, fix = gpsd.read(receiver)
            return {"scope": operation, "source": source, "observation": fix}
        if operation == "gps-record":
            self.fields(arguments, set())
            source, fix = gpsd.read(receiver)
            if not self.db.in_transaction:
                self.db.execute("BEGIN IMMEDIATE")
            current = self.projects.get(snapshot.id)
            if current.semantic_hash != snapshot.semantic_hash:
                raise core.Conflict("GPS configuration changed during acquisition.")
            duplicate = self.db.execute(
                "SELECT document FROM gps_observations WHERE topology=? AND device_id=? ORDER BY sequence DESC LIMIT 1",
                (topology, source),
            ).fetchone()
            if not (
                duplicate
                and fix["receiver_time"]
                and json.loads(duplicate[0]).get("receiver_time")
                == fix["receiver_time"]
            ):
                # Legacy rows retain their source revision. New captures carry a
                # separate acquisition identity so map edits do not split routes.
                stream = core.digest({"acquisition": acquisition, "settings": settings})
                gps.record(
                    self.db,
                    {
                        "id": source,
                        "topology": topology,
                        "revision": snapshot.semantic_hash,
                    },
                    {
                        **fix,
                        "source_revision": snapshot.revision,
                        "acquisition_revision": stream,
                    },
                )
            return {"scope": operation, "source": source, "observation": fix}
        if operation == "gps-replay":
            self.fields(arguments, {"source"})
            if arguments["source"] == "firmware":
                topology = self.validator(self.projection(snapshot))["revisions"].get(
                    "topology"
                )
                if not topology:
                    raise ValueError("Validate the firmware topology before replay.")
            elif arguments["source"] != "gpsd":
                raise ValueError("Choose firmware or gpsd route history.")
            rows = list(reversed(gps.history(self.db, topology)[:240]))
            route = geospatial.route_fence(gps.replay(rows, settings), vertices, circle)
            outline = config.get("polygon") or (
                geospatial.circle_outline(*circle) if circle else []
            )
            return {
                "scope": operation,
                "source": arguments["source"],
                "fence_outline": outline,
                **route,
            }
        if operation == "gps-fence-test":
            self.fields(arguments, {"points"})
            if (
                not isinstance(arguments["points"], list)
                or not 1 <= len(arguments["points"]) <= 240
            ):
                raise ValueError("Provide 1–240 simulated coordinate pairs.")
            frames = []
            for index, pair in enumerate(arguments["points"]):
                if not isinstance(pair, list) or len(pair) != 2:
                    raise ValueError(
                        "Each simulated point needs latitude and longitude."
                    )
                lat, lon = geospatial.point(*pair)
                frames.append(
                    {
                        "latitude": lat,
                        "longitude": lon,
                        "segment": 0,
                        "elapsed": index * 1000,
                    }
                )
            outline = config.get("polygon") or (
                geospatial.circle_outline(*circle) if circle else []
            )
            return {
                "scope": operation,
                "mode": "simulated",
                "fence_outline": outline,
                "duration_ms": (len(frames) - 1) * 1000,
                **geospatial.route_fence({"frames": frames}, vertices, circle),
            }
        if operation in ("gps-geodesic", "gps-project"):
            self.fields(
                arguments,
                {"latitude", "longitude"}
                | (
                    {"epsg"}
                    if operation == "gps-project"
                    else {"target_latitude", "target_longitude"}
                ),
            )
            coordinate = geospatial.point(arguments["latitude"], arguments["longitude"])
            evidence = (
                geospatial.project(coordinate, arguments["epsg"])
                if operation == "gps-project"
                else geospatial.geodesic(
                    coordinate,
                    geospatial.point(
                        arguments["target_latitude"], arguments["target_longitude"]
                    ),
                )
            )
            return {"scope": operation, **evidence}
        raise ValueError("Unsupported GPS operation.")

    def record_result(self, identifier, revision, semantic_hash, kind, evidence):
        current = self.projects.get(identifier)
        origin = self.db.execute(
            "SELECT semantic_hash FROM engineering_revisions WHERE project_id=? AND revision=?",
            (identifier, revision),
        ).fetchone()
        if type(revision) is not int or not origin or origin[0] != semantic_hash:
            raise ValueError(
                "Engineering result does not identify a real source revision."
            )
        if current.semantic_hash != semantic_hash:
            raise core.Conflict(
                "Engineering inputs changed while the operation ran; result is stale."
            )
        if not isinstance(kind, str) or kind not in (
            "validation",
            "simulation",
            "firmware",
            "build",
            "deployment",
            "diagnostics",
            "pcb",
            "electrical",
            "digital",
            "gps",
            "communication",
            "extension",
            "assembly",
        ):
            raise ValueError("Unsupported engineering result kind.")
        identifier_result = uuid.uuid4().hex
        self.db.execute(
            "INSERT INTO engineering_results VALUES(?,?,?,?,?,?,?)",
            (
                identifier_result,
                identifier,
                revision,
                semantic_hash,
                kind,
                core.encoded(evidence),
                time.time_ns() // 1000000,
            ),
        )
        return self.result(identifier, identifier_result)

    def result(self, identifier, result_id):
        current = self.projects.get(identifier)
        row = self.db.execute(
            "SELECT revision,semantic_hash,kind,evidence,created_ms FROM engineering_results WHERE id=? AND project_id=?",
            (result_id, identifier),
        ).fetchone()
        if not row:
            raise FileNotFoundError("Engineering result does not exist.")
        evidence = json.loads(row[3])
        stale = row[1] != current.semantic_hash or (
            row[2] == "deployment"
            and evidence.get("scope") == "fpga-deployment-preflight"
            and row[0] != current.revision
        )
        return {
            "id": result_id,
            "project_id": identifier,
            "revision": row[0],
            "semantic_hash": row[1],
            "kind": row[2],
            "evidence": evidence,
            "created_ms": row[4],
            "stale": stale,
        }
