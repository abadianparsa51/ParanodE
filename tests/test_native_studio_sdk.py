"""Native Studio SDK acceptance with Qt Quick and independent PEE sessions."""

import json
import os
import tempfile
import unittest
from pathlib import Path

from engine import project_core, storage
from engine.project import new_project


class NativeStudioSDKTests(unittest.TestCase):
    def setUp(self):
        from PySide6.QtGui import QGuiApplication
        from native.studio_sdk import StudioBridge

        self.app = QGuiApplication.instance() or QGuiApplication([])
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        folder = temporary.name
        self.data = folder
        with storage.database(Path(folder)) as db:
            repository = project_core.ProjectRepository(db)
            repository.commit(
                "alpha",
                0,
                project_core.from_legacy(new_project("proximity-led")),
                {"unrelated": {"retained": True}},
                "Seed",
            )
            repository.commit(
                "beta", 0, project_core.from_legacy(new_project()), {}, "Seed"
            )
        self.bridge = StudioBridge(folder)
        self.peer = StudioBridge(folder)
        self.addCleanup(self.peer.close)
        self.addCleanup(self.bridge.close)
        self.wait(
            lambda: self.bridge.snapshot.get("id")
            == self.peer.snapshot.get("id")
            == "alpha"
        )

    def wait(self, predicate):
        from PySide6.QtTest import QTest

        for _ in range(250):
            self.app.processEvents()
            if predicate():
                return
            QTest.qWait(20)
        self.fail(
            f"Expected Qt state not reached. SDK: {self.bridge.status[:220]}; peer: {self.peer.status[:220]}"
        )

    def open_desktop(self):
        from PySide6.QtCore import Qt
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest

        from native.app import NativeDesktop

        desktop = NativeDesktop(self.data, bridge=self.bridge)
        self.addCleanup(desktop.close)
        window = desktop.window
        self.assertIsInstance(window, QQuickWindow)
        for _ in range(250):
            if window.isExposed() and window.property(
                "workspaceProject"
            ) == self.bridge.snapshot.get("id"):
                break
            QTest.qWait(20)
        else:
            self.fail(
                f"Workspace did not expose the active project. SDK: {self.bridge.status[:220]}"
            )

        def item(name):
            remaining = [window.contentItem()]
            while remaining:
                candidate = remaining.pop()
                if candidate.objectName() == name:
                    return candidate
                remaining.extend(candidate.childItems())
            self.fail(f"No visual item named {name}")

        def click(name):
            target = item(name)
            self.assertTrue(target.isVisible(), name)
            QTest.mouseClick(
                window,
                Qt.LeftButton,
                Qt.NoModifier,
                target.mapToScene(target.boundingRect().center()).toPoint(),
            )

        return window, item, click

    def test_qml_project_and_engineering_actions_from_visible_windows(self):
        window, item, click = self.open_desktop()
        self.assertFalse(item("renameButton").isVisible())
        self.assertFalse(item("validateButton").isVisible())
        click("openProject")
        item("projectName").setProperty("text", "Renamed in Qt")
        click("renameButton")
        self.wait(lambda: self.bridge.snapshot["revision"] == 2)
        self.assertEqual(
            self.bridge.snapshot["model"]["metadata"]["name"], "Renamed in Qt"
        )
        click("project-minimize")
        self.assertTrue(item("projectWindow").property("minimized"))
        click("project-minimize")
        self.assertFalse(item("projectWindow").property("minimized"))
        click("openEngineering")
        click("validateButton")
        self.wait(lambda: "validation" in self.bridge.results)
        click("firmwareButton")
        self.wait(lambda: "firmware" in self.bridge.results)
        self.assertIn(
            "void setup()", self.bridge.results["firmware"]["evidence"]["source"]
        )
        click("openSimulation")
        click("simulateButton")
        self.wait(lambda: "simulation" in self.bridge.results)
        simulation = self.bridge.results["simulation"]
        self.assertEqual(simulation["revision"], 2)
        self.assertTrue(
            any(
                row["outputs"].get("led") == 1
                for row in simulation["evidence"]["trace"]
            )
        )

    def test_launcher_creates_shared_project_and_restores_active_context(self):
        from PySide6.QtTest import QTest
        from native.studio_sdk import StudioBridge

        window, item, click = self.open_desktop()
        click("workspaceLauncher")
        click("openNewProject")
        item("newProjectName").setProperty("text", "Integrated project")
        click("createProject")
        self.wait(
            lambda: self.bridge.snapshot["model"]["metadata"]["name"]
            == "Integrated project"
        )
        project_id = self.bridge.snapshot["id"]
        self.assertEqual(window.property("workspaceProject"), project_id)
        click("openBoardManager")
        self.assertIn("GPIO", item("inspectBoardPin-2").property("text"))
        click("openProject")
        item("projectName").setProperty("text", "Renamed in workspace")
        click("renameButton")
        self.wait(lambda: self.bridge.snapshot["revision"] == 2)
        self.assertTrue(
            any(
                project["id"] == project_id
                and project["model"]["metadata"]["name"] == "Renamed in workspace"
                for project in self.bridge.projects
            )
        )
        restored = StudioBridge(self.data)
        self.addCleanup(restored.close)
        self.wait(lambda: restored.snapshot.get("id") == project_id)
        self.assertEqual(restored.snapshot["revision"], 2)
        click("openEngineering")
        click("firmwareButton")
        self.wait(lambda: "firmware" in self.bridge.results)
        generated = self.bridge.results["firmware"]
        self.assertEqual(generated["revision"], 2)
        self.assertIn("void setup()", generated["evidence"]["source"])

        evidence = os.environ.get("PAOS_WORKSPACE_BUILD_EVIDENCE")
        if evidence:
            click("buildButton")
            for _ in range(1800):
                if "build" in self.bridge.results or self.bridge.job.get("state") in (
                    "failed",
                    "cancelled",
                ):
                    break
                QTest.qWait(100)
            self.assertEqual(
                self.bridge.job.get("state"), "complete", self.bridge.status
            )
            result = self.bridge.results["build"]
            self.assertEqual(result["revision"], 2)
            self.assertEqual(
                result["semantic_hash"], self.bridge.snapshot["semantic_hash"]
            )
            artifact = result["evidence"]["artifact"]
            manifest = Path(self.data, "artifacts", artifact + ".json")
            self.assertTrue(manifest.is_file())
            Path(evidence).write_text(
                json.dumps(
                    {
                        "project": project_id,
                        "result": result,
                        "manifest": json.loads(manifest.read_text()),
                    },
                    indent=2,
                )
            )

        click("workspaceLauncher")
        click("selectProject-alpha")
        self.wait(lambda: window.property("workspaceProject") == "alpha")
        self.assertEqual(self.bridge.snapshot["id"], "alpha")
        self.assertFalse(item("boardManagerWindow").isVisible())
        self.assertNotIn("firmware", self.bridge.results)

    def test_board_manager_inspects_and_switches_board_in_shared_project(self):
        window, item, click = self.open_desktop()
        self.wait(lambda: bool(self.bridge.boards))
        click("openBoardManager")
        click("inspectBoardPin-2")
        self.assertIn("GPIO 2", item("boardPinDetails").property("text"))
        click("selectBoard-esp32-s3-mini")
        self.assertEqual(self.bridge.snapshot["revision"], 1)
        click("confirmBoard-esp32-s3-mini")
        self.wait(
            lambda: self.peer.snapshot["model"]["hardware"]["board"] == "esp32-s3-mini"
        )
        self.assertEqual(self.peer.snapshot["revision"], 2)

    def test_keyboard_focus_reveals_studio_on_narrow_desktop(self):
        from PySide6.QtCore import Qt
        from PySide6.QtTest import QTest

        window, item, _ = self.open_desktop()
        window.setWidth(640)
        button = item("openSimulation")
        strip = item("workspaceTaskStrip")
        self.wait(lambda: button.x() > strip.width())
        button.forceActiveFocus(Qt.TabFocusReason)
        self.wait(lambda: strip.property("contentX") > 0)
        self.assertLessEqual(
            button.x() + button.width(), strip.property("contentX") + strip.width() + 1
        )
        QTest.keyClick(window, Qt.Key_Return)
        self.wait(
            lambda: window.property("foreground") is not None
            and window.property("foreground").property("studioId") == "simulation"
        )

    def test_qml_studios_sync_and_keep_local_edits(self):
        from PySide6.QtCore import QPoint, QPointF, Qt
        from PySide6.QtTest import QTest

        bridge, peer = self.bridge, self.peer
        events = []
        bridge.eventsReceived.connect(
            lambda project, batch: events.extend((project, row) for row in batch)
        )
        window, item, click = self.open_desktop()

        click("openScenario")
        editor = item("scenarioEditor")
        properties = item("scenarioProperties")
        self.assertEqual(editor.property("baseRevision"), 1)
        draft = '{"kind":"comparison","source":"hc-sr04","op":"<","threshold":17}'
        properties.setProperty("text", draft)
        self.assertTrue(editor.property("unsaved"))

        click("openCircuit")
        component_id = bridge.snapshot["model"]["hardware"]["components"][0]["id"]
        component = item("circuitComponent-" + component_id)
        start = component.mapToScene(QPointF(55, 24)).toPoint()
        destination = start + QPoint(65, 50)
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
        QTest.mouseMove(window, destination, 25)
        dragged = QPointF(component.x(), component.y())
        self.assertEqual(dragged, QPointF(85, 80))

        bridge.execute("validate")
        self.wait(lambda: "validation" in bridge.results)
        result = bridge.results["validation"]
        self.assertEqual(result["revision"], 1)
        self.assertEqual(result["semantic_hash"], bridge.snapshot["semantic_hash"])

        peer.rename("Peer revision")
        self.wait(lambda: bridge.snapshot["revision"] == 2)
        self.assertEqual(bridge.snapshot["model"]["metadata"]["name"], "Peer revision")
        self.assertTrue(bridge.results["validation"]["stale"])
        self.assertIn("Stale validation result from revision 1", bridge.status)
        self.assertEqual(QPointF(component.x(), component.y()), dragged)
        self.assertEqual(properties.property("text"), draft)
        self.assertEqual(editor.property("baseRevision"), 1)

        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, destination)
        self.assertEqual(bridge.error["code"], "conflict")
        self.assertEqual(QPointF(component.x(), component.y()), dragged)
        self.assertNotIn("nativeCircuitPositions", bridge.snapshot["workspace"])
        bridge.execute("validate")
        self.wait(lambda: bridge.results["validation"]["revision"] == 2)
        click("circuitComponent-" + component_id)
        self.wait(lambda: bridge.snapshot["revision"] == peer.snapshot["revision"] == 3)
        self.assertEqual(
            peer.snapshot["workspace"]["nativeCircuitPositions"][component_id],
            {"x": dragged.x(), "y": dragged.y()},
        )
        self.assertEqual(peer.snapshot["workspace"]["unrelated"], {"retained": True})
        self.assertFalse(bridge.results["validation"]["stale"])

        click("openScenario")
        click("saveScenario")
        self.assertEqual(bridge.error["code"], "conflict")
        self.assertTrue(editor.property("unsaved"))
        self.assertFalse(editor.property("saving"))
        self.assertIn('"threshold": 17', properties.property("text"))
        self.assertEqual(peer.snapshot["revision"], 3)
        self.assertNotEqual(
            peer.snapshot["model"]["behavior"]["rules"][0]["threshold"], 17
        )

        self.wait(lambda: any(row["revision"] == 3 for _, row in events))
        for _ in range(3):
            bridge.refresh()
            QTest.qWait(100)
        sequences = [row["sequence"] for _, row in events]
        self.assertEqual(sequences, sorted(set(sequences)))
        self.assertTrue(all(project == "alpha" for project, _ in events))
        self.assertEqual(
            [row["revision"] for _, row in events if row["revision"] > 1], [2, 3]
        )

    def test_switch_errors_and_shutdown_dispose_inflight_callbacks(self):
        from PySide6.QtCore import QProcess

        bridge = self.bridge
        errors = []
        results = []
        bridge.errorChanged.connect(lambda: errors.append(bridge.error))
        bridge.resultsChanged.connect(lambda: results.append(bridge.results))
        bridge.execute("validate")
        bridge.selectProject("beta")
        self.wait(lambda: bridge.snapshot["id"] == "beta")
        self.assertEqual(results, [])
        self.assertEqual(bridge.results, {})

        bridge.command("InvalidCommand", {})
        self.wait(lambda: bridge.error.get("code") == "invalid_request")
        self.assertEqual(bridge.snapshot["revision"], 1)
        bridge.execute("unsupported")
        self.assertEqual(bridge.error["code"], "unsupported_operation")

        bridge.execute("validate")
        bridge.close()
        self.assertEqual(bridge.process.state(), QProcess.NotRunning)
        self.assertFalse(bridge.timer.isActive())
        self.app.processEvents()
        self.assertEqual(results, [])
        self.assertEqual(
            [error["code"] for error in errors],
            ["invalid_request", "unsupported_operation"],
        )

        self.peer.process.kill()
        self.wait(lambda: self.peer.error.get("code") == "disconnected")
        self.assertFalse(self.peer.timer.isActive())
