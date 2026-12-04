import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts

ColumnLayout {
    id: editor
    required property QtObject bridge
    required property string section
    property string projectId: ""
    property int revision: 0
    property string original: ""
    readonly property bool dirty: document.text !== original
    property alias text: document.text
    spacing: 5

    function reload() {
        projectId = bridge.snapshot.id || ""
        revision = bridge.snapshot.revision || 0
        original = JSON.stringify(bridge.snapshot.model?.[section] || {}, null, 2)
        document.text = original
    }

    Component.onCompleted: reload()
    Connections {
        target: bridge
        function onSnapshotChanged() {
            const saved = bridge.snapshot.model?.[editor.section]
            try {
                if (editor.dirty && editor.projectId === bridge.snapshot.id
                        && JSON.stringify(saved || {}) === JSON.stringify(JSON.parse(document.text))) {
                    editor.reload()
                    return
                }
            } catch (_) {}
            if (!editor.dirty) editor.reload()
        }
    }

    RowLayout {
        StudioButton {
            text: "Save"
            enabled: editor.dirty && editor.projectId === bridge.snapshot.id
            onClicked: bridge.saveStudioDocument(editor.section, editor.projectId, editor.revision, document.text)
        }
        StudioButton { text: "Reload"; onClicked: editor.reload() }
        Label { color: Design.muted; text: "Revision " + editor.revision }
    }
    ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        TextArea {
            id: document
            objectName: editor.section + "Document"
            color: "white"
            selectionColor: Design.accent
            font.family: "monospace"
            selectByMouse: true
            wrapMode: TextEdit.NoWrap
            background: Rectangle { color: Design.background; border.color: Design.border }
        }
    }
}

