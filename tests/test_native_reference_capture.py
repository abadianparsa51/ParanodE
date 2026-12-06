"""Exercise the actual native Scenario Studio and capture it at the approved viewport."""

import os
import tempfile
import unittest
from pathlib import Path

from engine import project_core, storage
from engine.project import new_project

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "design/reference/screenshots/scenario-studio.jpg"
CAPTURE = Path(os.environ.get("PARANODE_QT_REFERENCE_CAPTURE", ROOT / ".work/native-qt/scenario-studio.png"))


class NativeReferenceCaptureTests(unittest.TestCase):
    def test_scenario_workspace(self):
        os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
        from PySide6.QtCore import QPoint, Qt
        from PySide6.QtGui import QGuiApplication, QImage
        from PySide6.QtQuick import QQuickWindow
        from PySide6.QtTest import QTest

        from native.app import NativeDesktop

        # Windows offscreen Qt does not load the approved system font.
        platform = (
            "windows"
            if os.name == "nt"
            else os.environ.get("QT_QPA_PLATFORM", "offscreen")
        )
        app = QGuiApplication.instance() or QGuiApplication(
            ["native-reference-capture", "-platform", platform]
        )
        reference = QImage(str(REFERENCE))
        self.assertFalse(reference.isNull(), str(REFERENCE))
        CAPTURE.unlink(missing_ok=True)

        def item(window, name, *, required=True):
            pending = [window.contentItem()]
            while pending:
                part = pending.pop()
                if part.objectName() == name:
                    return part
                pending.extend(part.childItems())
            if required:
                self.fail(f"Native item {name} is missing")

        def click(window, name):
            target = item(window, name)
            self.assertTrue(target.isVisible(), name)
            self.assertTrue(target.isEnabled(), name)
            QTest.mouseClick(
                window,
                Qt.LeftButton,
                Qt.NoModifier,
                target.mapToScene(target.boundingRect().center()).toPoint(),
            )

        def wait(predicate, bridge):
            for _ in range(250):
                app.processEvents()
                if predicate():
                    return
                QTest.qWait(20)
            self.fail(
                f"Expected Qt state was not reached. PEE reported {bridge.status[:240]}"
            )

        def open_workspace(directory):
            desktop = NativeDesktop(directory)
            self.addCleanup(desktop.close)
            bridge, window = desktop.bridge, desktop.window
            self.assertIsInstance(window, QQuickWindow)
            ratio = window.devicePixelRatio()
            window.resize(
                round(reference.width() / ratio), round(reference.height() / ratio)
            )
            wait(
                lambda: bridge.snapshot.get("id") == "scenario-reference"
                and window.isExposed(),
                bridge,
            )
            return bridge, desktop, window

        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with storage.database(directory) as db:
                project = new_project()
                project.update(
                    name="Field Station",
                    board="esp32-s3-mini",
                    modules=["hc-sr04", "sg90"],
                )
                project["rules"] = [
                    {
                        "uid": "field-station-rule",
                        "enabled": True,
                        "composer": {
                            "where": {
                                "kind": "comparison",
                                "source": "hc-sr04",
                                "op": "lt",
                                "threshold": 80,
                            },
                            "actions": [
                                {"target": "sg90", "value": 90, "delayMs": 1000}
                            ],
                            "release": {
                                "mode": "condition",
                                "when": {
                                    "kind": "comparison",
                                    "source": "hc-sr04",
                                    "op": "gte",
                                    "threshold": 80,
                                },
                            },
                        },
                    }
                ]
                repository = project_core.ProjectRepository(db)
                repository.commit(
                    "scenario-reference",
                    0,
                    project_core.from_legacy(project),
                    {},
                    "CaptureSeed",
                )

            bridge, desktop, window = open_workspace(directory)
            try:
                # The launcher opens the same Scenario window as the taskbar and rail.
                click(window, "workspaceLauncher")
                item(window, "studioLauncherSearch").setProperty("text", "Scenario Studio")
                QTest.qWait(50)
                click(window, "launchScenario")
                scenario = item(window, "scenarioWindow")
                editor = item(window, "scenarioEditor")
                self.assertTrue(scenario.isVisible())
                self.assertTrue(scenario.property("maximized"))
                click(window, "scenario-maximize")
                restored = scenario.size()
                click(window, "scenario-maximize")
                self.assertGreater(scenario.width(), restored.width())
                click(window, "scenario-minimize")
                self.assertFalse(item(window, "saveScenario").isVisible())
                click(window, "openScenario")
                self.assertTrue(item(window, "saveScenario").isVisible())

                node = item(window, "scenarioNodeWHERE")
                origin = node.mapToScene(node.boundingRect().center()).toPoint()
                destination = origin + QPoint(40, 35)
                QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, origin)
                QTest.mouseMove(window, destination, 25)
                QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, destination)
                self.assertGreater(
                    node.mapToScene(node.boundingRect().center()).toPoint().x(),
                    origin.x(),
                )
                self.assertTrue(item(window, "scenarioProperties").isVisible())
                click(window, "libraryTIMER")
                self.assertTrue(item(window, "scenarioNodeTIMER").isVisible())
                self.assertTrue(editor.property("unsaved"))

                click(window, "scenario-close")
                wait(lambda: item(window, "draftCloseMessage").isVisible(), bridge)
                self.assertTrue(scenario.isVisible())
                self.assertTrue(editor.property("unsaved"))
                QTest.keyClick(window, Qt.Key_Escape)
                wait(
                    lambda: item(window, "draftCloseMessage", required=False) is None,
                    bridge,
                )

                click(window, "saveScenario")
                wait(
                    lambda: bridge.snapshot["revision"] == 2
                    and not editor.property("unsaved"),
                    bridge,
                )
                runtime = bridge.snapshot["model"]["behavior"]["rules"][0]["composer"][
                    "runtime"
                ]
                self.assertEqual(runtime["schedule"]["everyMs"], 1000)
                click(window, "scenarioValidate")
                wait(lambda: "validation" in bridge.results, bridge)
                self.assertEqual(bridge.results["validation"]["evidence"]["errors"], [])
                self.assertEqual(bridge.results["validation"]["revision"], 2)

                click(window, "scenario-close")
                self.assertFalse(scenario.isVisible())
                click(window, "openScenario")
                self.assertTrue(scenario.isVisible())
            finally:
                desktop.close()
                app.processEvents()

            bridge, desktop, window = open_workspace(directory)
            try:
                self.assertTrue(
                    item(window, "scenarioWindow").isVisible(),
                    "Scenario did not restore",
                )
                self.assertTrue(item(window, "scenarioWindow").property("maximized"))
                self.assertTrue(item(window, "scenarioNodeTIMER").isVisible())
                slider = item(window, "scenarioSensor")
                slider.setProperty("value", 66)
                click(window, "scenarioRunSimulation")
                wait(lambda: "simulation" in bridge.results, bridge)
                result = bridge.results["simulation"]
                self.assertEqual(result["revision"], 2)
                self.assertEqual(
                    result["semantic_hash"], bridge.snapshot["semantic_hash"]
                )
                self.assertTrue(
                    any(
                        row["outputs"].get("sg90") == 90
                        for row in result["evidence"]["trace"]
                    )
                )
                CAPTURE.parent.mkdir(parents=True, exist_ok=True)
                QTest.qWait(80)
                image = window.grabWindow()
                self.assertEqual(image.size(), reference.size())
                self.assertTrue(image.save(str(CAPTURE)), str(CAPTURE))
            finally:
                desktop.close()
                app.processEvents()
