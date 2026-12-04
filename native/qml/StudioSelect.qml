import QtQuick
import QtQuick.Controls.Basic

ComboBox {
    id: control
    font.family:Design.fontFamily
    font.pixelSize:11
    implicitHeight:36
    leftPadding:10
    rightPadding:25

    background:Rectangle {
        color:"#1a1e17"
        radius:5
        border.color:control.activeFocus ? Design.accent : "#363e2e"
    }
    contentItem:Text {
        text:control.displayText
        color:"white"
        font:control.font
        verticalAlignment:Text.AlignVCenter
        elide:Text.ElideRight
    }
    indicator:Text {
        x:control.width-width-9
        anchors.verticalCenter:parent.verticalCenter
        text:"⌄"
        color:"white"
        font.pixelSize:14
    }
    delegate:ItemDelegate {
        required property int index
        width:control.width
        text:control.textAt(index)
        highlighted:control.highlightedIndex === index
        contentItem:Text {
            text:parent.text
            color:parent.highlighted ? Design.accent : "white"
            font:control.font
            verticalAlignment:Text.AlignVCenter
        }
        background:Rectangle { color:parent.highlighted ? "#273719" : Design.panel }
    }
}
