import QtQuick
import QtQuick.Controls.Basic

Rectangle {
    id: graph
    color: Design.background
    border.color: Design.border
    required property var studio
    property var pinsFor: null
        property var selectedTerminal: null
            signal pinSelected(string component, string pin)
            readonly property var snapshot: studio.snapshot
                readonly property var parts: snapshot.model ? snapshot.model.hardware.components: []]
                property string displayedProject: ""
                    property var componentIds: []
                    property var drafts: ({})
                    property var failures: ({})

                    function key(id)
                    { return JSON.stringify([snapshot.id, id]) }
                        function canonicalPoint(id, index)
                        {
                            const positions = snapshot.workspace?.nativeCircuitPositions
                            const saved = positions && Object.prototype.hasOwnProperty.call(positions, id) ? positions[id] : null
                            return saved || {x: 20 + (index % 3) * 130, y: 30 + Math.floor(index / 3) * 85}
                        }
                        function point(id, index)
                        { return drafts[key(id)] || canonicalPoint(id, index) }
                            function updateDraft(id, position)
                            {
                                drafts = Object.assign({}, drafts, {[key(id)]: position})
                            }
                            function syncComponents()
                            {
                                const identity = snapshot.id || ""
                                if (displayedProject !== identity)
                                {
                                    displayedProject = identity
                                    componentIds = []
                                }
                                const ids = snapshot.model ? snapshot.model.hardware.components.map(part => part.id) : []
                                if (JSON.stringify(componentIds) !== JSON.stringify(ids))
                                    componentIds = ids
                                wires.requestPaint()
                            }

                            onSnapshotChanged: syncComponents()
                            Component.onCompleted: syncComponents()
                            onDraftsChanged: wires.requestPaint()

                            Menu {
                                id: pinMenu
                                property string componentId: ""
                                    property var pins: []
                                    Instantiator {
                                        model: pinMenu.pins
                                        delegate: MenuItem {
                                            required property string modelData
                                            objectName: "canvasTerminal-" + modelData
                                            text: modelData
                                            onTriggered: graph.pinSelected(pinMenu.componentId, modelData)
                                        }
                                        onObjectAdded: (index, item) => pinMenu.insertItem(index, item)
                                        onObjectRemoved: (index, item) => pinMenu.removeItem(item)
                                    }
                                }

                                Connections {
                                    target: graph.studio
                                    function onCircuitPositionSaved(projectId, id, x, y)
                                    {
                                        const key = JSON.stringify([projectId, id])
                                        const draft = graph.drafts[key]
                                        if (draft && draft.x === x && draft.y === y)
                                        {
                                        const remaining = Object.assign({}, graph.drafts)
                                            delete remaining[key]
                                            graph.drafts = remaining
                                        }
                                    }
                                    function onCircuitPositionFailed(projectId, id, message)
                                    {
                                        graph.failures = Object.assign({}, graph.failures, {[JSON.stringify([projectId, id])]: message})
                                    }
                                }

                                Canvas {
                                    id: wires
                                    anchors.fill: parent
                                    onPaint: {
                                        const ctx = getContext("2d")
                                        ctx.reset()
                                        ctx.strokeStyle = Design.border
                                        ctx.lineWidth = 1
                                        ctx.beginPath()
                                        for (let x = 0; x < width; x += 20) { ctx.moveTo(x, 0); ctx.lineTo(x, height) }
                                            for (let y = 0; y < height; y += 20) { ctx.moveTo(0, y); ctx.lineTo(width, y) }
                                                ctx.stroke()
                                                ctx.strokeStyle = Design.accent
                                                const nets = graph.snapshot.model ? graph.snapshot.model.circuit.nets: []]
                                                for (const net of nets) {
                                                    const ends = net.terminals.map(t => graph.componentIds.indexOf(t.component)).filter(i => i >= 0)
                                                    if (ends.length < 2) continue
                                                    ctx.beginPath()
                                                    for (let i = 0; i < ends.length; i++) {
                                                        const position = graph.point(graph.componentIds[ends[i]], ends[i])
                                                        if (i === 0) ctx.moveTo(position.x + 55, position.y + 24)
                                                            else ctx.lineTo(position.x + 55, position.y + 24)
                                                    }
                                                    ctx.stroke()
                                                }
                                            }
                                        }

                                        Repeater {
                                            model: graph.componentIds
                                            Rectangle {
                                                id: part
                                                required property string modelData
                                                required property int index
                                                readonly property var position: graph.point(modelData, index)
                                                objectName: "circuitComponent-" + modelData
                                                width: 110
                                                height: 48
                                                x: position.x
                                                y: position.y
                                                color: Design.panel
                                                border.color: graph.selectedTerminal?.component === modelData ? "white" : Design.accent
                                                radius: 5

                                                Text {
                                                    anchors.centerIn: parent
                                                    text: part.modelData + "\n" + (graph.parts[part.index]?.profile || "")
                                                    color: "white"
                                                    font.pixelSize: 11
                                                }
                                                MouseArea {
                                                    anchors.fill: parent
                                                    cursorShape: pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                                                    property point offset
                                                    property string projectId
                                                    property int revision
                                                    onPressed: mouse => {
                                                    offset = Qt.point(mouse.x, mouse.y)
                                                    projectId = graph.snapshot.id
                                                    revision = graph.snapshot.revision
                                                }
                                                onPositionChanged: mouse => {
                                                if (!pressed || projectId !== graph.snapshot.id) return
                                                const pointer = mapToItem(graph, mouse.x, mouse.y)
                                                graph.updateDraft(part.modelData, {
                                                x: Math.max(0, pointer.x - offset.x),
                                                y: Math.max(0, pointer.y - offset.y)
                                            })
                                        }
                                        onReleased: {
                                            if (projectId !== graph.snapshot.id) return
                                            const key = graph.key(part.modelData)
                                            const draft = graph.drafts[key]
                                            if (!draft) return
                                            const remaining = Object.assign({}, graph.failures)
                                            delete remaining[key]
                                            graph.failures = remaining
                                            graph.studio.componentPosition(projectId, revision, part.modelData, draft.x, draft.y)
                                        }
                                    }
                                    StudioButton {
                                        id: pinsButton
                                        anchors { top: parent.bottom; right: parent.right }
                                        objectName: "canvasPins-" + part.modelData
                                        visible: graph.pinsFor !== null && graph.pinsFor(part.modelData).length > 0
                                        height: 22
                                        text: "Pins"
                                        onClicked: {
                                            pinMenu.componentId = part.modelData
                                            pinMenu.pins = graph.pinsFor(part.modelData)
                                            pinMenu.popup(pinsButton, 0, pinsButton.height)
                                        }
                                    }
                                }
                            }

                            Text {
                                anchors.centerIn: parent
                                visible: !graph.componentIds.length
                                text: "No engineering components in this project"
                                color: Design.muted
                            }
                            Text {
                                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 8 }
                                readonly property string failure: graph.componentIds.map(id => graph.drafts[graph.key(id)] && graph.failures[graph.key(id)]).find(Boolean) || ""
                                    visible: !!failure
                                    text: failure + " The position is unsaved. Click the component to retry."
                                    wrapMode: Text.Wrap
                                    color: Design.muted
                                }
                            }
