import QtQuick
import QtQuick.Window
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts
Window {
 id: desktop;width:1440;height:900;visible:true;color:Design.background;title:"ParanodE OS — ICSCO · PEE"
 required property QtObject bridge
 palette.window:Design.panel
 palette.windowText:"white"
 palette.base:"#1a1e17"
 palette.text:"white"
 palette.button:"#1a1e17"
 palette.buttonText:"white"
 palette.mid:Design.border
 palette.midlight:"#363e2e"
 palette.dark:Design.muted
 palette.light:"#273719"
 palette.highlight:Design.accent
 palette.highlightedText:Design.background
 palette.placeholderText:Design.muted
 property int stackOrder: 10
 property string workspaceProject: ""
 property var canonicalPositions: ({})
 property var windows: [project, engineering, circuit, scenario, simulation, digital, displayStudio, gpsStudio, communication, moduleStore, boardManager, breadboard, components, guided, schematic, pcb, powerStudio, firmwareWindow]
 readonly property bool engineeringDraft: displayEditor.dirty || gpsEditor.dirty || communicationEditor.dirty || schematicEditor.dirty || pcbEditor.dirty || firmwareEditor.dirty
 property var studios: ["Display Designer", "GPS Studio", "Wiring Studio", "Scenario Studio", "Module Store", "Board Manager", "Breadboard Studio", "Component Manager", "Guided Build", "Schematic Studio", "PCB Studio", "Power Studio"]
 property var symbols: ["▣", "⌖", "⌁", "⋈", "▦", "▤", "⠿", "⊕", "▸", "⌇", "▧", "ϟ"]
 property string clockText: Qt.formatTime(new Date(), "hh:mm:ss")
 property var foreground: null

 function raiseWindow(w, persist = true) {
  if (foreground !== w) {
   w.z = ++stackOrder
   foreground = w
   if (persist) saveLayout()
  }
  launcher.visible = false
 }
 function openWindow(w) {
  w.visible = true
  w.minimized = false
  raiseWindow(w, false)
  saveLayout()
 }
 function openStudio(i) {
  if (i === 0) openWindow(displayStudio)
  else if (i === 1) openWindow(gpsStudio)
  else if (i === 2) openWindow(circuit)
  else if (i === 3) openWindow(scenario)
  else if (i === 4) openWindow(moduleStore)
  else if (i === 5) openWindow(boardManager)
  else if (i === 6) openWindow(breadboard)
  else if (i === 7) openWindow(components)
  else if (i === 8) openWindow(guided)
  else if (i === 9) openWindow(schematic)
  else if (i === 10) openWindow(pcb)
  else if (i === 11) openWindow(powerStudio)
 }
 function closeWindow(w) {
  if (w === scenario && scenarioEditor.unsaved) {
   draftDialog.open()
   return
  }
  if (w === digital && digitalEditor.unsaved) {
   digitalDraftDialog.open()
   return
  }
  if ((w === displayStudio && displayEditor.dirty) || (w === gpsStudio && gpsEditor.dirty)
      || (w === communication && communicationEditor.dirty) || (w === schematic && schematicEditor.dirty)
      || (w === pcb && pcbEditor.dirty) || (w === firmwareWindow && firmwareEditor.dirty)) {
   studioDraftDialog.open()
   return
  }
  w.visible = false
  foreground = windows.filter(candidate => candidate.visible).sort((a,b) => b.z-a.z)[0] || null
  saveLayout()
 }
 function saveLayout() {
  if (!workspaceProject) return
  const layout = {}
  for (const w of windows) {
   const b = w.placement
   layout[w.studioId] = {open:w.visible, minimized:w.minimized, maximized:w.maximized, order:w.z,
                          bounds:w.placementEdited ? [b.x,b.y,b.width,b.height] : null}
  }
  bridge.saveWindowLayout(workspaceProject, layout)
 }
 function syncLayout() {
  const identity = bridge.snapshot.id || ""
  if (!identity) return
  if (workspaceProject !== identity) {
   workspaceProject = identity
   canonicalPositions = {}
   foreground = null
   const layout = bridge.windowLayout(identity)
   for (const w of windows) {
    const saved = layout[w.studioId]
    w.placementEdited = false
    w.placement = Qt.binding(() => w.normalBounds)
    w.visible = saved?.open ?? false
    w.minimized = saved?.minimized ?? false
    w.maximized = saved?.maximized ?? (w === scenario)
    w.z = saved?.order ?? 0
    stackOrder = Math.max(stackOrder, w.z)
    if (saved?.bounds?.length === 4) w.place(Qt.rect(...saved.bounds))
   }
   foreground = windows.filter(w => w.visible).sort((a,b) => b.z-a.z)[0] || null
  }
  const positions = bridge.snapshot.workspace?.nativeQtWindows || {}
  for (const w of windows) {
   const saved = positions[w.studioId]
   const previous = canonicalPositions[w.studioId]
   if (saved && ((!previous && !w.placementEdited) || (previous && (previous.x !== saved.x || previous.y !== saved.y))))
    w.place(Qt.rect(saved.x,saved.y,w.placement.width,w.placement.height))
  }
  canonicalPositions = positions
 }
 function tileWindows() {
  const open = windows.filter(w => w.visible && !w.minimized)
  open.forEach((w,i) => {
   const columns = Math.min(2,open.length)
   const width = canvas.width / columns
   const height = canvas.height / Math.ceil(open.length / columns)
   w.maximized = false
   w.place(Qt.rect((i % columns)*width,Math.floor(i / columns)*height,width,height))
  })
  saveLayout()
 }
 Component.onCompleted: syncLayout()
 onClosing: close => {
  if (scenarioEditor.unsaved || digitalEditor.unsaved || engineeringDraft) {
   close.accepted = false
   exitDialog.open()
  }
 }
 Timer { interval:1000; running:true; repeat:true; onTriggered:desktop.clockText=Qt.formatTime(new Date(), "hh:mm:ss") }
 Rectangle {
  id: header
  height: 56; width: parent.width; color: "#0e100c"
  Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:Design.border }
  Row {
   anchors { left:parent.left; leftMargin:22; verticalCenter:parent.verticalCenter }
   spacing: 20
   Row {
    spacing: 5
    Image { width:52; height:48; fillMode:Image.PreserveAspectFit; source:"../../design/reference/ParanodE-UI-UX/assets/paranode-master.png" }
    Text { anchors.bottom:parent.bottom; text:"ParanodE OS"; color:"white"; font.family:Design.fontFamily; font.pixelSize:20; font.bold:true }
   }
   Rectangle { width:1; height:24; anchors.verticalCenter:parent.verticalCenter; color:Design.border }
   Text { anchors.verticalCenter:parent.verticalCenter; text:"WORKSPACE / "+(bridge.snapshot.model?.metadata.name || "No project"); color:"white"; font.family:Design.fontFamily; font.pixelSize:12 }
   StudioButton { anchors.verticalCenter:parent.verticalCenter; text:"Rename project"; onClicked:desktop.openWindow(project) }
   StudioButton { objectName:"tileWindows"; anchors.verticalCenter:parent.verticalCenter; text:"▥ Tile"; onClicked:desktop.tileWindows() }
  }
  Row {
   anchors { right:parent.right; rightMargin:22; verticalCenter:parent.verticalCenter }
   spacing:18
   Text { text:"● LOCAL WORKSPACE"; color:Design.accent; font.family:Design.fontFamily; font.pixelSize:10; font.letterSpacing:2 }
   Text { text:desktop.clockText; color:Design.muted; font.family:Design.fontFamily; font.pixelSize:12 }
  }
 }
 Rectangle {
  id: rail
  width:64; anchors.top:header.bottom; anchors.bottom:footer.top; color:Design.background
  Rectangle { anchors.right:parent.right; height:parent.height; width:1; color:"#171a14" }
  Flickable {
   id:studioRail
   objectName:"workspaceStudioRail"
   anchors.fill:parent
   contentWidth:width
   contentHeight:studioShortcuts.height+40
   clip:true
   flickableDirection:Flickable.VerticalFlick
   boundsBehavior:Flickable.StopAtBounds
   ScrollBar.vertical:ScrollBar {
    objectName:"workspaceStudioScrollbar"
    policy:studioRail.contentHeight>studioRail.height ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff
   }
   Connections {
    target:desktop
    function onActiveFocusItemChanged() {
     const focused=desktop.activeFocusItem
     if (!focused || focused.parent!==studioShortcuts) return
     const top=studioShortcuts.y+focused.y
     if (top<studioRail.contentY) studioRail.contentY=top
     else if (top+focused.height>studioRail.contentY+studioRail.height)
      studioRail.contentY=top+focused.height-studioRail.height
    }
   }
   Column {
    id:studioShortcuts
    anchors.horizontalCenter:parent.horizontalCenter; y:20; spacing:12
    Repeater {
     model:desktop.studios
     StudioButton {
      required property int index
      required property string modelData
      objectName: index === 2 ? "openWiring" : index === 3 ? "openScenario" : index === 6 ? "openBreadboard" : index === 7 ? "openComponents" : index === 8 ? "openGuidedBuild" : index === 9 ? "openSchematic" : index === 10 ? "openPcb" : index === 11 ? "openPower" : ""
      width:43; height:43; text:desktop.symbols[index]; outlined:true
      active:(index === 2 && desktop.foreground === circuit) || (index === 3 && desktop.foreground === scenario)
          || (index === 5 && desktop.foreground === boardManager) || (index === 6 && desktop.foreground === breadboard)
          || (index === 7 && desktop.foreground === components) || (index === 8 && desktop.foreground === guided)
          || (index === 9 && desktop.foreground === schematic) || (index === 10 && desktop.foreground === pcb) || (index === 11 && desktop.foreground === powerStudio)
      onClicked:desktop.openStudio(index)
      ToolTip.visible:containsPointer
      ToolTip.text:modelData
     }
    }
   }
  }
 }
 Item {
  id: canvas
  anchors { left:rail.right; right:parent.right; top:header.bottom; bottom:footer.top }
  clip:true
  DotGrid { anchors.fill:parent }
  Connections { target:bridge; function onChanged() { desktop.syncLayout() } }
  StudioWindow {
   id:boardManager; objectName:"boardManagerWindow"; visible:false; studioId:"board-manager"; title:"Board Manager"
   normalBounds:Qt.rect(canvas.width*0.03,canvas.height*0.04,canvas.width*0.91,canvas.height*0.89)
   onActivated:desktop.raiseWindow(boardManager)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(boardManager)
   BoardManager { bridge:desktop.bridge; anchors.fill:parent }
  }
  StudioWindow {
   id:moduleStore; objectName:"moduleStoreWindow"; visible:false; studioId:"module-store"; title:"Module Store"
   normalBounds:Qt.rect(30,40,680,550)
   onVisibleChanged: if (visible) bridge.refreshPackages()
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(moduleStore)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(moduleStore)
   PackageStore { bridge:desktop.bridge; anchors.fill:parent }
  }
  StudioWindow{id:project;objectName:"projectWindow";studioId:"project";visible:false;title:"Project model";normalBounds:Qt.rect(20,20,620,480)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(project)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(project)
   Column{spacing:12;width:parent.width
    Text{text:"One Project. One Model. One Engine.";color:Design.accent}
    Rectangle{width:parent.width;height:38;color:"#1a1e17";border.color:Design.border
     TextInput{id:name;objectName:"projectName";anchors.fill:parent;anchors.margins:8;color:"white";text:bridge.snapshot.model ? bridge.snapshot.model.metadata.name : "";selectByMouse:true}
    }
    StudioButton{objectName:"renameButton";text:"Rename project";onClicked:bridge.rename(name.text)}
    Row {
     spacing:8
     StudioButton{objectName:"openProjectHistory";text:"Project history";enabled:!!bridge.snapshot.id;onClicked:historyDialog.open()}
     StudioButton{objectName:"openWorkspaceRecovery";text:"Workspace backup and recovery";onClicked:recoveryDialog.open()}
    }
    Text{text:"Board: "+(bridge.snapshot.model ? bridge.snapshot.model.hardware.board : "");color:"white"}
    Repeater{model:bridge.snapshot.model ? bridge.snapshot.model.hardware.components : []
     Text{required property var modelData;text:modelData.id+" · "+modelData.profile;color:Design.muted}
    }
   }
   Dialog {
    id:historyDialog
    title:"Project revision history"
    modal:true
    anchors.centerIn:Overlay.overlay
    width:Math.min(760,Overlay.overlay.width-24)
    height:Math.min(550,Overlay.overlay.height-24)
    standardButtons:Dialog.Close
    property string projectId:""
    property var page:({revisions:[],before:null})
    property var detail:({})
    property bool busy:false
    property string status:""
    readonly property bool canRestore: !busy && detail.revision > 0 && detail.revision < detail.current_revision
         && detail.id === bridge.snapshot.id && detail.current_revision === bridge.snapshot.revision
         && !desktop.engineeringDraft && !scenarioEditor.unsaved && !digitalEditor.unsaved
         && name.text === bridge.snapshot.model?.metadata.name
    function read(revision, inspect) {
     busy=true
     status=""
     detail={}
     bridge.readProjectHistory(projectId,revision,inspect)
    }
    onOpened:{
     projectId=bridge.snapshot.id || ""
     page={revisions:[],before:null}
     read(0,false)
    }
    Connections {
     target:bridge
     function onProjectHistoryFinished(result,error) {
      if (!historyDialog.visible) return
      historyDialog.busy=false
      if (error.code) {
       historyDialog.status=error.message
      } else if (result.project_id===historyDialog.projectId) {
       historyDialog.page=result
       projectHistoryList.currentIndex=result.revisions.length ? 0 : -1
      } else if (result.id===historyDialog.projectId) {
       historyDialog.detail=result
      }
     }
     function onProjectRestoreFinished(snapshot,error) {
      if (!historyDialog.visible) return
      historyDialog.busy=false
      if (error.code) {
       historyDialog.status=error.message
      } else if (snapshot.id===historyDialog.projectId) {
       historyDialog.read(0,false)
       historyDialog.status="Restored as revision "+snapshot.revision
      }
     }
    }
    contentItem:ColumnLayout {
     RowLayout {
      Layout.fillWidth:true
      StudioSelect {
       id:projectHistoryList
       objectName:"projectHistoryList"
       Layout.fillWidth:true
       model:historyDialog.page.revisions.map(item=>"Revision "+item.revision+" · "+item.command)
      }
      StudioButton {
       objectName:"inspectProjectRevision"
       text:"Inspect"
       enabled:!historyDialog.busy && projectHistoryList.currentIndex>=0
       onClicked:historyDialog.read(historyDialog.page.revisions[projectHistoryList.currentIndex].revision,true)
      }
      StudioButton {
       text:"Latest"
       enabled:!historyDialog.busy
       onClicked:historyDialog.read(0,false)
      }
      StudioButton {
       text:"Older"
       enabled:!historyDialog.busy && historyDialog.page.before!==null
       onClicked:historyDialog.read(historyDialog.page.before,false)
      }
      StudioButton {
       objectName:"restoreProjectRevision"
       text:"Restore inspected revision"
       enabled:historyDialog.canRestore
       onClicked:restoreProjectDialog.open()
      }
     }
     Label {
      Layout.fillWidth:true
      text:historyDialog.busy ? "Reading history…" : historyDialog.status
     }
     ScrollView {
      Layout.fillWidth:true
      Layout.fillHeight:true
      clip:true
      TextArea {
       objectName:"projectRevisionSnapshot"
       readOnly:true
       selectByMouse:true
       font.family:"monospace"
       wrapMode:TextEdit.NoWrap
       text:historyDialog.detail.id ? JSON.stringify(historyDialog.detail,null,2) : ""
      }
     }
    }
   }
   Dialog {
    id:restoreProjectDialog
    title:"Restore project revision "+historyDialog.detail.revision+" as a new revision?"
    modal:true
    anchors.centerIn:Overlay.overlay
    footer:DialogButtonBox {
     standardButtons:Dialog.Cancel
     Button {
      objectName:"confirmProjectRevisionRestore"
      text:"Restore"
      DialogButtonBox.buttonRole:DialogButtonBox.AcceptRole
     }
    }
    onAccepted:{
     if (!historyDialog.canRestore) {
      historyDialog.status="Project inputs changed or have unsaved edits. Review them before restoring."
      return
     }
     const inspected=historyDialog.detail
     historyDialog.busy=true
     bridge.restoreProjectRevision(inspected.id,inspected.current_revision,inspected.revision)
    }
   }
   Dialog {
    id:recoveryDialog
    title:"Workspace backup and recovery"
    modal:true
    anchors.centerIn:Overlay.overlay
    width:Math.min(580,Overlay.overlay.width-24)
    standardButtons:Dialog.Close
    property var backups:[]
    property var copies:[]
    property bool busy:false
    property string status:""
    function run(action, archive = "") {
     busy=true
     status=""
     bridge.workspaceRecovery(action,archive)
    }
    onOpened:if (!busy) run("workspaceBackups")
    FileDialog {
     id:importWorkspaceDialog
     objectName:"workspaceImportDestination"
     title:"Import workspace backup"
     nameFilters:["Workspace backup (*.zip)"]
     onAccepted:{
      recoveryDialog.busy=true
      recoveryDialog.status=""
      bridge.importWorkspaceBackup(selectedFile)
     }
    }
    FileDialog {
     id:exportWorkspaceDialog
     objectName:"workspaceExportDestination"
     title:"Export workspace backup"
     fileMode:FileDialog.SaveFile
     defaultSuffix:"zip"
     nameFilters:["Workspace backup (*.zip)"]
     onAccepted:{
      recoveryDialog.busy=true
      recoveryDialog.status=""
      bridge.exportWorkspaceBackup(backupList.currentText,selectedFile)
     }
    }
    Connections {
     target:bridge
     function onWorkspaceRecoveryFinished(result,error) {
      recoveryDialog.busy=false
      if (error.code) {
       recoveryDialog.status=error.message
       return
      }
      if (result.backups) recoveryDialog.backups=result.backups
      if (result.copies) {
       const selected=result.restored_name || copyList.currentValue
       recoveryDialog.copies=result.copies.map(copy=>({
           name:copy.name,
           label:new Date(copy.created_ms).toLocaleString()+" · "+copy.name.slice(-8)
       }))
       const index=recoveryDialog.copies.findIndex(copy=>copy.name===selected)
       copyList.currentIndex=index>=0 ? index : recoveryDialog.copies.length ? 0 : -1
      }
      recoveryDialog.status=result.restored ? "Restored copy: "+result.restored
                              : result.exported ? "Exported "+result.exported
                              : result.backup ? "Saved "+result.backup.name : ""
     }
    }
    contentItem:ColumnLayout {
     StudioSelect {
      id:backupList
      objectName:"workspaceBackupList"
      Layout.fillWidth:true
      model:recoveryDialog.backups
      textRole:"name"
     }
     RowLayout {
      StudioButton {
       objectName:"createWorkspaceBackup"
       text:"Create workspace backup"
       enabled:!recoveryDialog.busy
       onClicked:recoveryDialog.run("createWorkspaceBackup")
      }
      StudioButton {
       objectName:"restoreWorkspaceBackup"
       text:"Restore as copy"
       enabled:!recoveryDialog.busy && backupList.currentIndex >= 0
       onClicked:recoveryDialog.run("restoreWorkspaceBackup",backupList.currentText)
      }
      StudioButton {
       text:"Import backup"
       enabled:!recoveryDialog.busy
       onClicked:importWorkspaceDialog.open()
      }
      StudioButton {
       text:"Export backup"
       enabled:!recoveryDialog.busy && backupList.currentIndex >= 0
       onClicked:exportWorkspaceDialog.open()
      }
     }
     RowLayout {
      visible:recoveryDialog.copies.length>0
      StudioSelect {
       id:copyList
       objectName:"restoredWorkspaceList"
       Layout.fillWidth:true
       model:recoveryDialog.copies
       textRole:"label"
       valueRole:"name"
      }
      StudioButton {
       objectName:"openRestoredWorkspace"
       text:"Open restored workspace"
       enabled:copyList.currentIndex>=0 && !recoveryDialog.busy
       onClicked:recoveryDialog.run("openWorkspaceCopy",copyList.currentValue)
      }
     }
     Label {
      objectName:"workspaceRecoveryStatus"
      Layout.fillWidth:true
      text:recoveryDialog.busy ? "Working…" : recoveryDialog.status
      wrapMode:Text.WrapAnywhere
     }
    }
   }
  }
  StudioWindow{id:engineering;visible:false;studioId:"engineering";title:"Engineering · PEE";normalBounds:Qt.rect(660,70,480,480)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(engineering)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(engineering)
   Column{spacing:10;width:parent.width
    Row{spacing:8;StudioButton{objectName:"validateButton";text:"Validate";onClicked:bridge.execute("validate")}
     StudioButton{objectName:"firmwareButton";text:"Generate firmware";onClicked:bridge.execute("firmware")}}
    Flow {
     width:parent.width;spacing:8
     StudioButton{objectName:"buildButton";text:"Build firmware";enabled:bridge.job.state!=="running";onClicked:bridge.startToolJob("build",{})}
     StudioButton{objectName:"openFirmwareEditor";text:"Embedded IDE";onClicked:desktop.openWindow(firmwareWindow)}
     StudioButton{objectName:"cancelBuildButton";text:"Cancel job";enabled:bridge.job.state==="running" && bridge.job.operation!=="debug-inspect";onClicked:bridge.cancelToolJob()}
     StudioButton{text:"Tools";onClicked:bridge.readToolCapabilities()}
     StudioButton{text:"clangd";enabled:bridge.job.state!=="running";onClicked:bridge.startToolJob("clangd",{})}
     StudioButton{text:"cppcheck";enabled:bridge.job.state!=="running";onClicked:bridge.startToolJob("cppcheck",{})}
     StudioButton{text:"Scan analyzers";enabled:bridge.job.state!=="running";onClicked:bridge.startToolJob("instrument-scan",{})}
    }
    Flickable{width:parent.width;height:Math.max(80,parent.parent.height-y);contentHeight:output.height;clip:true
     Text{id:output;width:parent.width
      text:bridge.job.state==="running" ? bridge.job.operation+" · "+bridge.job.state+"\n"+bridge.job.log.join("\n") : bridge.status
      color:Design.muted;wrapMode:Text.WrapAnywhere;font.pixelSize:12}
    }
   }
  }
  StudioWindow {
   id:firmwareWindow; visible:false; studioId:"firmware"; title:"Embedded IDE"; normalBounds:Qt.rect(310,60,620,500)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(firmwareWindow)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(firmwareWindow)
   FirmwareEditor { id:firmwareEditor; bridge:desktop.bridge; anchors.fill:parent }
  }
  StudioWindow {
   id:circuit
   visible:false; studioId:"circuit"; title:"Wiring Studio"
   normalBounds:Qt.rect(canvas.width*0.03,canvas.height*0.04,canvas.width*0.91,canvas.height*0.89)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(circuit)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(circuit)
   WiringStudio{id:wiringEditor;anchors.fill:parent;bridge:desktop.bridge}
  }
  StudioWindow {
   id:powerStudio; objectName:"powerStudioWindow"; visible:false; studioId:"power"; title:"Power Studio"
   normalBounds:Qt.rect(70,55,780,580)
   onActivated:desktop.raiseWindow(powerStudio)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(powerStudio)
   PowerStudio { anchors.fill:parent; bridge:desktop.bridge }
  }
  StudioWindow {
   id:pcb; visible:false; studioId:"pcb"; title:"PCB Studio"
   normalBounds:Qt.rect(100,85,760,520)
   onActivated:desktop.raiseWindow(pcb)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(pcb)
   SchematicStudio { id:pcbEditor; anchors.fill:parent; bridge:desktop.bridge; boardMode:true }
  }
  StudioWindow {
   id:schematic; visible:false; studioId:"schematic"; title:"Schematic Studio"
   normalBounds:Qt.rect(85,75,760,520)
   onActivated:desktop.raiseWindow(schematic)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(schematic)
   SchematicStudio { id:schematicEditor; anchors.fill:parent; bridge:desktop.bridge }
  }
  StudioWindow {
   id:guided; visible:false; studioId:"guided"; title:"Guided Build"
   normalBounds:Qt.rect(80,75,680,490)
   onActivated:desktop.raiseWindow(guided)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(guided)
   GuidedBuild {
    anchors.fill:parent; bridge:desktop.bridge
    onInspectTerminal: (component, pin) => {
     desktop.openWindow(circuit)
     wiringEditor.inspectTerminal(component, pin)
    }
   }
  }
  StudioWindow {
   id:components; visible:false; studioId:"components"; title:"Component Manager"
   normalBounds:Qt.rect(70,65,740,490)
   onActivated:desktop.raiseWindow(components)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(components)
   ComponentManager { anchors.fill:parent; bridge:desktop.bridge }
  }
  StudioWindow {
   id:breadboard; visible:false; studioId:"breadboard"; title:"Breadboard Studio"
   normalBounds:Qt.rect(canvas.width*0.03,canvas.height*0.04,canvas.width*0.91,canvas.height*0.89)
   onActivated:desktop.raiseWindow(breadboard)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(breadboard)
   BreadboardStudio { anchors.fill:parent; bridge:desktop.bridge }
  }
  StudioWindow{id:simulation;visible:false;studioId:"simulation";title:"Simulation Studio · Scenario";normalBounds:Qt.rect(50,60,620,480)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(simulation)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(simulation)
   Column{spacing:12;width:parent.width
    Text{text:"Scenario input · "+(bridge.sensors.length ? bridge.sensors[0].name : "No supported sensor installed");color:Design.accent}
    Rectangle{width:parent.width;height:38;color:Design.panel;border.color:Design.border
     TextInput{id:sample;objectName:"simulationValue";anchors.fill:parent;anchors.margins:8;text:"20";color:"white";selectByMouse:true}
    }
    StudioButton{objectName:"simulateButton";text:"Run Scenario simulation";onClicked:bridge.simulate(bridge.sensors.length ? bridge.sensors[0].id : "",Number(sample.text),1000)}
    Flickable{width:parent.width;height:300;contentHeight:simOutput.height;clip:true
     Text{id:simOutput;width:parent.width;text:bridge.status;color:Design.muted;wrapMode:Text.WrapAnywhere}
    }
   }
  }
  StudioWindow {
   id:displayStudio; visible:false; studioId:"display-designer"; title:"Display Designer"
   normalBounds:Qt.rect(80,56,740,565)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(displayStudio)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(displayStudio)
   DisplayStudio { bridge:desktop.bridge; id:displayEditor; anchors.fill:parent }
  }
  StudioWindow {
   id:gpsStudio; visible:false; studioId:"gps"; title:"GPS Studio"
   normalBounds:Qt.rect(95,65,730,510)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(gpsStudio)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(gpsStudio)
   GpsStudio { bridge:desktop.bridge; id:gpsEditor; anchors.fill:parent }
  }
  StudioWindow {
   id:communication; visible:false; studioId:"communication"; title:"Communication and IoT Studio"
   normalBounds:Qt.rect(100,70,705,500)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(communication)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(communication)
   CommunicationStudio { bridge:desktop.bridge; id:communicationEditor; anchors.fill:parent }
  }
  StudioWindow {
   id:digital
   objectName:"digitalWindow"
   visible:false; studioId:"digital"; title:"Digital Logic and FPGA Studio"
   normalBounds:Qt.rect(100,50,720,620)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(digital)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(digital)
   DigitalStudio { bridge:desktop.bridge; id:digitalEditor; anchors.fill:parent }
  }
  StudioWindow {
   id:scenario
   objectName:"scenarioWindow"
   visible:false; studioId:"scenario"; title:"Scenario Studio"; subtitle:"Shared project"; contentMargin:1
   maximized:true
   normalBounds:Qt.rect(canvas.width*0.03,canvas.height*0.04,canvas.width*0.91,canvas.height*0.89)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(scenario)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(scenario)
   ScenarioEditor {
    bridge:desktop.bridge
    id:scenarioEditor
    objectName:"scenarioEditor"
    anchors.fill:parent
    onWiringRequested:desktop.openWindow(circuit)
    onProjectRequested:desktop.openWindow(project)
   }
  }
  Rectangle {
   id:launcher
   visible:false; x:12; y:canvas.height-height-12; width:360; height:Math.min(500,canvas.height-24)
   color:Design.panel; border.color:Design.border; radius:6; z:desktop.stackOrder+1
   onVisibleChanged: if (visible) {
    studioSearch.clear()
    studioSearch.forceActiveFocus()
   }
   ColumnLayout {
    anchors.fill:parent
    anchors.margins:12
    spacing:6
    TextField {
     id:studioSearch
     objectName:"studioLauncherSearch"
     Layout.fillWidth:true
     placeholderText:"Find a Studio"
     onAccepted:if (studioList.currentIndex>=0) desktop.openWindow(studioList.model[studioList.currentIndex])
     Keys.onDownPressed:studioList.incrementCurrentIndex()
     Keys.onUpPressed:studioList.decrementCurrentIndex()
     Keys.onEscapePressed:launcher.visible=false
    }
    ListView {
     id:studioList
     objectName:"studioLauncherResults"
     Layout.fillWidth:true
     Layout.fillHeight:true
     clip:true; spacing:4
     model:{
      const query=studioSearch.text.trim().toLowerCase()
      return desktop.windows.filter(w=>w.title.toLowerCase().includes(query))
          .sort((a,b)=>a.title.localeCompare(b.title))
     }
     onModelChanged:currentIndex=count ? 0 : -1
     ScrollBar.vertical:ScrollBar { policy:ScrollBar.AsNeeded }
     Label { anchors.centerIn:parent; visible:!studioList.count; text:"No matching Studios" }
     delegate:StudioButton {
      required property var modelData
      required property int index
      objectName:modelData===scenario ? "launchScenario" : modelData===digital ? "launchDigital" : "launchStudio-"+modelData.studioId
      width:ListView.view.width
      text:modelData.title
      active:index===studioList.currentIndex
      onClicked:desktop.openWindow(modelData)
     }
    }
    Row {
     spacing:12
     StudioButton {
      objectName:"openNewProject"; text:"New project"
      onClicked:{
       launcher.visible = false
       if (scenarioEditor.unsaved || digitalEditor.unsaved || desktop.engineeringDraft) switchDialog.open()
       else {
        newProjectName.clear()
        newProjectDialog.open()
       }
      }
     }
     Text { anchors.verticalCenter:parent.verticalCenter; text:"Saved projects"; color:Design.muted; font.family:Design.fontFamily; font.pixelSize:11 }
    }
    ListView {
     Layout.fillWidth:true; Layout.preferredHeight:120
     clip:true; spacing:4; model:bridge.projects
     delegate:StudioButton {
      required property var modelData
      objectName:"selectProject-" + modelData.id
      width:ListView.view.width; text:modelData.model.metadata.name
      active:modelData.id === desktop.workspaceProject
      onClicked:{
       if (modelData.id !== desktop.workspaceProject && (scenarioEditor.unsaved || digitalEditor.unsaved || desktop.engineeringDraft)) {
        switchDialog.open()
       } else if (modelData.id !== desktop.workspaceProject) {
        bridge.selectProject(modelData.id)
       }
       launcher.visible = false
      }
     }
    }
   }
  }
 }
 Rectangle {
  id:footer
  height:44; anchors.bottom:parent.bottom; width:parent.width; color:"#10130e"
  Rectangle { width:parent.width; height:1; color:Design.border }
  Flickable {
   id:taskStrip
   objectName:"workspaceTaskStrip"
   anchors { left:parent.left; right:sessionLabel.left; top:parent.top; bottom:parent.bottom; leftMargin:14; rightMargin:12 }
   contentWidth:tasks.width
   contentHeight:height
   clip:true
   flickableDirection:Flickable.HorizontalFlick
   boundsBehavior:Flickable.StopAtBounds
   ScrollBar.horizontal:ScrollBar { policy:ScrollBar.AsNeeded }
   Connections {
    target:desktop
    function onActiveFocusItemChanged() {
     const focused=desktop.activeFocusItem
     if (!focused || focused.parent!==tasks) return
     if (focused.x<taskStrip.contentX) taskStrip.contentX=focused.x
     else if (focused.x+focused.width>taskStrip.contentX+taskStrip.width)
      taskStrip.contentX=focused.x+focused.width-taskStrip.width
    }
   }
   Row {
    id:tasks
    anchors.verticalCenter:parent.verticalCenter; spacing:5
    StudioButton { objectName:"workspaceLauncher"; text:"◩  Launcher"; active:launcher.visible; onClicked:launcher.visible=!launcher.visible }
    StudioButton { objectName:"openDisplay"; text:"Display Designer"; active:desktop.foreground===displayStudio; onClicked:desktop.openWindow(displayStudio) }
    StudioButton { objectName:"openGps"; text:"GPS Studio"; active:desktop.foreground===gpsStudio; onClicked:desktop.openWindow(gpsStudio) }
    StudioButton { objectName:"openCircuit"; text:"Wiring Studio"; active:desktop.foreground===circuit; onClicked:desktop.openWindow(circuit) }
    StudioButton { text:"Scenario Studio"; active:desktop.foreground===scenario; onClicked:desktop.openWindow(scenario) }
    StudioButton { objectName:"openBoardManager"; text:"Board Manager"; active:desktop.foreground===boardManager; onClicked:desktop.openWindow(boardManager) }
    StudioButton { objectName:"openModuleStore"; text:"Module Store"; active:desktop.foreground===moduleStore; onClicked:desktop.openWindow(moduleStore) }
    StudioButton { objectName:"openCommunication"; text:"IoT"; active:desktop.foreground===communication; onClicked:desktop.openWindow(communication) }
    StudioButton { objectName:"openProject"; text:"Project model"; onClicked:desktop.openWindow(project) }
    StudioButton { objectName:"openEngineering"; text:"Engineering"; onClicked:desktop.openWindow(engineering) }
    StudioButton { objectName:"openSimulation"; text:"Simulation"; onClicked:desktop.openWindow(simulation) }
   }
  }
  Text { id:sessionLabel; anchors.right:parent.right; anchors.rightMargin:16; anchors.verticalCenter:parent.verticalCenter; text:"◉ Local session"; color:Design.muted; font.pixelSize:10 }
 }
 Dialog {
  id:studioDraftDialog
  anchors.centerIn:parent
  modal:true
  title:"Studio has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or reload the draft before closing the Studio." }
 }
 Dialog {
  id:draftDialog
  anchors.centerIn:parent
  modal:true
  title:"Scenario has unsaved edits"
  standardButtons:Dialog.Ok
  Label { objectName:"draftCloseMessage"; text:"Save or discard the draft before closing Scenario Studio." }
 }
 Dialog {
  id:digitalDraftDialog
  anchors.centerIn:parent
  modal:true
  title:"Digital design has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or reload the draft before closing Digital Logic and FPGA Studio." }
 }
 Dialog {
  id:newProjectDialog
  anchors.centerIn:parent
  modal:true
  title:"New project"
  onOpened:newProjectName.forceActiveFocus()
  onAccepted:bridge.createProject(newProjectName.text)
  TextField {
   id:newProjectName
   objectName:"newProjectName"
   placeholderText:"Project name"
   maximumLength:80
   onAccepted:if (text.trim().length) newProjectDialog.accept()
  }
  footer:DialogButtonBox {
   Button { text:"Cancel"; DialogButtonBox.buttonRole:DialogButtonBox.RejectRole }
   Button {
    objectName:"createProject"; text:"Create project"; enabled:newProjectName.text.trim().length > 0
    DialogButtonBox.buttonRole:DialogButtonBox.AcceptRole
   }
  }
 }
 Dialog {
  id:switchDialog
  anchors.centerIn:parent
  modal:true
  title:scenarioEditor.unsaved ? "Scenario has unsaved edits" : digitalEditor.unsaved ? "Digital design has unsaved edits" : "Studio has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or discard the draft before switching projects." }
 }
 Dialog {
  id:exitDialog
  anchors.centerIn:parent
  modal:true
  title:scenarioEditor.unsaved ? "Scenario has unsaved edits" : digitalEditor.unsaved ? "Digital design has unsaved edits" : "Studio has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or discard the draft before exiting Workspace." }
 }
}


