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
    readonly property int boxH: 56
    readonly property int subGap: 20               // 同一欄折成的小欄之間
    readonly property int colGap: 44               // 兩欄之間再多空一點(加起來 64),線才有地方彎
    readonly property int rowH: 72
    // 字在螢幕上至少多大(第 37 代):圖縮到 0.6 倍時,13 像素的字只剩 8 像素,看不清楚。
    // 方塊裡的字反過來放大 1/zoom 倍,螢幕上至少 titleMin / noteMin 像素;放不下兩行時只留名稱(說明在滑過的提示裡)
    readonly property real titleMin: 12
    readonly property real noteMin: 11
    readonly property real titlePx: Math.min(30, Math.max(Constants.sizeSmall, Math.ceil(titleMin / zoom)))      // 字級是整數:進位
    readonly property real notePx: Math.max(11, Math.ceil(noteMin / zoom))
    readonly property bool showNote: (titlePx + notePx) * 1.3 + 12 <= boxH
    readonly property int topPad: 64
    readonly property int tallest: graph.rows || 0
    // 一欄最多幾列;放不下的折成並排的小欄(R7-1:大專案的「接收資料的檔案」有幾十個,
    // 原本排成一長條,其他欄置中在很下面,畫面右半邊是空的、線都擠到看不到的地方)
    property int cap: Math.max(1, tallest)
    property var colStart: []                       // 每一欄從第幾個小欄開始
    property int subColumns: (graph.columns || []).length
    readonly property int shownRows: Math.min(cap, tallest)
    readonly property real sheetW: 60 + subColumns * (boxW + subGap) - subGap + Math.max(0, (graph.columns || []).length - 1) * colGap
    readonly property real sheetH: topPad + shownRows * rowH + 70

    function subOf(count) { return Math.max(1, Math.ceil(count / Math.max(cap, 1))) }
    function colX(column) { return 30 + (colStart[column] || 0) * (boxW + subGap) + column * colGap }

    function tone(kind) {
        return kind === "source" ? Constants.primary : kind === "table" ? Constants.ok
             : kind === "sink" ? Constants.high : Constants.nodeClean
    }
    function edgeTone(edge) {
        return edge.tainted ? Constants.critical : edge.kind === "read" ? Constants.ok : edge.kind === "write" ? Constants.medium
             : edge.kind === "input" ? Constants.primary : edge.kind === "output" ? Constants.high : Constants.inkFaint
    }
    function nodeX(node) { return colX(node.column) + Math.floor(node.row / Math.max(cap, 1)) * (boxW + subGap) }
    function nodeY(node) {
        var column = graph.columns ? graph.columns[node.column] : undefined     // 圖在更新時,欄可能暫時對不上
        var count = Math.min(column ? column.count : 0, cap)
        return topPad + (shownRows - count) * rowH / 2 + (node.row % Math.max(cap, 1)) * rowH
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

    // 排版:從 1 倍往下試,找到「一欄的列數放得進高度、折行後的總寬放得進寬度」的縮放;
    // 最小 0.45 倍,再放不下就左右捲動(有水平捲軸)。圖比畫面小時最多放大到 1.15 倍。
    function layoutFor(rows) {
        var cols = graph.columns || [], starts = [], sub = 0
        for (var c = 0; c < cols.length; c++) {
            starts.push(sub)
            sub += Math.max(1, Math.ceil(cols[c].count / Math.max(rows, 1)))
        }
        return { "starts": starts, "sub": sub,
                 "wide": 60 + sub * (boxW + subGap) - subGap + Math.max(0, cols.length - 1) * colGap,
                 "tall": topPad + Math.min(rows, tallest) * rowH + 70 }
    }
    function fit() {
        if (width <= 0 || height <= 0)
            return
        var best = null, z = 1.0
        for (; z >= 0.449; z -= 0.05) {
            var rows = Math.max(3, Math.floor((height / z - topPad - 70) / rowH))
            var plan = layoutFor(rows)
            if (plan.wide * z <= width) {
                best = { "z": z, "rows": rows, "plan": plan }
                break
            }
        }
        if (best === null) {
            var tightRows = Math.max(3, Math.floor((height / 0.45 - topPad - 70) / rowH))
            best = { "z": 0.45, "rows": tightRows, "plan": layoutFor(tightRows) }
        }
        cap = Math.max(1, best.rows)
        colStart = best.plan.starts
        subColumns = best.plan.sub
        zoom = Math.max(best.z, Math.min(1.15, width / Math.max(best.plan.wide, 1), height / Math.max(best.plan.tall, 1)))
        wires.requestPaint()
    }
    onGraphChanged: fit()
    onWidthChanged: fit()
    onHeightChanged: fit()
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
        contentWidth: Math.max(width, map.sheetW * map.zoom)
        contentHeight: Math.max(height, map.sheetH * map.zoom)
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
            objectName: "flowSheet"
            width: map.sheetW
            height: map.sheetH
            scale: map.zoom
            transformOrigin: Item.TopLeft

            Repeater {
                model: map.graph.columns || []
                delegate: Txt {
                    required property var modelData
                    required property int index
                    objectName: "flowColumnTitle"
                    x: map.colX(index)
                    y: 6
                    // 折成幾個小欄就跨幾個小欄寬;字放大之後(第 37 代)長的標題折成兩行,真的放不下才用 … 收起來,不疊到下一欄
                    width: map.subOf(modelData.count) * (map.boxW + map.subGap) - 12
                    height: map.topPad - 14
                    verticalAlignment: Text.AlignBottom
                    wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                    lineHeight: 0.95
                    elide: Text.ElideRight
                    text: Constants.tx(modelData.title) + "  " + modelData.count
                    font.pixelSize: Math.min(28, Math.max(Constants.sizeSmall, Math.ceil(map.titleMin / map.zoom)))
                    font.weight: Font.DemiBold
                    color: Constants.primary
                }
            }

            Canvas {
                id: wires
                objectName: "flowWires"
                // 只畫看得到的那一塊(加一點邊),不是整張圖。
                // 畫布用螢幕上的像素大小(R10-1):圖縮到 0.45 倍時,照圖的座標開畫布會大 5 倍(一張 2500×1900 的點陣圖),
                // 所以畫布本身反過來放大 1/zoom 倍抵銷 sheet 的縮小,畫的時候再把座標乘上 zoom
                readonly property real sheetX: Math.max(0, view.contentX / map.zoom - 40)
                readonly property real sheetY: Math.max(0, view.contentY / map.zoom - 40)
                x: sheetX
                y: sheetY
                scale: 1 / map.zoom
                transformOrigin: Item.TopLeft
                width: Math.ceil(Math.max(0, Math.min(sheet.width - sheetX, view.width / map.zoom + 80)) * map.zoom)
                height: Math.ceil(Math.max(0, Math.min(sheet.height - sheetY, view.height / map.zoom + 80)) * map.zoom)
                onXChanged: requestPaint()
                onYChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()
                onScaleChanged: requestPaint()
                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    ctx.scale(map.zoom, map.zoom)
                    ctx.translate(-sheetX, -sheetY)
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
                    opacity: map.onlyTainted && !modelData.tainted ? 0.12 : !map.related(index) ? 0.25 : modelData.test ? 0.7 : 1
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
                    readonly property string title: modelData.kind === "source" || modelData.kind === "sink" ? Constants.tx(modelData.label) : (modelData.label || "")
                    // 測試檔標出來(排在正式程式後面,R7-1)
                    readonly property string note: modelData.kind === "module" ? (modelData.test ? qsTr("測試 · ") : "") + Constants.plural(qsTr("%1 個函式讀寫資料").arg(modelData.count)) + (modelData.tainted ? qsTr(",有未驗證的輸入") : "")
                        : modelData.kind === "table" ? Constants.plural(qsTr("%1 個欄位").arg(modelData.fields || 0)) + (modelData.count === 0 ? qsTr(",沒有找到讀寫它的函式") : Constants.plural(qsTr(",%1 個函式讀寫").arg(modelData.count)))
                        : Constants.plural(qsTr("%1 處").arg(modelData.count)) + (modelData.tainted ? qsTr(",有未驗證的資料") : "")
                    // 完整的名稱與說明:字收起來或說明藏起來時,滑過看得到
                    ToolTip.visible: hovered && title !== ""
                    ToolTip.delay: 350
                    ToolTip.text: title + "\n" + note
                    contentItem: Loader {
                      active: box.shown
                      sourceComponent: Item {
                        Txt {
                            id: nodeTitle
                            objectName: "flowNodeTitle"
                            // 名稱一行放得下才在下面加說明;放不下就讓名稱折成兩行(說明在滑過的提示裡),真的放不下才在最後收起來
                            readonly property bool withNote: map.showNote && implicitWidth <= width
                            x: 12; y: 4
                            width: parent.width - 24
                            height: withNote ? map.titlePx * 1.3 : map.boxH - 8
                            wrapMode: Text.WrapAtWordBoundaryOrAnywhere
                            elide: Text.ElideRight
                            verticalAlignment: Text.AlignVCenter
                            lineHeight: 0.95
                            text: box.title
                            font.family: box.modelData.kind === "module" || box.modelData.kind === "table" ? Constants.codeFamily : Constants.textFamily
                            font.pixelSize: map.titlePx
                            font.weight: Font.DemiBold
                        }
                        Txt {
                            objectName: "flowNodeNote"
                            visible: nodeTitle.withNote
                            x: 12; y: 4 + map.titlePx * 1.3
                            width: parent.width - 24
                            elide: Text.ElideRight
                            color: Constants.inkFaint
                            font.pixelSize: map.notePx
                            text: box.note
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
