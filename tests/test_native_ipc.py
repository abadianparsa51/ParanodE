import json, os, subprocess, sys, tempfile, unittest
import base64, hashlib
from pathlib import Path
from engine import storage, project_core
from engine.project import new_project


class NativeIPCTests(unittest.TestCase):
    def test_firmware_drafts_round_trip_large_native_sources_and_history(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            with storage.database(data) as db:
                project_core.ProjectRepository(db).commit(
                    "source-project",
                    0,
                    project_core.from_legacy(new_project()),
                    {},
                    "NativeAcceptance",
                )
            project = {"project_id": "source-project"}
            files = [
                {"path": name, "content": "// " + ("c" * 60000) + "\n"}
                for name in ("user/main.cpp", "user/helper.cpp")
            ]
            updated = [{"path": "user/main.cpp", "content": "void setup() {}\n"}]
            revision_zero = {**project, "expected_revision": 0, "files": files}
            requests = [
                ("sourceDraft", project),
                ("saveSourceDraft", revision_zero),
                ("saveSourceDraft", {**revision_zero, "files": updated}),
                (
                    "saveSourceDraft",
                    {**project, "expected_revision": 1, "files": updated},
                ),
                ("sourceDraft", {**project, "revision": 1}),
                ("sourceDraft", project),
            ]
            run = subprocess.run(
                [sys.executable, "-m", "engine.native_ipc", "--data", folder],
                input="".join(
                    json.dumps({"id": i, "method": method, "params": params}) + "\n"
                    for i, (method, params) in enumerate(requests)
                ),
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            empty, first, stale, second, historical, current = map(
                json.loads, run.stdout.splitlines()
            )
            self.assertEqual(empty["result"]["revision"], 0)
            self.assertEqual(first["result"]["revision"], 1)
            self.assertEqual(stale["error"]["code"], "conflict")
            self.assertEqual(second["result"]["revision"], 2)
            self.assertEqual(historical["result"]["files"], list(reversed(files)))
            self.assertEqual(current["result"]["files"], updated)
            self.assertEqual(
                [item["revision"] for item in current["result"]["history"]], [2, 1]
            )

    def test_actual_process_without_http_preserves_revisions(self):
        with tempfile.TemporaryDirectory() as folder:
            with storage.database(Path(folder)) as db:
                project_core.ProjectRepository(db).commit(
                    "native-project",
                    0,
                    project_core.from_legacy(new_project()),
                    {},
                    "NativeAcceptance",
                )
            requests = [
                {
                    "id": 1,
                    "method": "snapshot",
                    "params": {"project_id": "native-project"},
                },
                {
                    "id": 2,
                    "method": "command",
                    "params": {
                        "project_id": "native-project",
                        "request": {
                            "expected_revision": 1,
                            "command": "RenameProject",
                            "arguments": {"name": "Native PEE"},
                        },
                    },
                },
                {
                    "id": 3,
                    "method": "command",
                    "params": {
                        "project_id": "native-project",
                        "request": {
                            "expected_revision": 1,
                            "command": "RenameProject",
                            "arguments": {"name": "Stale"},
                        },
                    },
                },
                {
                    "id": 4,
                    "method": "firmware",
                    "params": {"project_id": "native-project", "expected_revision": 2},
                },
            ]
            run = subprocess.run(
                [sys.executable, "-m", "engine.native_ipc", "--data", folder],
                input="\n".join(json.dumps(r) for r in requests) + "\n",
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            responses = [json.loads(line) for line in run.stdout.splitlines()]
            self.assertEqual(responses[0]["result"]["revision"], 1)
            self.assertEqual(
                responses[1]["result"]["model"]["metadata"]["name"], "Native PEE"
            )
            self.assertEqual(responses[2]["error"]["code"], "conflict")
            self.assertEqual(responses[3]["result"]["revision"], 2)
            self.assertIn("void setup()", responses[3]["result"]["evidence"]["source"])

    def test_simulation_provenance_conflict_and_invalid_input(self):
        with tempfile.TemporaryDirectory() as folder:
            with storage.database(Path(folder)) as db:
                project_core.ProjectRepository(db).commit(
                    "scenario-native",
                    0,
                    project_core.from_legacy(new_project("proximity-led")),
                    {},
                    "NativeScenarioAcceptance",
                )
            base = {
                "project_id": "scenario-native",
                "expected_revision": 1,
                "duration": 1000,
                "inputs": [{"at": 0, "sensor": "hc-sr04", "value": 20}],
            }
            requests = [
                {"id": 1, "method": "simulate", "params": base},
                {
                    "id": 2,
                    "method": "simulate",
                    "params": {**base, "expected_revision": 0},
                },
                {
                    "id": 3,
                    "method": "simulate",
                    "params": {
                        **base,
                        "inputs": [{"at": 0, "sensor": "hc-sr04", "value": -1}],
                    },
                },
            ]
            run = subprocess.run(
                [sys.executable, "-m", "engine.native_ipc", "--data", folder],
                input="\n".join(json.dumps(r) for r in requests) + "\n",
                capture_output=True,
                text=True,
                timeout=30,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            responses = [json.loads(line) for line in run.stdout.splitlines()]
            result = responses[0]["result"]
            self.assertEqual(result["revision"], 1)
            self.assertEqual(result["kind"], "simulation")
            self.assertTrue(
                any(
                    row["outputs"].get("led") == 1
                    for row in result["evidence"]["trace"]
                )
            )
            self.assertEqual(responses[1]["error"]["code"], "conflict")
            self.assertEqual(responses[2]["error"]["code"], "invalid_request")

    def test_oversize_fails_closed(self):
        with tempfile.TemporaryDirectory() as folder:
            run = subprocess.run(
                [sys.executable, "-m", "engine.native_ipc", "--data", folder],
                input="x" * 100001,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertEqual(run.returncode, 2)
            self.assertEqual(
                json.loads(run.stdout)["error"]["code"], "message_too_large"
            )

    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_schematic_erc_uses_current_project_and_hashes_artifacts(self):
        with tempfile.TemporaryDirectory() as folder:
            model = project_core.from_legacy(new_project())
            model["hardware"]["components"] = [
                {
                    "id": "r1",
                    "profile": "ideal-resistor",
                    "parameters": {"resistance": 1000},
                }
            ]
            with storage.database(Path(folder)) as db:
                project_core.ProjectRepository(db).commit(
                    "native-schematic", 0, model, {}, "NativeSchematicAcceptance"
                )
            layout = {
                "width_mm": 40,
                "height_mm": 30,
                "placements": [
                    {
                        "component": "r1",
                        "footprint": "Resistor_SMD:R_0603_1608Metric",
                        "pads": {"1": "1", "2": "2"},
                        "x_mm": 10,
                        "y_mm": 10,
                        "rotation_deg": 0,
                    }
                ],
            }
            command = {
                "expected_revision": 1,
                "command": "ReplacePCBLayout",
                "arguments": {"layout": layout},
            }
            tool = {
                "project_id": "native-schematic",
                "expected_revision": 2,
                "operation": "pcb-schematic",
                "arguments": {},
            }
            requests = [
                {
                    "id": 1,
                    "method": "command",
                    "params": {"project_id": "native-schematic", "request": command},
                },
                {"id": 2, "method": "tool", "params": tool},
                {"id": 3, "method": "tool", "params": {**tool, "expected_revision": 1}},
            ]
            run = subprocess.run(
                [sys.executable, "-m", "engine.native_ipc", "--data", folder],
                input="\n".join(json.dumps(item) for item in requests) + "\n",
                capture_output=True,
                text=True,
                timeout=150,
            )
            self.assertEqual(run.returncode, 0, run.stderr)
            saved, checked, stale = map(json.loads, run.stdout.splitlines())
            self.assertEqual(saved["result"]["model"]["pcb"], layout)
            evidence = checked["result"]["evidence"]
            self.assertEqual(checked["result"]["revision"], 2)
            self.assertEqual(evidence["erc"]["state"], "passed")
            self.assertFalse(evidence["physical_verified"])
            self.assertEqual(len(evidence["schematic_artifacts"]), 6)
            for artifact in evidence["schematic_artifacts"]:
                self.assertEqual(
                    hashlib.sha256(
                        base64.b64decode(artifact["content"], validate=True)
                    ).hexdigest(),
                    artifact["sha256"],
                )
            self.assertEqual(stale["error"]["code"], "conflict")

    @unittest.skipUnless(os.environ.get("PARANODE_KICAD"), "Real KiCad not configured")
    def test_import_tracks_round_trips_real_kicad_board(self):
        from engine.kicad_adapter import installed
        from engine.native_ipc import NativeSession

        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            model = project_core.from_legacy(new_project())
            model["hardware"]["components"] = [
                {
                    "id": part,
                    "profile": "ideal-resistor",
                    "parameters": {"resistance": 1000},
                }
                for part in ("r1", "r2")
            ]
            model["circuit"]["nets"] = [
                {
                    "id": "shared",
                    "terminals": [
                        {"component": "r1", "pin": "2"},
                        {"component": "r2", "pin": "1"},
                    ],
                }
            ]
            model["pcb"] = {
                "width_mm": 40,
                "height_mm": 30,
                "placements": [
                    {
                        "component": part,
                        "footprint": "Resistor_SMD:R_0603_1608Metric",
                        "pads": {"1": "1", "2": "2"},
                        "x_mm": index * 10,
                        "y_mm": 10,
                        "rotation_deg": 0,
                    }
                    for index, part in enumerate(("r1", "r2"), 1)
                ],
            }
            with storage.database(data) as db:
                project_core.ProjectRepository(db).commit(
                    "native-routing", 0, model, {}, "NativeRoutingAcceptance"
                )
            session = NativeSession(data)
            context = {"project_id": "native-routing", "expected_revision": 1}
            result = session.dispatch(
                {
                    "id": 1,
                    "method": "tool",
                    "params": {**context, "operation": "pcb-export", "arguments": {}},
                }
            )
            board = data / "edited.kicad_pcb"
            board.write_bytes(
                base64.b64decode(
                    result["evidence"]["artifact"]["content"], validate=True
                )
            )
            _, python, _ = installed()
            subprocess.run(
                [
                    str(python),
                    "-I",
                    "-c",
                    """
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
footprint = next(iter(board.GetFootprints()))
footprint.SetPosition(footprint.GetPosition() + pcb.VECTOR2I(pcb.FromMM(1), 0))
assert pcb.SaveBoard(sys.argv[2], board)
""",
                    str(board),
                    str(data / "moved-footprint.kicad_pcb"),
                ],
                check=True,
                timeout=30,
            )
            params = {**context, "base_result_id": result["id"], "path": str(board)}
            rejected = session.handle(
                {
                    "id": 2,
                    "method": "importPcbTracks",
                    "params": {
                        **params,
                        "path": str(data / "moved-footprint.kicad_pcb"),
                    },
                }
            )
            self.assertIn(
                "more than supported track geometry", rejected["error"]["message"]
            )
            imported = session.dispatch(
                {"id": 2, "method": "importPcbTracks", "params": params}
            )
            routing = imported["model"]["artifacts"]["kicad_routing"]
            self.assertEqual(imported["revision"], 2)
            self.assertEqual(len(routing["tracks"]), 1)
            self.assertEqual(
                routing["external_board_sha256"],
                hashlib.sha256(board.read_bytes()).hexdigest(),
            )
            self.assertEqual(
                session.handle(
                    {"id": 3, "method": "importPcbTracks", "params": params}
                )["error"]["code"],
                "conflict",
            )
            exported = session.dispatch(
                {
                    "id": 4,
                    "method": "tool",
                    "params": {
                        **context,
                        "expected_revision": 2,
                        "operation": "pcb-export",
                        "arguments": {},
                    },
                }
            )
            self.assertEqual(exported["evidence"]["routing"], "LINKED_TRACKS")
            self.assertEqual(exported["evidence"]["verified_tracks"], routing["tracks"])
            pads = exported["evidence"]["copper_pads"]
            self.assertEqual(len(pads), 4)
            self.assertTrue(
                all(pad["layer"] == "F.Cu" and pad["outlines_nm"] for pad in pads)
            )
            route = routing["tracks"][0]
            self.assertEqual(
                {tuple(pad["center_nm"]) for pad in pads if pad["net"] == route["net"]},
                {tuple(route["start_nm"]), tuple(route["end_nm"])},
            )
            track = {
                **routing["tracks"][0],
                "layer": "B.Cu",
                "end_nm": [21_000_000, 12_000_000],
            }
            edit = {
                "expected_revision": 2,
                "command": "AddKiCadTrack",
                "arguments": {"base_result_id": exported["id"], "track": track},
            }
            added = session.dispatch(
                {
                    "id": 5,
                    "method": "command",
                    "params": {"project_id": "native-routing", "request": edit},
                }
            )
            self.assertEqual(added["revision"], 3)
            self.assertEqual(
                added["model"]["artifacts"]["kicad_routing"]["tracks"],
                [*routing["tracks"], track],
            )
            checked = session.dispatch(
                {
                    "id": 6,
                    "method": "tool",
                    "params": {
                        **context,
                        "expected_revision": 3,
                        "operation": "pcb-drc",
                        "arguments": {},
                    },
                }
            )
            self.assertEqual(
                checked["evidence"]["verified_tracks"], [*routing["tracks"], track]
            )
            self.assertFalse(checked["evidence"]["manufacturing_ready"])


if __name__ == "__main__":
    unittest.main()
