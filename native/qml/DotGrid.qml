import QtQuick
Rectangle {
    id: grid
    color: "#080808"
    property color dotColor: "#26301d"
        property int spacing: 24
            Canvas {
                anchors.fill: parent
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    const ctx=getContext("2d");ctx.clearRect(0, 0, width, height);ctx.fillStyle=grid.dotColor
                    for (let y=grid.spacing/2;y<height;y+=grid.spacing) {
                        for (let x=grid.spacing/2;x<width;x+=grid.spacing) {
                            ctx.beginPath();ctx.arc(x, y, 1, 0, Math.PI*2);ctx.fill()
                        }
                    }
                }
            }
        }
