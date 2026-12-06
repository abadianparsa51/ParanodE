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
    import json
    wait(lambda:bridge.snapshot.get('revision')==1)
    initial_model=bridge.snapshot['model']
    click('openProject')
    window.findChild(QObject,'projectName').setProperty('text','Native graphical PEE')
    click('renameButton');wait(lambda:bridge.snapshot.get('revision')==2)
    self.assertEqual(bridge.snapshot['model']['metadata']['name'],'Native graphical PEE')
    click('openProjectHistory')
    revisions=find_item('projectHistoryList')
    wait(lambda:revisions.property('count')==2)
    revisions.setProperty('currentIndex',1)
    click('inspectProjectRevision')
    historical=find_item('projectRevisionSnapshot')
    wait(lambda:bool(historical.property('text')))
    prior=json.loads(historical.property('text'))
    self.assertTrue(historical.property('readOnly'))
    self.assertEqual((prior['revision'],prior['model']),(1,initial_model))
    self.assertEqual(bridge.snapshot['revision'],2)
    QTest.keyClick(window,Qt.Key_Escape)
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
      ide.save_draft(db,'build-ui',2,[{'path':'user/main.cpp','content':
                     'void setup() { nonexistentFunction(); }\nvoid loop() {}\n'}])
     export_messages=[]
     bridge.firmwareExportFinished.connect(export_messages.append)
     stale_export=Path(folder)/'stale-source.zip'
     bridge.exportFirmwareSource(QUrl.fromLocalFile(str(stale_export)))
     wait(lambda:bool(export_messages))
     self.assertIn('source revision changed',export_messages[-1].lower())
     self.assertFalse(stale_export.exists())
     click('reloadCurrentFirmware')
     wait(lambda:history.property('count')==3)
     previous=bridge.job['id']
     click('buildEditedFirmware')
     wait(lambda:bridge.job['id']!=previous or bool(bridge.error))
     self.assertFalse(bridge.error,bridge.error)
     deadline=time.monotonic()+240
     while time.monotonic()<deadline and bridge.job.get('state')=='running':
      QTest.qWait(100)
     self.assertEqual(bridge.job.get('state'),'failed',str(bridge.job))
     click('openFirmwareBuildReport')
     report=find_item('firmwareBuildOutput').property('text')
     self.assertIn('src/main.cpp:1:',report)
     self.assertIn('nonexistentFunction',report)
     self.assertIn('error:',report)
     self.assertTrue(bridge.results['build']['stale'])
     self.assertNotIn('result_id',bridge.job)
     jump=find_item('openFirmwareDiagnostic')
     self.assertTrue(jump.isEnabled())
     click('openFirmwareDiagnostic')
     self.assertEqual(source.property('selectedText'),'void setup() { nonexistentFunction(); }')
     source.setProperty('text','void setup() {}\nvoid loop() {}\n')
     click('saveFirmwareDraft')
     wait(lambda:history.property('count')==4)
     click('openFirmwareBuildReport')
     self.assertFalse(jump.isEnabled())
     QTest.keyClick(window,Qt.Key_Escape)
    if os.environ.get('PARANODE_KICAD'):
     from hashlib import sha256
     from zipfile import ZipFile
     from PySide6.QtCore import QUrl
     model=project_core.from_legacy(new_project())
     model['hardware']['components']=[{'id':part,'profile':'ideal-resistor','parameters':{'resistance':1000}}
                                     for part in ('r1','r2')]
     model['circuit']['nets']=[{'id':'shared','terminals':[{'component':'r1','pin':'2'},{'component':'r2','pin':'1'}]}]
     footprint=('Resistor_SMD:R_0603_1608Metric' if os.environ.get('PARANODE_TEST_KICAD_SMD') == '1'
                else 'Resistor_THT:R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal')
     model['pcb']={'width_mm':40,'height_mm':30,'placements':[{
         'component':part,'footprint':footprint,
         'pads':{'1':'1','2':'2'},'x_mm':index*10,'y_mm':10,'rotation_deg':0}
         for index,part in enumerate(('r1','r2'),1)]}
     with storage.database(Path(folder)) as db:
      project_core.ProjectRepository(db).commit('kicad-ui',0,model,{},'NativeUIAcceptance')
     bridge.selectProject('kicad-ui')
     wait(lambda:bridge.snapshot.get('id')=='kicad-ui')
     click('openSchematic');click('pcbDocumentReload')
     self.assertTrue(find_item('runKiCadErc').isEnabled())
     click('runKiCadErc')
     wait(lambda:'erc' in bridge.results.get('pcb',{}).get('evidence',{}))
     evidence=bridge.results['pcb']['evidence']
     self.assertEqual(evidence['erc']['state'],'passed')
     bundle_path=Path(folder)/'schematic.zip'
     destination=window.findChild(QObject,'schematicExportDestination')
     destination.setProperty('selectedFile',QUrl.fromLocalFile(str(bundle_path)))
     destination.accepted.emit()
     with ZipFile(bundle_path) as bundle:
      self.assertEqual({name:sha256(bundle.read(name)).hexdigest() for name in bundle.namelist()},
                       {item['name']:item['sha256'] for item in evidence['schematic_artifacts']})
     click('openPcb');click('boardMappingDocumentReload')
     self.assertTrue(find_item('runKiCadDrc').isEnabled())
     click('runKiCadDrc')
     wait(lambda:'drc' in bridge.results.get('pcb',{}).get('evidence',{}))
     evidence=bridge.results['pcb']['evidence']
     board_path=Path(folder)/'board.kicad_pcb'
     destination=window.findChild(QObject,'pcbExportDestination')
     destination.setProperty('selectedFile',QUrl.fromLocalFile(str(board_path)))
     destination.accepted.emit()
     self.assertEqual(sha256(board_path.read_bytes()).hexdigest(),evidence['drc']['board_sha256'])
     self.assertFalse(find_item('generateFabricationBundle').isVisible())
     baseline=bridge.results['pcb']
     pads=[pad for pad in evidence['copper_pads'] if pad['layer']=='F.Cu'
           and (pad['component'],pad['pad']) in (('r1','2'),('r2','1'))]
     self.assertEqual(len(pads),2)
     self.assertEqual(pads[0]['net'],pads[1]['net'])
     bridge.command('AddKiCadTrack',{'base_result_id':baseline['id'],'track':{
         'layer':'F.Cu','net':pads[0]['net'],'width_nm':250000,
         'start_nm':pads[0]['center_nm'],'end_nm':pads[1]['center_nm']}})
     wait(lambda:bridge.snapshot['revision']==2)
     click('generateFabricationBundle')
     wait(lambda:bridge.results.get('pcb',{}).get('evidence',{}).get('scope')=='kicad-fabrication-export')
     fabrication=bridge.results['pcb']['evidence']
     self.assertEqual([fabrication[check]['state'] for check in ('erc','drc')],['passed','passed'])
     self.assertFalse(fabrication['physical_verified'])
     self.assertTrue(find_item('saveFabricationBundle').isEnabled())
     destination=window.findChild(QObject,'fabricationExportDestination')
     zip_path=Path(folder)/'fabrication.zip'
     destination.setProperty('selectedFile',QUrl.fromLocalFile(str(zip_path)))
     destination.accepted.emit()
     with ZipFile(zip_path) as bundle:
      manifest=json.loads(bundle.read('paranode-fabrication.json'))
      result=bridge.results['pcb']
      self.assertEqual((manifest['project_id'],manifest['project_revision'],manifest['semantic_hash']),
                       ('kicad-ui',2,result['semantic_hash']))
      self.assertEqual(manifest['mapping_sha256'],fabrication['mapping_sha256'])
      self.assertEqual(manifest['erc']['report_sha256'],fabrication['erc']['report_sha256'])
      self.assertEqual(manifest['drc']['board_sha256'],fabrication['drc']['board_sha256'])
      self.assertFalse(manifest['physical_verified'] or manifest['manufacturing_ready'])
      self.assertEqual(set(bundle.namelist()),{'paranode-fabrication.json'}|
                       {item['name'] for item in fabrication['fabrication_artifacts']})
      self.assertEqual(manifest['files'],[{key:item[key] for key in ('name','bytes','sha256')}
                                         for item in fabrication['fabrication_artifacts']])
      for item in manifest['files']:
       content=bundle.read(item['name'])
       self.assertEqual((len(content),sha256(content).hexdigest()),(item['bytes'],item['sha256']))
     bridge.command('ReplacePCBLayout',{'layout':{**model['pcb'],'width_mm':41}})
     wait(lambda:bridge.snapshot['revision']==3)
     self.assertFalse(find_item('saveFabricationBundle').isEnabled())
     stale=Path(folder)/'stale-fabrication.zip'
     bridge.exportFabrication(QUrl.fromLocalFile(str(stale)))
     self.assertFalse(stale.exists())
     print(f'Qt KiCad ERC, DRC and fabrication verified for {footprint}: '
           + ', '.join(item['name'] for item in fabrication['fabrication_artifacts']),flush=True)
    from PySide6.QtCore import QPointF
    window.resize(1280,720)
    rail=find_item('workspaceStudioRail')
    power=find_item('openPower')
    wait(lambda:rail.height()==620)
    self.assertGreater(power.mapToScene(power.boundingRect().center()).y(),676)
    scrollbar=find_item('workspaceStudioScrollbar')
    start=scrollbar.mapToScene(QPointF(scrollbar.width()/2,scrollbar.height()/2)).toPoint()
    finish=start+QPoint(0,100)
    QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,start)
    QTest.mouseMove(window,finish,100)
    QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,finish)
    wait(lambda:rail.property('contentY')>0)
    wait(lambda:power.mapToScene(power.boundingRect().center()).y()<676)
    click('openPower')
    self.assertTrue(find_item('powerStudioWindow').isVisible())
    rail.setProperty('contentY',0)
    power.forceActiveFocus()
    wait(lambda:power.hasActiveFocus() and rail.property('contentY')>0)
    print('720p Studio rail scrollbar, lower shortcut and keyboard focus verified.',flush=True)
    click('workspaceLauncher')
    search=find_item('studioLauncherSearch')
    launcher_results=find_item('studioLauncherResults')
    wait(lambda:search.hasActiveFocus() and launcher_results.property('count')==18)
    search.setProperty('text','no such studio')
    wait(lambda:launcher_results.property('count')==0)
    search.setProperty('text','  EMBEDDED ide  ')
    wait(lambda:launcher_results.property('count')==1)
    QTest.keyClick(window,Qt.Key_Return)
    wait(lambda:find_item('firmwareSourcePath').isVisible() and not search.isVisible())
    print('720p Studio launcher lists 18 implemented workspaces and opens Embedded IDE by name.',flush=True)
    click('openProject');click('openWorkspaceRecovery')
    wait(find_item('createWorkspaceBackup').isEnabled)
    click('createWorkspaceBackup')
    backups=find_item('workspaceBackupList')
    wait(lambda:backups.property('count')==1)
    project_id=bridge.snapshot['id']
    original_name=bridge.snapshot['model']['metadata']['name']
    bridge.rename('Changed after backup')
    wait(lambda:bridge.snapshot['model']['metadata']['name']=='Changed after backup')
    click('restoreWorkspaceBackup')
    recovery_status=find_item('workspaceRecoveryStatus')
    wait(lambda:recovery_status.property('text').startswith('Restored copy: '))
    restored=Path(recovery_status.property('text').removeprefix('Restored copy: '))
    self.assertEqual(restored.parent,Path(folder).resolve()/'recovery')
    with storage.database(restored) as db:
     self.assertEqual(project_core.ProjectRepository(db).get(project_id).model['metadata']['name'],original_name)
     self.assertEqual(ide.draft(db,'native-ui')['revision'],3)
    self.assertEqual(bridge.snapshot['model']['metadata']['name'],'Changed after backup')
    click('openRestoredWorkspace')
    wait(lambda:restored in desktop._restored_desktops)
    recovered_desktop=desktop._restored_desktops[restored]
    recovered_bridge=recovered_desktop.bridge
    self.assertIn('Restored workspace',recovered_desktop.window.title())
    wait(lambda:bool(recovered_bridge.snapshot))
    recovered_bridge.selectProject(project_id)
    wait(lambda:recovered_bridge.snapshot.get('id')==project_id)
    self.assertEqual(recovered_bridge.snapshot['model']['metadata']['name'],original_name)
    recovered_bridge.rename('Edited restored copy')
    wait(lambda:recovered_bridge.snapshot['model']['metadata']['name']=='Edited restored copy')
    self.assertEqual(bridge.snapshot['model']['metadata']['name'],'Changed after backup')
    recovered_desktop.window.close()
    wait(lambda:restored not in desktop._restored_desktops)
    self.assertEqual(recovered_bridge.process.state(),QProcess.NotRunning)
    self.assertEqual(bridge.process.state(),QProcess.Running)
    QTest.keyClick(window,Qt.Key_Escape)
    (restored.parent/('restored-'+'a'*32)).symlink_to(Path(folder).resolve(),target_is_directory=True)
    desktop.close()
    self.assertEqual(bridge.process.state(),QProcess.NotRunning)
    desktop=NativeDesktop(folder)
    bridge,window=desktop.bridge,desktop.window
    wait(lambda:bridge.snapshot.get('id')==project_id)
    click('openProject');click('openWorkspaceRecovery')
    copies=find_item('restoredWorkspaceList')
    wait(lambda:copies.property('count')==1 and find_item('openRestoredWorkspace').isEnabled())
    self.assertEqual(copies.property('currentValue'),restored.name)
    click('openRestoredWorkspace')
    wait(lambda:restored in desktop._restored_desktops)
    recovered_bridge=desktop._restored_desktops[restored].bridge
    wait(lambda:recovered_bridge.snapshot.get('id')==project_id)
    self.assertEqual(recovered_bridge.snapshot['model']['metadata']['name'],'Edited restored copy')
    self.assertEqual(bridge.snapshot['model']['metadata']['name'],'Changed after backup')
    print('Native workspace backup, isolated edits and reopening after restart verified.',flush=True)
    desktop._restored_desktops[restored].window.close()
    wait(lambda:restored not in desktop._restored_desktops)
    QTest.keyClick(window,Qt.Key_Escape)
    click('openProject');click('openProjectHistory')
    revisions=find_item('projectHistoryList')
    wait(lambda:revisions.property('count')>=2)
    revisions.setProperty('currentIndex',1)
    click('inspectProjectRevision')
    historical=find_item('projectRevisionSnapshot')
    wait(lambda:bool(historical.property('text')))
    target=json.loads(historical.property('text'))
    self.assertEqual(target['model']['metadata']['name'],original_name)
    self.assertEqual(target['current_revision'],bridge.snapshot['revision'])
    restore=find_item('restoreProjectRevision')
    self.assertTrue(restore.isEnabled())
    click('restoreProjectRevision')
    click('confirmProjectRevisionRestore')
    wait(lambda:bridge.snapshot['revision']==target['current_revision']+1)
    self.assertEqual(bridge.snapshot['model'],target['model'])
    with storage.database(Path(folder)) as db:
     history_repo=project_core.ProjectRepository(db)
     self.assertEqual(history_repo.get_revision(project_id,target['current_revision']).model['metadata']['name'],
                      'Changed after backup')
     self.assertEqual(history_repo.revisions(project_id)['revisions'][0]['command'],'RestoreRevision')
    QTest.keyClick(window,Qt.Key_Escape)
    print('Historical project restored through PEE as a new revision, with prior history intact.',flush=True)
    from PySide6.QtCore import QUrl
    click('openWorkspaceRecovery')
    backups=find_item('workspaceBackupList')
    wait(lambda:backups.property('count')==1)
    with tempfile.TemporaryDirectory() as external:
     archive=Path(external)/'workspace.zip'
     exporter=window.findChild(QObject,'workspaceExportDestination')
     exporter.setProperty('selectedFile',QUrl.fromLocalFile(str(archive)))
     exporter.accepted.emit()
     status=find_item('workspaceRecoveryStatus')
     wait(lambda:status.property('text').startswith('Exported '))
     self.assertEqual(archive.read_bytes(),(Path(folder)/'recovery'/backups.property('currentText')).read_bytes())
     chooser=window.findChild(QObject,'workspaceImportDestination')
     chooser.setProperty('selectedFile',QUrl.fromLocalFile(str(archive)))
     chooser.accepted.emit()
     copies=find_item('restoredWorkspaceList')
     wait(lambda:copies.property('count')==2)
     imported=Path(folder)/'recovery'/copies.property('currentValue')
     self.assertNotEqual(imported,restored)
     with storage.database(imported) as db:
      self.assertEqual(project_core.ProjectRepository(db).get(project_id).model['metadata']['name'],original_name)
     archive.write_bytes(b'invalid backup')
     chooser.accepted.emit()
     wait(lambda:'not a valid ZIP' in status.property('text'))
     self.assertEqual(copies.property('count'),2)
    print('Workspace ZIP exported byte-for-byte, imported, and invalid ZIP refused.',flush=True)
   finally:desktop.close();app.processEvents()
   self.assertEqual(bridge.process.state(), QProcess.NotRunning)
   desktop.close()
if __name__=='__main__':unittest.main()
