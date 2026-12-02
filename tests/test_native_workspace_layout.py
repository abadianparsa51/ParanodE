"""Verify that activating a native Studio saves the Workspace stacking order."""

import tempfile
import unittest
from pathlib import Path

from engine import project_core, storage
from engine.project import new_project


class NativeWorkspaceLayoutTests(unittest.TestCase):
    def test_raise_window_restores_foreground_on_restart(self):
        from PySide6.QtCore import QPointF, Qt
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtQuick import QQuickItem
        from PySide6.QtTest import QTest

        from native.studio_sdk import StudioBridge

        app = QGuiApplication.instance() or QGuiApplication([])
        qml = Path(__file__).resolve().parents[1] / "native/qml/Main.qml"
        project_id = "native-window-order"

        def click(window, target, point=None):
            self.assertIsNotNone(target)
            self.assertTrue(target.isVisible())
            if point is None:
                point = target.boundingRect().center()
            QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier,
                             target.mapToScene(point).toPoint())

        with tempfile.TemporaryDirectory() as folder:
            with storage.database(Path(folder)) as db:
                project_core.ProjectRepository(db).commit(
                    project_id, 0, project_core.from_legacy(new_project()), {}, "NativeLayoutAcceptance"
                )

            for restarting in (False, True):
                bridge = StudioBridge(folder)
                engine = QQmlApplicationEngine()
                engine.rootContext().setContextProperty("bridge", bridge)
                window = None
                try:
                    engine.load(str(qml))
                    self.assertTrue(engine.rootObjects(), "Native Workspace failed to load")
                    window = engine.rootObjects()[0]
                    for _ in range(250):
                        if window.isExposed() and window.property("workspaceProject") == project_id:
                            break
                        QTest.qWait(20)
                    else:
                        self.fail(f"Workspace did not open the saved project. {bridge.status[:240]}")

                    project = window.findChild(QQuickItem, "projectWindow")
                    if not restarting:
                        click(window, window.findChild(QQuickItem, "openProject"))
                        click(window, window.findChild(QQuickItem, "openEngineering"))
                        self.assertEqual(window.property("foreground").property("studioId"), "engineering")
                        click(window, project, QPointF(60, 20))
                        self.assertEqual(window.property("foreground").property("studioId"), "project")
                        layout = bridge.windowLayout(project_id)
                        self.assertGreater(layout["project"]["order"], layout["engineering"]["order"])

                    self.assertTrue(project.isVisible())
                    self.assertEqual(window.property("foreground").property("studioId"), "project")
                    self.assertEqual(bridge.snapshot["revision"], 1)
                finally:
                    if window is not None:
                        window.close()
                    bridge.close()
                    engine.deleteLater()
                    app.processEvents()
