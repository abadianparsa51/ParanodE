import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: studio
    property alias dirty: editor.dirty
    property var current: bridge.results.gps?.stale ? null : bridge.results.gps?.evidence
    property var points: current?.frames || []
    property var fence: bridge.snapshot.model?.gps?.polygon || []
    property string inputError: ""
    function runTest() {
        try {
            const route = JSON.parse(coordinates.text)
            inputError = ""
            bridge.executeTool("gps-fence-test", {points: route})
        } catch (_) { inputError = "Enter a JSON array of latitude and longitude pairs." }
    }

    RowLayout {
        StudioButton { text: "Read GPS"; onClicked: bridge.executeTool("gps-live", {}) }
        StudioButton { text: "Record fix"; onClicked: bridge.executeTool("gps-record", {}) }
        ComboBox { id: source; model: ["gpsd", "firmware"] }
        StudioButton { text: "Load route"; onClicked: bridge.executeTool("gps-replay", {source: source.currentText}) }
    }
    RowLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        EngineeringJsonEditor { id: editor; section: "gps"; Layout.fillHeight: true; Layout.preferredWidth: 220 }
        Rectangle {
            Layout.fillWidth: true
            Layout.fillHeight: true
            color: Design.background
            border.color: Design.border
            Canvas {
                id: map
                anchors.fill: parent
                anchors.margins: 12
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                Connections {
                    target: studio
                    function onPointsChanged() {
                        seek.value = 0
                        map.requestPaint()
                    }
                    function onFenceChanged() { map.requestPaint() }
                }
                onPaint: {
                    const ctx = getContext("2d")
                    ctx.clearRect(0, 0, width, height)
                    const route = studio.points
                    const points = route.filter(row => row.segment !== null).map(row => [row.latitude, row.longitude])
                    const fence = studio.fence
                    const all = points.concat(fence)
                    if (!all.length) return
                    const origin = all[0][1]
                    const latOrigin = all[0][0]
                    const longitude = lon => ((lon - origin + 540) % 360) - 180
                    const factor = Math.max(0.01, Math.cos(latOrigin * Math.PI / 180))
                    const xValues = all.map(p => longitude(p[1]) * factor)
                    const yValues = all.map(p => p[0])
                    const minX = Math.min(...xValues), minY = Math.min(...yValues)
                    const dx = Math.max(0.00001, Math.max(...xValues) - minX)
                    const dy = Math.max(0.00001, Math.max(...yValues) - minY)
                    const scale = Math.min((width - 20) / dx, (height - 20) / dy)
                    const x = lon => 10 + (longitude(lon) * factor - minX) * scale
                    const y = lat => height - 10 - (lat - minY) * scale
                    if (fence.length) {
                        ctx.beginPath()
                        ctx.moveTo(x(fence[0][1]), y(fence[0][0]))
                        for (const p of fence.slice(1)) ctx.lineTo(x(p[1]), y(p[0]))
                        ctx.closePath()
                        ctx.fillStyle = "#253611"; ctx.fill()
                        ctx.strokeStyle = Design.muted; ctx.stroke()
                    }
                    ctx.beginPath()
                    let segment = null
                    for (let i = 0; i <= seek.value && i < route.length; i++) {
                        const row = route[i]
                        if (row.segment === null) { segment = null; continue }
                        if (segment !== row.segment) ctx.moveTo(x(row.longitude), y(row.latitude))
                        else ctx.lineTo(x(row.longitude), y(row.latitude))
                        segment = row.segment
                    }
                    ctx.lineWidth = 2; ctx.strokeStyle = Design.accent; ctx.stroke()
                    const current = route[Math.floor(seek.value)]
                    if (current && current.segment !== null) {
                        ctx.beginPath(); ctx.arc(x(current.longitude), y(current.latitude), 4, 0, 2 * Math.PI)
                        ctx.fillStyle = "white"; ctx.fill()
                    }
                }
            }
        }
    }
    RowLayout {
        StudioButton {
            text: playback.running ? "Pause" : "Play"
            enabled: studio.points.length > 1
            onClicked: {
                if (playback.running) playback.stop()
                else { if (seek.value >= seek.to) seek.value = 0; playback.start() }
            }
        }
        Slider {
            id: seek
            from: 0; to: Math.max(0, studio.points.length - 1); stepSize: 1
            Layout.fillWidth: true; onValueChanged: map.requestPaint()
        }
        Label {
            color: Design.muted
            text: {
                const frame = studio.points[seek.value]
                return frame ? (frame.elapsed / 1000).toFixed(1) + " s"
                    + (frame.entered ? " · Entered" : frame.exited ? " · Exited" : "")
                    : ""
            }
        }
        Timer {
            id: playback
            repeat: true
            interval: {
                const current = studio.points[seek.value], next = studio.points[seek.value + 1]
                return current && next ? Math.max(1, next.elapsed - current.elapsed) : 1000
            }
            onTriggered: { if (seek.value >= seek.to) stop(); else seek.value++ }
        }
    }
    RowLayout {
        TextField { id: coordinates; Layout.fillWidth: true; placeholderText: "[[latitude, longitude], …]" }
        StudioButton { text: "Simulate fence"; onClicked: studio.runTest() }
    }
    Label {
        Layout.fillWidth: true; wrapMode: Text.Wrap
        color: Design.muted
        text: studio.inputError || (studio.current?.observation ? JSON.stringify(studio.current.observation)
            : studio.current?.mode || "")
    }
}
