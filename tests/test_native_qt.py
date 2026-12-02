"""Actual Qt Quick graphical controls and independent PEE process acceptance."""
import tempfile,time,unittest
from pathlib import Path
from engine import storage,project_core
from engine.project import new_project
class NativeQtTests(unittest.TestCase):
 def test_actual_qml_controls_and_firmware(self):
  from PySide6.QtGui import QGuiApplication
  from PySide6.QtQml import QQmlApplicationEngine
  from PySide6.QtCore import QObject,Qt,QPoint
  from PySide6.QtTest import QTest
  from PySide6.QtQuick import QQuickItem
  from native.studio_sdk import StudioBridge
  app=QGuiApplication.instance() or QGuiApplication([])
  with tempfile.TemporaryDirectory() as folder:
   with storage.database(Path(folder)) as db:project_core.ProjectRepository(db).commit('native-ui',0,project_core.from_legacy(new_project("proximity-led")),{},'NativeUIAcceptance')
   bridge=StudioBridge(folder);engine=QQmlApplicationEngine();engine.rootContext().setContextProperty('bridge',bridge);engine.load(str(Path('native/qml/Main.qml').resolve()))
   self.assertTrue(engine.rootObjects(),'Actual QML compilation/load failed')
   window=engine.rootObjects()[0]
   def wait(check):
    for _ in range(150):
     app.processEvents();QTest.qWait(20)
     if check():return
    self.fail('Native control did not reach expected engineering state: '+bridge.status[:300])
   def click(name):
    item=window.findChild(QQuickItem,name);self.assertIsNotNone(item,name)
    point=item.mapToScene(item.boundingRect().center()).toPoint();QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,point)
   try:
    wait(lambda:bridge.snapshot.get('revision')==1)
    click('openProject')
    window.findChild(QObject,'projectName').setProperty('text','Native graphical PEE')
    click('renameButton');wait(lambda:bridge.snapshot.get('revision')==2)
    self.assertEqual(bridge.snapshot['model']['metadata']['name'],'Native graphical PEE')
    click('openEngineering')
    click('validateButton');wait(lambda:'"kind": "validation"' in bridge.status)
    click('firmwareButton');wait(lambda:'void setup()' in bridge.status)
    click('openProject')
    item=window.findChild(QQuickItem,'projectWindow');start=item.mapToScene(__import__('PySide6.QtCore',fromlist=['QPointF']).QPointF(60,20)).toPoint()
    QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,start);QTest.qWait(20);QTest.mouseMove(window,start+QPoint(70,40),50);QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,start+QPoint(70,40))
    wait(lambda:bridge.snapshot.get('revision')==3)
    self.assertIn('project',bridge.snapshot['workspace']['nativeQtWindows'])
    click('project-minimize');self.assertTrue(item.property('minimized'));click('project-minimize');self.assertFalse(item.property('minimized'))
    click('openSimulation');click('simulateButton');wait(lambda:'"kind": "simulation"' in bridge.status)
    import json
    result=json.loads(bridge.status);self.assertEqual(result['revision'],3);self.assertTrue(any(row['outputs'].get('led')==1 for row in result['evidence']['trace']))
    Path('.work/native-qt').mkdir(exist_ok=True)
    self.assertTrue(window.grabWindow().save('.work/native-qt/simulation-desktop.png'))
    with storage.database(Path(folder)) as db:self.assertEqual(project_core.ProjectRepository(db).get('native-ui').revision,3)
   finally:window.close();bridge.close();engine.deleteLater();app.processEvents()
if __name__=='__main__':unittest.main()
