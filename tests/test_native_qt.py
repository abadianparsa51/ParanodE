"""Actual Qt Quick graphical controls and independent PEE process acceptance."""
import os,tempfile,time,unittest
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
    click('openSchematic');click('prepareSchematicMapping')
    draft=json.loads(find_item('pcbDocument').property('text'))
    self.assertEqual([item['component'] for item in draft['placements']],['hc-sr04','led'])
    self.assertEqual(set(draft['placements'][0]['pads']),{'TRIG','ECHO','VCC','GND'})
    click('openPcb');click('preparePcbMapping')
    self.assertEqual(json.loads(find_item('boardMappingDocument').property('text')),draft)
    marker=find_item('pcbPlacement-led')
    outline=find_item('pcbBoardOutline')
    wait(lambda:outline.width()>55)
    start=marker.mapToScene(marker.boundingRect().center()).toPoint()
    QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,start)
    QTest.mouseMove(window,start+QPoint(55,45),30)
    QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,start+QPoint(55,45))
    moved=json.loads(find_item('boardMappingDocument').property('text'))
    self.assertGreater(moved['placements'][1]['x_mm'],draft['placements'][1]['x_mm'],str(start))
    self.assertGreater(moved['placements'][1]['y_mm'],draft['placements'][1]['y_mm'])
    self.assertEqual(moved['placements'][0],draft['placements'][0])
    for item in moved['placements']:
     count=len(item['pads'])
     item['footprint']=f'Connector_PinHeader_2.54mm:PinHeader_1x{count:02}_P2.54mm_Vertical'
     item['pads']={pin:str(index) for index,pin in enumerate(item['pads'],1)}
    find_item('boardMappingDocument').setProperty('text',json.dumps(moved))
    click('saveBoardMapping')
    wait(lambda:bridge.snapshot.get('revision')==14)
    self.assertEqual(bridge.snapshot['model']['pcb'],moved)
    self.assertFalse(find_item('saveBoardMapping').isEnabled())
    from engine import ide
    click('openEngineering');click('openFirmwareEditor')
    path=find_item('firmwareSourcePath')
    wait(path.isEnabled)
    path.setProperty('text','user/hooks.cpp')
    click('addFirmwareFile')
    source=find_item('firmwareSourceText')
    source.setProperty('text','void paosUserLoop() {}\n')
    click('saveFirmwareDraft')
    wait(lambda:not find_item('saveFirmwareDraft').isEnabled() and not source.property('readOnly'))
    with storage.database(Path(folder)) as db:
     draft=ide.draft(db,'native-ui')
     self.assertEqual(draft['revision'],1)
     self.assertEqual(draft['files'],[{'path':'user/hooks.cpp','content':'void paosUserLoop() {}\n'}])
    source.setProperty('text','void paosUserLoop() { delay(1); }\n')
    click('saveFirmwareDraft')
    history=find_item('firmwareRevisionHistory')
    wait(lambda:history.property('count')==2)
    history.activated.emit(1)
    wait(lambda:source.property('text')=='void paosUserLoop() {}\n')
    self.assertTrue(source.property('readOnly'))
    click('compareFirmwareRevision')
    wait(lambda:'-void paosUserLoop() {}' in find_item('generatedFirmwareText').property('text'))
    patch=find_item('generatedFirmwareText')
    self.assertTrue(patch.property('readOnly'))
    self.assertIn('+void paosUserLoop() { delay(1); }',patch.property('text'))
    self.assertIn('user/hooks.cpp · modified',find_item('generatedFirmwareFile').property('currentText'))
    QTest.keyClick(window,Qt.Key_Escape)
    history.activated.emit(0)
    wait(lambda:not source.property('readOnly'))
    self.assertEqual(source.property('text'),'void paosUserLoop() { delay(1); }\n')
    history.activated.emit(1)
    wait(lambda:source.property('readOnly'))
    click('restoreFirmwareRevision')
    click('confirmFirmwareRestore')
    wait(lambda:history.property('count')==3 and not source.property('readOnly'))
    self.assertEqual(source.property('text'),'void paosUserLoop() {}\n')
    with storage.database(Path(folder)) as db:
     self.assertEqual(ide.draft(db,'native-ui')['files'],draft['files'])
     self.assertIn('delay(1)',ide.draft(db,'native-ui',2)['files'][0]['content'])
    self.assertEqual(bridge.snapshot['revision'],14)
    if os.environ.get('PARANODE_TEST_NATIVE_FIRMWARE') == '1':
     from hashlib import sha256
     from zipfile import ZipFile
     from PySide6.QtCore import QUrl
     with storage.database(Path(folder)) as db:
      project_core.ProjectRepository(db).commit('build-ui',0,project_core.from_legacy(new_project()),{},'NativeUIAcceptance')
     bridge.selectProject('build-ui')
     wait(lambda:bridge.snapshot.get('id')=='build-ui')
     click('openEngineering');click('openFirmwareEditor')
     wait(path.isEnabled)
     path.setProperty('text','user/hooks.cpp')
     click('addFirmwareFile')
     source.setProperty('text','#include <Arduino.h>\nvoid paosUserSetup() {}\nvoid paosUserLoop() { delay(1); }\n')
     click('saveFirmwareDraft')
     wait(lambda:history.property('count')==1)
     inspections=[]
     bridge.firmwareInspectionFinished.connect(lambda result,error:inspections.append((result,error)))
     click('inspectFirmwareSource')
     wait(lambda:'void setup()' in find_item('generatedFirmwareText').property('text'))
     self.assertTrue(find_item('generatedFirmwareText').property('readOnly'))
     QTest.keyClick(window,Qt.Key_Escape)
     find_item('firmwareSourceMode').setProperty('currentIndex',1)
     click('inspectFirmwareSource')
     wait(lambda:'paosUserSetup();' in find_item('generatedFirmwareText').property('text'))
     generated=find_item('generatedFirmwareFile')
     self.assertEqual(generated.property('count'),4)
     generated.setProperty('currentIndex',3)
     self.assertIn('delay(1)',find_item('generatedFirmwareText').property('text'))
     destination=window.findChild(QObject,'firmwareSourceDestination')
     exported=Path(folder)/'hybrid-source.zip'
     self.assertTrue(find_item('chooseFirmwareSourceZip').isEnabled())
     destination.setProperty('selectedFile',QUrl.fromLocalFile(str(exported)))
     destination.accepted.emit()
     wait(exported.is_file)
     with ZipFile(exported) as bundle:
      inspection=inspections[-1][0]
      expected={item['path']:item['content'].encode() for item in inspection['files']}
      self.assertEqual(set(bundle.namelist()),set(expected)|{'paranode-source.json'})
      for path_name,content in expected.items():
       self.assertEqual(bundle.read(path_name),content)
      provenance=json.loads(bundle.read('paranode-source.json'))
      self.assertEqual(provenance['composition_sha256'],inspection['composition_sha256'])
      self.assertEqual({entry['path']:entry['sha256'] for entry in provenance['files']},
                       {name:sha256(content).hexdigest() for name,content in expected.items()})
     QTest.keyClick(window,Qt.Key_Escape)
     click('buildEditedFirmware')
     wait(lambda:bool(bridge.job) or bool(bridge.error))
     self.assertFalse(bridge.error,bridge.error)
     deadline=time.monotonic()+240
     while time.monotonic()<deadline and bridge.job.get('state')=='running':
      QTest.qWait(100)
     self.assertEqual(bridge.job.get('state'),'complete',str(bridge.job)+bridge.status[:300])
     wait(lambda:'build' in bridge.results)
     result=bridge.results['build']
     self.assertEqual(result['revision'],1)
     self.assertEqual(result['evidence']['source_revision'],1)
     self.assertFalse(result['stale'])
     artifacts=Path(folder)/'artifacts'
     manifest=json.loads((artifacts/(result['evidence']['artifact']+'.json')).read_text())
     self.assertEqual((manifest['source_mode'],manifest['source_revision']),('hybrid',1))
     self.assertEqual(manifest['origin']['semantic_hash'],bridge.snapshot['semantic_hash'])
     self.assertEqual(len(inspections),2)
     no_code,hybrid=inspections
     self.assertFalse(no_code[1] or hybrid[1])
     self.assertEqual(no_code[0]['source_mode'],'no-code')
     self.assertEqual(hybrid[0]['composition_sha256'],manifest['composition_sha256'])
     for image in manifest['images'].values():
      payload=(artifacts/(image['sha256']+'.bin')).read_bytes()
      self.assertEqual((len(payload),sha256(payload).hexdigest()),(image['bytes'],image['sha256']))
     symbols=manifest['symbols']
     elf=(artifacts/(symbols['sha256']+'.elf')).read_bytes()
     self.assertEqual((elf[:4],len(elf),sha256(elf).hexdigest()),(b'\x7fELF',symbols['bytes'],symbols['sha256']))
     print('Verified native Hybrid build evidence: '+json.dumps(manifest,sort_keys=True),flush=True)
     find_item('firmwareSourceMode').setProperty('currentIndex',2)
     click('addFirmwareScaffold')
     wait(lambda:'void setup() { paosBegin(); }' in source.property('text'))
     self.assertIn('void loop() { paosPoll(); }',source.property('text'))
     click('saveFirmwareDraft')
     wait(lambda:history.property('count')==2)
     self.assertTrue(bridge.results['build']['stale'])
     click('inspectFirmwareSource')
     wait(lambda:len(inspections)==3)
     expert,error=inspections[-1]
     self.assertFalse(error)
     self.assertEqual((expert['source_mode'],expert['source_revision']),('expert',2))
     self.assertEqual(expert['files'][0]['path'],'src/paos-runtime.cpp')
     self.assertIn('void paosBegin()',expert['files'][0]['content'])
     self.assertIn('void setup() { paosBegin(); }',expert['files'][-1]['content'])
     QTest.keyClick(window,Qt.Key_Escape)
     previous=bridge.job['id']
     click('buildEditedFirmware')
     wait(lambda:bridge.job['id']!=previous or bool(bridge.error))
     self.assertFalse(bridge.error,bridge.error)
     deadline=time.monotonic()+240
     while time.monotonic()<deadline and bridge.job.get('state')=='running':
      QTest.qWait(100)
     self.assertEqual(bridge.job.get('state'),'complete',str(bridge.job))
     wait(lambda:bridge.results['build']['evidence']['source_revision']==2)
     result=bridge.results['build']
     self.assertEqual(result['revision'],1)
     self.assertFalse(result['stale'])
     manifest=json.loads((artifacts/(result['evidence']['artifact']+'.json')).read_text())
     self.assertEqual((manifest['source_mode'],manifest['source_revision']),('expert',2))
     self.assertEqual(manifest['composition_sha256'],expert['composition_sha256'])
     for name,image in manifest['images'].items():
      payload=(artifacts/(image['sha256']+'.bin')).read_bytes()
      self.assertEqual((len(payload),sha256(payload).hexdigest()),(image['bytes'],image['sha256']),name)
     print('Verified native Expert build evidence: '+json.dumps(manifest,sort_keys=True),flush=True)
     with storage.database(Path(folder)) as db:
      ide.save_draft(db,'build-ui',2,[{'path':'user/main.cpp','content':'// newer source\n'}])
     export_messages=[]
     bridge.firmwareExportFinished.connect(export_messages.append)
     stale_export=Path(folder)/'stale-source.zip'
     bridge.exportFirmwareSource(QUrl.fromLocalFile(str(stale_export)))
     wait(lambda:bool(export_messages))
     self.assertIn('source revision changed',export_messages[-1].lower())
     self.assertFalse(stale_export.exists())
   finally:desktop.close();app.processEvents()
   self.assertEqual(bridge.process.state(), QProcess.NotRunning)
   desktop.close()
if __name__=='__main__':unittest.main()
