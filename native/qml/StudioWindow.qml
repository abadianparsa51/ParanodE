import QtQuick

Rectangle {
    id: studio
    property string title: ""
    property string subtitle: ""
    property string studioId: ""
    property bool minimized: false
    property bool maximized: false
    property real contentMargin: 12
    property rect normalBounds: Qt.rect(20, 20, 620, 480)
    property rect placement: normalBounds
    property bool placementEdited: false
    default property alias content: body.data
    signal moved(real px, real py)
    signal activated()
    signal layoutChanged()
    signal closeRequested()

    function place(bounds) {
        placement = bounds
        placementEdited = true
    }

    x: maximized && !minimized ? 0 : Math.max(0, Math.min(placement.x, parent.width - width))
    y: maximized && !minimized ? 0 : Math.max(0, Math.min(placement.y, parent.height - bar.height))
    width: maximized && !minimized ? parent.width : Math.min(parent.width, placement.width)
    height: minimized ? bar.height : Math.min(maximized ? parent.height : placement.height, parent.height - y)
    color: Design.panel
    border.color: "#48513b"
    radius: 8
    clip: true

    Item {
        id: bar
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 1 }
        height: 39

        Rectangle { anchors.fill: parent; color: "#1a1e17" }
        Rectangle { anchors { left: parent.left; right: parent.right; bottom: parent.bottom }
        height: 1; color: "#343b2d" }
        Row {
            anchors { left: parent.left; leftMargin: 12; verticalCenter: parent.verticalCenter }
            spacing: 12
            Text { text: studio.title; color: "white"; font.family: Design.fontFamily; font.pixelSize: 12; font.bold: true }
            Text { text: studio.subtitle; color: Design.muted; font.family: Design.fontFamily; font.pixelSize: 10 }
        }
        MouseArea {
            anchors { fill: parent; rightMargin: controls.width }
            cursorShape: studio.maximized ? Qt.ArrowCursor : Qt.SizeAllCursor
            property point origin
            property rect bounds
            property bool movedWindow
            onPressed: mouse => {
                studio.activated()
                origin = mapToItem(studio.parent, mouse.x, mouse.y)
                bounds = Qt.rect(studio.x, studio.y, studio.width, studio.placement.height)
                movedWindow = false
            }
            onPositionChanged: mouse => {
                if (!pressed || studio.maximized) return
                const point = mapToItem(studio.parent, mouse.x, mouse.y)
                if (!movedWindow && Math.abs(point.x - origin.x) + Math.abs(point.y - origin.y) < 5) return
                movedWindow = true
                studio.place(Qt.rect(
                    Math.max(0, Math.min(studio.parent.width - studio.width, bounds.x + point.x - origin.x)),
                    Math.max(0, Math.min(studio.parent.height - bar.height, bounds.y + point.y - origin.y)),
                    bounds.width, bounds.height))
            }
            onReleased: {
                if (movedWindow) {
                    studio.moved(studio.x, studio.y)
                    studio.layoutChanged()
                }
            }
            onDoubleClicked: {
                studio.minimized = false
                studio.maximized = !studio.maximized
                studio.layoutChanged()
            }
        }
        Row {
            id: controls
            anchors { right: parent.right; rightMargin: 6; verticalCenter: parent.verticalCenter }
            StudioButton {
                objectName: studio.studioId + "-minimize"; text: "−"; width: 40; height: 28; flat: true
                onClicked: { studio.activated(); studio.minimized = !studio.minimized; studio.layoutChanged() }
            }
            StudioButton {
                objectName: studio.studioId + "-maximize"; text: studio.maximized ? "❐" : "▫"; width: 40; height: 28; flat: true
                onClicked: { studio.activated(); studio.minimized = false; studio.maximized = !studio.maximized; studio.layoutChanged() }
            }
            StudioButton {
                objectName: studio.studioId + "-close"; text: "×"; width: 40; height: 28; flat: true
                onClicked: studio.closeRequested()
            }
        }
    }

    Item {
        id: body
        anchors { top: bar.bottom; bottom: parent.bottom; left: parent.left; right: parent.right; margins: studio.contentMargin }
        visible: !studio.minimized
    }

    TapHandler { onTapped: studio.activated() }

    MouseArea {
        anchors { right: parent.right; bottom: parent.bottom }
        width: 12; height: 12
        visible: !studio.minimized && !studio.maximized
        cursorShape: Qt.SizeFDiagCursor
        property rect start
        property point origin
        onPressed: mouse => {
            studio.activated()
            start = Qt.rect(studio.x, studio.y, studio.width, studio.height)
            origin = mapToItem(studio.parent, mouse.x, mouse.y)
        }
        onPositionChanged: mouse => {
            if (!pressed) return
            const point = mapToItem(studio.parent, mouse.x, mouse.y)
            studio.place(Qt.rect(start.x, start.y,
                Math.min(studio.parent.width - start.x, Math.max(360, start.width + point.x - origin.x)),
                Math.min(studio.parent.height - start.y, Math.max(220, start.height + point.y - origin.y))))
        }
        onReleased: studio.layoutChanged()
    }
}
