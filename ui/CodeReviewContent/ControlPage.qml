import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 專案管制表:所有專案放在一張表裡比較。
// 上面是全部專案的合計;下面一個專案一列。欄位由左到右:現在的狀況(評級、未解決)→ 修改流程的進度 → 檢測與操作 → AI 用量 → 規模與建立時間。
// 欄位多,可以左右捲;專案名稱那一欄與表頭固定不動。點一列打開那個專案。
Item {
    id: page

    readonly property int side: Constants.side
    readonly property var table: Backend.controlTable
    // 排序(第 4 代):預設照最近檢測;「最近變差」把分數掉最多的排最上面
    property string sortBy: "recent"
    // 走勢欄位:差多少的數字加上最近 8 次的小長條(第 4 代第 10 輪選定;只有數字的版本看不出是一時起伏還是一路變差,已移除)
    readonly property var rows: sortBy === "worse"
        ? (table.rows || []).slice().sort(function (a, b) { return (a.delta || 0) - (b.delta || 0) })
        : (table.rows || [])
    readonly property var totals: table.totals || ({})
    readonly property int nameWidth: 230
    readonly property int rowHeight: 40
    readonly property int headHeight: 58
    property int hoveredRow: -1

    function count(value) { return Number(value || 0).toLocaleString(Qt.locale("en_US"), "f", 0) }
    function compact(value) {
        var v = Number(value || 0)
        return v >= 1e6 ? (v / 1e6).toFixed(2) + " M" : v >= 1e3 ? (v / 1e3).toFixed(1) + " K" : String(v)
    }
    function money(value) { return "US$ " + Number(value || 0).toFixed(2) }

    // 欄位:key、表頭、寬度、分組。分組的名字畫在表頭上面一行
    readonly property var columns: [
        { "key": "grade", "label": qsTr("評級"), "w": 64, "group": qsTr("現在的狀況") },
        { "key": "trend", "label": qsTr("走勢"), "w": 130, "group": "" },
        { "key": "open", "label": qsTr("未解決"), "w": 74, "group": "" },
        { "key": "critical", "label": qsTr("嚴重"), "w": 58, "group": "" },
        { "key": "high", "label": qsTr("高"), "w": 52, "group": "" },
        { "key": "medium", "label": qsTr("中"), "w": 52, "group": "" },
        { "key": "low", "label": qsTr("低"), "w": 52, "group": "" },
        { "key": "fresh", "label": qsTr("待處理"), "w": 74, "group": qsTr("修改流程") },
        { "key": "doing", "label": qsTr("修改中"), "w": 74, "group": "" },
        { "key": "followup", "label": qsTr("需要延伸"), "w": 84, "group": "" },
        { "key": "check", "label": qsTr("等檢測"), "w": 74, "group": "" },
        { "key": "resolved", "label": qsTr("已解決"), "w": 74, "group": "" },
        { "key": "percent", "label": qsTr("解決率"), "w": 110, "group": "" },
        { "key": "round", "label": qsTr("輪數"), "w": 60, "group": "" },
        { "key": "roundNow", "label": qsTr("這一輪"), "w": 96, "group": "" },
        { "key": "scanCount", "label": qsTr("檢測次數"), "w": 84, "group": qsTr("檢測與操作") },
        { "key": "lastScan", "label": qsTr("最後一次檢測"), "w": 210, "group": "" },
        { "key": "lastOp", "label": qsTr("最後一次操作"), "w": 230, "group": "" },
        { "key": "tokens", "label": qsTr("AI token"), "w": 190, "group": qsTr("AI 用量") },
        { "key": "totalCost", "label": qsTr("AI 金額"), "w": 100, "group": "" },
        { "key": "size", "label": qsTr("行數 / 檔案"), "w": 130, "group": qsTr("專案") },
        { "key": "reference", "label": qsTr("僅供參考"), "w": 84, "group": "" },
        { "key": "createdAt", "label": qsTr("建立時間"), "w": 150, "group": "" }
    ]
    readonly property int gridWidth: {
        var total = 0
        for (var i = 0; i < columns.length; i++) total += columns[i].w
        return total
    }
    function cellText(row, key) {
        if (!row.scanned && key !== "scanCount" && key !== "createdAt" && key !== "lastOp")
            return "—"
        if (key === "trend") return (row.trend || []).length < 2 ? "—"
                                   : (row.delta > 0 ? "+" : "") + Number(row.delta).toFixed(1)
        if (key === "percent") return row.total > 0 ? row.percent + "%" : "—"
        if (key === "roundNow") return row.round > 0 ? qsTr("派 %1 · 解 %2").arg(row.roundSent).arg(row.roundSolved) : "—"
        if (key === "lastScan") return row.lastMode + "  " + row.lastScanAt
        if (key === "lastOp") return row.lastAction ? row.lastAction + "  " + row.lastActionAt : "—"
        if (key === "tokens") return row.tokens > 0 ? page.compact(row.tokens) + qsTr("(入 %1 · 出 %2)").arg(page.compact(row.inputTokens)).arg(page.compact(row.outputTokens)) : "0"
        if (key === "totalCost") return page.money(row.totalCost)
        if (key === "size") return page.count(row.loc) + " / " + row.files
        if (key === "round") return row.round > 0 ? String(row.round) : "—"
        return String(row[key])
    }
    function cellColor(row, key) {
        if (!row.scanned) return Constants.inkFaint
        if (key === "grade") return Constants.gradeColor(row.grade)
        if (key === "trend") return (row.delta || 0) < 0 ? Constants.high : (row.delta || 0) > 0 ? Constants.phaseAct : Constants.inkMuted
        if (key === "critical") return row.critical > 0 ? Constants.critical : Constants.inkGhost
        if (key === "high") return row.high > 0 ? Constants.high : Constants.inkGhost
        if (key === "medium") return row.medium > 0 ? Constants.medium : Constants.inkGhost
        if (key === "low") return row.low > 0 ? Constants.low : Constants.inkGhost
        if (key === "followup") return row.followup > 0 ? Constants.phaseFollow : Constants.inkGhost
        if (key === "check") return row.check > 0 ? Constants.phaseCheck : Constants.inkGhost
        if (key === "doing") return row.doing > 0 ? Constants.phaseDo : Constants.inkGhost
        if (key === "fresh") return row.fresh > 0 ? Constants.phasePlan : Constants.inkGhost
        if (key === "resolved") return row.resolved > 0 ? Constants.phaseAct : Constants.inkGhost
        if (key === "open") return row.open > 0 ? Constants.ink : Constants.phaseAct
        return Constants.inkMuted
    }

    Txt {
        id: title
        x: page.side
        y: 26
        text: qsTr("專案管制表")
        font.pixelSize: Constants.sizeHero
        font.weight: Font.Bold
    }
    Txt {
        anchors.left: title.right
        anchors.leftMargin: 14
        anchors.baseline: title.baseline
        muted: true
        font.pixelSize: Constants.sizeSmall
        text: qsTr("%1 更新").arg(page.table.generatedAt || "")
    }
    ActionButton {
        id: exportButton
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: title.verticalCenter
        glyph: Constants.icoExport
        text: qsTr("匯出 CSV")
        onClicked: Backend.exportControlTable()
    }
    Segmented {
        objectName: "controlSort"
        anchors.right: exportButton.left
        anchors.rightMargin: 12
        anchors.verticalCenter: title.verticalCenter
        segmentWidth: 96
        value: page.sortBy
        options: [{ "key": "recent", "label": qsTr("預設順序") }, { "key": "worse", "label": qsTr("最近變差") }]
        onChosen: function (key) { page.sortBy = key }
    }

    // ---- 全部專案的合計 ----
    Row {
        id: tiles
        x: page.side
        anchors.top: title.bottom
        anchors.topMargin: 18
        width: parent.width - page.side * 2
        spacing: 14
        readonly property real tileWidth: (width - spacing * 5) / 6
        Repeater {
            model: [
                { "label": qsTr("專案"), "value": String(page.totals.projects || 0), "note": qsTr("檢測過 %1 個").arg(page.totals.scanned || 0), "tone": Constants.ink },
                { "label": qsTr("檢測次數"), "value": String(page.totals.scans || 0), "note": Constants.plural(qsTr("共 %1 行程式").arg(page.count(page.totals.loc))), "tone": Constants.ink },
                { "label": qsTr("未解決的問題"), "value": String(page.totals.open || 0),
                  "note": qsTr("嚴重 %1 · 高 %2").arg(page.totals.critical || 0).arg(page.totals.high || 0),
                  "tone": (page.totals.critical || 0) > 0 ? Constants.critical : (page.totals.open || 0) > 0 ? Constants.high : Constants.phaseAct },
                { "label": qsTr("已解決"), "value": String(page.totals.resolved || 0), "note": qsTr("解決率 %1%").arg(page.totals.percent || 0), "tone": Constants.phaseAct },
                { "label": qsTr("AI token"), "value": page.compact(page.totals.tokens),
                  "note": qsTr("輸入 %1 · 輸出 %2").arg(page.compact(page.totals.inputTokens)).arg(page.compact(page.totals.outputTokens)), "tone": Constants.ink },
                { "label": qsTr("AI 金額"), "value": page.money(page.totals.cost), "note": qsTr("所有專案合計"), "tone": Constants.ink }
            ]
            delegate: Rectangle {
                required property var modelData
                width: tiles.tileWidth
                height: 96
                radius: Constants.cardRadius
                color: Constants.card
                Column {
                    x: 18; y: 14
                    width: parent.width - 36
                    spacing: 5
                    Txt { text: modelData.label; muted: true; font.pixelSize: Constants.sizeSmall }
                    Text { width: parent.width; elide: Text.ElideRight; text: modelData.value; font.family: Constants.numberFamily; font.pixelSize: 26; font.weight: Font.DemiBold; color: modelData.tone }
                    Txt { width: parent.width; elide: Text.ElideRight; text: modelData.note; font.pixelSize: Constants.sizeTiny; color: Constants.inkFaint }
                }
            }
        }
    }
    // 評級分布
    Row {
        id: gradeRow
        x: page.side
        anchors.top: tiles.bottom
        anchors.topMargin: 14
        spacing: 10
        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("評級分布"); muted: true; font.pixelSize: Constants.sizeSmall }
        Repeater {
            model: page.totals.grades || []
            delegate: Rectangle {
                required property var modelData
                width: 62; height: 26; radius: 13
                color: Constants.tint(Constants.gradeColor(modelData.letter), modelData.count > 0 ? 0.16 : 0.05)
                Row {
                    anchors.centerIn: parent
                    spacing: 6
                    Text { text: modelData.letter; font.family: Constants.numberFamily; font.weight: Font.Bold; font.pixelSize: 14; color: Constants.gradeColor(modelData.letter); opacity: modelData.count > 0 ? 1 : 0.4 }
                    Txt { text: String(modelData.count); font.pixelSize: Constants.sizeSmall; color: modelData.count > 0 ? Constants.ink : Constants.inkGhost }
                }
            }
        }
    }

    // ---- 表格 ----
    Rectangle {
        id: frame
        x: page.side
        anchors.top: gradeRow.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: parent.width - page.side * 2
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        Txt {
            anchors.centerIn: parent
            visible: page.rows.length === 0
            muted: true
            text: qsTr("還沒有專案。")
        }

        // 左上角
        Txt { x: 20; y: page.headHeight - 26; text: qsTr("專案"); font.pixelSize: Constants.sizeTiny; color: Constants.inkFaint }

        // 表頭:只跟著左右捲
        Flickable {
            id: head
            x: page.nameWidth
            width: parent.width - page.nameWidth
            height: page.headHeight
            clip: true
            interactive: false
            contentWidth: page.gridWidth
            contentX: body.contentX
            Row {
                Repeater {
                    model: page.columns
                    delegate: Item {
                        required property var modelData
                        width: modelData.w
                        height: page.headHeight
                        Txt { x: 8; y: 10; visible: modelData.group !== ""; text: modelData.group; font.pixelSize: 11; font.weight: Font.Bold; color: Constants.primary }
                        Rectangle { visible: modelData.group !== ""; x: 0; y: 10; width: 1; height: page.headHeight - 14; color: Constants.line }
                        Txt { x: 8; y: page.headHeight - 26; width: parent.width - 12; elide: Text.ElideRight; text: modelData.label; font.pixelSize: Constants.sizeTiny; color: Constants.inkFaint }
                    }
                }
            }
        }
        Rectangle { y: page.headHeight - 1; width: parent.width; height: 1; color: Constants.line }

        // 專案名稱:只跟著上下捲
        Flickable {
            id: names
            y: page.headHeight
            width: page.nameWidth
            height: parent.height - y
            clip: true
            interactive: false
            contentHeight: page.rows.length * page.rowHeight
            contentY: body.contentY
            Column {
                Repeater {
                    model: page.rows
                    delegate: AbstractButton {
                        id: nameCell
                        required property var modelData
                        required property int index
                        width: page.nameWidth
                        height: page.rowHeight
                        hoverEnabled: true
                        onHoveredChanged: page.hoveredRow = hovered ? index : (page.hoveredRow === index ? -1 : page.hoveredRow)
                        onClicked: Backend.openProjectSmooth(modelData.rootPath)
                        background: Rectangle { color: page.hoveredRow === nameCell.index ? Constants.raised : "transparent" }
                        contentItem: Item {
                            Rectangle { id: dot; x: 12; anchors.verticalCenter: parent.verticalCenter; width: 8; height: 8; radius: 4; color: nameCell.modelData.scanned ? Constants.gradeColor(nameCell.modelData.grade) : Constants.inkGhost }
                            Txt { anchors.left: dot.right; anchors.leftMargin: 10; anchors.right: parent.right; anchors.rightMargin: 8; anchors.verticalCenter: parent.verticalCenter; elide: Text.ElideRight; text: nameCell.modelData.name; font.weight: Font.DemiBold }
                        }
                        ToolTip.visible: hovered
                        ToolTip.delay: 600
                        ToolTip.text: modelData.rootPath
                    }
                }
            }
        }
        Rectangle { x: page.nameWidth - 1; width: 1; height: parent.height; color: Constants.line }

        // 資料:上下左右都可以捲
        Flickable {
            id: body
            x: page.nameWidth
            y: page.headHeight
            width: parent.width - page.nameWidth
            height: parent.height - y
            clip: true
            contentWidth: page.gridWidth
            contentHeight: page.rows.length * page.rowHeight
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            ScrollBar.horizontal: ScrollBar { policy: body.contentWidth > body.width ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded }
            Column {
                Repeater {
                    model: page.rows
                    delegate: Rectangle {
                        id: line
                        required property var modelData
                        required property int index
                        width: page.gridWidth
                        height: page.rowHeight
                        color: page.hoveredRow === index ? Constants.raised : index % 2 === 0 ? Constants.tint(Constants.ink, 0.02) : "transparent"
                        // 鍵盤:Tab 移到這一列,Enter 打開這個專案,上下鍵移到上一列、下一列
                        objectName: "controlRow"
                        activeFocusOnTab: true
                        border.width: activeFocus ? 2 : 0
                        border.color: Constants.focus
                        Accessible.role: Accessible.ListItem
                        Accessible.name: line.modelData.name || line.modelData.rootPath || ""
                        onActiveFocusChanged: if (activeFocus) Constants.revealInFlickable(line)
                        Keys.onPressed: function (event) {
                            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                                Backend.openProjectSmooth(line.modelData.rootPath)
                                event.accepted = true
                            } else if (event.key === Qt.Key_Down || event.key === Qt.Key_Up) {
                                var next = line.nextItemInFocusChain(event.key === Qt.Key_Down)
                                if (next)
                                    next.forceActiveFocus(event.key === Qt.Key_Down ? Qt.TabFocusReason : Qt.BacktabFocusReason)
                                event.accepted = true
                            }
                        }
                        Row {
                            Repeater {
                                model: page.columns
                                delegate: Item {
                                    id: cell
                                    required property var modelData
                                    width: modelData.w
                                    height: page.rowHeight
                                    // 解決率:一條細的進度
                                    Rectangle {
                                        visible: cell.modelData.key === "percent" && line.modelData.total > 0
                                        x: 8; y: parent.height - 9
                                        width: parent.width - 20; height: 3; radius: 2
                                        color: Constants.track
                                        Rectangle { width: parent.width * line.modelData.percent / 100; height: parent.height; radius: 2; color: Constants.phaseAct }
                                    }
                                    // 走勢的小長條(最近 8 次的健康分數;最後一根是這次)
                                    Row {
                                        visible: cell.modelData.key === "trend"
                                                 && (line.modelData.trend || []).length > 1
                                        anchors.right: parent.right
                                        anchors.rightMargin: 8
                                        anchors.bottom: parent.bottom
                                        anchors.bottomMargin: 8
                                        spacing: 2
                                        Repeater {
                                            model: cell.modelData.key === "trend" ? (line.modelData.trend || []) : []
                                            delegate: Rectangle {
                                                required property var modelData
                                                required property int index
                                                width: 6
                                                height: Math.max(2, 22 * modelData / 100)
                                                anchors.bottom: parent.bottom
                                                radius: 1
                                                color: index === (line.modelData.trend.length - 1)
                                                       ? page.cellColor(line.modelData, "trend") : Constants.inkGhost
                                            }
                                        }
                                    }
                                    Text {
                                        textFormat: Text.PlainText
                                        x: 8
                                        anchors.verticalCenter: parent.verticalCenter
                                        width: parent.width - 12
                                        elide: Text.ElideRight
                                        text: page.cellText(line.modelData, cell.modelData.key)
                                        font.family: cell.modelData.key === "lastScan" || cell.modelData.key === "lastOp" ? Constants.textFamily : Constants.numberFamily
                                        font.pixelSize: cell.modelData.key === "grade" ? 18 : Constants.sizeSmall
                                        font.weight: cell.modelData.key === "grade" || cell.modelData.key === "open" ? Font.Bold : Font.Normal
                                        color: page.cellColor(line.modelData, cell.modelData.key)
                                    }
                                }
                            }
                        }
                        MouseArea {
                            Accessible.role: Accessible.Button
                            Accessible.name: qsTr("看這個專案的細節")
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onEntered: page.hoveredRow = line.index
                            onExited: if (page.hoveredRow === line.index) page.hoveredRow = -1
                            onClicked: Backend.openProjectSmooth(line.modelData.rootPath)
                        }
                    }
                }
            }
        }
    }

    LoadingVeil {
        busy: Backend.controlTable.loading === true
        expected: 2
        text: qsTr("正在整理所有專案的統計…")
    }
}
