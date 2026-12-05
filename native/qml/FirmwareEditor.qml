import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

ColumnLayout {
    id: editor
    required property var bridge
    property string projectId: bridge.snapshot.id || ""
    property var files: []
    property var history: []
    property int revision: -1
    property int selected: -1
    property bool dirty: false
    property bool busy: false
    property bool buildRequested: false
    property bool inspecting: false
    property bool comparing: false
    property bool loadingScaffold: false
    property bool exportingSource: false
    property string exportStatus: ""
    property var inspection: ({})
    property var comparison: null
    property string notice: ""
    readonly property bool editable: revision >= 0 && (!history.length || revision === history[0].revision)
    spacing: 8

    function openRevision(number, discard = false) {
        if (!projectId || busy || comparing || loadingScaffold || (dirty && !discard)) return
        busy = true
        notice = ""
        bridge.loadSourceDraft(projectId, number)
    }

    function selectFile(index) {
        selected = index
        fileList.currentIndex = index
        source.text = index >= 0 ? files[index].content : ""
    }

    function buildArguments() {
        if (sourceMode.currentIndex === 0) return {}
        return {mode: sourceMode.currentIndex === 1 ? "hybrid" : "expert", source_revision: revision}
    }

    function addFile(path, content) {
        if (files.some(file => file.path.toLowerCase() === path.toLowerCase())) {
            notice = "That file already exists."
            return
        }
        files = files.concat([{path: path, content: content}])
        selectFile(files.length - 1)
        dirty = true
        notice = ""
    }

    onProjectIdChanged: {
        busy = false
        dirty = false
        revision = -1
        history = []
        files = []
        selectFile(-1)
        pathField.clear()
        notice = ""
        buildRequested = false
        inspecting = false
        comparing = false
        loadingScaffold = false
        exportingSource = false
        exportStatus = ""
        inspection = {}
        comparison = null
        preview.close()
        restoreRevision.close()
        if (visible) openRevision(-1)
    }
    onVisibleChanged: if (visible && revision < 0) openRevision(-1)

    Connections {
        target: editor.bridge
        function onFirmwareScaffoldFinished(scaffold, error) {
            if (!editor.loadingScaffold) return
            editor.loadingScaffold = false
            if (error.code) editor.notice = error.message
            else editor.addFile(scaffold.path, scaffold.content)
        }
        function onFirmwareInspectionFinished(inspection, error) {
            if (!editor.inspecting) return
            editor.inspecting = false
            if (error.code) {
                editor.notice = error.message
                return
            }
            editor.comparison = null
            editor.inspection = inspection
            editor.exportStatus = ""
            generatedFile.currentIndex = 0
            preview.open()
        }
        function onFirmwareExportFinished(message) {
            editor.exportingSource = false
            editor.exportStatus = message
        }
        function onFirmwareDiffFinished(diff, error) {
            if (!editor.comparing) return
            editor.comparing = false
            if (error.code) {
                editor.notice = error.message
                return
            }
            editor.comparison = diff
            generatedFile.currentIndex = 0
            preview.open()
        }
        function onSourceDraftFinished(projectId, draft, error) {
            if (projectId !== editor.projectId) return
            editor.busy = false
            if (error.code) {
                editor.notice = error.message
                return
            }
            const previousPath = editor.selected >= 0 ? editor.files[editor.selected].path : ""
            editor.dirty = false
            editor.revision = draft.revision
            editor.history = draft.history
            editor.files = draft.files
            const match = editor.files.findIndex(file => file.path === previousPath)
            editor.selectFile(match >= 0 ? match : editor.files.length ? 0 : -1)
            editor.notice = "Source revision " + draft.revision
        }
    }

    RowLayout {
        Layout.fillWidth: true
        StudioSelect {
            id: sourceMode
            objectName: "firmwareSourceMode"
            model: ["No-Code", "Hybrid", "Expert"]
        }
        StudioButton {
            objectName: "buildEditedFirmware"
            text: "Build"
            enabled: editor.editable && !editor.dirty && !editor.busy
                     && !editor.inspecting && !editor.loadingScaffold && editor.bridge.job.state !== "running"
            onClicked: {
                editor.buildRequested = true
                editor.bridge.startToolJob("build", editor.buildArguments())
            }
        }
        StudioButton {
            objectName: "inspectFirmwareSource"
            text: "Inspect source"
            enabled: editor.editable && !editor.dirty && !editor.busy && !editor.inspecting && !editor.loadingScaffold
            onClicked: {
                editor.inspecting = true
                editor.bridge.inspectFirmwareSource(editor.projectId, editor.buildArguments())
            }
        }
        StudioButton {
            text: "Cancel build"
            visible: editor.bridge.job.operation === "build" && editor.bridge.job.state === "running"
            onClicked: editor.bridge.cancelToolJob()
        }
        StudioButton {
            objectName: "saveFirmwareDraft"
            text: "Save draft"
            enabled: editor.editable && editor.dirty && !editor.busy && !editor.loadingScaffold
            onClicked: {
                editor.busy = true
                editor.bridge.saveSourceDraft(editor.projectId, editor.revision, editor.files)
            }
        }
        StudioButton {
            text: "Reload current"
            enabled: !editor.busy && !editor.loadingScaffold && editor.projectId.length > 0
            onClicked: {
                if (editor.dirty) discard.open()
                else editor.openRevision(-1)
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        StudioSelect {
            id: fileList
            objectName: "firmwareFileList"
            Layout.fillWidth: true
            model: editor.files.map(file => file.path)
            enabled: !editor.busy
            onActivated: index => editor.selectFile(index)
        }
        StudioSelect {
            objectName: "firmwareRevisionHistory"
            model: editor.history.map(item => "Revision " + item.revision)
            currentIndex: editor.history.findIndex(item => item.revision === editor.revision)
            enabled: !editor.dirty && !editor.busy && !editor.comparing && !editor.loadingScaffold && editor.history.length > 0
            onActivated: index => editor.openRevision(editor.history[index].revision)
        }
        StudioButton {
            objectName: "compareFirmwareRevision"
            text: "Compare with latest"
            enabled: editor.revision >= 0 && !editor.editable && !editor.busy && !editor.comparing
            onClicked: {
                editor.comparing = true
                editor.bridge.compareFirmwareRevision(editor.projectId, editor.revision)
            }
        }
        StudioButton {
            objectName: "restoreFirmwareRevision"
            text: "Restore revision"
            enabled: editor.revision >= 0 && !editor.editable && !editor.busy && !editor.comparing
            onClicked: restoreRevision.open()
        }
    }
    ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        TextArea {
            id: source
            objectName: "firmwareSourceText"
            readOnly: !editor.editable || editor.busy || editor.selected < 0
            font.family: "monospace"
            selectByMouse: true
            wrapMode: TextEdit.NoWrap
            onTextChanged: {
                const index = editor.selected
                if (index < 0 || !editor.editable || editor.files[index].content === text) return
                const updated = editor.files.slice()
                updated[index] = {path: updated[index].path, content: text}
                editor.files = updated
                fileList.currentIndex = index
                editor.dirty = true
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        TextField {
            id: pathField
            objectName: "firmwareSourcePath"
            Layout.fillWidth: true
            placeholderText: "user/hooks.cpp"
            enabled: editor.editable && !editor.busy
        }
        StudioButton {
            objectName: "addFirmwareFile"
            text: "Add file"
            enabled: pathField.enabled && pathField.text.trim().length > 0
            onClicked: {
                editor.addFile(pathField.text.trim(), "")
                pathField.clear()
            }
        }
        StudioButton {
            objectName: "addFirmwareScaffold"
            text: "Add scaffold"
            enabled: editor.editable && !editor.busy && !editor.loadingScaffold && sourceMode.currentIndex > 0
            onClicked: {
                editor.loadingScaffold = true
                editor.bridge.loadFirmwareScaffold(editor.buildArguments().mode)
            }
        }
        StudioButton {
            text: "Remove file"
            enabled: editor.editable && !editor.busy && editor.selected >= 0
            onClicked: {
                const selected = editor.selected
                editor.files = editor.files.filter((_, index) => index !== selected)
                editor.selectFile(editor.files.length ? Math.min(selected, editor.files.length - 1) : -1)
                editor.dirty = true
            }
        }
    }
    Label {
        Layout.fillWidth: true
        text: {
            const job = editor.bridge.job
            const failure = editor.buildRequested ? editor.bridge.error.message : ""
            const build = job.operation === "build" ? (job.error || "Build " + job.state) : ""
            return [editor.notice, editor.dirty ? "Unsaved changes" : "", failure || build].filter(Boolean).join(" · ")
        }
        wrapMode: Text.Wrap
    }
    Dialog {
        id: preview
        objectName: "firmwareSourcePreview"
        title: editor.comparison ? "Firmware revision diff" : "Generated firmware source"
        anchors.centerIn: Overlay.overlay
        width: Math.min(740, Overlay.overlay.width - 32)
        height: Math.min(560, Overlay.overlay.height - 32)
        modal: true
        standardButtons: Dialog.Close
        readonly property bool current: editor.inspection.semantic_hash === editor.bridge.snapshot.semantic_hash
        readonly property var files: editor.comparison ? editor.comparison.files
            : current ? (editor.inspection.files || []) : []
        contentItem: ColumnLayout {
            Label {
                text: editor.comparison
                    ? "Source revision " + editor.comparison.base_revision + " → " + editor.comparison.revision
                       + (preview.files.length ? "" : " · No file changes")
                    : !preview.current ? "Project inputs changed. Inspect the current revision."
                    : "Project revision " + editor.inspection.project_revision
                      + (editor.inspection.source_revision ? " · Source revision " + editor.inspection.source_revision : "")
            }
            StudioSelect {
                id: generatedFile
                objectName: "generatedFirmwareFile"
                Layout.fillWidth: true
                model: preview.files.map(file => file.change ? file.path + " · " + file.change : file.path)
            }
            RowLayout {
                visible: !editor.comparison
                Layout.fillWidth: true
                StudioButton {
                    objectName: "chooseFirmwareSourceZip"
                    text: "Export source ZIP"
                    enabled: preview.current && preview.files.length > 0 && !editor.exportingSource
                    onClicked: sourceDestination.open()
                }
                Label {
                    Layout.fillWidth: true
                    text: editor.exportStatus
                    wrapMode: Text.Wrap
                }
            }
            ScrollView {
                Layout.fillHeight: true
                Layout.fillWidth: true
                clip: true
                TextArea {
                    objectName: "generatedFirmwareText"
                    readOnly: true
                    selectByMouse: true
                    font.family: "monospace"
                    wrapMode: TextEdit.NoWrap
                    text: {
                        const file = preview.files[generatedFile.currentIndex]
                        return file ? (editor.comparison ? file.patch : file.content) : ""
                    }
                }
            }
        }
    }
    FileDialog {
        id: sourceDestination
        objectName: "firmwareSourceDestination"
        title: "Export firmware source"
        fileMode: FileDialog.SaveFile
        nameFilters: ["ZIP archives (*.zip)"]
        defaultSuffix: "zip"
        onAccepted: {
            editor.exportingSource = true
            editor.bridge.exportFirmwareSource(selectedFile)
        }
    }
    Dialog {
        id: restoreRevision
        title: "Restore source revision " + editor.revision + " as a new revision?"
        modal: true
        anchors.centerIn: Overlay.overlay
        footer: DialogButtonBox {
            standardButtons: Dialog.Cancel
            Button {
                objectName: "confirmFirmwareRestore"
                text: "Restore"
                DialogButtonBox.buttonRole: DialogButtonBox.AcceptRole
            }
        }
        onAccepted: {
            editor.busy = true
            editor.bridge.saveSourceDraft(editor.projectId, editor.history[0].revision, editor.files)
        }
    }
    Dialog {
        id: discard
        title: "Discard unsaved firmware edits?"
        standardButtons: Dialog.Discard | Dialog.Cancel
        onDiscarded: {
            editor.openRevision(-1, true)
            close()
        }
    }
}
