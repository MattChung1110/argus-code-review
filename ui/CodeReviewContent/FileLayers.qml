import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 分層圖:檔案或模組依匯入關係一層一層排。最左邊(第 0 層)是不用到別人的基礎,越往右越接近入口;
//   線從「用到的」連到「被用到的」,箭頭指向被用到的。每一個都是同樣大小的圓點加名稱,圓點的顏色是狀態。
//   滑鼠指著一個:它用到的(橘)與用到它的(紫)變亮,其他變淡。可以拖曳移動、滾輪捲動。
//   kind 是 file(檔案,資料來自 Backend.scopeLayers)或 module(模組,由檢測台把 Backend.moduleMap 轉好傳進來)。
//   效能:所有的線只在資料或捲動時重畫,而且只畫看得到的那一塊;滑鼠指著時只在上面那一層畫相連的幾條。
Item {
    id: layers

    property string kind: "file"
    property string labels: "scope"                     // scope、all、none(和範圍圖一樣的選項)
    property bool pickable: false                       // 點一下加入或取消(模組或檔案,只有「指定範圍」時)
    property string focusPath: ""                       // 要定位的那一個:捲過去、閃一下
    signal picked(string path)                          // 點了一個(畫面上顯示它的資訊卡)
    signal boxPicked(var paths)                         // 框選:框到的全部
    property bool boxing: false                         // 框選模式(或按住 Shift 拖曳)
    function indexOf(path) {
        for (var i = 0; i < nodes.length; i++)
            if (nodes[i].path === path)
                return i
        return -1
    }
    // 捲到這一個(放在畫面中間),並閃一下
    function locate(path) {
        focusPath = path
        var i = indexOf(path)
        pending = i < 0
        if (i < 0)
            return false
        var n = nodes[i]
        flick.contentX = Math.max(0, Math.min(flick.contentWidth - flick.width, nx(n) + colWidth / 2 - flick.width / 2))
        flick.contentY = Math.max(0, Math.min(flick.contentHeight - flick.height, ny(n) - flick.height / 2))
        if (built <= i)
            built = Math.min(nodes.length, i + 1)
        flash.restart()
        return true
    }
    property bool pending: false                        // 要定位的還沒畫出來:畫出來之後再捲過去
    property var source: null                           // kind 是 module 時傳進來
    // 看不到時不丟掉資料(丟掉的話切回來要整個重建,會卡一下)
    property var info: ({ "nodes": [], "edges": [], "layers": 0 })
    readonly property var live: !visible ? null : kind === "file" ? Backend.scopeLayers : source
    onLiveChanged: if (live) info = live

    readonly property var nodes: info.nodes || []
    readonly property var edges: info.edges || []
    readonly property int colWidth: 176
    readonly property int colGap: 64
    readonly property int rowHeight: 30
    readonly property int pad: 20
    readonly property int dot: 10
    property int hoverIndex: -1
    // 方塊分批建立(每一格畫面 40 個),第一次打開幾百個檔案時畫面不會停住;資料更新時已經建好的留著
    property int built: 0
    onNodesChanged: {
        if (built > nodes.length)
            built = nodes.length
        grow.start()
        if (pending && indexOf(focusPath) >= 0)
            Qt.callLater(function () { layers.locate(layers.focusPath) })
    }
    Timer {
        id: grow
        interval: 16
        repeat: true
        triggeredOnStart: true
        onTriggered: {
            layers.built = Math.min(layers.nodes.length, layers.built + 40)
            if (layers.built >= layers.nodes.length)
                stop()
        }
    }
    readonly property var linked: {
        var found = {}
        if (hoverIndex < 0)
            return found
        for (var k = 0; k < edges.length; k++) {
            if (edges[k][0] === hoverIndex)
                found[edges[k][1]] = "out"
            else if (edges[k][1] === hoverIndex)
                found[edges[k][0]] = "in"
        }
        return found
    }
    // 狀態的顏色(圖例用同一份)
    property var stateColors: [
        { "key": "changed", "color": Constants.high, "text": qsTr("上一次之後改過") },
        { "key": "added", "color": Constants.ok, "text": qsTr("新加的") },
        { "key": "scope", "color": Constants.primary, "text": qsTr("這次要檢查") },
        { "key": "related", "color": Constants.tint(Constants.primary, 0.5), "text": qsTr("相關,一起檢查") },
        { "key": "context", "color": Constants.contextMuted, "text": qsTr("只是上下游,沿用上一次") }
    ]
    function tone(state) {
        for (var i = 0; i < stateColors.length; i++)
            if (stateColors[i].key === state)
                return stateColors[i].color
        return Constants.contextMuted
    }
    function nx(n) { return pad + n.layer * (colWidth + colGap) }
    function ny(n) { return pad + 26 + n.row * rowHeight }
    readonly property int tallest: {
        var top = 0
        for (var i = 0; i < nodes.length; i++)
            top = Math.max(top, nodes[i].row)
        return top
    }
    // 一條線的形狀:從用到的(左邊緣)彎到被用到的(右邊緣)
    function wire(ctx, a, b) {
        var same = a.layer === b.layer
        var x1 = same ? nx(a) + colWidth : nx(a) + 2
        var y1 = ny(a) + 11
        var x2 = nx(b) + colWidth, y2 = ny(b) + 11
        var bend = same ? 40 : Math.max(30, (x1 - x2) * 0.45)
        ctx.beginPath()
        ctx.moveTo(x1, y1)
        if (same)
            ctx.bezierCurveTo(x1 + bend, y1, x2 + bend, y2, x2 + 2, y2)
        else
            ctx.bezierCurveTo(x1 - bend, y1, x2 + bend, y2, x2 + 2, y2)
        ctx.stroke()
        ctx.beginPath()
        ctx.moveTo(x2 + 1, y2)
        ctx.lineTo(x2 + 8, y2 - 4)
        ctx.lineTo(x2 + 8, y2 + 4)
        ctx.closePath()
        ctx.fill()
    }
    function visibleEdge(a, b, left, top, right, bottom) {
        var x0 = Math.min(nx(a), nx(b)) - 60, x1 = Math.max(nx(a), nx(b)) + colWidth + 60
        var y0 = Math.min(ny(a), ny(b)), y1 = Math.max(ny(a), ny(b)) + 22
        return x1 >= left && x0 <= right && y1 >= top && y0 <= bottom
    }
    function paintWires(canvas, onlyFocus) {
        var ctx = canvas.getContext("2d")
        ctx.reset()
        var left = flick.contentX, top = flick.contentY
        ctx.translate(-left, -top)
        var focus = layers.hoverIndex, many = layers.edges.length > 300
        for (var k = 0; k < layers.edges.length; k++) {
            var e = layers.edges[k]
            var out = focus >= 0 && e[0] === focus, into = focus >= 0 && e[1] === focus
            if (onlyFocus && !out && !into)
                continue
            var a = layers.nodes[e[0]], b = layers.nodes[e[1]]
            if (!a || !b || !visibleEdge(a, b, left, top, left + canvas.width, top + canvas.height))
                continue
            var hot = a.state !== "context" && b.state !== "context"
            ctx.strokeStyle = out ? Constants.alpha(Constants.linkOut, 0.95) : into ? Constants.alpha(Constants.violet, 0.95)
                            : hot ? Constants.alpha(Constants.primary, many ? 0.18 : 0.42)
                            : Constants.alpha(Constants.slate, many ? 0.09 : 0.2)
            ctx.fillStyle = ctx.strokeStyle
            ctx.lineWidth = out || into ? 1.8 : 1
            wire(ctx, a, b)
        }
    }

    // 圖例:顏色代表什麼
    // 圖例:顏色代表什麼(在圖的上方一排,不蓋住圖)
    Item {
        id: legendBar
        x: 14
        width: parent.width - 28
        height: layers.nodes.length > 0 ? legend.implicitHeight + 10 : 0
        visible: layers.nodes.length > 0
        Flow {
            id: legend
            y: 2
            width: parent.width
            spacing: 14
            Repeater {
                model: layers.stateColors
                delegate: Row {
                    required property var modelData
                    spacing: 6
                    Rectangle { width: 9; height: 9; radius: 4.5; color: modelData.color; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: modelData.text; font.pixelSize: Constants.sizeTiny; muted: true }
                }
            }
            Row {
                spacing: 6
                Rectangle { width: 18; height: 2; color: Constants.alpha(Constants.primary, 0.7); anchors.verticalCenter: parent.verticalCenter }
                Txt { text: qsTr("用到(箭頭指向被用到的)"); font.pixelSize: Constants.sizeTiny; muted: true }
            }
            Row {
                spacing: 6
                Rectangle { width: 18; height: 2; color: Constants.linkOut; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: qsTr("指著的用到的"); font.pixelSize: Constants.sizeTiny; muted: true }
            }
            Row {
                spacing: 6
                Rectangle { width: 18; height: 2; color: Constants.violet; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: qsTr("用到指著的"); font.pixelSize: Constants.sizeTiny; muted: true }
            }
            Row {
                visible: layers.kind === "module"
                spacing: 6
                Rectangle { width: 6; height: 6; radius: 3; color: Constants.critical; anchors.verticalCenter: parent.verticalCenter }
                Txt { text: qsTr("有嚴重問題還沒處理"); font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
    }

    SequentialAnimation {
        id: flash
        property real level: 1
        loops: 2
        NumberAnimation { target: flash; property: "level"; from: 1; to: 0.15; duration: 220 }
        NumberAnimation { target: flash; property: "level"; from: 0.15; to: 1; duration: 220 }
    }
    // 框選:拖出一個框,框到的檔案一次加入。框選模式時整片都可以拖;平常按住 Shift 拖曳也可以
    MouseArea {
        id: boxArea
        anchors.fill: flick
        z: 40
        enabled: layers.pickable
        hoverEnabled: false
        acceptedButtons: Qt.LeftButton
        property point from: Qt.point(0, 0)
        property point to: Qt.point(0, 0)
        property bool dragging: false
        onPressed: function (mouse) {
            if (!layers.boxing && !(mouse.modifiers & Qt.ShiftModifier)) {
                mouse.accepted = false                       // 不是框選:交給底下的檔案與捲動
                return
            }
            from = Qt.point(mouse.x, mouse.y); to = from; dragging = true
        }
        onPositionChanged: function (mouse) { if (dragging) to = Qt.point(mouse.x, mouse.y) }
        onReleased: {
            if (!dragging)
                return
            dragging = false
            var x0 = Math.min(from.x, to.x) + flick.contentX, x1 = Math.max(from.x, to.x) + flick.contentX
            var y0 = Math.min(from.y, to.y) + flick.contentY, y1 = Math.max(from.y, to.y) + flick.contentY
            var found = []
            for (var i = 0; i < layers.nodes.length; i++) {
                var n = layers.nodes[i], nx0 = layers.nx(n), ny0 = layers.ny(n)
                if (nx0 + layers.colWidth >= x0 && nx0 <= x1 && ny0 + 22 >= y0 && ny0 <= y1)
                    found.push(n.path)
            }
            if (found.length > 0)
                layers.boxPicked(found)
        }
        Rectangle {
            visible: boxArea.dragging
            x: Math.min(boxArea.from.x, boxArea.to.x)
            y: Math.min(boxArea.from.y, boxArea.to.y)
            width: Math.abs(boxArea.to.x - boxArea.from.x)
            height: Math.abs(boxArea.to.y - boxArea.from.y)
            color: Constants.alpha(Constants.primary, 0.10)
            border.width: 1
            border.color: Constants.primary
        }
    }
    Flickable {
        id: flick
        interactive: !layers.boxing
        anchors.top: legendBar.bottom
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        clip: true
        contentWidth: Math.max(width, layers.pad * 2 + layers.info.layers * (layers.colWidth + layers.colGap))
        contentHeight: Math.max(height, layers.pad * 2 + 60 + (layers.tallest + 1) * layers.rowHeight)
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        ScrollBar.horizontal: ScrollBar {}
        onContentXChanged: base.requestPaint()
        onContentYChanged: base.requestPaint()

        // 每一層的名字
        Repeater {
            model: layers.info.layers || 0
            delegate: Txt {
                required property int index
                x: layers.pad + index * (layers.colWidth + layers.colGap)
                y: layers.pad - 4
                width: layers.colWidth
                text: index === 0 ? qsTr("第 0 層 · 基礎") : index === layers.info.layers - 1 ? qsTr("第 %1 層 · 入口").arg(index) : qsTr("第 %1 層").arg(index)
                font.pixelSize: Constants.sizeTiny
                color: Constants.inkFaint
            }
        }
        // 所有的線:畫布只有看得到的那麼大,跟著捲動移動
        Canvas {
            id: base
            x: flick.contentX
            y: flick.contentY
            width: flick.width
            height: flick.height
            opacity: layers.hoverIndex >= 0 ? 0.22 : 1
            onPaint: layers.paintWires(base, false)
        }
        // 指著的那一個的線
        Canvas {
            id: hot
            x: flick.contentX
            y: flick.contentY
            width: flick.width
            height: flick.height
            visible: layers.hoverIndex >= 0
            onPaint: layers.paintWires(hot, true)
        }
        Connections {
            target: layers
            function onNodesChanged() { base.requestPaint(); hot.requestPaint() }
            function onHoverIndexChanged() { if (layers.hoverIndex >= 0) hot.requestPaint() }
            function onWidthChanged() { base.requestPaint() }
            function onHeightChanged() { base.requestPaint() }
        }
        // 檔案或模組:圓點 + 名稱
        Repeater {
            model: layers.built
            delegate: AbstractButton {
                id: box
                required property int index
                readonly property var n: layers.nodes[index]
                readonly property string link: layers.linked[index] || ""
                readonly property bool focused: index === layers.hoverIndex
                readonly property bool dim: layers.hoverIndex >= 0 && !focused && link === ""
                x: layers.nx(n)
                y: layers.ny(n)
                width: layers.colWidth
                height: 22
                hoverEnabled: true
                opacity: dim ? 0.28 : 1
                onHoveredChanged: layers.hoverIndex = hovered ? index : (layers.hoverIndex === index ? -1 : layers.hoverIndex)
                // 鍵盤:Tab 或上下鍵換檔案(像滑鼠指著一樣顯示它的上下游),Enter 或空白鍵選取
                Accessible.role: Accessible.Button
                Accessible.name: box.n.name || box.n.path || ""
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, box, null, -1) }
                onActiveFocusChanged: {
                    if (activeFocus && focusReason !== Qt.MouseFocusReason) {
                        layers.hoverIndex = index
                        Constants.revealInFlickable(box)
                    } else if (!activeFocus && layers.hoverIndex === index && !hovered) {
                        layers.hoverIndex = -1
                    }
                }
                onClicked: {
                    layers.focusPath = n.path
                    layers.picked(n.path)
                    if (layers.pickable)
                        layers.kind === "module" ? Backend.toggleScanModule(n.key) : Backend.toggleScanFile(n.path)
                }
                background: Rectangle {
                    radius: 11
                    color: box.focused ? Constants.hover : box.n.state === "context" ? "transparent" : Constants.alpha(Constants.white, 0.035)
                    // 定位到的那一個:外面一圈亮的框,閃兩下
                    Rectangle {
                        visible: layers.focusPath !== "" && box.n.path === layers.focusPath
                        anchors.fill: parent
                        anchors.margins: -4
                        radius: 14
                        color: "transparent"
                        border.width: 2
                        border.color: Constants.primary
                        opacity: flash.running ? flash.level : 0.9
                    }
                    Rectangle {                                   // 鍵盤焦點
                        visible: box.visualFocus
                        anchors.fill: parent
                        anchors.margins: -3
                        radius: 14
                        color: "transparent"
                        border.width: 2
                        border.color: Constants.focus
                    }
                    border.width: box.link !== "" || box.focused ? 1.5 : 1
                    border.color: box.link === "out" ? Constants.linkOut : box.link === "in" ? Constants.violet
                                : box.focused ? Constants.ink : box.n.state === "context" ? Constants.chipHover : Constants.line
                }
                contentItem: Item {
                    Rectangle {
                        id: mark
                        x: 6
                        anchors.verticalCenter: parent.verticalCenter
                        width: layers.dot; height: layers.dot; radius: layers.dot / 2
                        color: layers.tone(box.n.state)
                        Rectangle {                         // 模組:有還沒處理的嚴重問題
                            visible: (box.n.severe || 0) > 0
                            width: 5; height: 5; radius: 2.5
                            x: parent.width - 2; y: -2
                            color: Constants.critical
                        }
                    }
                    Txt {                                   // 自己點選要檢查的檔案:打勾
                        id: tick
                        visible: box.n.picked === true
                        anchors.right: parent.right
                        anchors.rightMargin: 7
                        anchors.verticalCenter: parent.verticalCenter
                        text: "✓"
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.Bold
                        color: Constants.primary
                    }
                    Txt {
                        anchors.left: mark.right
                        anchors.leftMargin: 7
                        anchors.right: tick.visible ? tick.left : parent.right
                        anchors.rightMargin: tick.visible ? 4 : 8
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideMiddle
                        // 重點:要檢查的名字亮、上下游的淡;隱藏:只有指著的與相連的
                        visible: layers.labels !== "none" || box.focused || box.link !== ""
                        text: box.n.name
                        opacity: layers.labels === "scope" && box.n.state === "context" && !box.focused && box.link === "" ? 0.55 : 1
                        font.pixelSize: Constants.sizeTiny
                        color: box.n.state === "context" ? Constants.inkMuted : Constants.ink
                    }
                }
                ToolTip.visible: focused
                ToolTip.delay: 400
                ToolTip.text: (n.tip || n.path) + "\n" + (n.state === "changed" ? qsTr("上一次之後改過") : n.state === "added" ? qsTr("新加的")
                              : n.state === "scope" ? qsTr("這次要檢查") : n.state === "related" ? qsTr("和要檢查的有關,一起檢查")
                              : qsTr("上下游(這次不檢查,沿用上一次)"))
                              + (n.picked ? "\n" + qsTr("你點選要檢查的") : "")
                              + (layers.pickable ? "\n" + qsTr("點一下加入或取消") : "")
            }
        }
    }

    Txt {
        anchors.centerIn: parent
        visible: layers.nodes.length === 0
        width: parent.width - 60
        horizontalAlignment: Text.AlignHCenter
        wrapMode: Text.WordWrap
        muted: true
        text: !Backend.hasResults ? qsTr("還沒有檢測過:檢測之後才知道彼此之間的匯入關係。")
            : layers.kind === "module" ? qsTr("沒有模組可以畫。") : qsTr("這個範圍沒有檔案。")
    }
    // 浮在圖上的說明:墊一層底,不會和檔案名稱疊在一起
    Rectangle {
        visible: hiddenNote.visible
        anchors.fill: hiddenNote
        anchors.margins: -6
        radius: 6
        color: Constants.card                      // 不透明:下面的檔案名稱不會透出來
        border.width: 1
        border.color: Constants.line
    }
    Txt {
        id: hiddenNote
        visible: (layers.info.hidden || 0) > 0
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 12
        font.pixelSize: Constants.sizeTiny
        muted: true
        text: layers.kind === "module" ? qsTr("模組太多:只畫最需要檢測的 %1 個,其餘 %2 個在清單裡").arg(layers.nodes.length).arg(layers.info.hidden)
            : qsTr("檔案太多:只畫 %1 個(異動的、要檢查的、關係多的優先),其餘 %2 個沒有畫").arg(layers.nodes.length).arg(layers.info.hidden)
    }
}
