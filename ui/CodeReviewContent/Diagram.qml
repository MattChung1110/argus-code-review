import QtQuick
import QtQuick.Controls
import CodeReview

// 平面的方塊圖:方塊排在格子上,箭頭連接方塊。系統架構圖與檢測流程圖都用它畫。
//   nodes:[{ id, col, row, span(佔幾欄,預設 1), title, lines: [..], tone }]
//   edges:[{ from, to, label, dashed }]
// 同一列的方塊用水平的箭頭相連,同一欄的用垂直的;其他的先垂直走到兩列中間、再水平、再垂直。
Item {
    id: diagram

    property var nodes: []
    property var edges: []
    property int cols: 4
    property int rows: 3
    property int gapX: 44
    property int gapY: 46
    // 字依方塊寬度折行(第 37 代,系統架構圖用):方塊夠高時每一行都看得完;
    // 不折行時(檢測流程圖,方塊很窄)照舊用 … 收起來。兩種都可以滑過方塊看完整內容
    property bool wrapText: false

    readonly property real cellWidth: (width - gapX * (cols - 1)) / cols
    readonly property real cellHeight: (height - gapY * (rows - 1)) / rows

    function box(id) {
        for (var i = 0; i < nodes.length; i++)
            if (nodes[i].id === id) {
                var n = nodes[i], span = n.span || 1
                return { "x": n.col * (cellWidth + gapX), "y": n.row * (cellHeight + gapY),
                         "w": cellWidth * span + gapX * (span - 1), "h": cellHeight, "col": n.col, "row": n.row }
            }
        return null
    }

    onNodesChanged: lines.requestPaint()
    onEdgesChanged: lines.requestPaint()
    onWidthChanged: lines.requestPaint()
    onHeightChanged: lines.requestPaint()

    Canvas {
        id: lines
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.lineWidth = 1.5
            ctx.font = "11px 'Segoe UI'"
            for (var i = 0; i < diagram.edges.length; i++) {
                var e = diagram.edges[i], a = diagram.box(e.from), b = diagram.box(e.to)
                if (!a || !b) continue
                var pts
                if (a.row === b.row) {
                    var right = b.x > a.x
                    pts = [[right ? a.x + a.w : a.x, a.y + a.h / 2], [right ? b.x : b.x + b.w, b.y + b.h / 2]]
                } else if (Math.abs((a.x + a.w / 2) - (b.x + b.w / 2)) < 4) {
                    var down = b.y > a.y
                    pts = [[a.x + a.w / 2, down ? a.y + a.h : a.y], [b.x + b.w / 2, down ? b.y : b.y + b.h]]
                } else {
                    var below = b.y > a.y
                    var fromY = below ? a.y + a.h : a.y, toY = below ? b.y : b.y + b.h
                    var midY = below ? a.y + a.h + (b.y - a.y - a.h) / 2 : b.y + b.h + (a.y - b.y - b.h) / 2
                    var ax = a.x + a.w / 2 + (e.shift || 0), bx = b.x + b.w / 2 + (e.shiftTo || 0)
                    pts = [[ax, fromY], [ax, midY], [bx, midY], [bx, toY]]
                }
                ctx.strokeStyle = Constants.alpha(Constants.primary, e.dashed ? 0.5 : 0.75)
                ctx.fillStyle = ctx.strokeStyle
                ctx.setLineDash(e.dashed ? [5, 4] : [])
                ctx.beginPath()
                ctx.moveTo(pts[0][0], pts[0][1])
                for (var k = 1; k < pts.length; k++) ctx.lineTo(pts[k][0], pts[k][1])
                ctx.stroke()
                ctx.setLineDash([])
                // 箭頭
                var p1 = pts[pts.length - 2], p2 = pts[pts.length - 1]
                var angle = Math.atan2(p2[1] - p1[1], p2[0] - p1[0])
                ctx.beginPath()
                ctx.moveTo(p2[0], p2[1])
                ctx.lineTo(p2[0] - 9 * Math.cos(angle - 0.42), p2[1] - 9 * Math.sin(angle - 0.42))
                ctx.lineTo(p2[0] - 9 * Math.cos(angle + 0.42), p2[1] - 9 * Math.sin(angle + 0.42))
                ctx.closePath()
                ctx.fill()
                if (e.label) {
                    var mid = pts.length === 2 ? [(pts[0][0] + pts[1][0]) / 2, (pts[0][1] + pts[1][1]) / 2]
                                               : [(pts[1][0] + pts[2][0]) / 2, pts[1][1]]
                    var w = ctx.measureText(e.label).width + 12
                    ctx.fillStyle = Constants.card
                    ctx.fillRect(mid[0] - w / 2, mid[1] - 9, w, 18)
                    ctx.fillStyle = Constants.inkMuted
                    ctx.textAlign = "center"
                    ctx.textBaseline = "middle"
                    ctx.fillText(e.label, mid[0], mid[1])
                }
            }
        }
    }

    Repeater {
        model: diagram.nodes
        delegate: Rectangle {
            id: node
            required property var modelData
            readonly property int span: modelData.span || 1
            readonly property color tone: modelData.tone || Constants.primary
            x: modelData.col * (diagram.cellWidth + diagram.gapX)
            y: modelData.row * (diagram.cellHeight + diagram.gapY)
            width: diagram.cellWidth * span + diagram.gapX * (span - 1)
            height: diagram.cellHeight
            radius: Constants.radius
            color: Constants.tint(tone, 0.08)
            border.width: 1
            border.color: Constants.tint(tone, modelData.outside ? 0.35 : 0.6)
            Rectangle { visible: !node.modelData.outside; width: 3; y: 10; height: parent.height - 20; radius: 2; color: node.tone }
            Column {
                id: words
                x: 14
                y: diagram.wrapText ? Math.max(6, (parent.height - height) / 2) : (parent.height - height) / 2
                width: parent.width - (diagram.wrapText ? 22 : 24)
                spacing: diagram.wrapText ? 4 : 3
                readonly property real room: node.height - 12
                Txt {
                    objectName: "diagramTitle"
                    width: parent.width
                    wrapMode: diagram.wrapText ? Text.Wrap : Text.NoWrap
                    elide: diagram.wrapText ? Text.ElideNone : Text.ElideRight
                    text: node.modelData.title
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                    color: node.tone
                }
                Repeater {
                    model: node.modelData.lines || []
                    delegate: Txt {
                        required property string modelData
                        objectName: "diagramLine"
                        width: parent.width
                        wrapMode: diagram.wrapText ? Text.Wrap : Text.NoWrap
                        elide: diagram.wrapText ? Text.ElideNone : Text.ElideRight
                        lineHeight: diagram.wrapText ? 1.05 : 1
                        text: modelData
                        font.pixelSize: 11
                        color: Constants.inkMuted
                    }
                }
            }
            clip: diagram.wrapText && words.height > words.room
            HoverHandler { id: nodeHover }
            ToolTip.visible: nodeHover.hovered
            ToolTip.text: [node.modelData.title].concat(node.modelData.lines || []).join("\n")
        }
    }
}
