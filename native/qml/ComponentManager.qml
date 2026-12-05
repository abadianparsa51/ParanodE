import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: manager
    required property var bridge
    color: Design.background
    readonly property var snapshot: bridge.snapshot
        readonly property var catalog: bridge.circuitComponents
            readonly property var installed: snapshot.model?.hardware.components || []
            readonly property var editable: installed.filter(item => catalog.some(profile => profile.id === item.profile))
            readonly property var selected: editable.find(item => item.id === editing)
            readonly property var profile: selected ? catalog.find(item => item.id === selected.profile) : catalog[profiles.currentIndex]
            property string editing: ""
                property string project: snapshot.id || ""
                    property int draftRevision: snapshot.revision || 0
                        property int formGeneration: 0

                            onProjectChanged: select("")
                            onSnapshotChanged: if (!editing && !identityField.text) draftRevision = snapshot.revision || 0
                            function select(identity)
                            {
                                editing = identity
                                draftRevision = snapshot.revision || 0
                                identityField.text = identity
                                formGeneration++
                            }

                            function submit()
                            {
                                const values = {}
                                    for (let index = 0; index < parameters.count; index++) {
                                        const field = parameters.itemAt(index)
                                        const value = field.value.trim()
                                        if (!value && !profile.parameters[field.key].required)
                                            continue
                                        values[field.key] = value === "" || !Number.isFinite(Number(value)) ? null : Number(value)
                                    }
                                    bridge.saveCircuitComponent(project, draftRevision, identityField.text.trim(), editing ? "" : profile.id, values)
                                }

                                ColumnLayout {
                                    anchors.fill: parent
                                    anchors.margins: 14
                                    Label { text: "Project components" }
                                    ComboBox {
                                        objectName: "installedCircuitComponent"
                                        model: ["Add circuit component"].concat(manager.editable.map(item => item.id))
                                        currentIndex: manager.editable.findIndex(item => item.id === manager.editing) + 1
                                        onActivated: manager.select(index === 0 ? "" : currentText)
                                    }
                                    Label {
                                        visible: manager.installed.length > manager.editable.length
                                        text: "Board modules are managed in Module Store."
                                    }
                                    GridLayout {
                                        columns: 2
                                        Label { text: "Identity" }
                                        TextField {
                                            id: identityField
                                            objectName: "circuitComponentIdentity"
                                            enabled: !manager.editing
                                            placeholderText: "e.g. R1"
                                            onTextEdited: if (!manager.editing) manager.draftRevision = manager.snapshot.revision
                                        }
                                        Label { text: "Electrical model" }
                                        ComboBox {
                                            id: profiles
                                            objectName: "circuitComponentProfile"
                                            model: manager.catalog
                                            textRole: "name"
                                            enabled: !manager.editing
                                            currentIndex: manager.editing ? manager.catalog.findIndex(item => item.id === manager.selected?.profile) : 0
                                            onActivated: {
                                                manager.draftRevision = manager.snapshot.revision
                                                manager.formGeneration++
                                            }
                                        }
                                        Repeater {
                                            id: parameters
                                            model: manager.profile ? Object.keys(manager.profile.parameters).map(key => ({key: key, generation: manager.formGeneration})) : []
                                            RowLayout {
                                                required property var modelData
                                                readonly property string key: modelData.key
                                                    property alias value: valueField.text
                                                        Layout.columnSpan: 2
                                                        Label { text: parent.key + " (" + manager.profile.parameters[parent.key].unit + ")" }
                                                        TextField {
                                                            id: valueField
                                                            objectName: "circuitParameter-" + parent.key
                                                            text: manager.selected?.parameters[parent.key] ?? ""
                                                            placeholderText: manager.profile.parameters[parent.key].required ? "Required" : "Optional"
                                                        }
                                                    }
                                                }
                                            }
                                            RowLayout {
                                                StudioButton {
                                                    objectName: "saveCircuitComponent"
                                                    text: manager.editing ? "Save parameters" : "Add component"
                                                    enabled: Boolean(manager.project && manager.profile && identityField.text.trim() &&
                                                    manager.draftRevision === manager.snapshot.revision)
                                                    onClicked: manager.submit()
                                                }
                                                StudioButton {
                                                    text: "Reload form"
                                                    enabled: Boolean(manager.project)
                                                    onClicked: manager.select(manager.selected ? manager.editing : "")
                                                }
                                                StudioButton {
                                                    text: "Remove component"
                                                    enabled: Boolean(manager.selected && manager.draftRevision === manager.snapshot.revision)
                                                    onClicked: {
                                                        removal.identity = manager.editing
                                                        removal.revision = manager.draftRevision
                                                        removal.projectId = manager.project
                                                        removal.open()
                                                    }
                                                }
                                            }
                                            Label {
                                                Layout.fillWidth: true
                                                text: manager.bridge.error.message || (manager.project && manager.draftRevision !== manager.snapshot.revision
                                                ? "Project revision changed. Reload the form before editing." : "")
                                                wrapMode: Text.WordWrap
                                            }
                                            Item { Layout.fillHeight: true }
                                        }

                                        Dialog {
                                            id: removal
                                            property string identity: ""
                                                property string projectId: ""
                                                    property int revision: 0
                                                        anchors.centerIn: parent
                                                        title: "Remove " + identity + "?"
                                                        modal: true
                                                        standardButtons: Dialog.Ok | Dialog.Cancel
                                                        Label { text: "Connected wires and breadboard placements will be updated." }
                                                        onAccepted: manager.bridge.removeCircuitComponent(projectId, revision, identity)
                                                    }
                                                }
