import QtQuick

Rectangle {
    id: graph
    required property var editor
    readonly property var blocks: editor.graphBlocks
    property var offsets: ({})
    color: "#0c0e09"
    clip: true
    onBlocksChanged: links.requestPaint()
    onOffsetsChanged: links.requestPaint()
    onWidthChanged: links.requestPaint()
    onHeightChanged: links.requestPaint()

    function key(block) {
        return JSON.stringify([editor.projectId, editor.rule?.uid || editor.selectedRule, block])
    }
    function position(block, index) {
        const saved = offsets[key(block)]
        const locations = {TIMER:[0.054,0.068], WHERE:[0.024,0.662], THEN:[0.205,0.670],
                           RELEASE_WHERE:[0.277,0.321], RELEASE:[0.713,0.255],
                           ACTION_DELAY:[0.774,0.662], EVENT:[0.76,0.08]}
        const origin = saved || locations[block] || [0.07 + (index % 5)*0.20, 0.73 + Math.floor(index / 5)*0.12]
        return Qt.point(origin[0]*Math.max(0,width-165), origin[1]*Math.max(0,height-125))
    }

    Canvas {
        id: links
        anchors.fill: parent
        onPaint: {
            const ctx = getContext("2d")
            ctx.reset()
            ctx.fillStyle = "#2f312b"
            for (let x = 9; x < width; x += 20)
                for (let y = 9; y < height; y += 20)
                    ctx.fillRect(x,y,2,2)

            const chains = [
                ["TIMER","WHERE",20,130], ["TIMER","THEN",20,130],
                ["EVENT","WHERE",150,20], ["WHERE","THEN",150,20],
                ["THEN","RELEASE",150,20], ["RELEASE_WHERE","RELEASE",150,20],
                ["THEN","ACTION_DELAY",150,20], ["TRANSITION","STATE",150,20]
            ]
            ctx.strokeStyle = Design.accent
            ctx.lineWidth = 2.5
            for (const [source, target, fromPort, toPort] of chains) {
                if (!graph.blocks.includes(source) || !graph.blocks.includes(target)) continue
                const a = graph.position(source,graph.blocks.indexOf(source))
                const b = graph.position(target,graph.blocks.indexOf(target))
                const start = a.x + fromPort, end = b.x + toPort
                const bend = Math.max(25, Math.abs(end-start)*0.20)
                const backward = source === "TIMER"
                ctx.beginPath()
                ctx.moveTo(start,a.y+110)
                ctx.bezierCurveTo(start+(backward ? -bend : bend),a.y+110,end-bend,b.y+110,end,b.y+110)
                ctx.stroke()
            }
        }
    }

    Text {
        x:20; y:20; text:"VISUAL SCENARIO / SHARED PROJECT"
        color:Design.muted; font.family:Design.fontFamily; font.pixelSize:10; font.letterSpacing:2
    }

    Repeater {
        model: graph.blocks
        Rectangle {
            id: node
            required property string modelData
            required property int index
            readonly property point position: graph.position(modelData,index)
            readonly property bool active: ["TIMER","WHERE","THEN","ACTION_DELAY"].includes(modelData)
                && !!graph.editor.lastSample?.active_rules?.includes(graph.editor.selectedRule + 1)
            readonly property bool selected: graph.editor.inspecting && graph.editor.selectedBlock === graph.editor.inspectorBlock(modelData)
            objectName: "scenarioNode" + modelData
            x:position.x; y:position.y; width:165; height:125
            color:"#1b2117"; border.color:selected || active ? Design.accent : "#4a6330"; radius:6; clip:true

            Rectangle {
                x:1; y:1; width:parent.width-2; height:40; color:"#28391a"
                Text {
                    anchors { left:parent.left; leftMargin:12; verticalCenter:parent.verticalCenter }
                    text:node.modelData === "ACTION_DELAY" ? "TIMER" : node.modelData === "RELEASE_WHERE" ? "WHERE" : node.modelData; color:Design.accent; font.family:Design.fontFamily; font.pixelSize:12; font.bold:true
                }
            }
            Text {
                x:13; y:53; width:parent.width-26
                text:graph.editor.summary(node.modelData)
                elide:Text.ElideRight; color:Design.muted; font.family:Design.fontFamily; font.pixelSize:11
            }
            Text {
                x:13; y:80; text:graph.editor.rule?.enabled === false ? "DISABLED" : node.active ? "ACTIVE" : node.selected ? "SELECTED" : ""
                color:Design.accent; font.family:Design.fontFamily; font.pixelSize:10
            }
            Repeater {
                model:[{x:10, label:"○"}, {x:137, label:"•"}]
                Rectangle {
                    required property var modelData
                    x:modelData.x; y:100; width:20; height:18
                    color:"#131810"; border.color:"#536740"; radius:5
                    Text { anchors.centerIn:parent; text:parent.modelData.label; color:Design.accent; font.pixelSize:14 }
                }
            }
            MouseArea {
                anchors.fill:parent
                cursorShape:pressed ? Qt.ClosedHandCursor : Qt.OpenHandCursor
                property point offset
                property point origin
                onPressed: mouse => {
                    offset = Qt.point(mouse.x,mouse.y)
                    origin = mapToItem(graph,mouse.x,mouse.y)
                }
                onPositionChanged: mouse => {
                    if (!pressed) return
                    const point = mapToItem(graph,mouse.x,mouse.y)
                    if (Math.abs(point.x-origin.x) + Math.abs(point.y-origin.y) < 6) return
                    const x = Math.max(0, Math.min(1,(point.x-offset.x)/Math.max(1,graph.width-node.width)))
                    const y = Math.max(0, Math.min(1,(point.y-offset.y)/Math.max(1,graph.height-node.height)))
                    graph.offsets = Object.assign({},graph.offsets,{[graph.key(node.modelData)]:[x,y]})
                }
                onReleased:graph.editor.select(node.modelData)
            }
        }
    }

    Rectangle {
        anchors { left:parent.left; bottom:parent.bottom; margins:20 }
        width:Math.min(parent.width-40,600); height:40
        color:"#182013"; border.color:"#39462e"; visible:width>0
        Text {
            anchors { fill:parent; margins:12 }
            text:graph.editor.notice
            verticalAlignment:Text.AlignVCenter; elide:Text.ElideRight
            color:Design.accent; font.family:Design.fontFamily; font.pixelSize:10
        }
    }
}
