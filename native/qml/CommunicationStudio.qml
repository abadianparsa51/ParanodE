import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: studio
    required property QtObject bridge
    property alias dirty: editor.dirty
        property var result: bridge.results.communication?.stale ? null : bridge.results.communication?.evidence
            property var config: bridge.snapshot.model?.communication || { }

            EngineeringJsonEditor { bridge: studio.bridge;
                id: editor; section: "communication"; Layout.fillHeight: true; Layout.fillWidth: true
            }
            RowLayout {
                StudioButton {
                    text: "Use local broker defaults"
                    onClicked: editor.text = JSON.stringify({host: "127.0.0.1", port: 1883, tls: false,
                    credential: "", publish: [], subscribe: []}, null, 2)
                }
                StudioButton { text: "Check connection"; onClicked: bridge.executeTool("mqtt-status", {}) }
                StudioButton {
                    text: "Verify provisioning"
                    enabled: studio.config.tls === true && !!studio.config.credential
                    onClicked: bridge.executeTool("mqtt-provision", {})
                }
                StudioButton { text: "Refresh outbox"; onClicked: bridge.executeTool("mqtt-outbox", {}) }
            }
            RowLayout {
                StudioSelect { id: outbound; model: studio.config.publish || []; Layout.fillWidth: true }
                TextField { id: payload; placeholderText: "Message"; Layout.fillWidth: true }
                StudioButton {
                    text: "Queue"
                    enabled: outbound.currentIndex >= 0
                    onClicked: bridge.executeTool("mqtt-queue", {topic: outbound.currentText, payload: payload.text})
                }
            }
            RowLayout {
                StudioSelect { id: inbound; model: studio.config.subscribe || []; Layout.fillWidth: true }
                StudioButton {
                    text: "Receive"
                    enabled: inbound.currentIndex >= 0
                    onClicked: bridge.executeTool("mqtt-receive", {topic: inbound.currentText})
                }
                TextField { id: messageId; placeholderText: "Outbox ID"; Layout.fillWidth: true }
                StudioButton { text: "Retry"; onClicked: bridge.executeTool("mqtt-retry", {id: messageId.text}) }
                StudioButton { text: "Discard"; onClicked: bridge.executeTool("mqtt-discard", {id: messageId.text}) }
            }
            ListView {
                Layout.fillWidth: true; Layout.preferredHeight: 75; clip: true
                model: studio.result?.messages || []
                delegate: StudioButton {
                    required property var modelData
                    width: ListView.view.width
                    text: modelData.topic + (modelData.stale ? " · Stale" : " · Attempts " + modelData.attempts)
                    onClicked: messageId.text = modelData.id
                }
            }
            Label {
                Layout.fillWidth: true; wrapMode: Text.WrapAnywhere; color: Design.muted
                text: studio.result?.messages ? "" : studio.result ? JSON.stringify(studio.result) : ""
            }
        }
