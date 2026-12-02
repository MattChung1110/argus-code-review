import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 架構圖。兩種看法可以切換:
//   2D 分層圖:模組由左(入口)到右(底層)分層排列,箭頭代表「匯入」;可以縮放、依模組名稱搜尋。
//             點一個模組會亮出「改它會影響到誰」,右邊顯示它的依賴關係。
//   3D 網狀圖:和總覽同一張立體網狀圖,節點是檔案。
Item {
    id: page

    readonly property int side: Constants.side
    // 只有看得到這一頁時才建圖:大型專案有幾百個模組,背景裡也建的話開專案時畫面會停好幾秒
    readonly property var graphData: page.visible ? Backend.graph : ({ "nodes": [], "edges": [], "columns": 0, "rows": 0 })
    readonly property var nodes: graphData.nodes || []
    readonly property var edges: graphData.edges || []
    readonly property var picked: Backend.selectedNode
    readonly property bool hasPick: picked !== undefined && picked.id !== undefined

    readonly property int nodeW: 172
    readonly property int nodeH: 58
    readonly property int colGap: 88
    readonly property int rowGap: 22
    readonly property int margin: 32

    property string viewMode: "2d"          // 2d / 3d
    // 方塊的顏色依什麼:issues(問題的風險)或 change(這次改動的風險與影響範圍;第 3 代,參考 Trail of Bits 的 differential-review)
    property string colorBy: "issues"
    readonly property bool byChange: colorBy === "change" && (graphData.changeKnown || false)
    function changeTone(tier) {
        return tier === "high" ? Constants.critical : tier === "medium" ? Constants.medium : tier === "low" ? Constants.ok
             : Constants.inkGhost
    }
    property real zoom: 1
    property string query: ""
    function hit(n) { return query === "" || n.id.toLowerCase().indexOf(query.toLowerCase()) >= 0 }
    function setZoom(value) { zoom = Math.max(0.2, Math.min(3, value)) }
    function fit() {
        setZoom(Math.min(1, (frame.width - 4) / (margin * 2 + graphW + 60), (frame.height - 4) / (margin * 2 + graphH)))
    }
    // 選到第一個符合的模組,並把畫面捲到它
    function jump() {
        for (var i = 0; i < nodes.length; i++) {
            if (query !== "" && hit(nodes[i])) {
                Backend.selectNode(nodes[i].id)
                view.contentX = Math.max(0, Math.min(view.contentWidth - view.width,
                                                     (nodeX(nodes[i]) + nodeW / 2) * zoom - view.width / 2))
                view.contentY = Math.max(0, Math.min(view.contentHeight - view.height,
                                                     (nodeY(nodes[i]) + nodeH / 2) * zoom - view.height / 2))
                return
            }
        }
    }

    // 圖比畫面小的時候置中
    readonly property real graphW: (graphData.columns || 0) * (nodeW + colGap) - colGap
    readonly property real graphH: (graphData.rows || 0) * (nodeH + rowGap) - rowGap
    readonly property real offX: Math.max(margin, (frame.width / zoom - graphW) / 2)
    readonly property real offY: Math.max(margin, Math.min(96, (frame.height / zoom - graphH) / 2))

    function nodeX(n) { return offX + n.col * (nodeW + colGap) }
    // 模組方塊在看得到的範圍(加一圈 300 像素)裡才畫出外框與文字:大型專案有四百多個模組,
    // 全部畫出來要多兩千多個元件、一百 MB 記憶體;方塊本身(可以 Tab、可以被搜尋)一直都在
    function inView(x, y, w, h) {
        var left = view.contentX / zoom - 300, top = view.contentY / zoom - 300
        var right = (view.contentX + view.width) / zoom + 300, bottom = (view.contentY + view.height) / zoom + 300
        return x + w >= left && x <= right && y + h >= top && y <= bottom
    }
    function nodeY(n) { return offY + n.row * (nodeH + rowGap) }
    function related(n) {
        // 選取時:自己、它依賴的、依賴它的(直接或間接)都算相關
        if (!hasPick)
            return true
        return n.id === picked.id || picked.impact.indexOf(n.id) >= 0 || picked.dependsOn.indexOf(n.id) >= 0
    }

    onNodesChanged: canvas.requestPaint()
    onPickedChanged: canvas.requestPaint()
    onOffXChanged: canvas.requestPaint()
    onOffYChanged: canvas.requestPaint()

    AnalysisNotice {
        id: archNotice
        anchors.left: title.right
        anchors.leftMargin: 12
        anchors.verticalCenter: title.verticalCenter
    }
    Txt {
        id: title
        x: page.side
        y: 20
        width: parent.width - page.side * 2 - toolbar.width - 20 - (archNotice.visible ? archNotice.width + 12 : 0)
        elide: Text.ElideRight
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: ((page.graphData.hidden || 0) > 0
               ? qsTr("共 %1 個檔案,圖上只畫最重要的 %2 個(問題多、被很多檔案依賴、風險高),%3 條依賴")
                     .arg(page.graphData.total).arg(page.nodes.length).arg(page.edges.length)
               : qsTr("%1 個檔案,%2 條依賴").arg(page.nodes.length).arg(page.edges.length))
              + (Backend.hasDiff && (Backend.archDiff.addedModules.length + Backend.archDiff.removedModules.length
                                     + Backend.archDiff.addedDependencies.length) > 0
                 ? qsTr("。和上次比:多了 %1 個檔案、少了 %2 個檔案、多了 %3 條依賴")
                       .arg(Backend.archDiff.addedModules.length).arg(Backend.archDiff.removedModules.length)
                       .arg(Backend.archDiff.addedDependencies.length)
                 : "")
    }

    // 工具列:搜尋模組、縮放、2D 與 3D 切換
    Row {
        id: toolbar
        anchors.right: parent.right
        anchors.rightMargin: page.side
        y: 10
        spacing: 8

        Field {
            visible: page.viewMode === "2d"
            width: 220
            implicitHeight: 34
            placeholderText: qsTr("搜尋檔案,按 Enter 跳過去")
            onTextChanged: page.query = text
            onAccepted: page.jump()
        }
        ActionButton {
            glyph: Constants.icoZoomOut
            visible: page.viewMode === "2d"
            implicitHeight: 34
            Accessible.name: qsTr("縮小")
            ToolTip.visible: hovered
            ToolTip.delay: 500
            ToolTip.text: qsTr("縮小")
            onClicked: page.setZoom(page.zoom / 1.2)
        }
        ActionButton {
            glyph: Constants.icoZoom
            visible: page.viewMode === "2d"
            implicitHeight: 34
            text: Math.round(page.zoom * 100) + "%"
            ToolTip.visible: hovered
            ToolTip.delay: 500
            ToolTip.text: qsTr("回到 100%")
            onClicked: page.setZoom(1)
        }
        ActionButton {
            glyph: Constants.icoZoomIn
            visible: page.viewMode === "2d"
            implicitHeight: 34
            Accessible.name: qsTr("放大")
            ToolTip.visible: hovered
            ToolTip.delay: 500
            ToolTip.text: qsTr("放大")
            onClicked: page.setZoom(page.zoom * 1.2)
        }
        ActionButton {
            glyph: Constants.icoFit
            visible: page.viewMode === "2d"
            implicitHeight: 34
            text: qsTr("符合畫面")
            onClicked: page.fit()
        }
        Segmented {
            options: [{ "key": "2d", "label": qsTr("2D 分層圖") }, { "key": "3d", "label": qsTr("3D 網狀圖") },
                      { "key": "matrix", "label": qsTr("風險矩陣") }, { "key": "treemap", "label": qsTr("樹狀地圖") },
                      { "key": "dsm", "label": qsTr("依賴矩陣") }, { "key": "calls", "label": qsTr("呼叫鏈") }]
            segmentWidth: 92
            value: page.viewMode
            onChosen: function (key) { page.viewMode = key }
        }
    }

    // 風險矩陣與樹狀地圖:占整個寬度
    Rectangle {
        visible: page.viewMode === "matrix" || page.viewMode === "treemap" || page.viewMode === "dsm" || page.viewMode === "calls"
        anchors.left: parent.left
        anchors.leftMargin: page.side
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        radius: Constants.cardRadius
        color: Constants.card
        clip: true
        Loader {
            anchors.fill: parent
            active: page.viewMode === "matrix"
            sourceComponent: RiskMatrix {}
        }
        Loader {
            anchors.fill: parent
            active: page.viewMode === "treemap"
            sourceComponent: Treemap {}
        }
        Loader {
            anchors.fill: parent
            active: page.viewMode === "dsm"
            sourceComponent: DepMatrix {}
        }
        Loader {
            anchors.fill: parent
            active: page.viewMode === "calls"
            sourceComponent: CallChain {}
        }
    }

    // 3D:和總覽同一張立體網狀圖
    Rectangle {
        visible: page.viewMode === "3d"
        anchors.left: parent.left
        anchors.leftMargin: page.side
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        radius: Constants.cardRadius
        color: Constants.space
        clip: true
        Loader {
            id: neuroLoader
            anchors.fill: parent
            active: page.viewMode === "3d" && page.visible
            asynchronous: true
            sourceComponent: NeuroGraph {}
        }
        LoadingVeil {
            busy: neuroLoader.status === Loader.Loading
            expected: 1.5
            text: qsTr("正在建立 3D 網狀圖…")
        }
    }

    Rectangle {
        id: frame
        visible: page.viewMode === "2d"
        anchors.left: parent.left
        anchors.leftMargin: page.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        anchors.right: panel.left
        anchors.rightMargin: Constants.gutter
        color: Constants.card
        radius: Constants.cardRadius
        clip: true

        Txt {
            anchors.centerIn: parent
            visible: page.nodes.length === 0
            muted: true
            text: qsTr("這個專案沒有可以畫的檔案。")
        }
        // 幾百個模組一次建立會讓畫面停住:分批建立,建立期間顯示轉圈
        Staged {
            id: stagedNodes
            source: page.nodes
            batch: 25
        }
        LoadingVeil {
            busy: stagedNodes.busy
            progress: stagedNodes.progress
            text: qsTr("正在畫出 %1 個模組…").arg(page.nodes.length)
        }

        Flickable {
            id: view
            anchors.fill: parent
            anchors.margins: 1
            clip: true
            contentWidth: Math.max(width, (page.margin * 2 + page.graphW + 60) * page.zoom)
            contentHeight: Math.max(height, (page.margin * 2 + page.graphH) * page.zoom)
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ScrollBar.horizontal: ScrollBar {}

            // 滾輪縮放,游標指的地方不動;拖曳移動(Flickable 本身的行為)
            WheelHandler {
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: function (event) {
                    var before = page.zoom
                    page.setZoom(page.zoom * (event.angleDelta.y > 0 ? 1.12 : 1 / 1.12))
                    var k = page.zoom / before
                    view.contentX = Math.max(0, Math.min(Math.max(0, view.contentWidth - view.width),
                                                         (view.contentX + point.position.x) * k - point.position.x))
                    view.contentY = Math.max(0, Math.min(Math.max(0, view.contentHeight - view.height),
                                                         (view.contentY + point.position.y) * k - point.position.y))
                }
            }

            Item {
            id: sheet
            width: view.contentWidth / page.zoom
            height: view.contentHeight / page.zoom
            scale: page.zoom
            transformOrigin: Item.TopLeft

            // 點空白處取消選取
            MouseArea {
                Accessible.role: Accessible.Button
                Accessible.name: qsTr("取消選取")
                width: sheet.width
                height: sheet.height
                onClicked: Backend.selectNode("")
            }

            Canvas {
                id: canvas
                // 只畫看得到的那一塊(加一點邊),不是整張圖:大型專案整張圖有幾萬像素高
                x: Math.max(0, view.contentX / page.zoom - 40)
                y: Math.max(0, view.contentY / page.zoom - 40)
                width: Math.min(sheet.width - x, view.width / page.zoom + 80)
                height: Math.min(sheet.height - y, view.height / page.zoom + 80)
                onXChanged: requestPaint()
                onYChanged: requestPaint()
                onWidthChanged: requestPaint()
                onHeightChanged: requestPaint()

                onPaint: {
                    var ctx = getContext("2d")
                    ctx.reset()
                    ctx.translate(-x, -y)
                    var nodes = page.nodes
                    for (var i = 0; i < page.edges.length; i++) {
                        var e = page.edges[i]
                        var a = nodes[e.source], b = nodes[e.target]
                        if (!a || !b)
                            continue
                        var lit = page.hasPick && page.related(a) && page.related(b)
                        var faded = page.hasPick && !lit
                        var color = e.cycle ? Constants.critical : lit ? Constants.primary : Constants.inkFaint
                        ctx.globalAlpha = faded ? 0.18 : e.cycle || lit ? 0.95 : 0.6
                        ctx.strokeStyle = color
                        ctx.fillStyle = color
                        ctx.lineWidth = e.cycle || lit ? 2 : 1.4

                        var x1 = page.nodeX(a) + page.nodeW, y1 = page.nodeY(a) + page.nodeH / 2
                        var x2, y2, tipDir
                        ctx.beginPath()
                        ctx.moveTo(x1, y1)
                        if (b.col > a.col) {
                            // 往右:接到目標左緣
                            x2 = page.nodeX(b)
                            y2 = page.nodeY(b) + page.nodeH / 2
                            var mid = (x2 - x1) / 2
                            ctx.bezierCurveTo(x1 + mid, y1, x2 - mid, y2, x2 - 7, y2)
                            tipDir = 1
                        } else {
                            // 同一層或往回(循環):從右側繞到目標右緣
                            x2 = page.nodeX(b) + page.nodeW
                            y2 = page.nodeY(b) + page.nodeH / 2 + (e.source < e.target ? -9 : 9)
                            y1 += e.source < e.target ? 9 : -9
                            ctx.moveTo(x1, y1)
                            var bulge = 46 + Math.abs(y2 - y1) * 0.18
                            ctx.bezierCurveTo(x1 + bulge, y1, x2 + bulge, y2, x2 + 7, y2)
                            tipDir = -1
                        }
                        ctx.stroke()
                        // 箭頭
                        ctx.beginPath()
                        ctx.moveTo(x2, y2)
                        ctx.lineTo(x2 - 8 * tipDir, y2 - 4.5)
                        ctx.lineTo(x2 - 8 * tipDir, y2 + 4.5)
                        ctx.closePath()
                        ctx.fill()
                    }
                    ctx.globalAlpha = 1
                }
            }

            Repeater {
                model: stagedNodes.model
                delegate: AbstractButton {
                    Accessible.role: Accessible.ListItem
                    Accessible.name: node.modelData.label
                    id: node
                    required property int i
                    readonly property var modelData: page.nodes[i] || ({ "id": "", "col": 0, "row": 0, "risk": 0 })
                    readonly property bool isPicked: page.hasPick && page.picked.id === modelData.id
                    readonly property color tone: page.byChange ? page.changeTone(modelData.change || "")
                                                                : Constants.riskColor(modelData.risk)
                    // 改動模式:沒改、也沒有受高風險改動影響的淡一點,一眼看出改了哪裡、會波及哪裡
                    readonly property bool quiet: page.byChange && !(modelData.change || "") && !(modelData.affectedBy > 0)

                    x: page.nodeX(modelData)
                    y: page.nodeY(modelData)
                    width: page.nodeW
                    height: page.nodeH
                    hoverEnabled: true
                    opacity: page.related(modelData) && page.hit(modelData) ? (quiet ? 0.45 : 1) : 0.3
                    // 鍵盤:Tab 或上下鍵換模組,Enter 或空白鍵選取看細節,Esc 取消選取
                    Keys.onPressed: function (event) {
                        if (event.key === Qt.Key_Escape) {
                            Backend.selectNode("")
                            event.accepted = true
                        } else {
                            event.accepted = Constants.rowKeys(event, node, null, -1)
                        }
                    }
                    onActiveFocusChanged: if (activeFocus && focusReason !== Qt.MouseFocusReason) Constants.revealInFlickable(node)

                    readonly property bool shown: page.inView(x, y, width, height) || activeFocus || isPicked
                    background: Loader {
                        active: node.shown
                        sourceComponent: Rectangle {
                            radius: 10
                            color: node.isPicked ? Constants.hover : node.hovered ? Constants.hover : Constants.raised
                            border.width: node.isPicked || node.visualFocus ? 2 : 1
                            border.color: node.isPicked || (page.query !== "" && page.hit(node.modelData)) ? Constants.primary
                                        : node.visualFocus ? Constants.focus
                                        : page.byChange && node.modelData.affectedBy > 0 && !node.modelData.change
                                          ? Constants.tint(Constants.critical, 0.6) : Constants.line
                            Rectangle {
                                x: 1; y: 8
                                width: 4
                                height: parent.height - 16
                                radius: 2
                                color: node.tone
                            }
                        }
                    }
                    contentItem: Loader {
                      active: node.shown
                      sourceComponent: Item {
                        Txt {
                            x: 14
                            y: 9
                            width: parent.width - 24
                            text: node.modelData.label
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                        }
                        Txt {
                            x: 14
                            y: 31
                            width: parent.width - 24
                            elide: Text.ElideRight
                            font.pixelSize: Constants.sizeTiny
                            text: page.byChange
                                  ? (node.modelData.change ? qsTr("%1的改動,影響 %2 個檔案").arg(Constants.tx(node.modelData.changeLabel))
                                                                 .arg(node.modelData.impact.length)
                                     : node.modelData.affectedBy > 0 ? qsTr("受 %1 個高風險改動影響").arg(node.modelData.affectedBy)
                                     : qsTr("這次沒有改"))
                                  : node.modelData.issues > 0
                                  ? qsTr("%1 個問題,%2 行").arg(node.modelData.issues).arg(node.modelData.loc)
                                  : qsTr("%1 行").arg(node.modelData.loc)
                            color: page.byChange ? (node.modelData.change ? node.tone
                                                    : node.modelData.affectedBy > 0 ? Constants.high : Constants.inkFaint)
                                   : node.modelData.issues > 0 ? node.tone : Constants.inkMuted
                        }
                      }
                    }
                    onClicked: Backend.selectNode(modelData.id)
                }
            }
            }
        }

        // 圖例與操作提示:浮在圖上,墊一層底,圖捲到下面時不會和節點名稱疊在一起
        Rectangle {
            x: 10
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 6
            width: legendRow.implicitWidth + 12
            height: legendRow.implicitHeight + 12
            radius: 6
            color: Constants.card                  // 不透明:下面的節點名稱不會透出來
            border.width: 1
            border.color: Constants.line
            Row {
                id: legendRow
                anchors.centerIn: parent
                spacing: 16
                Segmented {
                    objectName: "archColorBy"
                    visible: page.graphData.changeKnown || false
                    anchors.verticalCenter: parent.verticalCenter
                    segmentWidth: 84
                    value: page.colorBy
                    options: [{ "key": "issues", "label": qsTr("問題") }, { "key": "change", "label": qsTr("這次改動") }]
                    onChosen: function (key) { page.colorBy = key }
                }
                Repeater {
                    model: page.byChange ? [
                        { "tone": Constants.critical, "label": qsTr("高風險改動") },
                        { "tone": Constants.medium, "label": qsTr("中風險改動") },
                        { "tone": Constants.ok, "label": qsTr("低風險改動") },
                        { "tone": Constants.tint(Constants.critical, 0.6), "label": qsTr("外框:受高風險改動影響") }
                    ] : [
                        { "tone": Constants.ok, "label": qsTr("沒有問題") },
                        { "tone": Constants.medium, "label": qsTr("有風險") },
                        { "tone": Constants.critical, "label": qsTr("高風險或循環依賴") }
                    ]
                    delegate: Row {
                        required property var modelData
                        spacing: 6
                        Rectangle {
                            width: 10; height: 10; radius: 3
                            anchors.verticalCenter: parent.verticalCenter
                            color: modelData.tone
                        }
                        Txt { text: modelData.label; muted: true; font.pixelSize: Constants.sizeTiny }
                    }
                }
                Txt { text: qsTr("滾輪縮放,拖曳移動"); color: Constants.inkFaint; font.pixelSize: Constants.sizeTiny }
            }
        }
    }

    // ---- 右側:選取模組的資訊 ----
    Card {
        id: panel
        visible: page.viewMode === "2d"
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: frame.top
        anchors.bottom: frame.bottom
        width: 320
        title: page.hasPick ? page.picked.label : qsTr("檔案資訊")

        Txt {
            visible: !page.hasPick
            width: parent.width
            wrapMode: Text.WordWrap
            muted: true
            lineHeight: 1.45
            text: qsTr("每個方塊是一個檔案(一個模組就是一個檔案)。點一個,會亮出它依賴誰、誰依賴它,並列出它的問題。\n\n左邊是入口,越往右越底層;箭頭指向被匯入的檔案。紅色箭頭代表循環依賴。")
                  + (Backend.units.limits.length > 0
                     ? "\n\n" + Constants.tx(Backend.units.styleLabel) + qsTr("。") + Backend.units.limits.join("") : "")
        }

        Flickable {
            anchors.fill: parent
            visible: page.hasPick
            clip: true
            contentHeight: info.height
            boundsBehavior: Flickable.StopAtBounds

            Column {
                id: info
                width: parent.width
                spacing: 14

                Txt {
                    width: parent.width
                    text: page.hasPick ? page.picked.path : ""
                    elide: Text.ElideMiddle
                    muted: true
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeTiny
                }

                Row {
                    spacing: 22
                    Repeater {
                        model: page.hasPick ? [
                            { "n": page.picked.issues, "label": qsTr("個問題"), "tone": Constants.riskColor(page.picked.risk) },
                            { "n": page.picked.loc, "label": qsTr("行"), "tone": Constants.ink },
                            { "n": page.picked.impact.length, "label": qsTr("個檔案受影響"), "tone": Constants.primary }
                        ] : []
                        delegate: Column {
                            required property var modelData
                            Text {
                                textFormat: Text.PlainText
                                text: modelData.n
                                font.family: Constants.numberFamily
                                font.pixelSize: 26
                                font.weight: Font.DemiBold
                                color: modelData.tone
                            }
                            Txt { text: modelData.label; muted: true; font.pixelSize: Constants.sizeTiny }
                        }
                    }
                }

                // 這次改動的風險與原因(第 3 代)
                Txt {
                    visible: page.hasPick && ((page.picked.change || "") !== "" || (page.picked.affectedBy || 0) > 0)
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    color: page.changeTone(page.hasPick ? (page.picked.change || "") : "")
                    text: !page.hasPick ? ""
                          : (page.picked.change || "") !== ""
                            ? qsTr("這次的改動:%1(%2)").arg(Constants.tx(page.picked.changeLabel)).arg(Backend.changeReasons(page.picked.id))
                            : qsTr("這次沒有改,但依賴 %1 個高風險改動的檔案").arg(page.picked.affectedBy)
                }

                // 這個檔案的問題:先在這裡看有哪些,點一個直接看那個問題
                Column {
                    id: issueList
                    readonly property var rows: page.hasPick ? Backend.fileIssues(page.picked.path) : []
                    width: parent.width
                    spacing: 2
                    Txt {
                        text: issueList.rows.length > 0 ? qsTr("這個檔案的問題") : qsTr("這個檔案沒有待處理的問題。")
                        font.pixelSize: Constants.sizeSmall
                        font.weight: issueList.rows.length > 0 ? Font.DemiBold : Font.Normal
                        color: issueList.rows.length > 0 ? Constants.primary : Constants.inkMuted
                    }
                    Repeater {
                        model: issueList.rows.slice(0, 10)
                        delegate: AbstractButton {
                            Accessible.role: Accessible.ListItem
                            Accessible.name: issueRow.modelData.title
                            id: issueRow
                            required property var modelData
                            width: issueList.width
                            height: Math.max(28, issueText.implicitHeight + 10)
                            hoverEnabled: true
                            background: Rectangle {
                                radius: 6
                                color: issueRow.hovered ? Constants.tint(Constants.ink, 0.06) : "transparent"
                                border.width: issueRow.visualFocus ? 2 : 0
                                border.color: Constants.focus
                            }
                            contentItem: Item {
                                Txt {
                                    x: 6
                                    y: 5
                                    width: 30
                                    text: Constants.tx(issueRow.modelData.severityLabel)
                                    font.pixelSize: Constants.sizeSmall
                                    font.weight: Font.Bold
                                    color: Constants.severityColor(issueRow.modelData.severity)
                                }
                                Txt {
                                    id: issueText
                                    x: 42
                                    y: 5
                                    width: parent.width - 48
                                    wrapMode: Text.WordWrap
                                    maximumLineCount: 2
                                    elide: Text.ElideRight
                                    font.pixelSize: Constants.sizeSmall
                                    text: qsTr("%1(第 %2 行)").arg(issueRow.modelData.title).arg(issueRow.modelData.line)
                                }
                            }
                            onClicked: Backend.showFinding(modelData.fingerprint)
                        }
                    }
                    Txt {
                        visible: issueList.rows.length > 10
                        leftPadding: 6
                        color: Constants.inkFaint
                        font.pixelSize: Constants.sizeTiny
                        text: qsTr("還有 %1 個。").arg(issueList.rows.length - 10)
                    }
                }
                ActionButton {
                    glyph: Constants.icoTabFindings
                    width: parent.width
                    primary: false
                    visible: page.hasPick && page.picked.issues > 0
                    text: qsTr("看這個檔案的全部問題")
                    onClicked: Backend.showFile(page.picked.path)
                }

                Repeater {
                    model: page.hasPick ? [
                        { "label": qsTr("它匯入的檔案"), "items": page.picked.dependsOn, "none": qsTr("沒有匯入專案裡的其他檔案。") },
                        { "label": qsTr("直接匯入它的檔案"), "items": page.picked.usedBy, "none": qsTr("沒有其他檔案匯入它。") },
                        { "label": qsTr("改它會影響到的檔案"), "items": page.picked.impact, "none": qsTr("改它不會影響其他檔案。") }
                    ] : []
                    delegate: Column {
                        id: group
                        required property var modelData
                        width: info.width
                        spacing: 4

                        Txt {
                            text: group.modelData.label
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                            color: Constants.primary
                        }
                        Txt {
                            visible: group.modelData.items.length === 0
                            text: group.modelData.none
                            muted: true
                            font.pixelSize: Constants.sizeSmall
                        }
                        Repeater {
                            model: group.modelData.items
                            delegate: AbstractButton {
                                Accessible.role: Accessible.Button
                                Accessible.name: link.modelData
                                id: link
                                required property string modelData
                                width: group.width
                                height: 28
                                hoverEnabled: true
                                background: Rectangle {
                                    radius: 6
                                    color: link.hovered ? Constants.tint(Constants.ink, 0.06) : "transparent"
                                    border.width: link.visualFocus ? 2 : 0
                                    border.color: Constants.focus
                                }
                                contentItem: Txt {
                                    leftPadding: 6
                                    text: link.modelData
                                    elide: Text.ElideMiddle
                                    verticalAlignment: Text.AlignVCenter
                                    font.family: Constants.codeFamily
                                    font.pixelSize: Constants.sizeSmall
                                }
                                onClicked: Backend.selectNode(modelData)
                            }
                        }
                    }
                }
            }
        }
    }
}
