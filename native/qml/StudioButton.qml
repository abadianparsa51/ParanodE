import QtQuick

Rectangle {
    id: control
    property string text: ""
    property color textColor: "white"
    property bool flat: false
    property bool outlined: false
    property bool active: false
    signal clicked()
    property alias containsPointer: hover.containsMouse
    implicitWidth: label.implicitWidth + 18
    implicitHeight: 34
    activeFocusOnTab: enabled
    opacity: enabled ? 1 : 0.55
    color: outlined && !hover.containsMouse ? "transparent" : active ? "#253019" : flat && !hover.containsMouse ? "transparent" : "#1a1e17"
    border.color: active || activeFocus || hover.containsMouse ? Design.accent : flat ? "transparent" : "#363e2e"
    radius: 5

    Text {
        id: label
        anchors.centerIn: parent
        text: control.text
        width: Math.min(implicitWidth, control.width - 6)
        elide: Text.ElideRight
        color: control.active || hover.containsMouse ? Design.accent : control.textColor
        font.family: Design.fontFamily
        font.pixelSize: control.outlined ? 16 : 12
    }
    MouseArea {
        id: hover
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: control.clicked()
    }
    Keys.onSpacePressed: clicked()
    Keys.onReturnPressed: clicked()
}
