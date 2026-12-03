import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 資料流:每個函式的「輸入 → 處理 → 輸出」。外部輸入沒有驗證就到危險出口的路徑用紅色標出。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property var flow: Backend.selectedFlow
    readonly property bool hasFlow: flow !== undefined && flow.symbol !== undefined
    // 依功能:同一個功能(檔案)的函式排在一起,每個函式有一句中文說明;依函式:原本的清單
    property string groupBy: "feature"
    // list:一個函式一張圖;2d / 3d:整個專案的資料流向圖
    property string viewMode: "2d"
    property bool onlyTainted: false            // 只看未驗證的外部輸入流到危險操作的那幾條(第 5 代)
    // 資料流有幾千筆(幾 MB):只在看這一頁時從後端拿一次,清單與「沒有資料」的判斷共用;
    // 不在這一頁時不拿(後端每次有變動都會通知,每拿一次都要整份搬過來)
    readonly property var flows: page.visible ? Backend.dataflows : []
    readonly property var rows: {
        var flows = page.flows
        if (groupBy !== "feature")
            return flows
        var order = [], groups = {}
        for (var i = 0; i < flows.length; i++) {
            var key = flows[i].featureLabel || flows[i].path
            if (!groups[key]) {
                groups[key] = []
                order.push(key)
            }
            groups[key].push(flows[i])
        }
        var out = []
        for (var g = 0; g < order.length; g++) {
            var members = groups[order[g]]
            out.push({ "header": true, "label": order[g], "count": members.length,
                       "risky": members.filter(function (f) { return f.tainted }).length })
            out = out.concat(members)
        }
        return out
    }

    readonly property var kindLabels: ({
        "param": qsTr("函式參數"), "http": qsTr("HTTP 請求"), "user": qsTr("使用者輸入"), "argv": qsTr("命令列參數"),
        "env": qsTr("環境變數"), "file": qsTr("檔案"), "db": qsTr("資料庫"), "return": qsTr("回傳"),
        "raise": qsTr("例外"), "command": qsTr("系統指令"), "code": qsTr("執行程式碼"), "log": qsTr("日誌"),
        "deserialize": qsTr("反序列化"), "html": qsTr("HTML 輸出")
    })

    Txt {
        id: title
        x: page.side
        y: 20
        // 不蓋到右邊的勾選與切換:放不下時用 … 收起來,滑過去看完整的句子(R7-1:法文、德文比較長)
        readonly property real rightEdge: hideTestsBox.visible ? hideTestsBox.x : onlyTaintedBox.visible ? onlyTaintedBox.x
                                        : grouping.visible ? grouping.x : viewPick.x
        width: Math.max(0, Math.min(implicitWidth, rightEdge - 16 - x - (notice.visible ? notice.width + 14 : 0)))
        elide: Text.ElideRight
        HoverHandler { id: titleHover }
        ToolTip.visible: titleHover.hovered && title.truncated
        ToolTip.delay: 400
        ToolTip.text: title.text
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: Backend.taintedCount > 0
              ? Constants.plural(qsTr("%1 個函式,其中 %2 個有未驗證的外部輸入流到危險操作").arg(Backend.dataflowTotal).arg(Backend.taintedCount))
              : Constants.plural(qsTr("%1 個函式,沒有發現未驗證的外部輸入流到危險操作").arg(Backend.dataflowTotal))
        color: Backend.taintedCount > 0 ? Constants.critical : Constants.inkMuted
    }
    AnalysisNotice {
        id: notice
        anchors.left: title.right
        anchors.leftMargin: 14
        anchors.verticalCenter: title.verticalCenter
    }
    Segmented {
        id: viewPick
        anchors.right: parent.right
        anchors.rightMargin: page.side
        y: 12
        segmentWidth: 104
        options: [{ "key": "2d", "label": qsTr("2D 流向圖") }, { "key": "3d", "label": qsTr("3D 流向圖") }, { "key": "list", "label": qsTr("逐一函式") }]
        value: page.viewMode
        onChosen: function (key) { page.viewMode = key }
    }
    // 不畫測試檔(R7-1):大專案的測試檔常常佔滿「接收資料的檔案」那一欄;預設照畫,排在正式程式後面
    SharpCheck {
        id: hideTestsBox
        objectName: "flowHideTests"
        visible: page.viewMode !== "list" && ((Backend.flowGraphInfo.testModules || 0) > 0 || Backend.flowHideTests)
        anchors.right: onlyTaintedBox.visible ? onlyTaintedBox.left : viewPick.left
        anchors.rightMargin: 16
        anchors.verticalCenter: viewPick.verticalCenter
        checked: Backend.flowHideTests
        text: qsTr("不畫測試檔(%1 個)").arg(Backend.flowGraphInfo.testModules || 0)
        onToggled: Backend.setFlowHideTests(checked)
    }
    SharpCheck {
        id: onlyTaintedBox
        objectName: "onlyTainted"
        visible: page.viewMode === "2d" && Backend.taintedCount > 0
        anchors.right: viewPick.left
        anchors.rightMargin: 16
        anchors.verticalCenter: viewPick.verticalCenter
        checked: page.onlyTainted
        text: qsTr("只看未驗證的資料流")
        onToggled: page.onlyTainted = checked
    }
    Segmented {
        id: grouping
        visible: page.viewMode === "list"
        anchors.right: viewPick.left
        anchors.rightMargin: 14
        y: 12
        options: [{ "key": "feature", "label": qsTr("依功能") }, { "key": "function", "label": qsTr("依函式") }]
        value: page.groupBy
        onChosen: function (key) { page.groupBy = key }
    }
    Txt {
        anchors.right: grouping.left
        anchors.rightMargin: 14
        anchors.verticalCenter: grouping.verticalCenter
        visible: page.groupBy === "feature" && page.viewMode === "list" && page.width > 1500
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeTiny
        text: qsTr("功能依檔案位置分,中文說明依函式名稱推測")
    }

    // ---- 左:函式清單 ----
    Rectangle {
        id: listFrame
        visible: page.viewMode === "list"
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: 380
        color: Constants.card
        radius: Constants.cardRadius
        clip: true

        Txt {
            anchors.centerIn: parent
            width: parent.width - 48
            visible: page.flows.length === 0
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            muted: true
            text: qsTr("這個專案沒有可以分析的 Python 函式。")
        }

        ListView {
            anchors.fill: parent
            anchors.margins: 1
            anchors.topMargin: 8
            anchors.bottomMargin: 8
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.rows
            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: row.header ? row.modelData.label : row.fn
                id: row
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, null, -1) }
                required property var modelData
                readonly property bool header: modelData.header === true
                readonly property bool current: !header && page.hasFlow && page.flow.symbol === modelData.symbol
                readonly property bool titled: page.groupBy === "feature" && !header && (modelData.title || "") !== ""
                readonly property string fn: header ? "" : modelData.symbol.split(".").slice(-1)[0] + "()"
                width: ListView.view.width
                height: header ? 44 : 58
                hoverEnabled: !header
                enabled: !header
                background: Rectangle {
                    color: row.header ? Constants.card : row.current ? Constants.raised
                         : row.hovered ? Constants.tint(Constants.ink, 0.04) : "transparent"
                    Rectangle {
                        width: 4
                        height: parent.height
                        color: row.header ? "transparent" : row.modelData.tainted ? Constants.critical
                             : row.modelData.validated ? Constants.ok : "transparent"
                    }
                    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Constants.line }
                    Rectangle {
                        anchors.fill: parent
                        color: "transparent"
                        border.width: row.visualFocus ? 2 : 0
                        border.color: Constants.focus
                    }
                }
                contentItem: Item {
                    Txt {
                        x: 16
                        y: row.header ? 16 : 9
                        width: parent.width - 32 - (flag.visible ? flag.width + 8 : 0)
                        text: row.header ? Constants.plural(qsTr("%1,%2 個函式").arg(row.modelData.label).arg(row.modelData.count))
                                           + (row.modelData.risky > 0 ? qsTr(",%1 個有風險").arg(row.modelData.risky) : "")
                            : row.titled ? row.modelData.title : row.fn
                        elide: Text.ElideRight
                        font.family: row.header || row.titled ? Constants.textFamily : Constants.codeFamily
                        font.pixelSize: row.header ? Constants.sizeSmall : Constants.sizeBody
                        color: row.header ? Constants.inkMuted : Constants.ink
                        font.weight: row.header || row.current ? Font.DemiBold : Font.Normal
                    }
                    Txt {
                        x: 16
                        y: 32
                        width: parent.width - 32
                        visible: !row.header
                        text: row.header ? "" : (row.titled ? row.fn + "   " : "") + row.modelData.path + ":" + row.modelData.line
                        elide: Text.ElideMiddle
                        muted: true
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                    }
                    Rectangle {
                        id: flag
                        visible: row.modelData.tainted === true
                        anchors.right: parent.right
                        anchors.rightMargin: 14
                        y: 10
                        width: flagText.implicitWidth + 14
                        height: 20
                        radius: 10
                        color: Constants.tint(Constants.critical, 0.18)
                        Txt {
                            id: flagText
                            anchors.centerIn: parent
                            text: qsTr("有風險")
                            font.pixelSize: 11
                            font.weight: Font.DemiBold
                            color: Constants.critical
                        }
                    }
                }
                onClicked: Backend.selectFlow(modelData.symbol)
            }
        }
    }

    // ---- 右:三欄圖 ----
    // ---- 整個專案的資料流向圖(2D / 3D)與右邊的說明 ----
    Rectangle {
        id: mapFrame
        visible: page.viewMode !== "list"
        anchors.left: parent.left
        anchors.leftMargin: page.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        anchors.right: mapPanel.left
        anchors.rightMargin: Constants.gutter
        radius: Constants.cardRadius
        color: page.viewMode === "3d" ? Constants.space : Constants.card
        clip: true

        Loader {
            anchors.fill: parent
            anchors.margins: 1
            anchors.bottomMargin: legend.height + 22         // 圖例折成兩行時,圖往上讓出位置
            active: page.viewMode === "2d"
            sourceComponent: FlowMap { onlyTainted: page.onlyTainted }
        }
        Loader {
            anchors.fill: parent
            anchors.margins: 1
            id: flow3dLoader
            active: page.viewMode === "3d" && page.visible
            // 拿掉立體場景之後整理記憶體(R5-1):JavaScript 的垃圾回收與繪圖快取,實測可以還給系統約 100 MB;
            // 不整理的話,換回平面之後記憶體一點都沒少
            onActiveChanged: if (!active) Backend.tidyMemory(true); else Backend.makeRoomFor3d()
            asynchronous: true
            sourceComponent: FlowMap3D {}
        }
        // 圖例:每一項照字的長度排,放不下就換行(第 37 代;原本排成一列,窄的畫面最後幾項被切掉)
        Flow {
            id: legend
            objectName: "flowLegend"
            x: 20
            width: parent.width - 40
            anchors.bottom: parent.bottom
            anchors.bottomMargin: 12
            spacing: 16
            Repeater {
                model: [{ "c": Constants.primary, "t": qsTr("從外部進來") }, { "c": Constants.ok, "t": qsTr("讀資料表") },
                        { "c": Constants.medium, "t": qsTr("寫資料表") }, { "c": Constants.inkFaint, "t": qsTr("呼叫別的檔案") },
                        { "c": Constants.high, "t": qsTr("送到出口") }, { "c": Constants.critical, "t": qsTr("未驗證的外部輸入") }]
                delegate: Row {
                    required property var modelData
                    spacing: 6
                    Rectangle { width: 18; height: 3; radius: 1.5; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
                }
            }
            Txt {
                visible: mapFrame.width > 1100
                font.pixelSize: Constants.sizeTiny
                color: Constants.inkFaint
                text: page.viewMode === "3d" ? qsTr("左鍵拖曳旋轉,右鍵或中鍵拖曳移動,滾輪縮放,點節點選取")
                                             : qsTr("滾輪縮放,拖曳移動,點節點只看和它有關的線")
            }
        }
    }
    Card {
        id: mapPanel
        visible: page.viewMode !== "list"
        readonly property var n: Backend.flowNode
        readonly property bool has: n.id !== undefined
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: mapFrame.top
        anchors.bottom: mapFrame.bottom
        width: 320
        title: has ? n.label : qsTr("資料怎麼流動")
        note: has ? ({ "source": qsTr("外部來源"), "module": qsTr("檔案"), "table": qsTr("資料表"), "sink": qsTr("出口") })[n.kind] : ""

        Flickable {
            anchors.fill: parent
            clip: true
            contentHeight: panelColumn.height
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            Column {
                id: panelColumn
                width: parent.width - 8
                spacing: 10
                Txt {
                    visible: !mapPanel.has
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.5
                    text: Constants.plural(qsTr("由左到右:資料從哪裡進來(來源)、哪些檔案的函式處理它、讀寫哪些資料表、最後送到哪裡(出口)。\n\n點一個節點,會列出它的資料從哪來、往哪去,以及是哪些函式做的。\n\n紅色的線:外部輸入沒有經過驗證,就流到危險的操作。\n\n這張圖有 %1 張資料表;其中 %2 張找得到讀寫它的函式。哪個函式讀寫哪張表是從程式裡的 SQL 與 ORM 模型推出來的,執行時才組出來的資料表名稱看不到。%3")
                              .arg(Backend.flowGraphInfo.tablesTotal || 0).arg(Backend.flowGraphInfo.tables || 0)
                              .arg((Backend.flowGraphInfo.hidden || 0) > 0 ? qsTr("\n\n檔案太多,另外 %1 個讀寫資料較少的檔案沒有畫出來。").arg(Backend.flowGraphInfo.hidden) : ""))
                }
                Txt {
                    visible: mapPanel.has && (mapPanel.n.detail || "") !== ""
                    width: parent.width
                    elide: Text.ElideMiddle
                    muted: true
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeTiny
                    text: mapPanel.n.detail || ""
                }
                Repeater {
                    model: mapPanel.has ? [{ "title": qsTr("資料從哪裡來"), "rows": mapPanel.n.incoming, "none": qsTr("沒有找到來源。") },
                                           { "title": qsTr("資料往哪裡去"), "rows": mapPanel.n.outgoing, "none": qsTr("沒有找到去處。") }] : []
                    delegate: Column {
                        id: part
                        required property var modelData
                        width: panelColumn.width
                        spacing: 4
                        Txt { text: part.modelData.title; font.weight: Font.Bold; font.pixelSize: Constants.sizeSmall; color: Constants.primary; topPadding: 6 }
                        Txt { visible: part.modelData.rows.length === 0; text: part.modelData.none; muted: true; font.pixelSize: Constants.sizeSmall }
                        Repeater {
                            model: part.modelData.rows
                            delegate: AbstractButton {
                                Accessible.role: Accessible.ListItem
                                Accessible.name: hop.modelData.label
                                id: hop
                                required property var modelData
                                width: part.width
                                height: 44
                                hoverEnabled: true
                                onClicked: Backend.selectFlowNode(modelData.id)
                                background: Rectangle { radius: Constants.radius; color: hop.hovered ? Constants.hover : "transparent"
                                                         border.width: hop.visualFocus ? 2 : 0; border.color: Constants.focus }
                                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, hop, null, -1) }
                                contentItem: Item {
                                    Txt {
                                        x: 6; y: 4
                                        width: parent.width - 12
                                        elide: Text.ElideMiddle
                                        font.pixelSize: Constants.sizeSmall
                                        color: hop.modelData.tainted ? Constants.critical : Constants.ink
                                        text: Constants.tx(hop.modelData.label)
                                    }
                                    Txt {
                                        x: 6; y: 24
                                        width: parent.width - 12
                                        elide: Text.ElideRight
                                        color: Constants.inkFaint
                                        font.pixelSize: 11
                                        text: Constants.tx(hop.modelData.kind) + (hop.modelData.via !== "" ? qsTr(",由 %1").arg(hop.modelData.via) : "")
                                              + (hop.modelData.tainted ? qsTr(",未驗證") : "")
                                    }
                                }
                            }
                        }
                    }
                }
                Txt {
                    visible: mapPanel.has && (mapPanel.n.functions || []).length > 0
                    text: qsTr("這個檔案裡讀寫資料的函式")
                    font.weight: Font.Bold; font.pixelSize: Constants.sizeSmall; color: Constants.primary; topPadding: 6
                }
                Repeater {
                    model: mapPanel.has ? (mapPanel.n.functions || []) : []
                    delegate: AbstractButton {
                        Accessible.role: Accessible.ListItem
                        Accessible.name: fnRow.modelData.name
                        id: fnRow
                        required property var modelData
                        width: panelColumn.width
                        height: 30
                        hoverEnabled: true
                        onClicked: { Backend.selectFlow(modelData.symbol); page.viewMode = "list" }
                        background: Rectangle { radius: Constants.radius; color: fnRow.hovered ? Constants.hover : "transparent"
                                                 border.width: fnRow.visualFocus ? 2 : 0; border.color: Constants.focus }
                        Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, fnRow, null, -1) }
                        contentItem: Txt {
                            leftPadding: 6
                            verticalAlignment: Text.AlignVCenter
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeSmall
                            color: fnRow.modelData.tainted ? Constants.critical : Constants.ink
                            text: fnRow.modelData.name + qsTr("  第 %1 行").arg(fnRow.modelData.line)
                        }
                    }
                }
            }
        }
    }

    Card {
        id: diagram
        visible: page.viewMode === "list"
        anchors.left: listFrame.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: listFrame.top
        anchors.bottom: listFrame.bottom
        title: !page.hasFlow ? qsTr("選一個函式")
             : (page.flow.title || "") !== "" ? page.flow.title + "  " + page.flow.symbol : page.flow.symbol
        note: page.hasFlow ? page.flow.path + ":" + page.flow.line : ""

        readonly property real columnW: (body.width - 2 * 90) / 3
        readonly property int boxH: 50
        readonly property int boxGap: 12
        readonly property int headH: 34

        function boxY(index) { return headH + index * (boxH + boxGap) }

        onWidthChanged: wires.requestPaint()

        Connections {
            target: page
            function onFlowChanged() { wires.requestPaint() }
        }

        // 欄位標題
        Repeater {
            model: [qsTr("輸入"), qsTr("處理"), qsTr("輸出")]
            delegate: Txt {
                required property string modelData
                required property int index
                x: index * (diagram.columnW + 90)
                text: modelData
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.DemiBold
                color: Constants.primary
            }
        }

        Canvas {
            id: wires
            anchors.fill: parent
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                if (!page.hasFlow)
                    return
                var ins = page.flow.inputs, steps = page.flow.steps, outs = page.flow.outputs
                var midCount = Math.max(steps.length, 1)
                var w = diagram.columnW, gap = 90
                var danger = false
                for (var o = 0; o < outs.length; o++)
                    danger = danger || outs[o].tainted
                function link(x1, y1, x2, y2, hot) {
                    ctx.strokeStyle = hot ? Constants.critical : Constants.inkFaint
                    ctx.globalAlpha = hot ? 0.95 : 0.5
                    ctx.lineWidth = hot ? 2 : 1.2
                    ctx.beginPath()
                    ctx.moveTo(x1, y1)
                    ctx.bezierCurveTo(x1 + gap / 2, y1, x2 - gap / 2, y2, x2, y2)
                    ctx.stroke()
                }
                var midY = diagram.boxY(0) + (midCount * (diagram.boxH + diagram.boxGap) - diagram.boxGap) / 2
                for (var i = 0; i < ins.length; i++)
                    link(w, diagram.boxY(i) + diagram.boxH / 2, w + gap, midY, ins[i].tainted && danger)
                for (var j = 0; j < outs.length; j++)
                    link(2 * w + gap, midY, 2 * w + 2 * gap, diagram.boxY(j) + diagram.boxH / 2, outs[j].tainted)
                ctx.globalAlpha = 1
            }
        }

        component FlowBox: Rectangle {
            property string label: ""
            property string caption: ""
            property bool hot: false
            property bool quiet: false
            width: diagram.columnW
            height: diagram.boxH
            radius: 10
            color: hot ? Constants.tint(Constants.critical, 0.14) : Constants.raised
            border.width: hot ? 2 : 1
            border.color: hot ? Constants.critical : Constants.line
            Txt {
                x: 12
                y: parent.caption === "" ? 15 : 7
                width: parent.width - 24
                text: parent.label
                elide: Text.ElideMiddle
                font.family: Constants.codeFamily
                font.pixelSize: Constants.sizeSmall
                color: parent.quiet ? Constants.inkMuted : Constants.ink
            }
            Txt {
                x: 12
                y: 28
                visible: parent.caption !== ""
                width: parent.width - 24
                text: parent.caption
                elide: Text.ElideRight
                font.pixelSize: 11
                color: parent.hot ? Constants.critical : Constants.inkMuted
            }
        }

        Repeater {
            model: page.hasFlow ? page.flow.inputs : []
            delegate: FlowBox {
                required property var modelData
                required property int index
                x: 0
                y: diagram.boxY(index)
                label: modelData.label
                caption: (page.kindLabels[modelData.kind] || modelData.kind)
                         + (modelData.tainted ? qsTr(",來自外部、未驗證") : "")
                hot: modelData.tainted
            }
        }
        Repeater {
            model: page.hasFlow ? (page.flow.steps.length > 0 ? page.flow.steps : [qsTr("(沒有呼叫其他函式)")]) : []
            delegate: FlowBox {
                required property string modelData
                required property int index
                x: diagram.columnW + 90
                y: diagram.boxY(index)
                label: modelData
                quiet: page.flow.steps.length === 0
            }
        }
        Repeater {
            model: page.hasFlow ? page.flow.outputs : []
            delegate: FlowBox {
                required property var modelData
                required property int index
                x: 2 * (diagram.columnW + 90)
                y: diagram.boxY(index)
                label: modelData.label
                caption: (page.kindLabels[modelData.kind] || modelData.kind)
                         + (modelData.tainted ? qsTr(",收到未驗證的輸入") : "")
                hot: modelData.tainted
            }
        }

        // 這個函式碰到的資料表,以及它和別的檔案的關係
        Txt {
            anchors.bottom: verdict.top
            anchors.bottomMargin: 10
            width: parent.width
            visible: page.hasFlow && text !== ""
            wrapMode: Text.WordWrap
            maximumLineCount: 4
            elide: Text.ElideRight
            muted: true
            lineHeight: 1.4
            font.pixelSize: Constants.sizeSmall
            text: {
                if (!page.hasFlow)
                    return ""
                var f = page.flow, parts = []
                if ((f.tablesRead || []).length > 0) parts.push(qsTr("讀取資料表:") + f.tablesRead.join(Constants.listSep))
                if ((f.tablesWritten || []).length > 0) parts.push(qsTr("寫入資料表:") + f.tablesWritten.join(Constants.listSep))
                if ((f.callsOut || []).length > 0) parts.push(qsTr("呼叫別的檔案:") + f.callsOut.join(Constants.listSep))
                if ((f.calledBy || []).length > 0) parts.push(qsTr("被這些函式呼叫:") + f.calledBy.join(Constants.listSep))
                return parts.join("\n")
            }
        }
        // 下方說明與動作
        Rectangle {
            id: verdict
            anchors.bottom: parent.bottom
            width: parent.width
            height: 56
            radius: Constants.radius
            visible: page.hasFlow
            color: Constants.tint(page.hasFlow && page.flow.tainted ? Constants.critical : Constants.ok, 0.10)
            border.width: 1
            border.color: Constants.tint(page.hasFlow && page.flow.tainted ? Constants.critical : Constants.ok, 0.35)

            Txt {
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - seeIssues.width - 40
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeSmall
                text: !page.hasFlow ? ""
                    : page.flow.tainted ? qsTr("紅色路徑:外部輸入沒有經過驗證或轉換,就到達危險的操作。")
                    : page.flow.validated ? qsTr("這個函式裡的外部輸入在使用前有經過驗證或轉換。")
                    : qsTr("這個函式沒有發現未驗證的外部輸入流到危險操作。分析只看單一函式內的資料傳遞。")
            }
            ActionButton {
                id: seeIssues
                glyph: Constants.icoTabFindings
                anchors.right: parent.right
                anchors.rightMargin: 10
                anchors.verticalCenter: parent.verticalCenter
                primary: false
                implicitHeight: 34
                text: qsTr("看這個檔案的問題")
                onClicked: Backend.showFile(page.flow.path)
            }
        }
    }
}
