import QtQuick
import QtQuick.Window
import QtQuick.Controls
Window {
 id: desktop;width:1440;height:900;visible:true;color:Design.background;title:"ParanodE OS — ICSCO · PEE"
 property int stackOrder: 10
 property string workspaceProject: ""
 property var canonicalPositions: ({})
 property var windows: [project, engineering, circuit, scenario, simulation]
 property var studios: ["Display Designer", "GPS Studio", "Wiring Studio", "Scenario Studio", "Module Store", "Board Manager"]
 property var symbols: ["▣", "⌖", "⌁", "⋈", "▦", "▤"]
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
  if (i === 2) openWindow(circuit)
  else if (i === 3) openWindow(scenario)
 }
 function closeWindow(w) {
  if (w === scenario && scenarioEditor.unsaved) {
   draftDialog.open()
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
  if (scenarioEditor.unsaved) {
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
  Column {
   anchors.horizontalCenter:parent.horizontalCenter; y:20; spacing:12
   Repeater {
    model:desktop.studios
    StudioButton {
     required property int index
     required property string modelData
     objectName: index === 3 ? "openScenario" : ""
     width:43; height:43; text:desktop.symbols[index]; outlined:true
     active:(index === 2 && desktop.foreground === circuit) || (index === 3 && desktop.foreground === scenario)
     onClicked:desktop.openStudio(index)
     ToolTip.visible:containsPointer
     ToolTip.text: index === 2 || index === 3 ? modelData : modelData + " · Native migration pending"
     opacity: index === 2 || index === 3 ? 1 : 0.6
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
    Text{text:"Board: "+(bridge.snapshot.model ? bridge.snapshot.model.hardware.board : "");color:"white"}
    Repeater{model:bridge.snapshot.model ? bridge.snapshot.model.hardware.components : []
     Text{required property var modelData;text:modelData.id+" · "+modelData.profile;color:Design.muted}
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
    Flickable{width:parent.width;height:350;contentHeight:output.height;clip:true
     Text{id:output;width:parent.width;text:bridge.status;color:Design.muted;wrapMode:Text.WrapAnywhere;font.pixelSize:12}
    }
   }
  }
  StudioWindow {
   id:circuit
   visible:false; studioId:"circuit"; title:"Wiring Studio"
   normalBounds:Qt.rect(canvas.width*0.03,canvas.height*0.04,canvas.width*0.91,canvas.height*0.89)
   onMoved:(px,py)=>bridge.position(studioId,px,py)
   onActivated:desktop.raiseWindow(circuit)
   onLayoutChanged:desktop.saveLayout()
   onCloseRequested:desktop.closeWindow(circuit)
   EngineeringCanvas{anchors.fill:parent;studio:bridge}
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
    id:scenarioEditor
    objectName:"scenarioEditor"
    anchors.fill:parent
    onWiringRequested:desktop.openWindow(circuit)
    onProjectRequested:desktop.openWindow(project)
   }
  }
  Rectangle {
   id:launcher
   visible:false; x:12; y:canvas.height-height-12; width:360; height:350
   color:Design.panel; border.color:Design.border; radius:6; z:desktop.stackOrder+1
   Column {
    anchors { left:parent.left; right:parent.right; top:parent.top; margins:12 }
    spacing:6
    StudioButton { objectName:"launchScenario"; width:parent.width; text:"Scenario Studio"; onClicked:desktop.openWindow(scenario) }
    StudioButton { width:parent.width; text:"Wiring Studio"; onClicked:desktop.openWindow(circuit) }
    StudioButton { width:parent.width; text:"Simulation Studio"; onClicked:desktop.openWindow(simulation) }
    Text { text:"Saved projects"; color:Design.muted; font.family:Design.fontFamily; font.pixelSize:11 }
    ListView {
     width:parent.width; height:180; clip:true; spacing:4; model:bridge.projects
     delegate:StudioButton {
      required property var modelData
      width:ListView.view.width; text:modelData.model.metadata.name
      active:modelData.id === desktop.workspaceProject
      onClicked:{
       if (modelData.id !== desktop.workspaceProject && scenarioEditor.unsaved) {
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
  height:44; anchors.bottom:parent.bottom; width:parent.width; color:"#0e100c"
  Rectangle { width:parent.width; height:1; color:"#20241b" }
  Row {
   x:14; anchors.verticalCenter:parent.verticalCenter; spacing:5
   StudioButton { objectName:"workspaceLauncher"; text:"◩  Launcher"; active:launcher.visible; onClicked:launcher.visible=!launcher.visible }
   StudioButton { text:"Display Designer"; opacity:0.6; ToolTip.visible:containsPointer; ToolTip.text:"Native migration pending" }
   StudioButton { text:"GPS Studio"; opacity:0.6; ToolTip.visible:containsPointer; ToolTip.text:"Native migration pending" }
   StudioButton { objectName:"openCircuit"; text:"Wiring Studio"; active:desktop.foreground===circuit; onClicked:desktop.openWindow(circuit) }
   StudioButton { text:"Scenario Studio"; active:desktop.foreground===scenario; onClicked:desktop.openWindow(scenario) }
   StudioButton { text:"Board Manager"; opacity:0.6; ToolTip.visible:containsPointer; ToolTip.text:"Native migration pending" }
   StudioButton { text:"Module Store"; opacity:0.6; ToolTip.visible:containsPointer; ToolTip.text:"Native migration pending" }
   StudioButton { objectName:"openProject"; text:"Project model"; onClicked:desktop.openWindow(project) }
   StudioButton { objectName:"openEngineering"; text:"Engineering"; onClicked:desktop.openWindow(engineering) }
   StudioButton { objectName:"openSimulation"; text:"Simulation"; onClicked:desktop.openWindow(simulation) }
  }
  Text { anchors.right:parent.right; anchors.rightMargin:16; anchors.verticalCenter:parent.verticalCenter; text:"◉ Local session"; color:Design.muted; font.pixelSize:10 }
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
  id:switchDialog
  anchors.centerIn:parent
  modal:true
  title:"Scenario has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or discard the draft before switching projects." }
 }
 Dialog {
  id:exitDialog
  anchors.centerIn:parent
  modal:true
  title:"Scenario has unsaved edits"
  standardButtons:Dialog.Ok
  Label { text:"Save or discard the draft before exiting Workspace." }
 }
}


