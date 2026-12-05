import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs

Item {
    id: editor
    required property QtObject bridge

    property string projectId: ""
        property int revision: 0
            property string baselineText: ""
                property bool saving: false
                    property string inputError: ""
                        property string exportField: ""
                            property bool launchViewer: false
                                readonly property bool unsaved: saving || designText.text !== baselineText
                                    readonly property var result: bridge.results.digital
                                        readonly property var evidence: result && !result.stale ? result.evidence : null
                                            readonly property var deployment: bridge.results.deployment
                                                readonly property bool canCheckDeployment: ready && !running && evidence?.scope === "fpga-build"
                                                        && result.revision === bridge.snapshot.revision
                                                    readonly property var waveform: evidence?.waveform
                                                        readonly property bool ready: !!bridge.snapshot.model?.digital && !unsaved
                                                            readonly property bool running: bridge.job.state === "running"
                                                                readonly property var example: ({
                                                                    version: 1, inputs: [{id:"a", width:1}, {id:"b", width:1}],
                                                                    nodes: [{id:"gate", op:"xor", width:1, args: ["a", "b"]}],
                                                                    outputs: [{id:"out", width:1, source:"gate"}]
                                                                })

                                                                function loadDesign()
                                                                {
                                                                    projectId = bridge.snapshot.id || ""
                                                                    revision = bridge.snapshot.revision || 0
                                                                    baselineText = JSON.stringify(bridge.snapshot.model?.digital || example, null, 2)
                                                                    designText.text = baselineText
                                                                    inputError = ""
                                                                }

                                                                function save()
                                                                {
                                                                    try {
                                                                        const design = JSON.parse(designText.text)
                                                                        if (!design || Array.isArray(design) || typeof design !== "object")
                                                                            throw new Error("Enter a digital design object.")
                                                                        inputError = ""
                                                                        saving = true
                                                                        bridge.saveDigitalDesign(projectId, revision, design)
                                                                    } catch (error) {
                                                                    inputError = error.message
                                                                }
                                                            }

                                                            function run()
                                                            {
                                                                inputError = ""
                                                                try {
                                                                    switch (operation.currentIndex) {
                                                                    case 0:
                                                                    bridge.executeTool("digital-truth-table", {})
                                                                    break
                                                                    case 1:
                                                                    bridge.executeTool("digital-evaluate", JSON.parse(stimulusText.text))
                                                                    break
                                                                    case 2:
                                                                    bridge.executeTool("digital-source", {language: language.currentText})
                                                                    break
                                                                    case 3: {
                                                                    const args = JSON.parse(stimulusText.text)
                                                                    args.backend = backend.currentText
                                                                    args.language = language.currentText
                                                                    bridge.startToolJob("digital-simulate", args)
                                                                    break
                                                                }
                                                                case 4:
                                                                bridge.startToolJob("digital-synthesize", {})
                                                                break
                                                                case 5:
                                                                bridge.startToolJob("fpga-build", JSON.parse(constraintsText.text))
                                                                break
                                                            }
                                                        } catch (error) {
                                                        inputError = error.message
                                                    }
                                                }

                                                function exportArtifact(field, launch)
                                                {
                                                    exportField = field
                                                    launchViewer = launch
                                                    filePicker.defaultSuffix = ({
                                                    source: {verilog:"v", systemverilog:"sv", vhdl:"vhd"}[evidence.language] || "v",
                                                    netlist: "json", bitstream: "bin", vcd: "vcd"
                                                })[field]
                                                filePicker.open()
                                            }

                                            Component.onCompleted: loadDesign()

                                            Connections {
                                                target: bridge
                                                function onChanged()
                                                {
                                                    if (editor.projectId !== (bridge.snapshot.id || "") || !editor.unsaved)
                                                        editor.loadDesign()
                                                }
                                                function onDigitalSaved(id, savedRevision)
                                                {
                                                    if (id === editor.projectId && savedRevision === bridge.snapshot.revision)
                                                        editor.loadDesign()
                                                }
                                                function onDigitalSaveFinished()
                                                { editor.saving = false }
                                                }

                                                FileDialog {
                                                    id: filePicker
                                                    title: "Export digital artifact"
                                                    fileMode: FileDialog.SaveFile
                                                    onAccepted: bridge.exportDigitalArtifact(selectedFile, editor.exportField, editor.launchViewer)
                                                }

                                                ScrollView {
                                                    anchors.fill: parent
                                                    contentWidth: availableWidth
                                                    clip: true

                                                    Column {
                                                        width: parent.width
                                                        spacing: 9

                                                        Label { text: "Digital design"; color: Design.muted; font.family: Design.fontFamily }
                                                        ScrollView {
                                                            width: parent.width; height: 190
                                                            TextArea {
                                                                id: designText
                                                                objectName: "digitalDesign"
                                                                color: "white"; font.family: "monospace"; selectByMouse: true
                                                                readOnly: editor.saving
                                                                background: Rectangle { color: Design.background; border.color: Design.border }
                                                            }
                                                        }
                                                        Flow {
                                                            width: parent.width; spacing: 6
                                                            StudioButton {
                                                                objectName: "saveDigitalDesign"; text: "Save design"
                                                                enabled: !!editor.projectId && !editor.saving
                                                                onClicked: editor.save()
                                                            }
                                                            StudioButton { text: "Reload design"; enabled: !editor.saving; onClicked: editor.loadDesign() }
                                                        }
                                                        Flow {
                                                            width: parent.width; spacing: 6
                                                            StudioSelect {
                                                                id: operation
                                                                model: ["Truth table", "Evaluate model", "Generate HDL", "Simulate HDL", "Synthesize", "Build FPGA bitstream"]
                                                            }
                                                            StudioSelect {
                                                                id: backend; visible: operation.currentIndex === 3
                                                                model: ["icarus", "verilator", "ghdl"]
                                                            }
                                                            StudioSelect {
                                                                id: language
                                                                visible: operation.currentIndex === 2 || operation.currentIndex === 3
                                                                model: operation.currentIndex === 2 ? ["verilog", "systemverilog", "vhdl"]
                                                                : backend.currentText === "ghdl" ? ["vhdl"] : ["verilog", "systemverilog"]
                                                            }
                                                            StudioButton {
                                                                objectName: "runDigitalOperation"; text: "Run"
                                                                enabled: editor.ready && !editor.running; onClicked: editor.run()
                                                            }
                                                            StudioButton {
                                                                text: "Cancel job"; visible: editor.running && bridge.job.operation?.startsWith("digital-")
                                                                || editor.running && bridge.job.operation === "fpga-build"
                                                                onClicked: bridge.cancelToolJob()
                                                            }
                                                        }
                                                        Label {
                                                            visible: stimulus.visible
                                                            text: "Stimulus in ns"
                                                            color: Design.muted
                                                        }
                                                        ScrollView {
                                                            id: stimulus
                                                            visible: operation.currentIndex === 1 || operation.currentIndex === 3
                                                            width: parent.width; height: 130
                                                            TextArea {
                                                                id: stimulusText
                                                                text: JSON.stringify({duration_ns: 20, events: [
                                                            {at_ns:0, values: {a:0, b:0}}, {at_ns:5, values: {a:1}},
                                                            {at_ns:10, values: {b:1}}
                                                                ]}, null, 2)
                                                                color: "white"; font.family: "monospace"; selectByMouse: true
                                                                background: Rectangle { color: Design.background; border.color: Design.border }
                                                            }
                                                        }
                                                        Label {
                                                            visible: constraintsEditor.visible
                                                            text: "Offline iCE40UP5K SG48 constraints. Programming requires a verified board profile."
                                                            color: Design.muted
                                                        }
                                                        ScrollView {
                                                            id: constraintsEditor
                                                            visible: operation.currentIndex === 5
                                                            width: parent.width; height: 100
                                                            TextArea {
                                                                id: constraintsText
                                                                text: JSON.stringify({target:"ice40-up5k-sg48", pins: {}, clock_mhz: {}}, null, 2)
                                                                color: "white"; font.family: "monospace"; selectByMouse: true
                                                                background: Rectangle { color: Design.background; border.color: Design.border }
                                                            }
                                                        }
                                                        Label {
                                                            width: parent.width; wrapMode: Text.Wrap
                                                            color: editor.inputError || bridge.error.message ? "#ffae91" : Design.muted
                                                            text: editor.inputError || bridge.error.message ||
                                                            (editor.running ? "Engineering job running" : bridge.job.error ||
                                                            (editor.result?.stale ? "Result is stale. Run the operation again." :
                                                            editor.result ? "Result from revision " + editor.result.revision : ""))
                                                        }
                                                        Flow {
                                                            width: parent.width; spacing: 6
                                                            Repeater {
                                                                model: ["source", "netlist", "bitstream", "vcd"]
                                                                StudioButton {
                                                                    required property string modelData
                                                                    visible: !!editor.evidence?.[modelData]
                                                                    text: "Export " + modelData
                                                                    onClicked: editor.exportArtifact(modelData, false)
                                                                }
                                                            }
                                                            StudioButton {
                                                                text: "Open in GTKWave"; visible: !!editor.waveform
                                                                onClicked: editor.exportArtifact("vcd", true)
                                                            }
                                                            StudioButton {
                                                                objectName: "checkFpgaDeployment"
                                                                text: "Check FPGA deployment"
                                                                visible: editor.evidence?.scope === "fpga-build"
                                                                enabled: editor.canCheckDeployment
                                                                onClicked: bridge.executeTool("fpga-deployment-preflight", {
                                                                result_id: editor.result.id,
                                                                target: editor.evidence.target,
                                                                bitstream_sha256: editor.evidence.bitstream_sha256
                                                            })
                                                        }
                                                    }
                                                    Label {
                                                        objectName: "fpgaDeploymentStatus"
                                                        width: parent.width; wrapMode: Text.Wrap
                                                        visible: editor.canCheckDeployment && !!editor.deployment && !editor.deployment.stale
                                                            && editor.deployment.evidence.build_result_id === editor.result.id
                                                        text: visible ? editor.deployment.evidence.reason : ""
                                                        color: Design.muted
                                                    }
                                                    StudioSelect {
                                                        id: waveformSignal
                                                        visible: !!editor.waveform
                                                        model: editor.waveform ? Object.keys(editor.waveform.signals) : []
                                                        onCurrentTextChanged: trace.requestPaint()
                                                    }
                                                    Canvas {
                                                        id: trace
                                                        visible: !!editor.waveform
                                                        width: parent.width; height: 90
                                                        property var signalData: editor.waveform?.signals[waveformSignal.currentText]
                                                        onSignalDataChanged: requestPaint()
                                                        onWidthChanged: requestPaint()
                                                        onPaint: {
                                                            const ctx = getContext("2d")
                                                            ctx.reset()
                                                            ctx.fillStyle = Design.background
                                                            ctx.fillRect(0, 0, width, height)
                                                            if (!signalData || !editor.waveform) return
                                                            const end = editor.waveform.duration_ns * 1000000
                                                            const changes = signalData.changes
                                                            const left = 10
                                                            const span = Math.max(0, width - 20)
                                                            ctx.strokeStyle = Design.accent
                                                            ctx.fillStyle = Design.accent
                                                            ctx.font = "11px monospace"
                                                            for (let i = 0; i < changes.length; ++i) {
                                                                const x = left + span * changes[i][0] / end
                                                                const next = i + 1 < changes.length ? changes[i+1][0] : end
                                                                const right = left + span * next / end
                                                                const value = changes[i][1]
                                                                const y = value === "0" ? 56 : value === "1" ? 19 : 37
                                                                ctx.beginPath()
                                                                ctx.moveTo(x, y)
                                                                ctx.lineTo(right, y)
                                                                ctx.stroke()
                                                                if (i > 0)
                                                                {
                                                                    const prev = changes[i-1][1]
                                                                    ctx.beginPath()
                                                                    ctx.moveTo(x, prev === "0" ? 56 : prev === "1" ? 19 : 37)
                                                                    ctx.lineTo(x, y)
                                                                    ctx.stroke()
                                                                }
                                                                if (signalData.width > 1 || value === "x" || value === "z")
                                                                    ctx.fillText(value, x + 2, y - 4, Math.max(1, right - x - 3))
                                                            }
                                                            ctx.fillText("0", left, 79)
                                                            ctx.textAlign = "right"
                                                            ctx.fillText(editor.waveform.duration_ns + " ns", left + span, 79)
                                                        }
                                                    }
                                                    Label {
                                                        width: parent.width
                                                        visible: !!editor.evidence && !editor.waveform
                                                        text: editor.evidence?.source && !editor.evidence?.netlist ? editor.evidence.source
                                                        : editor.evidence?.rows ? editor.evidence.rows.map(r => JSON.stringify(r)).join("\n")
                                                        : editor.evidence?.samples ? editor.evidence.samples.map(r => JSON.stringify(r)).join("\n")
                                                        : editor.evidence?.netlist ? "Mapped cells: " + editor.evidence.cell_count : ""
                                                        wrapMode: Text.WrapAnywhere
                                                        textFormat: Text.PlainText
                                                        color: Design.muted
                                                        font.family: "monospace"
                                                    }
                                                }
                                            }
                                        }

