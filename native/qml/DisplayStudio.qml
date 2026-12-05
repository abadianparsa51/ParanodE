import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs
import QtQuick.Layouts

RowLayout {
    id: studio
    required property QtObject bridge
    property alias dirty: editor.dirty
        property var designs: ({})
        property bool validDraft: false
            property bool preview: false
                property int selected: -1
                    property string module: panels.currentText
                        property var design: designs[module] || { }
                        property var screen: design.screens?.[screens.currentIndex] || { }
                        readonly property var resolution: design.resolution || [128, module.startsWith("ssd1306") ? 64 : 160]
                        readonly property var channels: bridge.snapshot.scenario_channels?.sensors || []
                        readonly property var widgetTypes: design.renderer === "lvgl"
                            ? ["text", "metric", "rect", "line", "bar", "chart", "indicator", "button"]
                            : ["text", "metric", "rect", "line", "ellipse", "bar"]
                            readonly property var selectedWidget: screen.widgets?.[selected]
                            readonly property var simulation: bridge.results.simulation?.stale ? [] : bridge.results.simulation?.evidence?.trace || []
                            readonly property real zoom: Math.min(2, Math.max(0.5,
                                Math.min(canvasColumn.width / resolution[0], (canvasColumn.height - 70) / resolution[1])))

                                function readDraft()
                                {
                                    try {
                                        const parsed = JSON.parse(editor.text)
                                        validDraft = parsed !== null && typeof parsed === "object" && !Array.isArray(parsed)
                                        if (validDraft) designs = parsed
                                    } catch (_) { validDraft = false }
                                }

                                function editDesign(change)
                                {
                                    if (!validDraft || !module) return
                                    const document = JSON.parse(editor.text)
                                    const index = screens.currentIndex
                                    change(document, index)
                                    editor.text = JSON.stringify(document, null, 2)
                                    if (index >= 0 && index < (design.screens?.length || 0))
                                        screens.currentIndex = index
                                }

                                function createDesign()
                                {
                                    editDesign(document => {
                                    if (!document[module]) document[module] = {
                                        active: 0, screens: []
                                    }
                                    const list = document[module].screens
                                    list.push({name: "Screen " + (list.length + 1), background: "#080808", widgets: []})
                                })
                                screens.currentIndex = design.screens.length - 1
                            }

                            function editWidget(index, fields)
                            {
                                if (!screen.widgets?.[index]) return
                                editDesign((document, screenIndex) => {
                                const widget = document[module].screens[screenIndex].widgets[index]
                                Object.assign(widget, fields)
                            })
                        }

                        function addWidget(kind, fields)
                        {
                            editDesign((document, screenIndex) => {
                            const screens = document[module].screens
                            const widgets = screens[screenIndex].widgets
                            const used = new Set()
                            for (const row of screens)
                                for (const widget of row.widgets) used.add(widget.id)
                                    let n = 1
                                    while (used.has("widget-" + n)) n++
                                    const widget = {id: "widget-" + n, type: kind, x: 0, y: 0, scale: 1, color: "#b5ff00",
                                        text: kind === "text" ? "LABEL".slice(0, Math.floor(resolution[0] / 6))
                                        : kind === "button" ? "NEXT" : ""}
                                        if (["rect", "line", "ellipse", "bar", "chart", "indicator", "button"].includes(kind))
                                        Object.assign(widget, {width: Math.min(32, resolution[0]), height: Math.min(16, resolution[1])})
                                            if (["metric", "bar", "chart", "indicator", "button"].includes(kind))
                                            {
                                                const match = channels.find(channel => kind !== "button"
                                                || (channel.metric.range[0] === 0 && channel.metric.range[1] === 1))
                                                if (!match) return
                                                widget.source = match.id
                                                if (kind === "button") widget.target = (screenIndex + 1) % screens.length
                                            }
                                            widgets.push(Object.assign(widget, fields || {}))
                                            selected = widgets.length - 1
                                        })
                                    }

                                    Component.onCompleted: readDraft()
                                    ColumnLayout {
                                        Layout.preferredWidth: Math.min(210, studio.width * 0.28)
                                        Layout.fillWidth: false
                                        Layout.fillHeight: true
                                        StudioSelect {
                                            id: panels
                                            Layout.fillWidth: true
                                            model: (bridge.snapshot.model?.hardware?.components || []).map(part => part.profile)
                                            .filter(name => name === "st7735r-adafruit-358" || name === "ssd1306-adafruit-326")
                                        }
                                        StudioSelect {
                                            id: screens
                                            objectName: "displayScreen"
                                            Layout.fillWidth: true
                                            model: studio.design.screens || []
                                            textRole: "name"
                                            onActivated: studio.selected = -1
                                        }
                                        StudioButton {
                                            objectName: "displayAddScreen"
                                            text: "Add screen"
                                            enabled: studio.validDraft && studio.module !== "" && (studio.design.screens?.length || 0) < 4
                                            onClicked: studio.createDesign()
                                        }
                                        StudioSelect { id: kind; objectName: "displayWidgetType"; Layout.fillWidth: true; model: studio.widgetTypes }
                                        StudioButton {
                                            objectName: "displayAddWidget"
                                            text: "Add widget"
                                            enabled: studio.validDraft && screens.currentIndex >= 0 && studio.screen.widgets?.length < 12
                                                && (!["metric", "bar", "chart", "indicator", "button"].includes(kind.currentText)
                                            || studio.channels.some(channel => kind.currentText !== "button"
                                            || (channel.metric.range[0] === 0 && channel.metric.range[1] === 1)))
                                            onClicked: studio.addWidget(kind.currentText)
                                        }
                                        StudioButton {
                                            text: "Import image"
                                            enabled: studio.validDraft && screens.currentIndex >= 0 && studio.screen.widgets?.length < 12
                                            onClicked: imagePicker.open()
                                        }
                                        StudioButton { text: "Generate firmware"; enabled: !editor.dirty; onClicked: bridge.execute("firmware") }
                                        Label { text: "Layers"; color: Design.muted }
                                        ListView {
                                            Layout.fillWidth: true; Layout.fillHeight: true
                                            clip: true
                                            model: studio.screen.widgets || []
                                            delegate: StudioButton {
                                                required property var modelData
                                                required property int index
                                                width: ListView.view.width
                                                text: modelData.text || modelData.type
                                                active: index === studio.selected
                                                onClicked: studio.selected = index
                                            }
                                        }
                                    }
                                    ColumnLayout {
                                        id: canvasColumn
                                        Layout.fillWidth: true
                                        Layout.maximumWidth: Infinity
                                        Layout.fillHeight: true
                                        Item { Layout.fillHeight: true }
                                        Rectangle {
                                            id: panel
                                            Layout.alignment: Qt.AlignHCenter
                                            Layout.preferredWidth: studio.resolution[0] * studio.zoom
                                            Layout.preferredHeight: studio.resolution[1] * studio.zoom
                                            color: studio.screen.background || Design.background
                                            border.color: Design.border
                                            clip: true
                                            Repeater {
                                                model: studio.screen.widgets || []
                                                delegate: Rectangle {
                                                    id: widget
                                                    objectName: "displayCanvasWidget-" + index
                                                    required property var modelData
                                                    required property int index
                                                    readonly property var range: studio.channels.find(channel => channel.id === modelData.source)?.metric.range
                                                        readonly property var history: studio.preview && range
                                                            ? studio.simulation.filter(row => Object.prototype.hasOwnProperty.call(row.inputs, modelData.source))
                                                            .slice(-16).map(row => row.inputs[modelData.source])
                                                            : []
                                                            readonly property var reading: history.length ? history[history.length - 1] : null
                                                                function fraction(value)
                                                                {
                                                                    return Math.max(0, Math.min(1, (value - range[0]) / (range[1] - range[0])))
                                                                }
                                                                x: (modelData.x || 0) * studio.zoom
                                                                y: (modelData.y || 0) * studio.zoom
                                                                width: Math.min(panel.width, (modelData.width || Math.max(12, label.implicitWidth / studio.zoom)) * studio.zoom)
                                                                height: Math.min(panel.height, (modelData.height || Math.max(8, label.implicitHeight / studio.zoom)) * studio.zoom)
                                                                color: modelData.type === "button" || modelData.type === "rect" && modelData.filled
                                                                ? modelData.color || Design.accent : "transparent"
                                                                border.color: mouse.containsMouse || index === studio.selected ? Design.accent: (modelData.color || Design.border))
                                                                border.width: ["text", "metric", "bitmap"].includes(modelData.type) && !mouse.containsMouse ? 0 : 1
                                                                radius: modelData.type === "ellipse" ? Math.min(width, height) / 2 : 0
                                                                clip: true
                                                                Text {
                                                                    id: label
                                                                    anchors.centerIn: parent
                                                                    color: modelData.type === "button" ? Design.background : modelData.color || Design.accent
                                                                    text: (modelData.text || "") + (modelData.type === "metric"
                                                                    ? (Number.isFinite(widget.reading) ? widget.reading.toFixed(modelData.decimals ?? 2) : "?") : "")
                                                                    font.pixelSize: (modelData.font === "compact" ? 7 : 10) * (modelData.scale || 1) * studio.zoom
                                                                    font.bold: modelData.font === "bold"
                                                                }
                                                                Rectangle {
                                                                    anchors.left: parent.left
                                                                    width: modelData.type === "bar" && Number.isFinite(widget.reading)
                                                                    ? parent.width * widget.fraction(widget.reading) : parent.width
                                                                    height: parent.height
                                                                    visible: ["bar", "indicator"].includes(modelData.type) && Number.isFinite(widget.reading)
                                                                    color: modelData.color
                                                                    opacity: modelData.type === "indicator" && widget.reading <= 0 ? 0.3 : 1
                                                                }
                                                                Canvas {
                                                                    id: graph
                                                                    anchors.fill: parent
                                                                    visible: modelData.type === "chart" || modelData.type === "line"
                                                                    onVisibleChanged: requestPaint()
                                                                    Connections {
                                                                        target: widget
                                                                        function onHistoryChanged()
                                                                        { graph.requestPaint() }
                                                                        }
                                                                        onPaint: {
                                                                            const ctx = getContext("2d")
                                                                            ctx.clearRect(0, 0, width, height)
                                                                            ctx.strokeStyle = modelData.color
                                                                            ctx.beginPath()
                                                                            if (modelData.type === "line")
                                                                            {
                                                                                ctx.moveTo(0, 0)
                                                                                ctx.lineTo(width, height)
                                                                            } else {
                                                                            let connected = false
                                                                            widget.history.forEach((value, i) => {
                                                                            if (!Number.isFinite(value)) {
                                                                                 connected = false; return 
                                                                            }
                                                                            const x = width * i / 15
                                                                            const y = height * (1 - widget.fraction(value))
                                                                            if (connected) ctx.lineTo(x, y)
                                                                                else ctx.moveTo(x, y)
                                                                            connected = true
                                                                        })
                                                                    }
                                                                    ctx.stroke()
                                                                }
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
                                                                drag.target: studio.preview || !studio.validDraft ? null : widget
                                                                drag.minimumX: 0; drag.minimumY: 0
                                                                drag.maximumX: Math.max(0, panel.width - widget.width)
                                                                drag.maximumY: Math.max(0, panel.height - widget.height)
                                                                onPressed: studio.selected = widget.index
                                                                onReleased: {
                                                                    if (studio.preview)
                                                                    {
                                                                        if (modelData.type === "button" && modelData.target >= 0
                                                                            && modelData.target < screens.count)
                                                                        screens.currentIndex = modelData.target
                                                                        return
                                                                    }
                                                                    const x = Math.round(widget.x / studio.zoom)
                                                                    const y = Math.round(widget.y / studio.zoom)
                                                                    if (x !== modelData.x || y !== modelData.y) studio.editWidget(widget.index, {
                                                                        x: x, y: y
                                                                    })
                                                                    else {
                                                                        widget.x = Qt.binding(() => (modelData.x || 0) * studio.zoom)
                                                                        widget.y = Qt.binding(() => (modelData.y || 0) * studio.zoom)
                                                                    }
                                                                }
                                                            }
                                                        }
                                                    }
                                                }
                                                StudioButton {
                                                    objectName: "displayPreview"
                                                    Layout.alignment: Qt.AlignHCenter
                                                    text: studio.preview ? "Edit layout" : "Preview controls"
                                                    onClicked: studio.preview = !studio.preview
                                                }
                                                Label {
                                                    Layout.alignment: Qt.AlignHCenter
                                                    visible: studio.preview
                                                    color: Design.muted
                                                    text: studio.simulation.length ? "Scenario simulation" : "No simulation readings"
                                                }
                                                Item { Layout.fillHeight: true }
                                            }
                                            ColumnLayout {
                                                Layout.preferredWidth: Math.min(210, studio.width * 0.28)
                                                Layout.fillWidth: false
                                                Layout.fillHeight: true
                                                StudioSelect {
                                                    Layout.fillWidth: true
                                                    model: ["builtin", "lvgl"]
                                                    enabled: studio.validDraft && screens.currentIndex >= 0
                                                    currentIndex: studio.design.renderer === "lvgl" ? 1 : 0
                                                    onActivated: studio.editDesign(document => {
                                                    const design = document[studio.module]
                                                    design.renderer = currentText
                                                    if (currentText === "builtin") {
                                                         delete design.theme; delete design.resolution 
                                                    }
                                                })
                                            }
                                            RowLayout {
                                                visible: studio.design.renderer === "lvgl"
                                                TextField {
                                                    Layout.preferredWidth: 45; text: String(studio.resolution[0]); Accessible.name: "Display width"
                                                    validator: IntValidator { bottom: 16; top: 128 }
                                                    onEditingFinished: if (acceptableInput) studio.editDesign(document => {
                                                    document[studio.module].resolution = [Number(text), studio.resolution[1]]
                                                })
                                            }
                                            TextField {
                                                Layout.preferredWidth: 45; text: String(studio.resolution[1]); Accessible.name: "Display height"
                                                validator: IntValidator { bottom: 16; top: studio.module.startsWith("ssd1306") ? 64 : 160 }
                                                onEditingFinished: if (acceptableInput) studio.editDesign(document => {
                                                document[studio.module].resolution = [studio.resolution[0], Number(text)]
                                            })
                                        }
                                        StudioSelect {
                                            Layout.fillWidth: true; model: ["default", "flat"]
                                            currentIndex: studio.design.theme === "flat" ? 1 : 0
                                            onActivated: studio.editDesign(document => { document[studio.module].theme = currentText })
                                        }
                                    }
                                    RowLayout {
                                        visible: !!studio.selectedWidget && !studio.preview
                                        TextField {
                                            Layout.fillWidth: true; text: studio.selectedWidget?.text || ""; maximumLength: 32
                                            Accessible.name: "Widget text"
                                            onEditingFinished: studio.editWidget(studio.selected, {text: text.toUpperCase()})
                                        }
                                        StudioButton {
                                            text: "Delete"
                                            onClicked: studio.editDesign((document, index) => {
                                            document[studio.module].screens[index].widgets.splice(studio.selected, 1)
                                            studio.selected = -1
                                        })
                                    }
                                }
                                RowLayout {
                                    visible: !!studio.selectedWidget && !studio.preview
                                    TextField {
                                        Layout.preferredWidth: 80
                                        text: studio.selectedWidget?.color || ""
                                        Accessible.name: "Widget color"
                                        validator: RegularExpressionValidator { regularExpression: /#[\da-fA-F]{6}/ }
                                        onEditingFinished: if (acceptableInput) studio.editWidget(studio.selected, {color: text})
                                    }
                                    StudioSelect {
                                        Layout.fillWidth: true; model: ["standard", "compact", "bold"]
                                        visible: ["text", "metric"].includes(studio.selectedWidget?.type)
                                        currentIndex: model.indexOf(studio.selectedWidget?.font || "standard")
                                        onActivated: studio.editWidget(studio.selected, {font: currentText})
                                    }
                                }
                                StudioSelect {
                                    Layout.fillWidth: true
                                    visible: !!studio.selectedWidget?.source && !studio.preview
                                    model: studio.channels.filter(channel => studio.selectedWidget?.type !== "button"
                                    || (channel.metric.range[0] === 0 && channel.metric.range[1] === 1))
                                    textRole: "name"; valueRole: "id"
                                    currentIndex: indexOfValue(studio.selectedWidget?.source || "")
                                    onActivated: studio.editWidget(studio.selected, {source: currentValue})
                                }
                                StudioSelect {
                                    Layout.fillWidth: true
                                    visible: studio.selectedWidget?.type === "button" && !studio.preview
                                    model: studio.design.screens || []
                                    textRole: "name"
                                    currentIndex: studio.selectedWidget?.target ?? -1
                                    Accessible.name: "Button destination screen"
                                    onActivated: studio.editWidget(studio.selected, {target: currentIndex})
                                }
                                EngineeringJsonEditor { bridge: studio.bridge;
                                    id: editor; section: "display"; Layout.fillWidth: true; Layout.fillHeight: true
                                    onTextChanged: studio.readDraft()
                                }
                            }
                            FileDialog {
                                id: imagePicker
                                title: "Import display image"
                                nameFilters: ["Images (*.png *.jpg *.jpeg *.webp)"]
                                onAccepted: {
                                    const image = bridge.displayImage(selectedFile, studio.screen.background || "#080808",
                                    Math.min(64, studio.resolution[0]), Math.min(64, studio.resolution[1]))
                                    if (image.data) studio.addWidget("bitmap", image)
                                        }
                                }
                            }
