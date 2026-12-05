import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

Rectangle {
    id: studio
    required property QtObject bridge
    color: Design.background
    readonly property var components: bridge.snapshot.model?.hardware.components || []
    readonly property var terminals: components.reduce((items, part) => items.concat(
        (bridge.circuitPins[part.profile] || []).map(pin => ({component: part.id, pin: pin, label: part.id + ":" + pin}))), [])
    readonly property var sources: components.filter(part => part.profile === "ideal-dc-source").map(part => part.id)
    readonly property var electrical: bridge.results.electrical
    readonly property var result: electrical?.evidence?.netlist ? electrical : null
    readonly property var vectors: result && !result.stale ? result.evidence.result?.vectors || [] : []
    readonly property var selected: vectors[vector.currentIndex]
    readonly property var axis: result?.evidence.analysis.type === "op" ? null : vectors[0]

    function terminal(index) {
        const item = terminals[index]
        return {component:item.component, pin:item.pin}
    }

    function numeric(text) {
        return text.trim() && Number.isFinite(Number(text)) ? Number(text) : null
    }

    function run(sourceOnly) {
        const kind = analysisType.currentText
        const config = {type:kind, reference:terminal(reference.currentIndex)}
        if (kind === "dc")
            Object.assign(config, {source:source.currentText, start:numeric(start.text), stop:numeric(stop.text), step:numeric(step.text)})
        else if (kind === "ac")
            Object.assign(config, {start:numeric(start.text), stop:numeric(stop.text), points:points.value, spacing:spacing.currentText})
        else if (kind === "tran")
            Object.assign(config, {step:numeric(step.text), stop:numeric(stop.text),
                initial_conditions:initial.currentIndex > 0 ? [{terminal:terminal(initial.currentIndex-1), voltage:numeric(initialVoltage.text)}] : []})
        bridge.runSpice(config, sourceOnly)
    }

    function sample(value) {
        return typeof value === "number" ? value : Math.hypot(value.real, value.imaginary)
    }

    FileDialog {
        id: exportFile
        property bool netlistOnly: true
        title: netlistOnly ? "Save SPICE netlist" : "Save SPICE evidence"
        fileMode: FileDialog.SaveFile
        defaultSuffix: netlistOnly ? "cir" : "json"
        nameFilters: netlistOnly ? ["SPICE netlist (*.cir)"] : ["SPICE evidence (*.json)"]
        onAccepted: studio.bridge.exportSpice(selectedFile, netlistOnly)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        RowLayout {
            Label { text: "Analysis" }
            ComboBox { id:analysisType; objectName:"powerAnalysisType"; model:["op","dc","ac","tran"] }
            Label { text: "Reference terminal" }
            ComboBox { id:reference; objectName:"powerReference"; model:studio.terminals; textRole:"label" }
        }
        RowLayout {
            visible: analysisType.currentText !== "op"
            ComboBox { id:source; visible:analysisType.currentText === "dc"; model:studio.sources }
            Label { visible:start.visible; text:analysisType.currentText === "ac" ? "Start Hz" : "Start V" }
            TextField {
                id:start
                visible:analysisType.currentText !== "tran"
                text:analysisType.currentText === "ac" ? "10" : "0"
                Layout.preferredWidth:75
            }
            Label { text:analysisType.currentText === "ac" ? "Stop Hz" : analysisType.currentText === "dc" ? "Stop V" : "Stop s" }
            TextField {
                id:stop
                text:analysisType.currentText === "ac" ? "10000" : analysisType.currentText === "dc" ? "5" : "0.005"
                Layout.preferredWidth:80
            }
            Label { visible:step.visible; text:analysisType.currentText === "dc" ? "Step V" : "Step s" }
            TextField { id:step; visible:analysisType.currentText !== "ac"; text:analysisType.currentText === "dc" ? "0.5" : "0.00001"; Layout.preferredWidth:80 }
            SpinBox { id:points; visible:analysisType.currentText === "ac"; from:1; to:10000; value:40; editable:true }
            ComboBox { id:spacing; visible:analysisType.currentText === "ac"; model:["lin","dec","oct"] }
        }
        RowLayout {
            visible:analysisType.currentText === "tran"
            Label { text:"Initial voltage" }
            ComboBox { id:initial; model:["None"].concat(studio.terminals.map(item => item.label)) }
            TextField { id:initialVoltage; enabled:initial.currentIndex > 0; text:"0"; Layout.preferredWidth:80 }
        }
        RowLayout {
            StudioButton {
                objectName: "generatePowerNetlist"
                text: "Generate netlist"
                enabled: reference.currentIndex >= 0
                onClicked:studio.run(true)
            }
            StudioButton {
                objectName: "runPowerAnalysis"
                text: "Run ngspice"
                enabled:reference.currentIndex >= 0
                onClicked:studio.run(false)
            }
            StudioButton {
                text: "Save netlist"
                enabled: Boolean(studio.result && !studio.result.stale)
                onClicked: { exportFile.netlistOnly = true; exportFile.open() }
            }
            StudioButton {
                text: "Save evidence"
                enabled: Boolean(studio.result && !studio.result.stale)
                onClicked: { exportFile.netlistOnly = false; exportFile.open() }
            }
            Label {
                text:studio.result ? (studio.result.stale ? "Stale result" : "Revision " + studio.result.revision) : ""
            }
        }
        Label {
            Layout.fillWidth:true
            text:studio.bridge.error.message || ""
            visible:Boolean(text)
            wrapMode:Text.WordWrap
        }
        RowLayout {
            visible:studio.vectors.length > 0
            ComboBox { id:vector; model:studio.vectors.map(item => item.name) }
            Label {
                text:studio.selected ? studio.selected.unit + (studio.result?.evidence.result.complex ? " · magnitude" : "")
                    + " · " + studio.selected.values.length + " points" : ""
            }
            Label {
                text:studio.selected?.values.length === 1 ? String(studio.sample(studio.selected.values[0])) : ""
            }
        }
        Label {
            visible:Boolean(studio.axis && studio.axis.values.length > 1)
            text:studio.axis ? "Horizontal axis: " + studio.axis.name + " (" + studio.axis.unit + ")" : ""
        }
        Canvas {
            objectName: "powerWaveform"
            Layout.fillWidth:true
            Layout.fillHeight:true
            visible:Boolean(studio.selected && studio.selected.values.length > 1)
            readonly property var trace:studio.selected
            readonly property var coordinates:studio.axis
            onTraceChanged:requestPaint()
            onCoordinatesChanged:requestPaint()
            onWidthChanged:requestPaint()
            onHeightChanged:requestPaint()
            onPaint: {
                const ctx=getContext("2d")
                ctx.clearRect(0,0,width,height)
                if (!trace || trace.values.length < 2) return
                const values=trace.values.map(studio.sample)
                const xs=coordinates ? coordinates.values.map(value => typeof value === "number" ? value : value.real)
                                     : values.map((value,index) => index)
                const low=Math.min(...values), high=Math.max(...values)
                const xLow=Math.min(...xs), xHigh=Math.max(...xs)
                ctx.strokeStyle=Design.accent
                ctx.beginPath()
                for (let index=0;index<values.length;index++) {
                    const px=10+(xs[index]-xLow)/(xHigh-xLow || 1)*(width-20)
                    const py=height-10-(values[index]-low)/(high-low || 1)*(height-20)
                    if (index===0) ctx.moveTo(px,py)
                    else ctx.lineTo(px,py)
                }
                ctx.stroke()
            }
        }
        ScrollView {
            Layout.fillWidth:true
            Layout.fillHeight:true
            visible:!studio.selected || studio.selected.values.length <= 1
            TextArea {
                objectName:"powerNetlist"
                readOnly:true
                selectByMouse:true
                font.family:"monospace"
                text:studio.result && !studio.result.stale ? studio.result.evidence.netlist : ""
            }
        }
    }
}
