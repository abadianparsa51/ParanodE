"""Author and simulate a guarded state machine through the actual Qt Studio and PEE."""

import json
from pathlib import Path
import tempfile
import unittest

from engine import project_core, storage
import scenario_timeline_fixture as fixture
import test_native_studio_sdk as qt_contracts


class NativeScenarioTimelineTests(unittest.TestCase):
    def test_edit_save_inject_and_run_without_a_sensor(self):
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtTest import QTest
        from native.studio_sdk import StudioBridge

        self.app = QGuiApplication.instance() or QGuiApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        project = fixture.project()
        del project["rules"][1]["composer"]["runtime"]["transitions"]
        with storage.database(self.data) as db:
            project_core.ProjectRepository(db).commit(
                "timeline", 0, project_core.from_legacy(project), {}, "Seed"
            )
        self.bridge = StudioBridge(self.data)
        self.addCleanup(self.bridge.close)

        def wait(predicate):
            for _ in range(250):
                if predicate():
                    return
                QTest.qWait(20)
            self.fail("Qt state did not arrive. " + self.bridge.status[:300])

        wait(lambda: self.bridge.snapshot.get("id") == "timeline")
        self.assertEqual(self.bridge.sensors, [])
        window, item, click = qt_contracts.NativeStudioSDKTests.open_desktop(self)
        click("openScenario")
        click("scenarioRule")
        QTest.keyClick(window, Qt.Key_Down)
        QTest.keyClick(window, Qt.Key_Return)
        editor = item("scenarioEditor")
        wait(lambda: editor.property("selectedRule") == 1)
        click("scenarioNodeSTATE")
        click("scenarioAddTransition")
        wait(lambda: editor.property("selectedBlock") == "TRANSITION")
        properties = item("scenarioProperties")
        initial = json.loads(properties.property("text"))
        self.assertEqual(
            initial, [{"variable": "phase", "from": "idle", "to": "armed"}]
        )
        properties.setProperty("text", json.dumps(fixture.transitions()))
        click("saveScenario")
        wait(
            lambda: self.bridge.snapshot["revision"] == 2
            and not editor.property("unsaved")
        )
        rules = self.bridge.snapshot["model"]["behavior"]["rules"]
        self.assertEqual(rules[1]["uid"], "phase-monitor")
        self.assertEqual(
            rules[1]["composer"]["runtime"]["transitions"], fixture.transitions()
        )
        self.assertTrue(item("scenarioNodeTRANSITION").isVisible())

        def reveal(name):
            # Scroll the actual inspector before sending the mouse click.
            QTest.qWait(50)
            target = item(name)
            view = item("scenarioInspectorScroll").property("contentItem")
            point = target.mapToItem(view, QPointF(0, target.height() / 2))
            y = view.property("contentY") + point.y() - view.height() / 2
            view.setProperty(
                "contentY",
                max(0, min(y, view.property("contentHeight") - view.height())),
            )
            QTest.qWait(30)
            center = target.mapToItem(view, target.boundingRect().center())
            self.assertTrue(
                view.boundingRect().contains(center),
                (name, center, view.size(), view.property("contentY")),
            )

        reveal("scenarioTimelineToggle")
        click("scenarioTimelineToggle")
        wait(lambda: item("scenarioQueueEvent").isVisible())
        reveal("scenarioQueueEvent")
        item("scenarioInputTime").setProperty("value", 150)
        click("scenarioQueueEvent")
        self.assertEqual(
            editor.property("timeline").toVariant(), [{"at": 150, "event": "2/advance"}]
        )
        reveal("scenarioRunSimulation")
        click("scenarioRunSimulation")
        wait(lambda: "simulation" in self.bridge.results)
        result = self.bridge.results["simulation"]
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["semantic_hash"], self.bridge.snapshot["semantic_hash"])
        rows = result["evidence"]["trace"]
        self.assertEqual(rows[1]["registers"]["2"], {"phase": "idle", "ready": False})
        self.assertEqual(rows[2]["events"], ["2/advance"])
        self.assertEqual(rows[2]["registers"]["2"], {"phase": "armed", "ready": True})
        self.assertEqual(rows[2]["outputs"]["sg90"], 60)
        self.assertEqual(rows[3]["registers"]["2"]["phase"], "running")
        with storage.database(Path(folder.name)) as db:
            saved = project_core.ProjectRepository(db).get("timeline")
            self.assertEqual(saved.model["behavior"]["rules"], rules)
        capture = Path(".work/native-qt/scenario-event-timeline.png")
        capture.parent.mkdir(parents=True, exist_ok=True)
        self.assertTrue(window.grabWindow().save(str(capture)))
