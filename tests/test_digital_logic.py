import copy
import importlib.util
from pathlib import Path
import tempfile
import unittest

from engine import digital_logic as logic, project_core, storage
from engine.native_ipc import NativeSession
from engine.project import new_project

XOR = {
    "version": 1,
    "inputs": [{"id": "a", "width": 1}, {"id": "b", "width": 1}],
    "nodes": [{"id": "gate", "op": "xor", "width": 1, "args": ["a", "b"]}],
    "outputs": [{"id": "out", "width": 1, "source": "gate"}],
}
COUNTER = {
    "version": 1,
    "inputs": [{"id": "clk", "width": 1}, {"id": "reset", "width": 1}],
    "nodes": [
        {
            "id": "q",
            "width": 2,
            "op": "register",
            "args": ["next-q"],
            "clock": "clk",
            "initial": 3,
        },
        {"id": "zero", "width": 2, "op": "constant", "args": [], "value": 0},
        {"id": "one", "width": 2, "op": "constant", "args": [], "value": 1},
        {"id": "inc", "width": 2, "op": "add", "args": ["q", "one"]},
        {"id": "next-q", "width": 2, "op": "mux", "args": ["reset", "zero", "inc"]},
    ],
    "outputs": [{"id": "count", "width": 2, "source": "q"}],
}
COUNTER_EVENTS = [
    {"at_ns": 0, "values": {"clk": 0, "reset": 0}},
    {"at_ns": 5, "values": {"clk": 1}},
    {"at_ns": 10, "values": {"clk": 0}},
    {"at_ns": 15, "values": {"clk": 1}},
    {"at_ns": 20, "values": {"clk": 0, "reset": 1}},
    {"at_ns": 25, "values": {"clk": 1}},
]


class DigitalLogicTests(unittest.TestCase):
    def test_xor_truth_table_and_unsupported_width(self):
        table = logic.truth_table(logic.validate(XOR))
        self.assertEqual([row["outputs"]["out"] for row in table["rows"]], [0, 1, 1, 0])
        wide = copy.deepcopy(XOR)
        for group in ("inputs", "nodes", "outputs"):
            for item in wide[group]:
                item["width"] = 8
        with self.assertRaisesRegex(ValueError, "10 input bits"):
            logic.truth_table(logic.validate(wide))

    def test_clocked_counter_wrap_and_synchronous_reset(self):
        design = logic.validate(COUNTER)
        with self.assertRaisesRegex(ValueError, "clocked simulation"):
            logic.truth_table(design)
        samples = logic.simulate(design, logic.stimulus(design, COUNTER_EVENTS, 30))
        self.assertEqual(
            [frame["values"]["count"] for frame in samples], [3, 0, 0, 1, 1, 0]
        )
        mixed = copy.deepcopy(COUNTER_EVENTS)
        mixed[1]["values"]["reset"] = 1
        with self.assertRaisesRegex(ValueError, "before a rising"):
            logic.stimulus(design, mixed, 30)

    def test_feedback_requires_register_and_clock_is_not_data(self):
        cyclic = copy.deepcopy(XOR)
        cyclic["nodes"][0]["args"][0] = "gate"
        with self.assertRaisesRegex(ValueError, "Combinational cycle"):
            logic.validate(cyclic)
        invalid = copy.deepcopy(COUNTER)
        invalid["nodes"][-1]["args"][0] = "clk"
        with self.assertRaisesRegex(ValueError, "data operands"):
            logic.validate(invalid)

    def test_parallel_registers_capture_old_state(self):
        design = logic.validate(
            {
                "version": 1,
                "inputs": [{"id": "clk", "width": 1}],
                "nodes": [
                    {
                        "id": "a",
                        "width": 1,
                        "op": "register",
                        "args": ["b"],
                        "clock": "clk",
                        "initial": 0,
                    },
                    {
                        "id": "b",
                        "width": 1,
                        "op": "register",
                        "args": ["a"],
                        "clock": "clk",
                        "initial": 1,
                    },
                ],
                "outputs": [{"id": "out", "width": 1, "source": "b"}],
            }
        )
        frames = logic.stimulus(
            design,
            [{"at_ns": 0, "values": {"clk": 0}}, {"at_ns": 1, "values": {"clk": 1}}],
            2,
        )
        first, second = [sample["values"] for sample in logic.simulate(design, frames)]
        self.assertEqual(
            (first["a"], first["b"], second["a"], second["b"]), (0, 1, 1, 0)
        )

    def test_native_command_legacy_projection_and_revision_result(self):
        with tempfile.TemporaryDirectory() as folder:
            legacy = new_project("proximity-led")
            with storage.database(Path(folder)) as db:
                repo = project_core.ProjectRepository(db)
                repo.commit(
                    "digital", 0, project_core.from_legacy(legacy), {}, "ImportLegacy"
                )
            session = NativeSession(folder)

            def call(method, **params):
                return session.handle(
                    {
                        "id": 1,
                        "method": method,
                        "params": {"project_id": "digital", **params},
                    }
                )

            def replace(design, rev):
                return call(
                    "command",
                    request={
                        "expected_revision": rev,
                        "command": "ReplaceDigitalDesign",
                        "arguments": {"design": design},
                    },
                )

            saved = replace(XOR, 1)["result"]
            self.assertEqual(saved["model"]["digital"], XOR)
            self.assertEqual(
                project_core.update_from_legacy(saved["model"], legacy)["digital"], XOR
            )
            self.assertEqual(replace(COUNTER, 1)["error"]["code"], "conflict")
            source = call(
                "tool",
                expected_revision=2,
                operation="digital-source",
                arguments={"language": "verilog"},
            )["result"]
            self.assertEqual(
                (source["revision"], source["semantic_hash"]),
                (2, saved["semantic_hash"]),
            )
            self.assertFalse(source["stale"])
            self.assertEqual(replace(COUNTER, 2)["result"]["revision"], 3)
            self.assertTrue(call("jobResult", id=source["id"])["result"]["stale"])
            self.assertEqual(call("snapshot")["result"]["model"]["digital"], COUNTER)

    @unittest.skipUnless(importlib.util.find_spec("PySide6"), "Native Qt unavailable")
    def test_native_studio_saves_runs_and_exports_through_shared_sdk(self):
        from PySide6.QtCore import QUrl, Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest
        from native.app import NativeDesktop

        app = QGuiApplication.instance() or QGuiApplication([])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            with storage.database(path) as db:
                project_core.ProjectRepository(db).commit(
                    "digital",
                    0,
                    project_core.from_legacy(new_project("proximity-led")),
                    {},
                    "ImportLegacy",
                )
            desktop = NativeDesktop(path)
            bridge, window = desktop.bridge, desktop.window
            try:

                def wait(predicate):
                    for _ in range(150):
                        app.processEvents()
                        if predicate():
                            return
                        QTest.qWait(20)
                    self.fail(bridge.status)

                def click(name):
                    item = window.findChild(QQuickItem, name)
                    self.assertIsNotNone(item, name)
                    point = item.mapToScene(item.boundingRect().center()).toPoint()
                    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
                    app.processEvents()

                wait(lambda: bridge.snapshot.get("revision") == 1)
                click("workspaceLauncher")
                click("launchDigital")
                click("saveDigitalDesign")
                wait(lambda: bridge.snapshot.get("revision") == 2)
                click("runDigitalOperation")
                wait(lambda: "digital" in bridge.results)
                result = bridge.results["digital"]
                self.assertEqual(result["evidence"]["scope"], "digital-truth-table")
                self.assertEqual(
                    [row["outputs"]["out"] for row in result["evidence"]["rows"]],
                    [0, 1, 1, 0],
                )
                bridge.executeTool("digital-source", {"language": "vhdl"})
                wait(
                    lambda: bridge.results["digital"]["evidence"]["scope"]
                    == "digital-source"
                )
                target = path / "export.vhd"
                bridge.exportDigitalArtifact(
                    QUrl.fromLocalFile(str(target)), "source", False
                )
                self.assertEqual(
                    target.read_bytes(),
                    bridge.results["digital"]["evidence"]["source"].encode("utf-8"),
                )
            finally:
                desktop.close()
                app.processEvents()


if __name__ == "__main__":
    unittest.main()
