"""Actual Qt Quick graphical controls and independent PEE process acceptance."""
import tempfile,time,unittest
from pathlib import Path
from engine import storage,project_core
from engine.project import new_project
class NativeQtTests(unittest.TestCase):
 def test_actual_qml_controls_and_firmware(self):
  from PySide6.QtGui import QGuiApplication
  from PySide6.QtCore import QObject,Qt,QPoint,QProcess
  from PySide6.QtTest import QTest
  from PySide6.QtQuick import QQuickItem
  from native.app import NativeDesktop
  app=QGuiApplication.instance() or QGuiApplication([])
  with tempfile.TemporaryDirectory() as folder:
   with storage.database(Path(folder)) as db:project_core.ProjectRepository(db).commit('native-ui',0,project_core.from_legacy(new_project("proximity-led")),{},'NativeUIAcceptance')
   desktop=NativeDesktop(folder)
   bridge,window=desktop.bridge,desktop.window
   def wait(check):
    for _ in range(150):
     app.processEvents();QTest.qWait(20)
     if check():return
    self.fail('Native control did not reach expected engineering state: '+bridge.status[:300])
   def click(name):
    item=find_item(name)
    point=item.mapToScene(item.boundingRect().center()).toPoint();QTest.mouseClick(window,Qt.LeftButton,Qt.NoModifier,point)
   def find_item(name):
    item=window.findChild(QQuickItem,name)
    if item is None:
     pending=[window.contentItem()]
     while pending:
      candidate=pending.pop()
      if candidate.objectName()==name:
       item=candidate
       break
      pending.extend(candidate.childItems())
    self.assertIsNotNone(item,name)
    return item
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
    Path('.work/native-qt').mkdir(parents=True, exist_ok=True)
    self.assertTrue(window.grabWindow().save('.work/native-qt/simulation-desktop.png'))
    with storage.database(Path(folder)) as db:self.assertEqual(project_core.ProjectRepository(db).get('native-ui').revision,3)
    click('openBreadboard');click('addBreadboard')
    wait(lambda:bridge.snapshot.get('revision')==4)
    component=window.findChild(QObject,'breadboardComponent')
    pin=window.findChild(QObject,'breadboardPin')
    for index, name, hole, revision in ((0,'TRIG','a1',5),(1,'ANODE','b1',6)):
     component.setProperty('currentIndex',index);pin.setProperty('text',name)
     click('breadboardHole-'+hole);click('placeBreadboardPin')
     wait(lambda:bridge.snapshot.get('revision')==revision)
    click('checkBreadboardCircuit')
    wait(lambda:'"kind": "electrical"' in bridge.status)
    result=json.loads(bridge.status)
    self.assertEqual(result['revision'],6)
    self.assertTrue(any({('hc-sr04','TRIG'),('led','ANODE')} <= {(t['component'],t['pin']) for t in net['terminals']}
                        for net in result['evidence']['nets']))
    wait(lambda:bool(bridge.circuitComponents))
    click('openComponents')
    find_item('circuitComponentIdentity').setProperty('text','R1')
    find_item('circuitParameter-resistance').setProperty('text','330')
    click('saveCircuitComponent')
    wait(lambda:bridge.snapshot.get('revision')==7)
    self.assertIn({'id':'R1','profile':'ideal-resistor','parameters':{'resistance':330}},
                  bridge.snapshot['model']['hardware']['components'])
    bridge.saveCircuitComponent('native-ui',7,'R1','',{'resistance':470})
    wait(lambda:bridge.snapshot.get('revision')==8)
    self.assertEqual(next(item for item in bridge.snapshot['model']['hardware']['components']
                          if item['id']=='R1')['parameters']['resistance'],470)
    bridge.removeCircuitComponent('native-ui',8,'R1')
    wait(lambda:bridge.snapshot.get('revision')==9)
    self.assertFalse(any(item['id']=='R1' for item in bridge.snapshot['model']['hardware']['components']))
    click('openWiring')
    find_item('wireFromComponent').setProperty('currentIndex',0)
    find_item('wireToComponent').setProperty('currentIndex',3)
    for control, terminal in (('wireFromPin','GND'),('wireToPin','ln1')):
     selector=find_item(control)
     selector.setProperty('currentIndex',selector.property('model').index(terminal))
    click('connectWire')
    wait(lambda:bridge.snapshot.get('revision')==10)
    circuit=bridge.snapshot['model']['circuit']
    self.assertEqual(circuit['nets'][-1]['terminals'],[
        {'component':'$board','pin':'GND'},{'component':'breadboard-1','pin':'ln1'}])
    self.assertEqual(len(circuit['breadboards'][0]['placements']),2)
    self.assertTrue(bridge.results['electrical']['stale'])
    click('removeWire')
    wait(lambda:bridge.snapshot.get('revision')==11)
    self.assertEqual(bridge.snapshot['model']['circuit']['nets'],[])
    click('canvasPins-hc-sr04');click('canvasTerminal-GND')
    click('canvasPins-led');click('canvasTerminal-Cathode')
    wait(lambda:bridge.snapshot.get('revision')==12)
    self.assertEqual(bridge.snapshot['model']['circuit']['nets'][0]['terminals'],[
        {'component':'hc-sr04','pin':'GND'},{'component':'led','pin':'Cathode'}])
    click('openGuidedBuild');click('generateAssembly')
    wait(lambda:'assembly' in bridge.results)
    assembly=bridge.results['assembly']
    self.assertEqual(assembly['revision'],12)
    self.assertEqual([step['action'] for step in assembly['evidence']['steps']],['place','place','connect'])
    self.assertFalse(assembly['evidence']['physical_verified'])
    click('nextAssemblyStep');click('nextAssemblyStep')
    self.assertIn('led:Cathode',find_item('assemblyStep').property('text'))
    click('inspectAssemblyEnd')
    self.assertEqual(find_item('wireFromPin').property('currentText'),'Cathode')
    click('removeWire')
    wait(lambda:bridge.snapshot.get('revision')==13)
    self.assertTrue(bridge.results['assembly']['stale'])
   finally:desktop.close();app.processEvents()
   self.assertEqual(bridge.process.state(), QProcess.NotRunning)
   desktop.close()
if __name__=='__main__':unittest.main()
