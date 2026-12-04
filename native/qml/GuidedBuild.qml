import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

Rectangle {
    id: guide
    required property var bridge
    signal inspectTerminal(string component, string pin)
    color: Design.background
    readonly property var result: bridge.results.assembly
    readonly property var steps: result && !result.stale ? result.evidence.steps : []
    readonly property var step: steps[index]
    readonly property var issues: result && !result.stale ? result.evidence.errors.concat(result.evidence.warnings) : []
    property int index: 0

    onResultChanged: index = 0

    function terminalText(terminal) { return terminal.component + ":" + terminal.pin }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        RowLayout {
            StudioButton {
                objectName: "generateAssembly"
                text: "Check circuit and load steps"
                enabled: Boolean(guide.bridge.snapshot.id)
                onClicked: guide.bridge.executeTool("guided-build", {})
            }
            Label {
                text: guide.result && !guide.result.stale ? "Revision " + guide.result.revision : ""
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: guide.bridge.error.message || (guide.result?.stale ? "Circuit changed. Reload the assembly steps."
                : guide.result?.evidence.errors.length ? "Stop and resolve the electrical errors before assembly."
                : "Keep physical power disconnected. These checks apply to the declared circuit model.")
        }
        Label {
            objectName: "assemblyStep"
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            text: guide.step
                ? "Assembly " + (guide.index + 1) + " / " + guide.steps.length + "\n"
                    + (guide.step.action === "place" ? "Place " : "Connect ")
                    + guide.terminalText(guide.step.start) + " → " + guide.terminalText(guide.step.end)
                : guide.result && !guide.result.stale ? "No placements or connections in this project." : ""
        }
        RowLayout {
            visible: Boolean(guide.step)
            StudioButton {
                text: "Inspect start"
                onClicked: guide.inspectTerminal(guide.step.start.component, guide.step.start.pin)
            }
            StudioButton {
                objectName: "inspectAssemblyEnd"
                text: "Inspect destination"
                onClicked: guide.inspectTerminal(guide.step.end.component, guide.step.end.pin)
            }
            StudioButton { text: "Previous"; enabled: guide.index > 0; onClicked: guide.index-- }
            StudioButton {
                objectName: "nextAssemblyStep"
                text: "Next"
                enabled: guide.index + 1 < guide.steps.length
                onClicked: guide.index++
            }
        }
        ListView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            model: guide.issues
            delegate: Label {
                required property var modelData
                width: ListView.view.width
                text: modelData.message
                wrapMode: Text.WordWrap
            }
        }
    }
}
