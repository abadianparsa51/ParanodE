import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

Rectangle {
    id: studio
    required property QtObject bridge
    property bool boardMode: false
    color: Design.background
    readonly property bool dirty: mapping.dirty
    readonly property var snapshot: bridge.snapshot
    readonly property var result: (boardMode ? bridge.results.pcb?.evidence?.artifact
                                            : bridge.results.pcb?.evidence?.schematic_artifacts) ? bridge.results.pcb : null
    readonly property bool exportReady: Boolean(result && !result.stale && !mapping.dirty)
    readonly property bool canRun: Boolean(snapshot.model?.pcb?.placements?.length) && !mapping.dirty
    readonly property var linkedTracks: snapshot.model?.artifacts?.kicad_routing
    readonly property var previewTracks: boardMode && exportReady ? result.evidence.verified_tracks || [] : []
    readonly property var previewPads: boardMode && exportReady ? result.evidence.copper_pads || [] : []
    readonly property var routeNets: boardMode && exportReady ? result.evidence.mapping.nets.map((net, index) => {
        const mounted = net.terminals.filter(terminal => result.evidence.mapping.layout.placements.some(
            placement => placement.component === terminal.component))
        return mounted.length < 2 ? null : {id:"N" + (index + 1), label:mounted.map(t => t.component + ":" + t.pin).join(" — ")}
    }).filter(Boolean) : []
    property bool routing: false
    property var routeStart: null
    onExportReadyChanged: if (!exportReady) cancelRoute()
    onResultChanged: cancelRoute()

    function cancelRoute() {
        routing = false
        routeStart = null
    }

    function routePoint(x, y) {
        const raw = [Math.round(x * placementDraft.width_mm * 1000000),
                     Math.round(y * placementDraft.height_mm * 1000000)]
        let point = raw
        let distance = 9 * placementDraft.width_mm * 1000000 / boardOutline.width
        for (const pad of previewPads) {
            if (pad.net !== routeNets[routeNet.currentIndex].id || pad.layer !== routeLayer.currentText)
                continue
            const candidate = Math.hypot(pad.center_nm[0] - raw[0], pad.center_nm[1] - raw[1])
            if (candidate < distance) {
                distance = candidate
                point = pad.center_nm
            }
        }
        if (!routeStart) {
            routeStart = point
            return
        }
        bridge.addPcbTrack(snapshot.id, snapshot.revision, result.id, {
            net:routeNets[routeNet.currentIndex].id, layer:routeLayer.currentText,
            start_nm:routeStart, end_nm:point, width_nm:Math.round(Number(trackWidth.text) * 1000000)
        })
        cancelRoute()
    }
    readonly property var placementDraft: {
        try {
            const value = JSON.parse(mapping.text)
            return value && Array.isArray(value.placements) && value.placements.every(item => item &&
                typeof item.component === "string" && Number.isFinite(item.x_mm) && Number.isFinite(item.y_mm)) && Number.isFinite(value.width_mm)
                && Number.isFinite(value.height_mm) && value.width_mm > 0 && value.height_mm > 0 ? value : null
        } catch (_) { return null }
    }

    function movePlacement(index, x, y) {
        const updated = JSON.parse(mapping.text)
        updated.placements[index].x_mm = Math.round(x * updated.width_mm * 100) / 100
        updated.placements[index].y_mm = Math.round(y * updated.height_mm * 100) / 100
        mapping.text = JSON.stringify(updated, null, 2)
    }

    FileDialog {
        id: openRoutedBoard
        title: "Import tracks from an edited KiCad board"
        nameFilters: ["KiCad board (*.kicad_pcb)"]
        property string projectId: ""
        property int revision: 0
        property string baseResultId: ""
        onAccepted: studio.bridge.importPcbTracks(selectedFile, projectId, revision, baseResultId)
    }

    FileDialog {
        id: saveBundle
        objectName: studio.boardMode ? "pcbExportDestination" : "schematicExportDestination"
        title: studio.boardMode ? "Save KiCad board" : "Save KiCad schematic bundle"
        fileMode: FileDialog.SaveFile
        defaultSuffix: studio.boardMode ? "kicad_pcb" : "zip"
        nameFilters: studio.boardMode ? ["KiCad board (*.kicad_pcb)"] : ["KiCad project bundle (*.zip)"]
        onAccepted: studio.boardMode ? studio.bridge.exportPcb(selectedFile) : studio.bridge.exportSchematic(selectedFile)
    }
    FileDialog {
        id: saveFabrication
        objectName: "fabricationExportDestination"
        title: "Save fabrication ZIP"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "zip"
        nameFilters: ["ZIP archives (*.zip)"]
        onAccepted: studio.bridge.exportFabrication(selectedFile)
    }

    Dialog {
        id: clearRouting
        property string projectId: ""
        property int revision: 0
        anchors.centerIn: parent
        modal: true
        title: "Clear imported KiCad tracks?"
        standardButtons: Dialog.Ok | Dialog.Cancel
        Label { text: "This removes the linked routing from the current project revision." }
        onAccepted: studio.bridge.clearPcbTracks(projectId, revision)
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        RowLayout {
            StudioButton {
                objectName: studio.boardMode ? "preparePcbMapping" : "prepareSchematicMapping"
                text: "Prepare mapping"
                enabled: Boolean(studio.snapshot.model?.hardware.components.length) && !mapping.dirty
                onClicked: {
                    const layout = studio.snapshot.model.pcb
                    const existing = layout?.placements || []
                    const parts = studio.snapshot.model.hardware.components
                    const width = layout?.width_mm || 40
                    const height = layout?.height_mm || 30
                    const placements = parts.map((part, index) =>
                        existing.find(item => item.component === part.id) ||
                        {component: part.id, footprint: "", pads: (studio.bridge.circuitPins[part.profile] || [])
                            .reduce((pads, pin) => { pads[pin] = ""; return pads }, Object.create(null)),
                            x_mm: Math.round(width * (index + 1) * 100 / (parts.length + 1)) / 100,
                            y_mm: height / 2, rotation_deg: 0})
                    mapping.text = JSON.stringify({
                        width_mm: width, height_mm: height, placements: placements
                    }, null, 2)
                }
            }
            StudioButton {
                objectName: studio.boardMode ? "generateKiCadBoard" : "runKiCadErc"
                text: studio.boardMode ? "Generate board" : "Run schematic ERC"
                enabled: studio.canRun
                onClicked: studio.bridge.executeTool(studio.boardMode ? "pcb-export" : "pcb-schematic", {})
            }
            StudioButton {
                objectName: "runKiCadDrc"
                text: "Run DRC"
                visible: studio.boardMode
                enabled: studio.canRun
                onClicked: studio.bridge.executeTool("pcb-drc", {})
            }
            StudioButton {
                text: studio.boardMode ? "Save KiCad board" : "Save KiCad bundle"
                enabled: studio.exportReady
                onClicked: saveBundle.open()
            }
            StudioButton {
                text: "Import tracks"
                visible: studio.boardMode
                enabled: studio.exportReady
                onClicked: {
                    openRoutedBoard.projectId = studio.snapshot.id
                    openRoutedBoard.revision = studio.snapshot.revision
                    openRoutedBoard.baseResultId = studio.result.id
                    openRoutedBoard.open()
                }
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: studio.bridge.error.message || (studio.result?.stale ? "Circuit changed. Run the KiCad operation again."
                : studio.result ? (studio.boardMode
                    ? (studio.result.evidence.drc ? "DRC " + studio.result.evidence.drc.state : "Board generated")
                      + " · " + studio.result.evidence.routing
                    : "ERC " + studio.result.evidence.erc.state) + " · Revision " + studio.result.revision
                : "Assign each component a KiCad library footprint and map its pins to pad numbers.")
        }
        RowLayout {
            visible: studio.boardMode && Boolean(studio.linkedTracks)
            Label { text: studio.linkedTracks ? studio.linkedTracks.tracks.length + " imported tracks" : "" }
            StudioButton {
                text: "Clear imported tracks"
                enabled: !mapping.dirty
                onClicked: {
                    clearRouting.projectId = studio.snapshot.id
                    clearRouting.revision = studio.snapshot.revision
                    clearRouting.open()
                }
            }
            StudioButton {
                objectName: "generateFabricationBundle"
                text: "Check and generate fabrication files"
                enabled: studio.canRun
                onClicked: studio.bridge.executeTool("pcb-fabrication", {})
            }
            StudioButton {
                objectName: "saveFabricationBundle"
                text: "Save fabrication ZIP"
                enabled: studio.exportReady && studio.result?.evidence?.scope === "kicad-fabrication-export"
                onClicked: saveFabrication.open()
            }
        }
        RowLayout {
            visible: studio.boardMode && studio.routeNets.length > 0
            ComboBox { id:routeNet; Layout.fillWidth:true; model:studio.routeNets; textRole:"label"; enabled:!studio.routing }
            ComboBox { id:routeLayer; model:["F.Cu", "B.Cu"]; enabled:!studio.routing }
            TextField { id:trackWidth; Layout.preferredWidth:72; text:"0.25"; placeholderText:"mm"; enabled:!studio.routing }
            StudioButton {
                objectName: studio.boardMode ? "startBoardRoute" : ""
                text: studio.routing ? "Cancel track" : "Draw track"
                enabled: studio.routing || (routeNet.currentIndex >= 0 && Number.isFinite(Number(trackWidth.text)) && Number(trackWidth.text) >= 0.000001)
                onClicked: studio.routing ? studio.cancelRoute() : studio.routing = true
            }
        }
        Label {
            visible: studio.routing
            text: studio.routeStart ? "Click the end of the track, then regenerate the board to check it." : "Click the start of the track."
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            EngineeringJsonEditor {
                id: mapping
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.preferredWidth: Math.max(160, studio.width * 0.5)
                section: "pcb"
                documentObjectName: studio.boardMode ? "boardMappingDocument" : "pcbDocument"
                saveObjectName: studio.boardMode ? "saveBoardMapping" : "saveSchematicMapping"
                bridge: studio.bridge
            }
            Item {
                visible: studio.boardMode && Boolean(studio.placementDraft)
                Layout.fillHeight: true
                Layout.fillWidth: true
                Layout.minimumWidth: 120
                Layout.preferredWidth: Math.max(160, Math.round(studio.width * 0.42))
                Label {
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: studio.placementDraft ? studio.placementDraft.width_mm + " × " + studio.placementDraft.height_mm + " mm" : ""
                }
                Rectangle {
                    id: boardOutline
                    objectName: studio.boardMode ? "pcbBoardOutline" : ""
                    anchors.centerIn: parent
                    readonly property real aspect: studio.placementDraft ? studio.placementDraft.width_mm / studio.placementDraft.height_mm : 1
                    width: Math.max(1, Math.min(parent.width - 18, (parent.height - 58) * aspect))
                    height: width / aspect
                    color: Design.panel
                    border.color: Design.accent
                    Canvas {
                        objectName: studio.boardMode ? "pcbCopperPads" : ""
                        anchors.fill: parent
                        readonly property var pads: studio.previewPads
                        onPadsChanged: requestPaint()
                        onWidthChanged: requestPaint()
                        onHeightChanged: requestPaint()
                        onPaint: {
                            const ctx = getContext("2d")
                            ctx.clearRect(0, 0, width, height)
                            const scale = width / ((studio.placementDraft?.width_mm || 1) * 1000000)
                            for (const pad of pads) {
                                ctx.strokeStyle = pad.layer === "F.Cu" ? Design.accent : "#71a9ef"
                                for (const outline of pad.outlines_nm) {
                                    if (outline.length < 3) continue
                                    ctx.beginPath()
                                    ctx.moveTo(outline[0][0] * scale, outline[0][1] * scale)
                                    for (let index = 1; index < outline.length; index++)
                                        ctx.lineTo(outline[index][0] * scale, outline[index][1] * scale)
                                    ctx.closePath()
                                    ctx.stroke()
                                }
                            }
                        }
                    }
                    Repeater {
                        model: studio.previewTracks
                        Rectangle {
                            required property var modelData
                            required property int index
                            readonly property real pixelsPerNm: boardOutline.width / ((studio.placementDraft?.width_mm || 1) * 1000000)
                            readonly property real dx: (modelData.end_nm[0] - modelData.start_nm[0]) * pixelsPerNm
                            readonly property real dy: (modelData.end_nm[1] - modelData.start_nm[1]) * pixelsPerNm
                            objectName: "verifiedPcbTrack-" + index
                            x: modelData.start_nm[0] * pixelsPerNm
                            y: modelData.start_nm[1] * pixelsPerNm
                            width: Math.sqrt(dx * dx + dy * dy)
                            height: Math.max(1, modelData.width_nm * pixelsPerNm)
                            transformOrigin: Item.TopLeft
                            rotation: Math.atan2(dy, dx) * 180 / Math.PI
                            color: modelData.layer === "F.Cu" ? Design.accent : "#71a9ef"
                        }
                    }
                    Repeater {
                        model: studio.boardMode ? studio.placementDraft?.placements || [] : []
                        Rectangle {
                            id: marker
                            required property var modelData
                            required property int index
                            property point moving: Qt.point(0, 0)
                            property bool movingActive: false
                            objectName: "pcbPlacement-" + modelData.component
                            width: Math.max(36, partName.implicitWidth + 12)
                            height: 25
                            x: (movingActive ? moving.x : boardOutline.width * modelData.x_mm / (studio.placementDraft?.width_mm || 1)) - width / 2
                            y: (movingActive ? moving.y : boardOutline.height * modelData.y_mm / (studio.placementDraft?.height_mm || 1)) - height / 2
                            color: studio.exportReady ? "transparent" : Design.background
                            border.color: studio.exportReady ? "transparent" : Design.muted
                            Label {
                                id: partName
                                anchors.centerIn: parent
                                anchors.verticalCenterOffset: studio.exportReady ? -16 : 0
                                text: marker.modelData.component
                            }
                            MouseArea {
                                id: placementDrag
                                anchors.fill: parent
                                cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                property point offset
                                onPressed: mouse => {
                                    marker.moving = Qt.point(marker.x + marker.width / 2, marker.y + marker.height / 2)
                                    offset = Qt.point(mouse.x - marker.width / 2, mouse.y - marker.height / 2)
                                    marker.movingActive = true
                                }
                                onPositionChanged: mouse => {
                                    if (!pressed) return
                                    const pointer = mapToItem(boardOutline, mouse.x, mouse.y)
                                    marker.moving = Qt.point(Math.max(0, Math.min(boardOutline.width, pointer.x - offset.x)),
                                                             Math.max(0, Math.min(boardOutline.height, pointer.y - offset.y)))
                                }
                                onCanceled: marker.movingActive = false
                                onReleased: {
                                    marker.movingActive = false
                                    studio.movePlacement(marker.index, marker.moving.x / boardOutline.width,
                                                         marker.moving.y / boardOutline.height)
                                }
                            }
                        }
                    }
                    MouseArea {
                        objectName: studio.boardMode ? "boardRouter" : ""
                        anchors.fill: parent
                        z: 100
                        enabled: studio.routing
                        cursorShape: Qt.CrossCursor
                        onClicked: mouse => studio.routePoint(Math.max(0, Math.min(1, mouse.x / width)),
                                                             Math.max(0, Math.min(1, mouse.y / height)))
                    }
                }
            }
        }
    }
}
