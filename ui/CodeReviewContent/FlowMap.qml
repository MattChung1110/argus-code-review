import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 資料流向圖(2D):由左到右是 來源 → 處理的檔案 → 資料表 → 出口。
// 點一個節點,只留下和它有關的線;右邊列出它的資料從哪來、往哪去。滾輪縮放,拖曳移動。
Item {
    id: map

    readonly property var graph: Backend.flowGraph
    readonly property var nodes: graph.nodes || []
    readonly property var edges: graph.edges || []
    readonly property string chosen: Backend.flowNode.id || ""
    property bool onlyTainted: false            // 只看未驗證的資料流:其他的方塊與線淡掉(第 5 代)
    onOnlyTaintedChanged: wires.requestPaint()
    property real zoom: 1
    readonly property int boxW: 150
    readonly property int boxH: 50
    readonly property int gapX: 60
    readonly property int rowH: 66
    readonly property int topPad: 54
    readonly property int tallest: graph.rows || 0

    function tone(kind) {
        return kind === "source" ? Constants.primary : kind === "table" ? Constants.ok
             : kind === "sink" ? Constants.high : Constants.nodeClean
    }
    function edgeTone(edge) {
        return edge.tainted ? Constants.critical : edge.kind === "read" ? Constants.ok : edge.kind === "write" ? Constants.medium
             : edge.kind === "input" ? Constants.primary : edge.kind === "output" ? Constants.high : Constants.inkFaint
    }
    function nodeX(node) { return 30 + node.column * (boxW + gapX) }
    function nodeY(node) {
        var column = graph.columns ? graph.columns[node.column] : undefined     // 圖在更新時,欄可能暫時對不上
        var count = column ? column.count : 0
        return topPad + (tallest - count) * rowH / 2 + node.row * rowH
    }
    function related(index) {
        if (chosen === "")
            return true
        if (nodes[index].id === chosen)
            return true
        for (var i = 0; i < edges.length; i++)
            if ((edges[i].from === chosen && edges[i].b === index) || (edges[i].to === chosen && edges[i].a === index))
                return true
        return false
    }

    // 只建立看得到的函式方塊(加一圈邊)(第 2 代,P24):大專案的資料流圖有上千個方塊,全部建立很吃記憶體
    function inView(x, y, w, h) {
        var left = view.contentX / zoom - 200, top = view.contentY / zoom - 200
        var right = (view.contentX + view.width) / zoom + 200, bottom = (view.contentY + view.height) / zoom + 200
        return x + w >= left && x <= right && y + h >= top && y <= bottom
    }

    function fit() {
        var wide = 60 + (graph.columns || []).length * (boxW + gapX) - gapX + 20
        var tall = topPad + tallest * rowH + 40
        zoom = Math.max(0.72, Math.min(1.15, Math.min(width / Math.max(wide, 1), height / Math.max(tall, 1))))
    }
    onGraphChanged: fit()
    onWidthChanged: fit()
    Component.onCompleted: fit()
    onEdgesChanged: wires.requestPaint()
    onChosenChanged: wires.requestPaint()

    Txt {
        anchors.centerIn: parent
        visible: map.nodes.length === 0
        muted: true
        text: qsTr("這個專案沒有找到讀寫外部資料或資料表的函式。")
    }

    Flickable {
        id: view
        anchors.fill: parent
        clip: true
        contentWidth: Math.max(width, (60 + map.graph.columns.length * (map.boxW + map.gapX)) * map.zoom)
        contentHeight: Math.max(height, (map.topPad + map.tallest * map.rowH + 70) * map.zoom)
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ScrollBar.horizontal: ScrollBar {}

        WheelHandler {
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: function (event) {
                var before = map.zoom
                map.zoom = Math.max(0.4, Math.min(2.2, map.zoom * (event.angleDelta.y > 0 ? 1.1 : 1 / 1.1)))
                var k = map.zoom / before
                view.contentX = Math.max(0, (view.contentX + event.x) * k - event.x)
                view.contentY = Math.max(0, (view.contentY + event.y) * k - event.y)
            }
        }
        TapHandler { onTapped: Backend.selectFlowNode("") }

        Item {
            id: sheet
            width: 60 + map.graph.columns.length * (map.boxW + map.gapX)
            height: map.topPad + map.tallest * map.rowH + 70
            scale: map.zoom
            transformOrigin: Item.TopLeft

            Repeater {
                model: map.graph.columns || []
                delegate: Txt {
                    required property var modelData
                    required property int index
                    x: 30 + index * (map.boxW + map.gapX)
                    y: 14
                    width: map.boxW + map.gapX - 12          // 字比較長的語言:用 … 收起來,不疊到下一欄
                    elide: Text.ElideRight
                    text: Constants.tx(modelData.title) + "  " + modelData.count
                    font.pixelSize: Constants.sizeSmall
                    font.weight: Font.DemiBold
                    color: Constants.primary
                }
            }

            Canvas {
                id: wires
                // 只畫看得到的那一塊(加一點邊),不是整張圖
                x: Math.max(0, view.contentX / map.zoom - 40)
                y: Math.max(0, view.contentY / map.zoom - 40)
                width: Math.min(sheet.width - x, view.width / map.zoom + 80)
                height: Math.min(sheet.height - y, view.height / map.zoom + 80)
                onXChanged: requestPaint()
                onYChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    ctx.translate(-x, -y)
                    for (var pass = 0; pass < 2; pass++) {
                        for (var i = 0; i < map.edges.length; i++) {
                            var e = map.edges[i], a = map.nodes[e.a], b = map.nodes[e.b]
                            var lit = (map.chosen === "" || e.from === map.chosen || e.to === map.chosen)
                                      && (!map.onlyTainted || e.tainted)
                            if ((pass === 1) !== (lit && map.chosen !== ""))
                                continue
                            var forward = b.column >= a.column
                            var x1 = map.nodeX(a) + (forward ? map.boxW : 0), y1 = map.nodeY(a) + map.boxH / 2
                            var x2 = map.nodeX(b) + (forward ? 0 : map.boxW), y2 = map.nodeY(b) + map.boxH / 2
                            if (a.column === b.column) {
                                x1 = map.nodeX(a) + map.boxW; x2 = map.nodeX(b) + map.boxW
                            }
                            var bend = a.column === b.column ? 60 : Math.max(50, Math.abs(x2 - x1) * 0.45) * (forward ? 1 : -1)
                            ctx.beginPath()
                            ctx.moveTo(x1, y1)
                            ctx.bezierCurveTo(x1 + bend, y1, a.column === b.column ? x2 + bend : x2 - bend, y2, x2, y2)
                            ctx.strokeStyle = map.edgeTone(e)
                            ctx.globalAlpha = lit ? (map.chosen === "" ? 0.55 : 1) : 0.08
                            ctx.lineWidth = e.tainted ? 2.2 : Math.min(3, 1 + e.count * 0.25)
                            ctx.stroke()
                            // 箭頭
                            var dir = a.column === b.column ? -1 : (forward ? 1 : -1)
                            ctx.beginPath()
                            ctx.moveTo(x2, y2)
                            ctx.lineTo(x2 - 8 * dir, y2 - 4)
                            ctx.lineTo(x2 - 8 * dir, y2 + 4)
                            ctx.closePath()
                            ctx.fillStyle = map.edgeTone(e)
                            ctx.fill()
                        }
                    }
                }
            }

            Repeater {
                model: stagedBoxes.model
                // 方塊(可以點、可以 Tab)一直都在;看不到的只是不畫外框與文字(和架構圖同一個做法)。
                // 第 2 代原本把整個可以點的方塊放進 Loader,捲動時會刪掉正被滑鼠按住或停在上面的方塊,Qt 有機會崩潰
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: box.modelData.label
                    id: box
                    required property int i
                    readonly property int index: i
                    readonly property var modelData: map.nodes[i] || ({ "id": "", "kind": "", "col": 0, "row": 0 })
                    readonly property bool mine: map.chosen === modelData.id
                    readonly property color hue: modelData.tainted && modelData.kind !== "table" ? Constants.critical : map.tone(modelData.kind)
                    readonly property bool shown: map.inView(x, y, width, height) || mine || hovered || pressed || activeFocus
                    x: map.nodeX(modelData)
                    y: map.nodeY(modelData)
                    width: map.boxW
                    height: map.boxH
                    opacity: map.onlyTainted && !modelData.tainted ? 0.12 : map.related(index) ? 1 : 0.25
                    hoverEnabled: true
                    onClicked: Backend.selectFlowNode(modelData.id)
                    background: Loader {
                      active: box.shown
                      sourceComponent: Rectangle {
                        radius: box.modelData.kind === "module" ? Constants.radius : box.modelData.kind === "table" ? 2 : height / 2
                        color: box.mine ? Constants.tint(box.hue, 0.22) : box.hovered ? Constants.hover : Constants.raised
                        border.width: box.mine || box.visualFocus ? 2 : 1
                        border.color: box.mine ? box.hue : Constants.tint(box.hue, 0.5)
                        Rectangle {
                            visible: box.modelData.kind === "table"
                            width: parent.width; height: 4
                            color: box.hue
                        }
                      }
                    }
                    contentItem: Loader {
                      active: box.shown
                      sourceComponent: Item {
                        Txt {
                            x: 14; y: 7
                            width: parent.width - 28
                            elide: Text.ElideMiddle
                            text: box.modelData.kind === "source" || box.modelData.kind === "sink" ? Constants.tx(box.modelData.label) : box.modelData.label
                            font.family: box.modelData.kind === "module" || box.modelData.kind === "table" ? Constants.codeFamily : Constants.textFamily
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                        }
                        Txt {
                            x: 14; y: 27
                            width: parent.width - 28
                            elide: Text.ElideRight
                            color: Constants.inkFaint
                            font.pixelSize: 11
                            text: box.modelData.kind === "module" ? qsTr("%1 個函式讀寫資料").arg(box.modelData.count) + (box.modelData.tainted ? qsTr(",有未驗證的輸入") : "")
                                : box.modelData.kind === "table" ? qsTr("%1 個欄位").arg(box.modelData.fields || 0) + (box.modelData.count === 0 ? qsTr(",沒有找到讀寫它的函式") : qsTr(",%1 個函式讀寫").arg(box.modelData.count))
                                : qsTr("%1 處").arg(box.modelData.count) + (box.modelData.tainted ? qsTr(",有未驗證的資料") : "")
                        }
                      }
                    }
                }
            }
        }
    }

    Staged {
        id: stagedBoxes
        source: map.visible ? map.nodes : []
        batch: 30
    }
    LoadingVeil {
        busy: stagedBoxes.busy
        progress: stagedBoxes.progress
        text: qsTr("正在畫出資料流…")
    }
}
