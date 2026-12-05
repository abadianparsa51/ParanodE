import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

RowLayout {
    id: studio
    required property QtObject bridge
    property string selectedPin: ""
        property bool back: false
            property bool comparing: false
                readonly property var boards: bridge.boards
                    readonly property var board: boards.find(candidate => candidate.id === bridge.snapshot.model?.hardware.board) || null
                        readonly property var assignments: bridge.snapshot.model?.circuit.assignments || ({})
                        onBoardChanged: selectedPin = ""

                        ColumnLayout {
                            Layout.preferredWidth: 210
                            Layout.fillHeight: true
                            Label { text: "BOARD LIBRARY"; color: Design.muted }
                            TextField { id: search; placeholderText: "Search boards"; Layout.fillWidth: true }
                            StudioSelect {
                                id: family
                                Layout.fillWidth: true
                                model: ["All families", "ESP32", "ESP32-S3"]
                            }
                            ListView {
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                spacing: 5
                                model: studio.boards.filter(candidate => candidate.name.toLowerCase().includes(search.text.toLowerCase())
                                    && (family.currentIndex === 0 || (family.currentIndex === 2) === candidate.chip.includes("S3")))
                                delegate: StudioButton {
                                    required property var modelData
                                    objectName: "selectBoard-" + modelData.id
                                    width: ListView.view.width
                                    text: modelData.name
                                    active: modelData.id === studio.board?.id
                                    enabled: !!studio.board
                                    onClicked: if (!active) {
                                    replaceBoard.projectId = bridge.snapshot.id
                                    replaceBoard.revision = bridge.snapshot.revision
                                    replaceBoard.open()
                                }
                                Dialog {
                                    id: replaceBoard
                                    property string projectId
                                    property int revision
                                    title: "Switch to " + modelData.name + "?"
                                    modal: true
                                    Label { text: "Review wiring after switching boards. Legacy pin assignments will be cleared." }
                                    footer: DialogButtonBox {
                                        Button { text: "Cancel"; DialogButtonBox.buttonRole: DialogButtonBox.RejectRole }
                                        Button { objectName: "confirmBoard-" + modelData.id; text: "Switch board"; DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole }
                                    }
                                    onAccepted: bridge.replaceBoard(modelData.id, projectId, revision)
                                }
                            }
                        }
                    }

                    Item {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        DotGrid { anchors.fill: parent; color: "#0b0e09"; spacing: 20; dotColor: "#303829" }
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 16
                            RowLayout {
                                StudioButton { text: "Front / back"; onClicked: studio.back = !studio.back }
                                StudioButton { text: "Compare boards"; active: studio.comparing; onClicked: studio.comparing = !studio.comparing }
                                Label { text: studio.board?.name || "Select a project"; color: Design.accent }
                            }
                            Label {
                                visible: studio.comparing
                                Layout.fillWidth: true
                                wrapMode: Text.Wrap
                                text: studio.boards.map(item => item.name + " · " + item.chip + " · " + item.flash).join("\n")
                            }
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: 120
                                Layout.preferredHeight: 180
                                radius: 8
                                color: studio.back ? "#143629" : "#172e25"
                                border.color: "#809b75"
                                visible: !!studio.board
                                Rectangle {
                                    anchors.horizontalCenter: parent.horizontalCenter
                                    y: 22; width: 68; height: 74; radius: 3
                                    color: studio.back ? "#527b49" : "#9caaa5"
                                    Label { anchors.centerIn: parent; text: studio.board?.chip || ""; color: Design.background }
                                }
                                Label { anchors.horizontalCenter: parent.horizontalCenter; y: 145; color: Design.accent; text: studio.back ? "BACK" : "FRONT" }
                            }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 4
                                Repeater {
                                    model: Object.keys(studio.board?.pins || ({}))
                                    delegate: StudioButton {
                                        required property string modelData
                                        objectName: "inspectBoardPin-" + modelData
                                        text: "GPIO " + modelData
                                        active: studio.selectedPin === modelData
                                        onClicked: studio.selectedPin = modelData
                                    }
                                }
                            }
                            Item { Layout.fillHeight: true }
                        }
                    }

                    ColumnLayout {
                        Layout.preferredWidth: 250
                        Layout.fillHeight: true
                        Label { text: "BOARD SPECIFICATIONS"; color: Design.muted }
                        Label { text: studio.board?.description || ""; Layout.fillWidth: true; wrapMode: Text.Wrap }
                        Label { text: studio.board ? studio.board.chip + " · " + studio.board.flash : "" }
                        Label { text: "PIN INSPECTOR"; color: Design.muted }
                        Label {
                            objectName: "boardPinDetails"
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: studio.selectedPin ? "GPIO " + studio.selectedPin + " · " + String(studio.board.pins[studio.selectedPin])
                            : "Choose a GPIO to inspect capabilities."
                        }
                        Label { text: "RESOURCE MAP"; color: Design.muted }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.Wrap
                            text: Object.entries(studio.assignments).map(([terminal, pin]) => terminal + " → GPIO " + pin).join("\n")
                        }
                        Item { Layout.fillHeight: true }
                    }
                }
