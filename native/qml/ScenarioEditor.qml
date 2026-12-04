import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Item {
    id: editor
    required property QtObject bridge
    signal wiringRequested()
    signal projectRequested()
    property bool inspecting: false
    property bool inspectorOpen: true
    property bool inspectorOnLeft: false
    property var rules: []
    property int selectedRule: 0
    property string selectedBlock: "WHERE"
    property string projectId: ""
    property int baseRevision: 0
    property int intervalMs: 200
    property bool dirty: false
    property bool saving: false
    property string feedback: ""
    property var rule: rules[selectedRule] || null
    property var composer: rule ? composerOf(rule) : null
    property var runtime: composer && composer.runtime || ({})
    property var blocks: ["WHERE", "THEN", "RELEASE", "TIMER", "EVENT", "STATE", "TRANSITION", "PARAMETER", "FUNCTION", "ASSIGN", "EXPRESSION", "ARBITRATION"]
    property var fields: ({"WHERE":"where", "THEN":"actions", "RELEASE":"release", "TIMER":"schedule", "EVENT":"events",
                          "STATE":"variables", "TRANSITION":"transitions", "PARAMETER":"parameters", "FUNCTION":"functions", "ASSIGN":"effects", "EXPRESSION":"when"})
    property var timeline: []
    readonly property var externalEvents: {
        let events = []
        rules.forEach((rule, index) => {
            const declared = rule.composer?.runtime?.events
            if (rule.enabled !== false && Array.isArray(declared))
                for (const event of declared)
                    if (event?.external === true) events.push((index + 1) + "/" + event.id)
        })
        return events
    }
    property var blockValue: valueFor(selectedBlock)
    property bool modifyingText: false
    property bool textDirty: false
    property bool unsaved: dirty || textDirty
    readonly property var delayedActions: Array.isArray(composer?.actions) ? composer.actions.filter(action => action.delayMs > 0) : []
    readonly property var graphBlocks: {
        if (!composer) return []
        const visibleBlocks = blocks.filter(b => valueFor(b) !== null && (b !== "ARBITRATION" || runtime.arbitration))
        if (composer.release?.mode === "condition") visibleBlocks.push("RELEASE_WHERE")
        if (delayedActions.length) visibleBlocks.push("ACTION_DELAY")
        return visibleBlocks
    }
    function inspectorBlock(block) {
        if (block === "RELEASE_WHERE") return "RELEASE"
        if (block === "ACTION_DELAY") return "THEN"
        return block
    }
    readonly property var parts: bridge.snapshot.model?.hardware.components || []
    readonly property var simulation: bridge.results.simulation
    readonly property var trace: simulation && !simulation.stale ? (simulation.evidence.trace || []) : []
    readonly property var lastSample: trace.length ? trace[trace.length-1] : null
    readonly property var validation: bridge.results.validation
    readonly property string notice: feedback || (unsaved
        ? (bridge.snapshot.id !== projectId || bridge.snapshot.revision !== baseRevision ? "Project changed. Review the draft before saving." : "Unsaved scenario draft")
        : (bridge.error.message || (validation && !validation.stale ? (validation.evidence.errors || [])[0] || "Graph and circuit validated" : "Project revision " + baseRevision)))

    function summary(block) {
        if (block === "ACTION_DELAY") return delayedActions.map(action => action.delayMs + " ms").join(", ")
        const value = block === "RELEASE_WHERE" ? composer.release.when : valueFor(block)
        if (!value) return ""
        if (block === "WHERE" || block === "RELEASE_WHERE")
            return value.kind === "comparison" ? [value.source,value.op,value.threshold].join(" ") : value.kind
        if (block === "THEN") return Array.isArray(value) ? value.map(action => action.target + " → " + action.value).join(", ") : "Invalid action list"
        if (block === "RELEASE") return value.mode + (value.ms !== undefined ? " · " + value.ms + " ms" : "")
        if (block === "TIMER") return "Every " + value.everyMs + " ms"
        if (block === "TRANSITION" && Array.isArray(value))
            return value.map(step => step.from + " → " + step.to).join(", ")
        if (Array.isArray(value)) return value.map(entry => entry.id || entry.target).join(", ")
        return block === "ARBITRATION" ? value.arbitration : value.kind || ""
    }

    function copy(value) { return JSON.parse(JSON.stringify(value)) }
    function composerOf(r) {
        if (r.composer) return r.composer
        return {where:{kind:"comparison", source:r.source, op:r.op, threshold:r.threshold},
                actions:[{target:r.target, value:r.value, delayMs:0}], release:{mode:"inactivity",ms:r.holdMs}, actionMode:"parallel"}
    }
    function load() {
        const snapshot = bridge.snapshot
        if (!snapshot.model) return
        if (snapshot.id !== projectId || snapshot.revision !== baseRevision) timeline = []
        projectId = snapshot.id
        baseRevision = snapshot.revision
        intervalMs = snapshot.model.behavior.interval
        rules = copy(snapshot.model.behavior.rules)
        selectedRule = Math.max(0, Math.min(selectedRule, rules.length - 1))
        dirty = false
        feedback = ""
        refreshProperties()
    }
    Connections {
        target: bridge
        function onChanged() {
            if (!editor.unsaved && !editor.saving &&
                (bridge.snapshot.id !== editor.projectId || bridge.snapshot.revision !== editor.baseRevision))
                editor.load()
        }
        function onScenarioSaved(id, revision) {
            if (editor.projectId === id) editor.load()
        }
        function onScenarioFinished() { editor.saving = false }
    }
    Component.onCompleted: load()
    function valueFor(block) {
        if (!composer) return null
        if (["WHERE","THEN","RELEASE"].includes(block)) return composer[fields[block]]
        if (block === "ARBITRATION") return {priority:runtime.priority ?? 0, arbitration:runtime.arbitration ?? "priority",
                                             timeoutMs:runtime.timeoutMs ?? 0, trigger:runtime.trigger ?? null}
        return runtime[fields[block]] ?? null
    }
    function refreshProperties() {
        modifyingText = true
        properties.text = JSON.stringify(valueFor(selectedBlock), null, 2)
        modifyingText = false
        textDirty = false
    }
    function setComposer(c) {
        let updated = rules.slice()
        updated[selectedRule] = Object.assign({}, rule, {composer:c})
        rules = updated
        dirty = true
    }
    function editRuntime(change) {
        if (!commitProperties()) return
        let c = copy(composer)
        c.runtime = c.runtime || {}
        change(c.runtime)
        setComposer(c)
        refreshProperties()
    }
    function commitProperties() {
        if (!textDirty) return true
        try {
            const value = JSON.parse(properties.text)
            let c = copy(composer)
            if (["WHERE","THEN","RELEASE"].includes(selectedBlock)) c[fields[selectedBlock]] = value
            else {
                c.runtime = c.runtime || {}
                if (selectedBlock === "ARBITRATION") {
                    if (!value || Array.isArray(value) || typeof value !== "object"
                        || Object.keys(value).some(k => !["priority","arbitration","timeoutMs","trigger"].includes(k)))
                        throw Error("Choose priority, arbitration, timeoutMs or trigger.")
                    for (let k of ["priority","arbitration","timeoutMs","trigger"]) delete c.runtime[k]
                    Object.assign(c.runtime, value)
                } else if (value === null) delete c.runtime[fields[selectedBlock]]
                else c.runtime[fields[selectedBlock]] = value
            }
            setComposer(c)
            refreshProperties()
            feedback = ""
            return true
        } catch (e) { feedback = e.message; return false }
    }
    function select(block) {
        if (!commitProperties()) return
        selectedBlock = inspectorBlock(block)
        inspecting = true
        inspectorOpen = true
        refreshProperties()
    }
    function newRule() {
        if (!commitProperties() || rules.length >= 16) return
        const sensor = bridge.sensors[0], actuator = bridge.actuators[0]
        const where = sensor ? {kind:"comparison",source:sensor.id,op:"gte",threshold:sensor.metric.range[0]} : {kind:"always"}
        const c = {where:where, actions:actuator ? [{target:actuator.id,value:actuator.action.range[0],delayMs:0}] : [],
                   release:{mode:"immediate"},actionMode:"parallel",runtime:{}}
        rules = rules.concat([{uid:bridge.newRuleIdentity(),enabled:true,composer:c}])
        selectedRule = rules.length - 1
        selectedBlock = "WHERE"
        dirty = true
        refreshProperties()
    }
    function addBlock(block) {
        if (!rule || !commitProperties()) return
        selectedBlock = block
        inspecting = true
        inspectorOpen = true
        let c = copy(composer), r = c.runtime || {}, sensor = bridge.sensors[0]
        const make = value => ({kind:"literal",value:value})
        const name = prefix => prefix + bridge.newRuleIdentity().slice(0,8)
        if (block === "EVENT") {
            let event = sensor ? {id:name("event"),source:{kind:"signal",source:sensor.id},edge:"rising",low:0.5,high:0.5,debounceMs:0}
                               : {id:name("event"),external:true}
            r.events = (r.events || []).concat([event])
            if (!r.trigger) r.trigger = event.id
        } else if (block === "TIMER") r.schedule = r.schedule || {startMs:0,endMs:0,everyMs:1000}
        else if (block === "STATE") r.variables = (r.variables || []).concat([{id:name("mode"),type:"state",states:["idle","active"],initial:"idle"}])
        else if (block === "TRANSITION") {
            const state = (r.variables || []).find(reg => reg.type === "state" && reg.states?.length &&
                    !(r.effects || []).some(effect => effect.target === reg.id))
            if (!state) { feedback = "Add a state machine without assignments first."; refreshProperties(); return }
            r.transitions = (r.transitions || []).concat([{variable:state.id, from:state.initial,
                    to:state.states.find(value => value !== state.initial) || state.initial}])
        }
        else if (block === "PARAMETER") r.parameters = (r.parameters || []).concat([{id:name("gain"),type:"number",min:0,max:100,initial:1}])
        else if (block === "FUNCTION") r.functions = (r.functions || []).concat([{id:name("scale"),params:[{id:"x",type:"number"}],returns:"number",
                    body:{kind:"operator",op:"mul",args:[{kind:"argument",id:"x"},make(2)]}}])
        else if (block === "ASSIGN") {
            const reg = (r.variables || []).find(entry => !(r.transitions || []).some(step => step.variable === entry.id))
            if (!reg) { feedback = "Add a variable without transitions first."; refreshProperties(); return }
            const val = reg.type === "state" ? {kind:"state",id:reg.id,value:reg.states[reg.states.length-1]} : make(reg.initial)
            r.effects = (r.effects || []).concat([{target:reg.id,value:val,delayMs:0}])
        } else if (block === "EXPRESSION") r.when = r.when || make(true)
        else if (block === "ARBITRATION") r.arbitration = r.arbitration || "priority"
        else { refreshProperties(); return }
        c.runtime = r
        setComposer(c)
        refreshProperties()
    }
    function save() {
        if (!commitProperties() || saving || !dirty) return
        saving = true
        bridge.saveScenario(projectId, baseRevision, rules, intervalMs)
    }
    function runSimulation() {
        const sensor = sensorBox.sensor
        let inputs = sensor && !timeline.some(row => row.sensor === sensor.id)
            ? [{at:0, sensor:sensor.id, value:sampleSlider.value}] : []
        bridge.simulateTimeline(runDuration.value, inputs.concat(timeline))
    }
    Rectangle {
        id: toolbar
        anchors { left:parent.left; right:parent.right; top:parent.top }
        height:54; color:Design.panel
        Row {
            anchors { left:parent.left; leftMargin:14; verticalCenter:parent.verticalCenter }
            spacing:7
            Rectangle {
                width:66; height:21; radius:3; color:"#273719"
                Text { anchors.centerIn:parent; text:"SIMULATED"; color:Design.accent; font.pixelSize:10 }
            }
            Text {
                anchors.verticalCenter:parent.verticalCenter; color:"white"; font.pixelSize:12
                text:(bridge.snapshot.model?.metadata.name || "No project") + (bridge.snapshot.model ? " / " + bridge.snapshot.model.hardware.board : "")
            }
        }
        Row {
            anchors { right:parent.right; rightMargin:14; verticalCenter:parent.verticalCenter }
            spacing:5
            StudioButton { objectName:"saveScenario"; text:"Save project"; enabled:editor.unsaved && !editor.saving; onClicked:editor.save() }
            StudioButton { text:"Inspector"; active:editor.inspectorOpen; onClicked:editor.inspectorOpen=!editor.inspectorOpen }
        }
        Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:"#30332d" }
    }
    Rectangle {
        id: navigation
        anchors { top:toolbar.bottom; left:parent.left; right:parent.right }
        height:39; color:Design.panel
        Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:Design.border }
        Row {
            anchors { left:parent.left; leftMargin:12; verticalCenter:parent.verticalCenter }
            spacing:5
            StudioButton { text:"Board"; height:26; flat:true; onClicked:editor.projectRequested() }
            StudioButton { text:"Modules"; height:26; flat:true; onClicked:editor.projectRequested() }
            StudioButton { text:"Wiring"; height:26; flat:true; onClicked:editor.wiringRequested() }
            StudioButton { text:"Scenario"; height:26; active:true; enabled:false }
        }
    }
    Rectangle {
        id: guidance
        anchors { top:navigation.bottom; left:parent.left; right:parent.right }
        height:36; color:"#192112"
        Rectangle { anchors.bottom:parent.bottom; width:parent.width; height:1; color:"#394134" }
        Text {
            anchors { left:parent.left; leftMargin:14; verticalCenter:parent.verticalCenter }
            text:"Select a block to edit its properties. Save the project before running simulation."
            color:"#e4eadc"; font.family:Design.fontFamily; font.pixelSize:11
        }
    }

    RowLayout {
        anchors { top:guidance.bottom; left:parent.left; right:parent.right; bottom:footer.top }
        spacing:0
        layoutDirection:editor.inspectorOnLeft ? Qt.RightToLeft : Qt.LeftToRight
        Rectangle {
            Layout.preferredWidth:Math.min(210,editor.width*0.29); Layout.fillHeight:true
            color:Design.panel
            Rectangle { anchors.right:parent.right; width:1; height:parent.height; color:Design.border }
            StudioSelect {
                anchors { right:parent.right; top:parent.top; margins:16 }
                width:80; height:22; z:1; rightPadding:16; leftPadding:8
                model:["Dock left","Dock right"]; currentIndex:editor.inspectorOnLeft ? 1 : 0
                displayText:"Dock panel…"
                onActivated:index => editor.inspectorOnLeft = index === 1
            }
            ColumnLayout {
                anchors { fill:parent; margins:16 }
                spacing:8
                Text { text:"BEHAVIOR BLOCKS"; color:Design.muted; font.pixelSize:10; font.letterSpacing:2; Layout.topMargin:40 }
                ListView {
                    objectName:"scenarioLibrary"
                    Layout.fillWidth:true; Layout.topMargin:9; Layout.preferredHeight:Math.min(202,parent.height * 0.41)
                    clip:true; spacing:8; model:editor.blocks
                    delegate:StudioButton {
                        required property string modelData
                        objectName:"library" + modelData; width:ListView.view.width; height:34; text:"+ " + modelData
                        enabled:!!editor.rule && !editor.saving; onClicked:editor.addBlock(modelData)
                    }
                    ScrollBar.vertical:ScrollBar {}
                }
                Text { text:"LINKED PROJECT"; color:Design.muted; font.pixelSize:10; font.letterSpacing:2; Layout.topMargin:22 }
                StudioSelect {
                    objectName:"scenarioRule"; Layout.fillWidth:true; Layout.topMargin:8
                    model:editor.rules.map((r,i) => "Rule " + (i+1)); currentIndex:editor.selectedRule
                    onActivated: index => {
                        if (editor.commitProperties()) { editor.selectedRule=index; editor.refreshProperties() }
                        else currentIndex=editor.selectedRule
                    }
                }
                Text {
                    Layout.fillWidth:true; wrapMode:Text.Wrap
                    text:bridge.snapshot.model ? [bridge.snapshot.model.hardware.board,...editor.parts.map(part => part.profile)].join(" / ") : ""
                    color:Design.accent; font.pixelSize:11
                }
                StudioButton { objectName:"scenarioValidate"; text:"Validate graph"; Layout.fillWidth:true; Layout.topMargin:3; enabled:!editor.unsaved && !editor.saving; onClicked:bridge.execute("validate") }
                Text {
                    Layout.fillWidth:true; elide:Text.ElideRight; text:editor.notice
                    leftPadding:9; topPadding:8; bottomPadding:8
                    color:Design.muted; font.pixelSize:10
                }
                StudioButton { text:"Open linked wiring"; Layout.fillWidth:true; onClicked:editor.wiringRequested() }
                StudioButton { text:"+ Rule"; Layout.fillWidth:true; enabled:!editor.saving && editor.rules.length<16; onClicked:editor.newRule() }
                StudioButton { text:editor.unsaved ? "Discard draft and reload" : "Reload"; Layout.fillWidth:true; enabled:!editor.saving; onClicked:editor.load() }
                Item { Layout.fillHeight:true }
            }
        }
        ScenarioGraph { Layout.fillWidth:true; Layout.fillHeight:true; editor:editor }
        Rectangle {
            Layout.preferredWidth:Math.min(editor.inspecting ? 300 : 210,editor.width*0.34); Layout.fillHeight:true
            visible:editor.inspectorOpen
            color:Design.panel
            Rectangle { width:1; height:parent.height; color:Design.border }
            StudioSelect {
                anchors { right:parent.right; top:parent.top; margins:25; topMargin:16 }
                width:80; height:22; z:1; rightPadding:16; leftPadding:8
                model:["Dock left","Dock right"]; currentIndex:editor.inspectorOnLeft ? 0 : 1
                displayText:"Dock panel…"
                onActivated:index => editor.inspectorOnLeft = index === 0
            }
            ScrollView {
                anchors { fill:parent; leftMargin:16; rightMargin:1; topMargin:12; bottomMargin:7 }
                id:inspectorScroll
                objectName:"scenarioInspectorScroll"
                rightPadding:25
                ScrollBar.vertical: ScrollBar {
                    x:inspectorScroll.width-width-2
                    y:0
                    width:8; height:inspectorScroll.height
                    padding:0
                    policy:ScrollBar.AlwaysOn
                    contentItem:Rectangle { implicitHeight:20; color:"#46543b"; radius:4 }
                    background:Rectangle { color:"#141a10"; radius:4 }
                }
                contentWidth:availableWidth; contentHeight:inspector.implicitHeight
                clip:true
                ColumnLayout {
                    id:inspector
                    width:parent.width
                    spacing:14
                    Text { text:"BLOCK PROPERTIES"; color:Design.muted; font.pixelSize:10; font.letterSpacing:2; Layout.topMargin:40 }
                    Text { text:editor.inspecting ? editor.selectedBlock : "Select a block"; color:"white"; font.pixelSize:12 }
                    StudioSelect {
                        visible:editor.inspecting && editor.selectedBlock === "ARBITRATION"
                        Layout.fillWidth:true; enabled:!editor.saving
                        model:["priority","exclusive","min","max","sum"]
                        currentIndex:model.indexOf(editor.runtime.arbitration || "priority")
                        displayText:"Resolve by " + currentText
                        onActivated:index => editor.editRuntime(r => r.arbitration = model[index])
                    }
                    RowLayout {
                        visible:editor.inspecting && editor.selectedBlock === "STATE"
                        Repeater {
                            model:["number","boolean"]
                            StudioButton {
                                required property string modelData
                                text:"+ " + modelData
                                enabled:!editor.saving
                                onClicked:editor.editRuntime(r => {
                                    const id = "var" + bridge.newRuleIdentity().slice(0,8)
                                    const reg = modelData === "number" ? {id:id,type:"number",min:0,max:100,initial:0}
                                                                       : {id:id,type:"boolean",initial:false}
                                    r.variables = (r.variables || []).concat([reg])
                                })
                            }
                        }
                    }
                    StudioButton {
                        objectName:"scenarioAddTransition"; text:"+ Transition"
                        visible:editor.inspecting && editor.selectedBlock === "STATE"
                        enabled:!editor.saving; onClicked:editor.addBlock("TRANSITION")
                    }
                    ColumnLayout {
                        visible:editor.inspecting && editor.selectedBlock === "TRANSITION" && transitionBox.count > 0
                        Layout.fillWidth:true; enabled:!editor.saving && !editor.textDirty
                        StudioSelect {
                            id:transitionBox; Layout.fillWidth:true
                            model:Array.isArray(editor.runtime.transitions)
                                ? editor.runtime.transitions.map((s,i) => (i+1) + " · " + s.variable + " · " + s.from + " → " + s.to) : []
                            readonly property var step:editor.runtime.transitions?.[currentIndex]
                            readonly property var machine:Array.isArray(editor.runtime.variables)
                                ? editor.runtime.variables.find(r => r.id === step?.variable) : undefined
                        }
                        Repeater {
                            model:["from","to"]
                            StudioSelect {
                                required property string modelData
                                Layout.fillWidth:true
                                model:transitionBox.machine?.states || []
                                currentIndex:model.indexOf(transitionBox.step?.[modelData])
                                displayText:modelData + " · " + currentText
                                onActivated:index => {
                                    const row = transitionBox.currentIndex, field = modelData, state = model[index]
                                    editor.editRuntime(r => r.transitions[row][field] = state)
                                    transitionBox.currentIndex = row
                                }
                            }
                        }
                    }
                    StudioButton {
                        visible:editor.inspecting && editor.selectedBlock === "EVENT"
                        enabled:!editor.saving
                        text:"+ External event"
                        onClicked:editor.editRuntime(r => {
                            const id = "event" + bridge.newRuleIdentity().slice(0,8)
                            r.events = (r.events || []).concat([{id:id,external:true}])
                        })
                    }
                    StudioSelect {
                        visible:editor.inspecting && editor.selectedBlock === "EVENT"
                        enabled:!editor.saving; Layout.fillWidth:true
                        model:["No trigger"].concat(Array.isArray(editor.runtime.events) ? editor.runtime.events.map(e => e.id) : [])
                        currentIndex:Math.max(0,model.indexOf(editor.runtime.trigger))
                        displayText:"Trigger · " + currentText
                        onActivated:index => editor.editRuntime(r => {
                            if (index === 0) delete r.trigger
                            else r.trigger = model[index]
                        })
                    }
                    ColumnLayout {
                        id:signalEventEditor
                        readonly property var events:Array.isArray(editor.runtime.events)
                            ? editor.runtime.events.filter(e => e?.id && !e.external) : []
                        property string selectedId:""
                        readonly property var current:events.find(e => e.id === selectedId) || events[0]
                        visible:editor.inspecting && editor.selectedBlock === "EVENT" && events.length > 0
                        Layout.fillWidth:true; enabled:!editor.saving && !editor.textDirty
                        StudioSelect {
                            Layout.fillWidth:true; visible:count > 1
                            model:signalEventEditor.events.map(e => e.id)
                            currentIndex:model.indexOf(signalEventEditor.current?.id)
                            displayText:"Edit event · " + currentText
                            onActivated:index => signalEventEditor.selectedId = model[index]
                        }
                        StudioSelect {
                            objectName:"scenarioEventSource"; Layout.fillWidth:true
                            model:bridge.sensors; textRole:"name"
                            currentIndex:model.findIndex(s => s.id === signalEventEditor.current?.source?.source
                                && signalEventEditor.current?.source?.kind === "signal")
                            displayText:"Source · " + (currentText || "Expression")
                            onActivated:index => {
                                const id = signalEventEditor.current.id, source = model[index].id
                                editor.editRuntime(r => r.events.find(e => e?.id === id).source = {kind:"signal",source:source})
                            }
                        }
                        StudioSelect {
                            objectName:"scenarioEventEdge"; Layout.fillWidth:true
                            model:["rising","falling","change","level"]
                            currentIndex:model.indexOf(signalEventEditor.current?.edge ?? "rising")
                            displayText:"Edge · " + currentText
                            onActivated:index => {
                                const id = signalEventEditor.current.id, edge = model[index]
                                editor.editRuntime(r => r.events.find(e => e?.id === id).edge = edge)
                            }
                        }
                    }
                    StudioSelect {
                        visible:editor.inspecting && editor.selectedBlock === "THEN"
                        Layout.fillWidth:true; model:["parallel","sequence"]
                        currentIndex:editor.composer?.actionMode === "sequence" ? 1 : 0
                        enabled:!editor.saving
                        onActivated:index => {
                            if (!editor.commitProperties()) return
                            let c = editor.copy(editor.composer)
                            c.actionMode = model[index]
                            editor.setComposer(c)
                        }
                    }
                    SpinBox {
                        objectName:"scenarioPeriod"; visible:editor.inspecting && editor.selectedBlock==="TIMER" && editor.blockValue !== null
                        from:0; to:600000; editable:true; stepSize:100; value:editor.blockValue?.everyMs ?? 0
                        onValueModified: { if (!editor.commitProperties()) return; let c=editor.copy(editor.composer); c.runtime.schedule.everyMs=value; editor.setComposer(c); editor.refreshProperties() }
                    }
                    ScrollView {
                        Layout.fillWidth:true; Layout.preferredHeight:145
                        visible:editor.inspecting; clip:true
                        TextArea {
                            id:properties; objectName:"scenarioProperties"; color:"white"; selectByMouse:true; wrapMode:TextEdit.WrapAnywhere
                            enabled:!!editor.rule && !editor.saving; font.family:"monospace"
                            background:Rectangle { color:Design.background; border.color:Design.border }
                            onTextChanged:if (!editor.modifyingText && editor.rule) editor.textDirty=true
                        }
                    }
                    StudioButton {
                        text:(sensorControls.visible ? "▾" : "▸") + " Sensor controls"
                        textColor:Design.accent
                        flat:true; onClicked:sensorControls.visible=!sensorControls.visible
                    }
                    ColumnLayout {
                        id:sensorControls
                        Layout.fillWidth:true; Layout.topMargin:16
                        spacing:15
                        Text { text:"PARANODE SIMULATION"; color:Design.muted; font.pixelSize:10; font.letterSpacing:2 }
                        StudioSelect {
                            id: sensorBox; objectName:"scenarioInputChannel"
                            visible:bridge.sensors.length > 1
                            Layout.fillWidth:true; textRole:"name"; model:bridge.sensors
                            readonly property var sensor:bridge.sensors[currentIndex] || null
                        }
                        StudioButton {
                            objectName:"scenarioRunSimulation"
                            text:"Run simulation"; Layout.fillWidth:true; enabled:!!editor.projectId && !editor.unsaved && !editor.saving
                            onClicked:editor.runSimulation()
                        }
                        Text {
                            text:sensorBox.sensor ? sensorBox.sensor.name : "No supported sensor installed"
                            color:Design.muted; font.pixelSize:11; wrapMode:Text.Wrap; Layout.fillWidth:true
                        }
                        Slider {
                            id: sampleSlider
                            Layout.bottomMargin:12
                            objectName:"scenarioSensor"
                            Layout.fillWidth:true
                            enabled:!!sensorBox.sensor
                            from:sensorBox.sensor?.metric.range[0] ?? 0
                            to:sensorBox.sensor?.metric.range[1] ?? 1
                            stepSize:1
                            background:Rectangle {
                                x:sampleSlider.leftPadding; y:(sampleSlider.height-height)/2
                                width:sampleSlider.availableWidth; height:7; radius:4; color:"#edf0eb"
                                Rectangle { width:sampleSlider.visualPosition*parent.width; height:parent.height; color:"#1678df"; radius:4 }
                            }
                            handle:Rectangle {
                                x:sampleSlider.leftPadding+sampleSlider.visualPosition*(sampleSlider.availableWidth-width)
                                y:(sampleSlider.height-height)/2
                                width:15; height:15; radius:8; color:"#1678df"
                            }
                            Connections {
                                target:sensorBox
                                function onSensorChanged() { sampleSlider.value = sampleSlider.from }
                            }
                        }
                        Text { text:sensorBox.sensor ? String(sampleSlider.value) + " " + (sensorBox.sensor.metric.unit || "") : "—"; color:Design.accent; font.pixelSize:24 }
                        Text { text:"Actuator response"; color:Design.muted; font.pixelSize:11 }
                        Text {
                            text:editor.lastSample ? Object.entries(editor.lastSample.outputs).filter(([, value]) => value !== undefined && value !== null).map(([id,value]) => id + " → " + value).join("\n") : "No current simulation result"
                            color:editor.lastSample ? Design.accent : Design.muted; font.pixelSize:editor.lastSample ? 22 : 11
                            wrapMode:Text.Wrap; Layout.fillWidth:true
                        }
                        Canvas {
                            id:plot
                            Layout.fillWidth:true; Layout.preferredHeight:34
                            readonly property var series:editor.trace
                            onSeriesChanged:requestPaint()
                            onWidthChanged:requestPaint()
                            onPaint: {
                                const ctx=getContext("2d")
                                ctx.reset()
                                const target=editor.rule?.composer?.actions?.[0]?.target || editor.rule?.target
                                const samples=series.filter(row => typeof row.outputs[target] === "number")
                                if (samples.length < 2) return
                                const values=samples.map(row => row.outputs[target])
                                const low=Math.min(0,...values), high=Math.max(1,...values)
                                ctx.strokeStyle=Design.accent
                                ctx.lineWidth=1.5
                                ctx.beginPath()
                                samples.forEach((row,index) => {
                                    const x=index*(width-1)/(samples.length-1)
                                    const y=height-2-(row.outputs[target]-low)*(height-4)/(high-low)
                                    if (!index) ctx.moveTo(x,y)
                                    else ctx.lineTo(x,y)
                                })
                                ctx.stroke()
                            }
                        }
                        StudioButton {
                            objectName:"scenarioTimelineToggle"
                            text:(timelineControls.visible ? "▾" : "▸") + " Input timeline"
                            flat:true; onClicked:timelineControls.visible=!timelineControls.visible
                        }
                        ColumnLayout {
                            id:timelineControls
                            visible:false; Layout.fillWidth:true
                            Text { text:"Run duration (ms)"; color:Design.muted }
                            SpinBox { id:runDuration; from:1; to:600000; value:2000; stepSize:100; editable:true }
                            Text { text:"Input time (ms)"; color:Design.muted }
                            SpinBox { id:inputTime; objectName:"scenarioInputTime"; from:0; to:runDuration.value; stepSize:100; editable:true }
                            StudioButton {
                                objectName:"scenarioQueueSensor"; text:"Add sensor value"; visible:!!sensorBox.sensor
                                enabled:editor.timeline.length < 127
                                onClicked:editor.timeline = editor.timeline.concat([{at:inputTime.value, sensor:sensorBox.sensor.id, value:sampleSlider.value}])
                            }
                            StudioSelect {
                                id:eventBox; model:editor.externalEvents; Layout.fillWidth:true; visible:count > 0
                            }
                            StudioButton {
                                objectName:"scenarioQueueEvent"; text:"Add external event"
                                visible:eventBox.count > 0; enabled:editor.timeline.length < (sensorBox.sensor ? 127 : 128)
                                onClicked:editor.timeline = editor.timeline.concat([{at:inputTime.value, event:eventBox.currentText}])
                            }
                            Text {
                                Layout.fillWidth:true; wrapMode:Text.Wrap; color:Design.muted
                                text:editor.timeline.map(row => row.at + " ms · " + (row.event || row.sensor + " → " + row.value)).join("\n")
                                visible:editor.timeline.length > 0
                            }
                            StudioButton { text:"Clear timeline"; visible:editor.timeline.length > 0; onClicked:editor.timeline=[] }
                        }
                        Text { Layout.topMargin:12; text:"SIMULATION LOG"; color:Design.muted; font.pixelSize:10; font.letterSpacing:2 }
                        Text {
                            text:editor.trace.slice(-12).map(row => {
                                const outputs = Object.entries(row.outputs).filter(([, value]) => value !== undefined && value !== null)
                                const messages = outputs.map(([id,value]) => id + " → " + value)
                                for (const [id,value] of Object.entries(row.registers?.[String(editor.selectedRule+1)] || {}))
                                    messages.push(id + " = " + value)
                                messages.push(...(row.events || []), ...(row.faults || []))
                                return row.at + " ms · " + (messages.join("  ") || "No sampled output")
                            }).join("\n\n")
                            color:Design.muted; font.family:"monospace"; font.pixelSize:10; wrapMode:Text.Wrap; Layout.fillWidth:true
                        }
                    }
                }
            }
        }
    }
    Rectangle {
        id:footer
        anchors { left:parent.left; right:parent.right; bottom:parent.bottom }
        height:29; color:Design.panel
        Rectangle { width:parent.width; height:1; color:Design.border }
        Text {
            anchors { left:parent.left; leftMargin:14; verticalCenter:parent.verticalCenter }
            text:"Local project · PEE simulation · Revision " + editor.baseRevision
            color:Design.muted; font.family:Design.fontFamily; font.pixelSize:10
        }
    }
}
