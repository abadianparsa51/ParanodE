from contextlib import ExitStack
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from engine import server
from engine.native_ipc import NativeSession
from engine.project import new_project


class EngineeringHttpTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(patch.object(server, "DATA", Path(folder)))
        stack.enter_context(patch.object(server.Api, "log_message"))
        http = stack.enter_context(
            server.ThreadingHTTPServer(("127.0.0.1", 0), server.Api)
        )
        thread = threading.Thread(target=http.serve_forever)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(http.shutdown)
        self.client = HTTPConnection("127.0.0.1", http.server_port, timeout=5)
        self.addCleanup(self.client.close)
        self.project = server.save_project(new_project("proximity-led"))
        self.path = "/api/engineering/projects/" + self.project["id"]

    def call(self, path, data=None, headers=None):
        self.client.request(
            "GET" if data is None else "POST",
            path,
            None if data is None else json.dumps(data),
            {**({} if data is None else {"Content-Type": "application/json"}), **(headers or {})},
        )
        response = self.client.getresponse()
        return response.status, json.loads(response.read())

    def command(self, name, args, revision):
        return self.call(
            self.path + "/commands",
            {"expected_revision": revision, "command": name, "arguments": args},
        )

    def test_native_creation_is_visible_in_the_legacy_projection(self):
        native = NativeSession(server.DATA)
        project = native.handle(
            {"id": 1, "method": "createProject", "params": {"name": "Native workspace"}}
        )["result"]
        status, projects = self.call("/api/projects")
        self.assertEqual(status, 200)
        projected = next(row for row in projects if row["id"] == project["id"])
        self.assertEqual(projected["expected_revision"], 1)
        status, saved = self.call(
            "/api/projects/save", {**projected, "name": "Same project"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(saved["expected_revision"], 2)
        snapshot = native.handle(
            {"id": 2, "method": "snapshot", "params": {"project_id": project["id"]}}
        )["result"]
        self.assertEqual(snapshot["model"]["metadata"]["name"], "Same project")

    def test_revision_queries_commands_results_and_conflict_status(self):
        status, initial = self.call(self.path)
        self.assertEqual(status, 200)
        self.assertEqual(initial["revision"], 1)
        status, result = self.call(
            self.path + "/validate", {"expected_revision": 1, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["evidence"]["errors"], [])
        self.assertFalse(result["stale"])
        status, moved = self.command(
            "SetWorkspace", {"workspace": {"layout": {"zoom": 1.5}}}, 1
        )
        self.assertEqual(status, 200)
        self.assertEqual(moved["revision"], 2)
        self.assertFalse(self.call(self.path + "/results/" + result["id"])[1]["stale"])
        status, changed = self.command("ReplaceBoard", {"board": "esp32-s3-mini"}, 2)
        self.assertEqual(status, 200)
        self.assertTrue(self.call(self.path + "/results/" + result["id"])[1]["stale"])
        self.assertEqual(
            self.call("/api/projects/save", {**self.project, "name": "Concurrent tab"})[
                0
            ],
            409,
        )
        self.assertEqual(self.command("RenameProject", {"name": "Stale"}, 2)[0], 409)
        self.assertEqual(
            self.call(
                self.path + "/simulate",
                {"expected_revision": 2, "arguments": {"duration": 200, "inputs": []}},
            )[0],
            409,
        )
        status, trace = self.call(
            self.path + "/simulate",
            {"expected_revision": 3, "arguments": {"duration": 400, "inputs": []}},
        )
        self.assertEqual(status, 200)
        self.assertEqual(trace["kind"], "simulation")
        self.assertEqual(trace["evidence"]["mode"], "logical-simulation")
        events = self.call(self.path + "/events")[1]
        self.assertEqual(events["events"][-1]["revision"], 3)
        self.assertEqual(
            self.call(self.path + "/events?after=" + str(events["cursor"]))[1][
                "events"
            ],
            [],
        )
        self.assertEqual(self.call(self.path + "/events?after=-1")[0], 400)
        current = self.call("/api/projects")[1][0]
        self.assertEqual(current["board"], "esp32-s3-mini")
        self.assertEqual(current["expected_revision"], 3)

    def test_existing_project_requires_revision_on_compatibility_save(self):
        status, changed = self.command("RenameProject", {"name": "New name"}, 1)
        self.assertEqual(status, 200)
        unpinned = dict(self.project)
        del unpinned["expected_revision"]
        self.assertEqual(self.call("/api/projects/save", unpinned)[0], 409)
        saved = self.call(self.path)[1]
        self.assertEqual(saved["revision"], changed["revision"])
        self.assertEqual(saved["model"]["metadata"]["name"], "New name")

    def test_authenticated_event_stream_replays_and_scopes_the_outbox(self):
        import base64
        from websockets.exceptions import InvalidStatus
        from websockets.sync.client import connect

        base = f"127.0.0.1:{self.client.port}"
        with patch.dict(os.environ, {"PAOS_GATEWAY_TOKEN": "integration-test"}):
            self.assertEqual(self.call(self.path + "/event-ticket")[0], 401)
            credentials = base64.b64encode(b"operator:integration-test").decode()
            self.client.request(
                "GET", self.path + "/event-ticket",
                headers={"Authorization": "Basic " + credentials},
            )
            response = self.client.getresponse()
            self.assertEqual(response.status, 200)
            ticket = json.loads(response.read())["ticket"]

            def subscribe(path, origin):
                return connect(
                    "ws://" + base + path + "/event-stream?after=0",
                    origin=origin, subprotocols=[ticket], proxy=None,
                )

            other = "/api/engineering/projects/" + "0" * 32
            for path, origin in [(other, "http://" + base), (self.path, "http://foreign.invalid")]:
                with self.assertRaises(InvalidStatus) as rejected:
                    subscribe(path, origin)
                self.assertEqual(rejected.exception.response.status_code, 403)

            with subscribe(self.path, "http://" + base) as stream:
                initial = json.loads(stream.recv(timeout=3))
                self.assertEqual(initial["project_id"], self.project["id"])
                self.assertEqual(initial["revision"], 1)
                self.client.request(
                    "POST", self.path + "/commands",
                    json.dumps({"expected_revision": 1, "command": "RenameProject",
                                "arguments": {"name": "Events test"}}),
                    headers={"Authorization": "Basic " + credentials,
                             "Content-Type": "application/json"},
                )
                result = self.client.getresponse()
                self.assertEqual(result.status, 200)
                result.read()
                batch = json.loads(stream.recv(timeout=3))
                self.assertGreater(batch["cursor"], initial["cursor"])
                self.assertEqual(batch["revision"], 2)
                self.assertEqual(batch["events"][0]["command"], "RenameProject")

    def test_invalid_operation_cannot_mutate_or_execute_arbitrary_tools(self):
        self.assertEqual(self.command("RunShell", {"command": "arbitrary"}, 1)[0], 400)
        self.assertEqual(self.command("ReplaceBoard", {"board": "unknown"}, 1)[0], 400)
        self.assertEqual(self.call(self.path)[1]["revision"], 1)
        self.assertEqual(
            self.call(
                self.path + "/validate",
                {"expected_revision": 1, "arguments": {"unexpected": 1}},
            )[0],
            400,
        )

    def test_native_circuit_is_shared_and_cannot_silently_compile_legacy_wiring(self):
        _, catalog = self.call("/api/engineering/registry")
        self.assertIn("hc-sr04", catalog["profiles"])
        self.assertFalse(catalog["physical_verified"])
        nets = [
            {
                "id": "led-ground",
                "terminals": [
                    {"component": "led", "pin": "Cathode"},
                    {"component": "$board", "pin": "GND"},
                ],
            }
        ]
        status, updated = self.command(
            "ReplaceCircuit", {"nets": nets, "breadboards": []}, 1
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["model"]["circuit"]["nets"], nets)
        self.assertTrue(
            any(
                "verified firmware net-to-pin adapter" in error
                for error in updated["validation"]["errors"]
            )
        )
        status, result = self.call(
            self.path + "/circuit", {"expected_revision": 2, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["kind"], "electrical")
        self.assertFalse(result["evidence"]["physical_verified"])
        projection = self.call("/api/projects")[1][0]
        self.assertEqual(projection["engineeringCircuit"]["nets"], nets)
        status, rejected = self.call("/api/ide/generated", projection)
        self.assertEqual(status, 400)
        self.assertIn("verified firmware net-to-pin adapter", rejected["error"])
        self.command("ReplaceCircuit", {"nets": [], "breadboards": []}, 2)
        self.assertFalse(self.call(self.path)[1]["model"]["circuit"]["nets"])
        projection = self.call("/api/projects")[1][0]
        self.assertNotIn("engineeringCircuit", projection)
        self.assertEqual(self.call("/api/ide/generated", projection)[0], 200)

    def test_native_supported_graph_generates_exact_gpio_source_with_revision_evidence(
        self,
    ):
        project = new_project()
        project["modules"] = ["bh1750"]
        project["wiring"] = {"bh1750.SDA": 18, "bh1750.SCL": 19}
        self.project = server.save_project(project)
        self.path = "/api/engineering/projects/" + self.project["id"]
        nets = [
            {
                "id": name,
                "terminals": [
                    {"component": "bh1750", "pin": signal},
                    {"component": "$board", "pin": pin},
                ],
            }
            for name, signal, pin in [
                ("sda", "SDA", "21"),
                ("scl", "SCL", "22"),
                ("supply", "VCC", "3V3"),
                ("ground", "GND", "GND"),
            ]
        ]
        status, updated = self.command(
            "ReplaceCircuit", {"nets": nets, "breadboards": []}, 1
        )
        self.assertEqual(status, 200)
        self.assertEqual(updated["validation"]["errors"], [])
        status, evidence = self.call(
            self.path + "/validate", {"expected_revision": 2, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(evidence["revision"], 2)
        projection = next(
            project
            for project in self.call("/api/projects")[1]
            if project["id"] == self.project["id"]
        )
        status, generated = self.call("/api/ide/generated", projection)
        self.assertEqual(status, 200)
        source = next(
            file["content"]
            for file in generated["files"]
            if file["path"] == "src/main.cpp"
        )
        self.assertIn("constexpr int SDA_PIN = 21;", source)
        self.assertIn("constexpr int SCL_PIN = 22;", source)
        nets[0]["terminals"][1]["pin"] = "19"
        self.assertEqual(
            self.command("ReplaceCircuit", {"nets": nets, "breadboards": []}, 2)[0], 200
        )
        self.assertTrue(self.call(self.path + "/results/" + evidence["id"])[1]["stale"])

    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_actual_pcb_export_revision_mapping_and_invalidation(self):
        # An empty saved project isolates this export from the pre-existing LED circuit.
        self.project = server.save_project(new_project())
        self.path = "/api/engineering/projects/" + self.project["id"]
        for revision, identity in [(1, "r1"), (2, "r2")]:
            self.assertEqual(
                self.command(
                    "AddCircuitComponent",
                    {
                        "id": identity,
                        "profile": "ideal-resistor",
                        "parameters": {"resistance": 1000},
                    },
                    revision,
                )[0],
                200,
            )
        nets = [
            {
                "id": "shared",
                "terminals": [
                    {"component": "r1", "pin": "2"},
                    {"component": "r2", "pin": "1"},
                ],
            }
        ]
        self.assertEqual(
            self.command("ReplaceCircuit", {"nets": nets, "breadboards": []}, 3)[0], 200
        )
        layout = {
            "width_mm": 40,
            "height_mm": 30,
            "placements": [
                {
                    "component": id,
                    "footprint": "Resistor_SMD:R_0603_1608Metric",
                    "pads": {"1": "1", "2": "2"},
                    "x_mm": 10 + index * 10,
                    "y_mm": 10,
                    "rotation_deg": 0,
                }
                for index, id in enumerate(["r1", "r2"])
            ],
        }
        status, updated = self.command("ReplacePCBLayout", {"layout": layout}, 4)
        self.assertEqual(status, 200)
        self.assertEqual(updated["model"]["pcb"], layout)
        status, result = self.call(
            self.path + "/pcb-export", {"expected_revision": 5, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["revision"], 5)
        self.assertEqual(result["kind"], "pcb")
        status, drc = self.call(
            self.path + "/pcb-drc", {"expected_revision": 5, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(drc["revision"], 5)
        self.assertEqual(drc["evidence"]["drc"]["state"], "violations")
        self.assertEqual(len(drc["evidence"]["drc"]["report"]["unconnected_items"]), 1)
        self.assertFalse(drc["evidence"]["manufacturing_ready"])
        status, schematic = self.call(
            self.path + "/pcb-schematic", {"expected_revision": 5, "arguments": {}}
        )
        self.assertEqual(status, 200)
        self.assertEqual(schematic["revision"], 5)
        self.assertIn("erc", schematic["evidence"])
        self.assertIn("project.kicad_sch", {
            artifact["name"] for artifact in schematic["evidence"]["schematic_artifacts"]
        })
        status, failure = self.call(
            self.path + "/pcb-fabrication", {"expected_revision": 5, "arguments": {}}
        )
        self.assertEqual(status, 400)
        self.assertIn("requires linked routing", failure["error"])
        mapped = result["evidence"]["verified_pad_nets"]
        self.assertEqual(mapped["r1:2"], mapped["r2:1"])
        self.assertFalse(result["evidence"]["manufacturing_ready"])
        self.assertEqual(
            self.call(
                self.path + "/pcb-export", {"expected_revision": 4, "arguments": {}}
            )[0],
            409,
        )
        self.command("SetWorkspace", {"workspace": {"zoom": 2}}, 5)
        self.assertFalse(self.call(self.path + "/results/" + result["id"])[1]["stale"])
        self.command(
            "SetCircuitComponentParameters",
            {"id": "r1", "parameters": {"resistance": 2200}},
            6,
        )
        self.assertTrue(self.call(self.path + "/results/" + result["id"])[1]["stale"])

        status, source = self.call(
            self.path + "/pcb-schematic", {"expected_revision": 7, "arguments": {}}
        )
        self.assertEqual(status, 200)
        route = self.path + "/native-working-copies"
        request = {"expected_revision": 7, "result_id": source["id"]}
        self.assertEqual(self.call(route, request)[0], 403)
        import base64
        import hashlib

        credentials = base64.b64encode(b"operator:integration-test").decode()
        headers = {"Authorization": "Basic " + credentials}
        with patch.dict(os.environ, {"PAOS_GATEWAY_TOKEN": "integration-test"}):
            self.assertEqual(self.call(route, request)[0], 401)
            self.assertEqual(self.call(route, {**request, "expected_revision": 4}, headers)[0], 409)
            status, session = self.call(route, request, headers)
            self.assertEqual(status, 201)
            self.assertEqual(session["source_revision"], 7)
            self.assertEqual(session["source_result_id"], source["id"])
            viewer_route = route + "/" + session["id"] + "/display-"
            self.assertEqual(self.call(viewer_route + "status")[0], 401)
            status, info = self.call(viewer_route + "status", headers=headers)
            self.assertEqual(status, 200)
            self.assertFalse(info["running"])
            self.assertEqual(self.call(viewer_route + "ticket", headers=headers)[0], 409)
            self.assertEqual(self.call(viewer_route + "stream", headers=headers)[0], 403)
            names = {item["name"] for item in session["files"]}
            self.assertTrue({"project.kicad_pcb", "project.kicad_sch", "project.kicad_pro"} <= names)
            folder = server.DATA / "native-app-sessions" / session["id"]
            for item in session["files"]:
                data = (folder / item["name"]).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), item["sha256"])
            import subprocess
            from engine.kicad_adapter import installed

            board = folder / "project.kicad_pcb"
            commit = route + "/" + session["id"] + "/commit"
            schematic_file = folder / "project.kicad_sch"
            initial = schematic_file.read_bytes()
            review = route + "/" + session["id"] + "/review"
            self.assertEqual(self.call(review)[0], 401)
            status, details = self.call(review, headers=headers)
            self.assertEqual(status, 200)
            self.assertTrue(details["source_compatible"])
            self.assertEqual({item["state"] for item in details["files"]}, {"unchanged"})
            schematic_file.write_bytes(initial + b"\n")
            status, details = self.call(review, headers=headers)
            self.assertEqual(status, 200)
            self.assertIn({
                "name": "project.kicad_sch", "state": "modified", "blocks_import": True,
            }, details["files"])
            self.assertEqual(details["current_revision"], 7)
            self.assertEqual(self.call(commit, {"expected_revision": 7}, headers)[0], 400)
            schematic_file.write_bytes(initial)
            _, python, _ = installed()
            # SaveBoard also writes project preferences beside its target.
            edited = server.DATA / "edited.kicad_pcb"
            edited.write_bytes(board.read_bytes())
            subprocess.run(
                [str(python), "-I", "-c", """
import pcbnew as pcb, sys
board = pcb.LoadBoard(sys.argv[1])
pads = {p.GetReference(): {pad.GetNumber(): pad for pad in p.Pads()} for p in board.GetFootprints()}
start, end = pads['r1']['2'], pads['r2']['1']
track = pcb.PCB_TRACK(board)
track.SetStart(start.GetPosition())
track.SetEnd(end.GetPosition())
track.SetWidth(pcb.FromMM(0.25))
track.SetLayer(pcb.F_Cu)
track.SetNet(start.GetNet())
board.Add(track)
assert pcb.SaveBoard(sys.argv[1], board)
""", str(edited)],
                check=True, timeout=30,
            )
            board.write_bytes(edited.read_bytes())
            status, imported = self.call(commit, {"expected_revision": 7}, headers)
            self.assertEqual(status, 200, imported)
            self.assertEqual(imported["revision"], 8)
            linked = imported["model"]["artifacts"]["kicad_routing"]
            self.assertEqual(len(linked["tracks"]), 1)
            self.assertEqual(base64.b64decode(linked["native_board"]["content"]), board.read_bytes())
            status, exported = self.call(
                self.path + "/pcb-export", {"expected_revision": 8, "arguments": {}}, headers
            )
            self.assertEqual(status, 200)
            self.assertEqual(base64.b64decode(exported["evidence"]["artifact"]["content"]), board.read_bytes())
            self.assertFalse(self.call(review, headers=headers)[1]["source_compatible"])
            self.assertEqual(self.call(commit, {"expected_revision": 8}, headers)[0], 409)
            self.assertEqual(self.call(route + "/" + session["id"] + "/discard", {}, headers)[0], 200)
            self.assertFalse(folder.exists())
            status, source = self.call(
                self.path + "/pcb-schematic", {"expected_revision": 8, "arguments": {}}, headers
            )
            self.assertEqual(status, 200)
            status, copy = self.call(
                route, {"expected_revision": 8, "result_id": source["id"]}, headers
            )
            self.assertEqual(status, 201)
            managed = server.DATA / "native-app-sessions" / copy["id"] / "project.kicad_pcb"
            edited.write_bytes(managed.read_bytes())
            subprocess.run(
                [str(python), "-I", "-c", """
import pcbnew as pcb, sys
board = pcb.LoadBoard(sys.argv[1])
footprint = next(p for p in board.GetFootprints() if p.GetReference() == 'r1')
footprint.SetPosition(footprint.GetPosition() + pcb.VECTOR2I(pcb.FromMM(1), 0))
track = next(iter(board.GetTracks()))
via = pcb.PCB_VIA(board)
via.SetPosition(track.GetEnd())
via.SetLayerPair(pcb.F_Cu, pcb.B_Cu)
via.SetWidth(pcb.FromMM(0.6))
via.SetDrill(pcb.FromMM(0.3))
via.SetNet(track.GetNet())
board.Add(via)
zone = pcb.ZONE(board)
zone.SetLayer(pcb.B_Cu)
zone.SetNet(track.GetNet())
outline = zone.Outline()
outline.NewOutline()
for x, y in [(2, 2), (20, 2), (20, 20), (2, 20)]:
    outline.Append(pcb.FromMM(x), pcb.FromMM(y))
board.Add(zone)
assert pcb.SaveBoard(sys.argv[1], board)
footprint.SetReference('unmapped')
assert pcb.SaveBoard(sys.argv[2], board)
""", str(edited), str(edited.with_name("unmapped.kicad_pcb"))],
                check=True, timeout=30,
            )
            commit = route + "/" + copy["id"] + "/commit-documents"
            managed.write_bytes(edited.with_name("unmapped.kicad_pcb").read_bytes())
            self.assertEqual(self.call(commit, {"expected_revision": 8}, headers)[0], 400)
            managed.write_bytes(edited.read_bytes())
            status, _ = self.call(self.path + "/commands", {
                "expected_revision": 8,
                "command": "SetWorkspace",
                "arguments": {"workspace": {"nativeWindows": {"pcb": {"minimized": True}}}},
            }, headers)
            self.assertEqual(status, 200)
            self.assertEqual(self.call(commit, {"expected_revision": 8}, headers)[0], 409)
            status, imported = self.call(commit, {"expected_revision": 9}, headers)
            self.assertEqual(status, 200, imported)
            self.assertEqual(imported["revision"], 10)
            self.assertIn(b"(via", edited.read_bytes())
            self.assertIn(b"(zone", edited.read_bytes())
            native = imported["model"]["artifacts"]["kicad_project"]
            self.assertEqual(native["base_revision"], 8)
            self.assertEqual(base64.b64decode(native["board"]["content"]), edited.read_bytes())
            status, exported = self.call(
                self.path + "/pcb-export", {"expected_revision": 10, "arguments": {}}, headers
            )
            self.assertEqual(status, 200, exported)
            self.assertEqual(exported["evidence"]["routing"], "NATIVE_GEOMETRY")
            self.assertEqual(base64.b64decode(exported["evidence"]["artifact"]["content"]), edited.read_bytes())


    def test_multiple_ideal_components_preserve_parameters_through_legacy_save(self):
        first = {
            "id": "r1",
            "profile": "ideal-resistor",
            "parameters": {"resistance": 1000},
        }
        second = {
            "id": "r2",
            "profile": "ideal-resistor",
            "parameters": {"resistance": 2000},
        }
        self.assertEqual(self.command("AddCircuitComponent", first, 1)[0], 200)
        status, added = self.command("AddCircuitComponent", second, 2)
        self.assertEqual(status, 200)
        native = [
            c
            for c in added["model"]["hardware"]["components"]
            if c["profile"] == "ideal-resistor"
        ]
        self.assertEqual(native, [first, second])
        projection = self.call("/api/projects")[1][0]
        projection["name"] = "Native with passives"
        self.assertEqual(self.call("/api/projects/save", projection)[0], 200)
        restored = self.call(self.path)[1]
        self.assertEqual(
            [
                c
                for c in restored["model"]["hardware"]["components"]
                if c["profile"] == "ideal-resistor"
            ],
            [first, second],
        )
        self.assertEqual(
            self.command("RemoveCircuitComponent", {"id": "r1"}, restored["revision"])[
                0
            ],
            200,
        )
        self.assertEqual(self.call("/api/projects/save", projection)[0], 409)

    def test_legacy_save_cannot_drop_new_studio_sections_or_native_circuit(self):
        _, configured = self.command(
            "SetSimulationConfiguration",
            {"configuration": {"seed": 42, "clock": "virtual"}},
            1,
        )
        project = self.call("/api/projects")[1][0]
        project["name"] = "Changed from compatibility UI"
        self.assertEqual(self.call("/api/projects/save", project)[0], 200)
        snapshot = self.call(self.path)[1]
        self.assertEqual(
            snapshot["model"]["simulation"], {"seed": 42, "clock": "virtual"}
        )
        native = {
            "id": "r1",
            "profile": "ideal-resistor",
            "parameters": {"resistance": 1000},
        }
        self.assertEqual(
            self.command("AddCircuitComponent", native, snapshot["revision"])[0], 200
        )
        project = self.call("/api/projects")[1][0]
        del project["engineeringComponents"]
        self.assertEqual(self.call("/api/projects/save", project)[0], 400)
        _, latest = self.call(self.path)
        self.assertEqual(
            self.command(
                "RemoveComponent", {"component_id": "led"}, latest["revision"]
            )[0],
            200,
        )
        self.assertTrue(
            any(
                c["id"] == "r1"
                for c in self.call(self.path)[1]["model"]["hardware"]["components"]
            )
        )

    @unittest.skipUnless(
        os.environ.get("PARANODE_NGSPICE"), "Real ngspice console is not configured"
    )
    def test_real_spice_http_is_bound_to_canonical_revision_and_invalidates_after_edit(
        self,
    ):
        from test_spice import divider, REFERENCE

        self.command("RemoveComponent", {"component_id": "hc-sr04"}, 1)
        self.command("RemoveComponent", {"component_id": "led"}, 2)
        self.command("ReplaceScenario", {"rules": [], "interval": 200}, 3)
        model = divider()
        revision = 4
        for component in model["hardware"]["components"]:
            self.assertEqual(
                self.command("AddCircuitComponent", component, revision)[0], 200
            )
            revision += 1
        self.assertEqual(
            self.command("ReplaceCircuit", model["circuit"], revision)[0], 200
        )
        revision += 1
        status, generated = self.call(
            self.path + "/spice-netlist",
            {
                "expected_revision": revision,
                "arguments": {"analysis": {"type": "op", "reference": REFERENCE}},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(generated["evidence"]["scope"], "spice-source-generation")
        self.assertNotIn("result", generated["evidence"])
        status, observed = self.call(
            self.path + "/spice",
            {
                "expected_revision": revision,
                "arguments": {"analysis": {"type": "op", "reference": REFERENCE}},
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(observed["revision"], revision)
        self.assertEqual(observed["evidence"]["scope"], "electrical-simulation")
        self.assertEqual(observed["evidence"]["tool"]["name"], "ngspice")
        values = observed["evidence"]["result"]["vectors"]
        node = next(
            node
            for node, ends in observed["evidence"]["nodes"].items()
            if {"component": "r1", "pin": "2"} in ends
        )
        self.assertAlmostEqual(
            next(v["values"][0] for v in values if v["name"] == "v(" + node + ")"),
            2.5,
            places=8,
        )
        self.assertEqual(
            self.call("/api/engineering/tools")[1]["ngspice"]["state"], "available"
        )
        changed = self.command(
            "SetCircuitComponentParameters",
            {"id": "r2", "parameters": {"resistance": 2000}},
            revision,
        )
        self.assertEqual(changed[0], 200)
        self.assertEqual(
            changed[1]["model"]["circuit"]["nets"], model["circuit"]["nets"]
        )
        self.assertTrue(self.call(self.path + "/results/" + observed["id"])[1]["stale"])

        status, rerun = self.call(
            self.path + "/spice",
            {
                "expected_revision": revision + 1,
                "arguments": {"analysis": {"type": "op", "reference": REFERENCE}},
            },
        )
        self.assertEqual(status, 200)
        values = rerun["evidence"]["result"]["vectors"]
        self.assertAlmostEqual(
            next(v["values"][0] for v in values if v["name"] == "v(" + node + ")"),
            10 / 3,
            places=8,
        )
