import QtQuick
Rectangle {
 color: "#080808"
 Canvas {
  anchors.fill: parent
  onWidthChanged: requestPaint()
  onHeightChanged: requestPaint()
  onPaint: {
   const ctx=getContext("2d");ctx.clearRect(0,0,width,height);ctx.fillStyle="#26301d"
   for(let y=12;y<height;y+=24) for(let x=12;x<width;x+=24) {ctx.beginPath();ctx.arc(x,y,1,0,Math.PI*2);ctx.fill()}
  }
 }
}
