"""Author a named-channel event and inspect adjacent samples in the actual native Studio."""

from pathlib import Path
import tempfile
import unittest

from engine import project_core, storage
from engine.project import new_project
from test_scenario_pulse_activation import counter
import test_native_studio_sdk as qt_contracts


class NativeScenarioChannelTests(unittest.TestCase):
    def test_select_named_channel_save_and_sample_edges(self):
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtTest import QTest
        from native.studio_sdk import StudioBridge

        self.app = QGuiApplication.instance() or QGuiApplication([])
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)
        project = new_project()
        project.update(
            modules=["tactile-button"],
            interval=100,
            rules=[
                counter(
                    "edge-counter",
                    {
                        "events": [
                            {
                                "id": "clicks",
                                "source": {
                                    "kind": "signal",
                                    "source": "tactile-button",
                                },
                            }
                        ],
                        "trigger": "clicks",
                    },
                )
            ],
        )
        with storage.database(self.data) as db:
            project_core.ProjectRepository(db).commit(
                "buttons", 0, project_core.from_legacy(project), {}, "Seed"
            )
        self.bridge = StudioBridge(self.data)
        self.addCleanup(self.bridge.close)

        def wait(predicate):
            for _ in range(250):
                if predicate():
                    return
                QTest.qWait(20)
            self.fail(self.bridge.status[:240])

        wait(lambda: self.bridge.snapshot.get("id") == "buttons")
        channel = "tactile-button.click_count"
        channels = [item["id"] for item in self.bridge.sensors]
        self.assertIn(channel, channels)
        self.assertEqual(self.bridge.actuators, [])
        self.assertEqual(
            self.bridge.projects[0]["scenario_channels"],
            self.bridge.snapshot["scenario_channels"],
        )
        window, item, click = qt_contracts.NativeStudioSDKTests.open_desktop(self)
        click("openScenario")
        click("scenarioNodeEVENT")

        def reveal(name):
            QTest.qWait(
                50
            )  # Let the inspector lay out newly visible timeline controls.
            control = item(name)
            self.assertTrue(control.isVisible(), name)
            view = item("scenarioInspectorScroll").property("contentItem")
            point = control.mapToItem(view, control.boundingRect().center())
            y = view.property("contentY") + point.y() - view.height() / 2
            view.setProperty(
                "contentY",
                min(max(0, y), max(0, view.property("contentHeight") - view.height())),
            )
            QTest.qWait(40)
            self.assertTrue(
                view.boundingRect().contains(
                    control.mapToItem(view, control.boundingRect().center())
                ),
                name,
            )

        def choose(name, index):
            reveal(name)
            click(name)
            QTest.keyClick(window, Qt.Key_Home)
            for _ in range(index):
                QTest.keyClick(window, Qt.Key_Down)
            QTest.keyClick(window, Qt.Key_Return)
            self.assertEqual(item(name).property("currentIndex"), index)

        choose("scenarioEventSource", channels.index(channel))
        choose("scenarioEventEdge", 2)  # change
        click("saveScenario")
        wait(lambda: self.bridge.snapshot["revision"] == 2)
        saved = self.bridge.snapshot["model"]["behavior"]["rules"][0]
        event = saved["composer"]["runtime"]["events"][0]
        self.assertEqual(
            (saved["uid"], event["source"]["source"], event["edge"]),
            ("edge-counter", channel, "change"),
        )
        choose("scenarioInputChannel", channels.index(channel))
        reveal("scenarioTimelineToggle")
        click("scenarioTimelineToggle")
        reveal("scenarioQueueSensor")
        for at, value in [(0, 1), (200, 0), (300, 1)]:
            item("scenarioInputTime").setProperty("value", at)
            item("scenarioSensor").setProperty("value", value)
            click("scenarioQueueSensor")
        reveal("scenarioRunSimulation")
        click("scenarioRunSimulation")
        wait(lambda: "simulation" in self.bridge.results)
        result = self.bridge.results["simulation"]
        self.assertEqual(result["revision"], 2)
        self.assertEqual(result["semantic_hash"], self.bridge.snapshot["semantic_hash"])
        rows = result["evidence"]["trace"][1:5]
        self.assertEqual([row["events"] for row in rows], [["1/clicks"]] * 3 + [[]])
        self.assertEqual([row["registers"]["1"]["count"] for row in rows], [1, 2, 3, 3])
        self.assertEqual(
            [row["inputs"] for row in rows],
            [{channel: 1}, {channel: 0}, {channel: 1}, {}],
        )
