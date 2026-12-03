import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    id: studio
    property alias dirty: editor.dirty
    property var designs: ({})
    property string module: panels.currentText
    property var design: designs[module] || {}
    property var screen: design.screens?.[screens.currentIndex] || {}
    readonly property var resolution: design.resolution || [128, module.startsWith("ssd1306") ? 64 : 160]
    readonly property int zoom: 2

    function readDraft() {
        try { designs = JSON.parse(editor.text) } catch (_) { designs = {} }
    }

    function changeWidget(index, x, y) {
        const document = JSON.parse(editor.text)
        const widget = document[module].screens[screens.currentIndex].widgets[index]
        widget.x = x
        widget.y = y
        editor.text = JSON.stringify(document, null, 2)
    }

    function createDesign() {
        const document = JSON.parse(editor.text)
        document[module] = {active: 0, screens: [{name: "Screen 1", background: "#080808", widgets: []}]}
        editor.text = JSON.stringify(document, null, 2)
    }

    Component.onCompleted: readDraft()
    ColumnLayout {
        Layout.preferredWidth: 284
        Layout.fillHeight: true
        ComboBox {
            id: panels
            Layout.fillWidth: true
            model: (bridge.snapshot.model?.hardware?.components || []).map(part => part.profile)
                .filter(name => name === "st7735r-adafruit-358" || name === "ssd1306-adafruit-326")
        }
        ComboBox {
            id: screens
            Layout.fillWidth: true
            model: studio.design.screens || []
            textRole: "name"
        }
        StudioButton {
            text: "Create screen"
            visible: studio.module !== "" && !studio.design.screens
            onClicked: studio.createDesign()
        }
        Rectangle {
            id: panel
            Layout.preferredWidth: studio.resolution[0] * studio.zoom
            Layout.preferredHeight: studio.resolution[1] * studio.zoom
            color: studio.screen.background || Design.background
            border.color: Design.border
            clip: true
            Repeater {
                model: studio.screen.widgets || []
                delegate: Rectangle {
                    id: widget
                    required property var modelData
                    required property int index
                    x: (modelData.x || 0) * studio.zoom
                    y: (modelData.y || 0) * studio.zoom
                    width: Math.min(panel.width, (modelData.width || Math.max(12, label.implicitWidth / studio.zoom)) * studio.zoom)
                    height: Math.min(panel.height, (modelData.height || Math.max(8, label.implicitHeight / studio.zoom)) * studio.zoom)
                    color: ["rect","indicator","button","bar"].includes(modelData.type) && modelData.filled !== false
                        ? modelData.color || Design.accent : "transparent"
                    border.color: mouse.containsMouse ? Design.accent : (modelData.color || Design.border)
                    border.width: ["text","metric","bitmap"].includes(modelData.type) && !mouse.containsMouse ? 0 : 1
                    radius: modelData.type === "ellipse" ? Math.min(width, height) / 2 : 0
                    clip: true
                    Text {
                        id: label
                        anchors.centerIn: parent
                        color: modelData.type === "button" ? Design.background : modelData.color || Design.accent
                        text: (modelData.text || "") + (modelData.type === "metric" ? "?" : "")
                        font.pixelSize: 10 * (modelData.scale || 1) * studio.zoom
                    }
                    Canvas {
                        visible: modelData.type === "bitmap"
                        anchors.fill: parent
                        onPaint: {
                            const context = getContext("2d")
                            context.clearRect(0, 0, width, height)
                            const row = modelData.width
                            const factor = (modelData.scale || 1) * studio.zoom
                            const data = modelData.data || ""
                            const rgb = modelData.format === "rgb565"
                            for (let k = 0; k < row * modelData.height && k < 4096; k++) {
                                const value = parseInt(data.slice(rgb ? 4 * k : 2 * Math.floor(k / 8),
                                    rgb ? 4 * k + 4 : 2 * Math.floor(k / 8) + 2), 16)
                                if (!rgb && !(value & (128 >> (k % 8)))) continue
                                context.fillStyle = rgb ? Qt.rgba((value >> 11) / 31, ((value >> 5) & 63) / 63, (value & 31) / 31, 1)
                                    : modelData.color || Design.accent
                                context.fillRect((k % row) * factor, Math.floor(k / row) * factor, factor, factor)
                            }
                        }
                    }
                    MouseArea {
                        id: mouse
                        anchors.fill: parent
                        hoverEnabled: true
                        drag.target: widget
                        drag.minimumX: 0; drag.minimumY: 0
                        drag.maximumX: Math.max(0, panel.width - widget.width)
                        drag.maximumY: Math.max(0, panel.height - widget.height)
                        onReleased: {
                            const x = Math.round(widget.x / studio.zoom)
                            const y = Math.round(widget.y / studio.zoom)
                            if (x !== modelData.x || y !== modelData.y) studio.changeWidget(widget.index, x, y)
                            else { widget.x = x * studio.zoom; widget.y = y * studio.zoom }
                        }
                    }
                }
            }
        }
        StudioButton { text: "Generate firmware"; enabled: !editor.dirty; onClicked: bridge.execute("firmware") }
        Item { Layout.fillHeight: true }
    }
    EngineeringJsonEditor {
        id: editor; section: "display"; Layout.fillWidth: true; Layout.fillHeight: true
        onTextChanged: studio.readDraft()
    }
}
