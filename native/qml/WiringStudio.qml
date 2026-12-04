import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: studio
    required property var bridge
    color: Design.background
    readonly property var snapshot: bridge.snapshot
    readonly property var model: snapshot.model
    readonly property var boards: model?.circuit.breadboards || []
    readonly property var nets: model?.circuit.nets || []
    readonly property var devices: model
        ? [{id: "$board", profile: model.hardware.board}].concat(model.hardware.components, boards)
        : []
    readonly property string project: snapshot.id || ""
    property int draftRevision: -1
    property var firstPin: null
    property int canvasRevision: -1

    onProjectChanged: {
        draftRevision = -1
        firstPin = null
    }

    function inspectTerminal(component, pin) {
        firstPin = null
        leftDevice.currentIndex = devices.findIndex(item => item.id === component)
        leftPin.currentIndex = pins(component).indexOf(pin)
        draftRevision = snapshot.revision
        leftPin.forceActiveFocus()
    }

    function pins(identity) {
        const board = boards.find(item => item.id === identity)
        if (board) {
            const holes = []
            for (let row = 1; row <= board.rows; row++)
                for (const strip of board.strips)
                    for (const column of strip)
                        holes.push(column + row)
            return holes.concat(...board.rails.map(rail => rail.holes))
        }
        const device = devices.find(item => item.id === identity)
        return device ? bridge.circuitPins[device.profile] || [] : []
    }

    function connectPins() {
        const left = {component: leftDevice.currentText, pin: leftPin.currentText}
        const right = {component: rightDevice.currentText, pin: rightPin.currentText}
        saveWire(left, right, draftRevision < 0 ? snapshot.revision : draftRevision)
    }

    function selectCanvasPin(component, pin) {
        if (!firstPin) {
            firstPin = {component: component, pin: pin}
            canvasRevision = snapshot.revision
        } else if (firstPin.component === component && firstPin.pin === pin) {
            firstPin = null
        } else {
            saveWire(firstPin, {component: component, pin: pin}, canvasRevision)
            firstPin = null
        }
    }

    function saveWire(left, right, revision) {
        let serial = 1
        const taken = new Set(nets.map(net => net.id))
        while (taken.has("wire-" + revision + "-" + serial))
            ++serial
        bridge.saveCircuitNets(project, revision, nets.concat([{
            id: "wire-" + revision + "-" + serial, terminals: [left, right]
        }]))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 6
        RowLayout {
            Layout.fillWidth: true
            ComboBox {
                id: leftDevice
                objectName: "wireFromComponent"
                model: studio.devices.map(device => device.id)
                onActivated: studio.draftRevision = studio.snapshot.revision
            }
            ComboBox {
                id: leftPin
                objectName: "wireFromPin"
                model: studio.pins(leftDevice.currentText)
                onActivated: studio.draftRevision = studio.snapshot.revision
            }
            Label { text: "→" }
            ComboBox {
                id: rightDevice
                objectName: "wireToComponent"
                model: studio.devices.map(device => device.id)
                onActivated: studio.draftRevision = studio.snapshot.revision
            }
            ComboBox {
                id: rightPin
                objectName: "wireToPin"
                model: studio.pins(rightDevice.currentText)
                onActivated: studio.draftRevision = studio.snapshot.revision
            }
            StudioButton {
                objectName: "connectWire"
                text: "Connect pins"
                enabled: Boolean(studio.project && leftPin.currentText && rightPin.currentText &&
                    (leftDevice.currentText !== rightDevice.currentText || leftPin.currentText !== rightPin.currentText) &&
                    (studio.draftRevision < 0 || studio.draftRevision === studio.snapshot.revision))
                onClicked: studio.connectPins()
            }
        }
        RowLayout {
            Layout.fillWidth: true
            ComboBox {
                id: wires
                objectName: "savedWires"
                Layout.fillWidth: true
                model: studio.nets.map(net => (net.name || net.id) + " · " +
                    net.terminals.map(terminal => terminal.component + ":" + terminal.pin).join(" — "))
            }
            StudioButton {
                objectName: "removeWire"
                text: "Remove net"
                enabled: wires.currentIndex >= 0
                onClicked: {
                    const id = studio.nets[wires.currentIndex].id
                    studio.bridge.saveCircuitNets(studio.project, studio.snapshot.revision,
                        studio.nets.filter(net => net.id !== id))
                }
            }
        }
        Label {
            Layout.fillWidth: true
            visible: Boolean(text)
            text: studio.bridge.error.message ||
                  (studio.draftRevision >= 0 && studio.draftRevision !== studio.snapshot.revision
                   ? "Select a terminal again to use the current project revision." : "")
            wrapMode: Text.WordWrap
        }
        RowLayout {
            visible: Boolean(studio.firstPin)
            Label { text: studio.firstPin ? studio.firstPin.component + ":" + studio.firstPin.pin + " · Select the second pin" : "" }
            StudioButton { text: "Cancel connection"; onClicked: studio.firstPin = null }
        }
        EngineeringCanvas {
            Layout.fillWidth: true
            Layout.fillHeight: true
            studio: studio.bridge
            pinsFor: studio.pins
            selectedTerminal: studio.firstPin
            onPinSelected: (component, pin) => studio.selectCanvasPin(component, pin)
        }
    }
}
