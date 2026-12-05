import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: studio
    required property var bridge
    color: Design.background
    readonly property var snapshot: bridge.snapshot
        readonly property var boards: snapshot.model?.circuit.breadboards || []
        readonly property var components: snapshot.model?.hardware.components || []
        readonly property var board: boards.find(item => item.id === selectedBoard)
        readonly property var analysis: bridge.results.electrical?.evidence.scope === "declared-electrical-connectivity"
            ? bridge.results.electrical : null
            property string selectedBoard: ""
                property string selectedHole: ""
                    property string projectId: snapshot.id || ""

                        onProjectIdChanged: {
                            selectedBoard = ""
                            selectedHole = ""
                            pin.text = ""
                        }
                        onBoardsChanged: {
                            if (!board)
                            {
                                selectedBoard = boards.length ? boards[0].id : ""
                                selectedHole = ""
                            }
                        }

                        function addBoard()
                        {
                            let suffix = 1
                            const used = new Set(boards.concat(components).map(item => item.id))
                            while (used.has("breadboard-" + suffix))
                            ++suffix
                            const rails = ["lp", "ln", "rp", "rn"].map(id => ({
                            id: id, holes: Array.from({length: 30}, (_, index) => id + (index + 1))
                        }))
                        bridge.saveBreadboards(snapshot.id, snapshot.revision, boards.concat([{
                        id: "breadboard-" + suffix, rows: 30,
                        strips: ["abcde".split(""), "fghij".split("")], rails: rails, placements: []
                    }]))
                }

                function savePlacement(remove)
                {
                    const placements = board.placements.filter(item => item.hole !== selectedHole)
                    if (!remove)
                    placements.push({hole: selectedHole, terminal: {component: component.currentText, pin: pin.text.trim()}})
                        const revised = boards.map(item => item.id === board.id ? Object.assign({}, item, {placements: placements}) : item)
                        bridge.saveBreadboards(snapshot.id, snapshot.revision, revised)
                    }

                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 12
                        RowLayout {
                            StudioButton {
                                objectName: "addBreadboard"
                                text: "Add breadboard"
                                enabled: Boolean(studio.snapshot.id) && studio.boards.length < 8
                                onClicked: studio.addBoard()
                            }
                            ComboBox {
                                model: studio.boards.map(item => item.id)
                                currentIndex: studio.boards.findIndex(item => item.id === studio.selectedBoard)
                                onActivated: {
                                    studio.selectedBoard = currentText
                                    studio.selectedHole = ""
                                }
                            }
                            StudioButton {
                                objectName: "checkBreadboardCircuit"
                                text: "Check circuit"
                                enabled: Boolean(studio.board)
                                onClicked: studio.bridge.execute("circuit")
                            }
                        }
                        RowLayout {
                            Label { text: studio.selectedHole ? "Hole " + studio.selectedHole : "Select a hole" }
                            ComboBox { id: component; objectName: "breadboardComponent"; model: studio.components.map(item => item.id) }
                            TextField { id: pin; objectName: "breadboardPin"; placeholderText: "Component pin"; Layout.preferredWidth: 140 }
                            StudioButton {
                                objectName: "placeBreadboardPin"
                                text: "Place pin"
                                enabled: Boolean(studio.board && studio.selectedHole && component.currentText && pin.text.trim())
                                onClicked: studio.savePlacement(false)
                            }
                            StudioButton {
                                text: "Remove pin"
                                enabled: Boolean(studio.board?.placements.some(item => item.hole === studio.selectedHole))
                                onClicked: studio.savePlacement(true)
                            }
                        }
                        ScrollView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            Column {
                                spacing: 4
                                Repeater {
                                    model: studio.board?.rows || 0
                                    Row {
                                        id: holeRow
                                        required property int index
                                        spacing: 14
                                        Label { width: 25; text: holeRow.index + 1 }
                                        Repeater {
                                            model: studio.board ? studio.board.strips.concat(studio.board.rails.map(rail => [rail.holes[holeRow.index] || ""])) : []
                                            Row {
                                                required property var modelData
                                                spacing: 3
                                                Repeater {
                                                    model: parent.modelData
                                                    Button {
                                                        required property string modelData
                                                        readonly property string hole: modelData.length === 1 ? modelData + (holeRow.index + 1) : modelData
                                                            readonly property var placement: studio.board?.placements.find(item => item.hole === hole)
                                                            width: 45
                                                            objectName: "breadboardHole-" + hole
                                                            height: 30
                                                            text: placement ? "● " + hole : hole
                                                            enabled: Boolean(modelData)
                                                            highlighted: hole === studio.selectedHole
                                                            onClicked: studio.selectedHole = hole
                                                            ToolTip.visible: hovered && Boolean(placement)
                                                            ToolTip.text: placement ? placement.terminal.component + ":" + placement.terminal.pin : ""
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                visible: Boolean(text)
                                text: studio.bridge.error.message || (studio.analysis?.stale ? "Circuit changed. Check again."
                                : studio.analysis ? "Revision " + studio.analysis.revision + " · "
                                + studio.analysis.evidence.errors.length + " errors · "
                                + studio.analysis.evidence.warnings.length + " warnings" : "")
                                wrapMode: Text.WordWrap
                            }
                            ListView {
                                Layout.fillWidth: true
                                Layout.preferredHeight: Math.min(96, contentHeight)
                                visible: count > 0
                                clip: true
                                model: studio.analysis && !studio.analysis.stale
                                ? studio.analysis.evidence.errors.concat(studio.analysis.evidence.warnings) : []
                                delegate: Label {
                                    required property var modelData
                                    width: ListView.view.width
                                    text: (modelData.terminal ? modelData.terminal.component + ":" + modelData.terminal.pin + " · " : "")
                                    + modelData.message
                                    wrapMode: Text.WordWrap
                                }
                            }
                        }
                    }
