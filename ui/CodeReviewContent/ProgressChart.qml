import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 修改進程圖:每一次匯出修改包是一輪。
//   最上面是時間軸:每一輪的時間、派了幾個、解決幾個、累計解決。
//   下面依問題的分類排開:一個問題一列、一輪一格,格子裡的字表示那一輪的結果。
// 輪數多的時候可以左右捲;問題多的時候可以上下捲。捲動時,上面的時間軸與左邊的問題名稱固定不動(像試算表的凍結窗格)。
// 內容跟著問題頁上面的篩選(五格、全部/未解決…、嚴重度、來源、關鍵字)。點一個問題跳出說明。
Item {
    id: chart

    readonly property var info: Backend.progressChart
    readonly property var rounds: info.rounds || []
    readonly property var groups: info.groups || []
    // 固定的尺寸:格子不會因為輪數多而被擠到字疊在一起
    readonly property int cellWidth: 132
    readonly property int rowHeight: 32
    readonly property int groupHeight: 40
    readonly property int headerHeight: 122
    readonly property var chosen: Backend.progressFilter
    readonly property int legendHeight: shape === "table" ? 84 : 38      // 表格多一列:這張圖自己的篩選
    readonly property int nowWidth: 136
    readonly property int leftWidth: Math.min(560, Math.max(380, width * 0.36))
    readonly property int gridWidth: rounds.length * cellWidth
    property int hoveredRow: -1
    property string shape: "table"              // 表格(一個問題一列)或折線圖(每一輪的數量)

    // 把分類與問題攤平成一列一列,左邊的名稱和右邊的格子用同一份,高度才對得齊。每一列的位置(tops)一起算好
    readonly property var layout: {
        var out = [], tops = [], y = 0
        for (var g = 0; g < groups.length; g++) {
            out.push({ "kind": "group", "label": groups[g].label, "solved": groups[g].solved, "count": groups[g].issues.length,
                       "fingerprint": "", "title": "", "severity": "low", "phase": "", "followup": false, "now": "", "cells": [] })
            tops.push(y)
            y += groupHeight
            for (var i = 0; i < groups[g].issues.length; i++) {
                var issue = groups[g].issues[i]
                out.push({ "kind": "issue", "label": "", "solved": 0, "count": 0, "fingerprint": issue.fingerprint, "title": issue.title,
                           "severity": issue.severity, "phase": issue.phase, "followup": issue.followup, "now": issue.now,
                           "cells": issue.cells })
                tops.push(y)
                y += rowHeight
            }
        }
        return { "rows": out, "tops": tops, "height": y + 12 }
    }
    readonly property var rows: layout.rows
    readonly property int bodyHeight: layout.height
    // 問題有幾百、幾千個時,一次建立全部的列與格子會卡住好幾秒:只建立「看得到的那幾列」這麼多個項目(pool),
    // 捲動時同一批項目換成顯示別的列(第 n 列固定用第 n % pool 個項目,捲一列只換一個)。
    readonly property var blankRow: ({ "kind": "none", "label": "", "solved": 0, "count": 0, "fingerprint": "", "title": "",
                                       "severity": "low", "phase": "", "followup": false, "now": "", "cells": [] })
    readonly property int pool: Math.max(0, Math.min(rows.length, Math.ceil(Math.max(0, body.height) / rowHeight) + 12))
    readonly property int firstRow: Math.max(0, rowAt(body.contentY) - 4)
    property int keyRow: -1                     // 用鍵盤走到的那一列
    // Tab 只停在一列(鍵盤走到的那一列;它不在畫面上時是看得到的第一個問題),再用上下鍵換列
    readonly property int tabRow: keyRow >= firstRow && keyRow < firstRow + pool && keyRow < rows.length ? keyRow : nextIssue(firstRow, 1)

    function rowAt(position) {                  // 這個高度在第幾列(二分搜尋)
        var tops = layout.tops, low = 0, high = tops.length - 1
        while (low < high) {
            var middle = (low + high + 1) >> 1
            if (tops[middle] <= position) low = middle
            else high = middle - 1
        }
        return Math.max(0, low)
    }
    function slotRow(slot) {                    // 第 slot 個項目現在顯示第幾列
        return pool > 0 ? firstRow + (((slot - firstRow) % pool) + pool) % pool : 0
    }
    function nextIssue(from, step) {            // 從 from 開始(含)往 step 的方向找下一個問題列;沒有就是 -1
        for (var i = from; i >= 0 && i < rows.length; i += step)
            if (rows[i].kind === "issue")
                return i
        return -1
    }
    function focusRow(from, step) {             // 上下鍵:換到上一個或下一個問題,捲到看得到,把焦點放上去
        var target = nextIssue(from + step, step)
        if (target < 0)
            return
        var top = layout.tops[target], limit = Math.max(0, body.contentHeight - body.height)
        if (top < body.contentY)
            body.contentY = Math.max(0, top - 12)
        else if (top + rowHeight > body.contentY + body.height)
            body.contentY = Math.min(limit, top + rowHeight - body.height + 12)
        keyRow = target
        Qt.callLater(function () {
            var item = chart.pool > 0 ? strips.itemAt(target % chart.pool) : null
            if (item && item.rowIndex === target)
                item.forceActiveFocus(step > 0 ? Qt.TabFocusReason : Qt.BacktabFocusReason)
        })
    }

    function cellColor(status) {
        return status === "solved" ? Constants.phaseAct : status === "done" ? Constants.tint(Constants.phaseAct, 0.28)
             : status === "back" ? Constants.phaseFollow : status === "waiting" ? Constants.phaseCheck
             : status === "sent" || status === "answered" ? Constants.phaseDo : "transparent"
    }
    function cellText(status) {
        return status === "solved" ? qsTr("解決") : status === "done" ? "✓" : status === "back" ? qsTr("未解決")
             : status === "waiting" ? qsTr("等檢測") : status === "sent" ? qsTr("修改中") : status === "answered" ? qsTr("已回報") : ""
    }
    // 結果切換的字:跟格子用同一組翻譯(每一種介面語言都有),後端給的 label 只是備用
    function resultText(key, fallback) {
        return key === "" ? qsTr("全部") : (cellText(key) || fallback || key)
    }
    function filterText() {
        var names = { "plan": qsTr("待處理"), "do": qsTr("修改中"), "check": qsTr("等重新檢測") }
        var views = { "open": qsTr("未解決"), "fresh": qsTr("待處理"), "followup": qsTr("需要延伸"), "resolved": qsTr("已解決"), "parked": qsTr("已擱置"),
                      "reference": qsTr("僅供參考") }
        var parts = []
        if (Backend.filterPhase !== "") parts.push(names[Backend.filterPhase] || Backend.filterPhase)
        if (Backend.filterView !== "") parts.push(views[Backend.filterView] || Backend.filterView)
        if (Backend.filterSeverity !== "") parts.push(Constants.severityLabel(Backend.filterSeverity))
        if (Backend.filterText !== "") parts.push("「" + Backend.filterText + "」")
        // 這張圖自己的篩選
        if (chosen.round > 0) parts.push(qsTr("第 %1 輪派出的").arg(chosen.round))
        for (var r = 0; r < chosen.results.length; r++)
            if (chosen.result !== "" && chosen.results[r].key === chosen.result)
                parts.push(qsTr("結果是「%1」").arg(resultText(chosen.results[r].key, chosen.results[r].label)))
        for (var c = 0; c < chosen.categories.length; c++)
            if (chosen.category !== "" && chosen.categories[c].value === chosen.category)
                parts.push(chosen.categories[c].text)
        return parts.join(Constants.listSep)
    }

    Txt {
        anchors.centerIn: parent
        visible: chart.rounds.length === 0
        width: Math.min(560, parent.width - 80)
        wrapMode: Text.WordWrap
        horizontalAlignment: Text.AlignHCenter
        muted: true
        lineHeight: 1.5
        text: qsTr("還沒有修改紀錄。匯出修改包、交給代理修改、匯入回報之後,這裡會畫出每一輪的結果:哪些問題解決了、哪些還沒有。")
    }

    Item {
        id: frame
        anchors.fill: parent
        anchors.margins: 18
        visible: chart.rounds.length > 0

        // ---- 最上面一列:標題與圖例(不會動)----
        Txt {
            id: axisTitle
            y: 6
            text: qsTr("每一輪的結果")
            font.weight: Font.Bold
        }
        Txt {
            id: summaryText
            anchors.left: axisTitle.right
            anchors.leftMargin: 12
            anchors.baseline: axisTitle.baseline
            anchors.right: legend.visible ? legend.left : shapeSwitch.left
            anchors.rightMargin: 16
            elide: Text.ElideRight
            // 英文介面圖例比較寬,這一句常被省略:滑鼠停上去看全文
            HoverHandler { id: summaryHover }
            ToolTip.visible: summaryHover.hovered && summaryText.truncated
            ToolTip.delay: 300
            ToolTip.text: summaryText.text
            muted: true
            font.pixelSize: Constants.sizeTiny
            text: Constants.plural(qsTr("派給代理過的問題 %1 個,其中已解決 %2 個(沒派出去就標記的不算在這裡)").arg(chart.info.issues || 0).arg(chart.info.solved || 0))
                  + (chart.filterText() !== "" ? qsTr(";目前只看:%1(%2 個)").arg(chart.filterText()).arg(chart.info.shown || 0) : "")
        }
        Segmented {
            id: shapeSwitch
            anchors.right: parent.right
            y: 0
            implicitHeight: 30
            segmentWidth: 76
            options: [{ "key": "table", "label": qsTr("表格") }, { "key": "lines", "label": qsTr("折線圖") }]
            value: chart.shape
            onChosen: function (key) { chart.shape = key }
        }
        Row {
            id: legend
            anchors.right: shapeSwitch.left
            anchors.rightMargin: 18
            y: 6
            spacing: 14
            // 視窗窄(或英文這種字比較長的語言)放不下時收起圖例,不蓋到左邊的標題;格子裡本來就有字
            visible: chart.shape === "table"
                     && frame.width - shapeSwitch.width - 18 - implicitWidth >= axisTitle.implicitWidth + 60
            Repeater {
                model: [{ "s": "solved", "t": qsTr("這一輪解決") }, { "s": "back", "t": qsTr("沒解決,需要延伸") },
                        { "s": "waiting", "t": qsTr("等重新檢測") }, { "s": "sent", "t": qsTr("修改中或還沒套用") },
                        { "s": "done", "t": qsTr("之前已解決") }]
                delegate: Row {
                    required property var modelData
                    spacing: 5
                    Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 3; color: chart.cellColor(modelData.s) }
                    Txt { anchors.verticalCenter: parent.verticalCenter; text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
                }
            }
        }

        // ---- 第二列:只管這張圖的篩選(和問題頁上面的篩選分開;兩邊同時成立的才顯示)----
        Row {
            id: ownFilter
            visible: chart.shape === "table"
            y: 42
            spacing: 10
            Txt { anchors.verticalCenter: parent.verticalCenter; muted: true; font.pixelSize: Constants.sizeSmall; text: qsTr("只看這張圖:") }
            Picker {
                id: roundBox
                anchors.verticalCenter: parent.verticalCenter
                width: 124
                implicitHeight: 32
                // 「所有輪次」與「第 n 輪」用介面的翻譯(每一種介面語言都有)
                model: (chart.chosen.rounds || []).map(function (o) {
                    return { "value": o.value, "text": o.value === 0 ? Constants.tx(o.text) : qsTr("第 %1 輪").arg(o.value) }
                })
                onActivated: Backend.setProgressFilter(currentValue, chart.chosen.result, chart.chosen.category)
                readonly property int want: chart.chosen.round
                onWantChanged: pick(want)
                onModelChanged: Qt.callLater(function () { roundBox.pick(roundBox.want) })
                Component.onCompleted: pick(want)
                ToolTip.visible: hovered
                ToolTip.delay: 500
                ToolTip.text: qsTr("只列出這一輪有派給代理的問題")
            }
            Segmented {
                anchors.verticalCenter: parent.verticalCenter
                implicitHeight: 30
                segmentWidth: 70
                options: (chart.chosen.results || []).map(function (o) { return { "key": o.key, "label": chart.resultText(o.key, o.label) } })
                value: chart.chosen.result
                onChosen: function (key) { Backend.setProgressFilter(chart.chosen.round, key, chart.chosen.category) }
            }
            Picker {
                id: categoryBox
                anchors.verticalCenter: parent.verticalCenter
                width: 168
                implicitHeight: 32
                model: (chart.chosen.categories || []).map(function (o) {
                    return { "value": o.value, "text": o.value === "" ? Constants.tx(o.text) : o.text }
                })
                onActivated: Backend.setProgressFilter(chart.chosen.round, chart.chosen.result, currentValue)
                readonly property string want: chart.chosen.category
                onWantChanged: pick(want)
                onModelChanged: Qt.callLater(function () { categoryBox.pick(categoryBox.want) })
                Component.onCompleted: pick(want)
            }
            ActionButton {
                glyph: Constants.icoClearSelection
                anchors.verticalCenter: parent.verticalCenter
                visible: chart.chosen.active
                primary: false
                text: qsTr("清除")
                onClicked: Backend.setProgressFilter(0, "", "")
            }
            Txt {
                id: listedText
                readonly property string first: qsTr("列出 %1 個。").arg(chart.info.shown !== undefined ? chart.info.shown : (chart.info.issues || 0))
                anchors.verticalCenter: parent.verticalCenter
                // 英文這些字比較長:放不下時省略,滑鼠停上去看全文(不超出圖的範圍)
                width: Math.max(60, Math.min(implicitWidth, frame.width - x))
                elide: Text.ElideRight
                muted: true
                font.pixelSize: Constants.sizeTiny
                // 中文的句號後面不空格;其他語言的句點後面要空一格
                text: first + (/[。]$/.test(first) ? "" : " ")
                      + (chart.chosen.round > 0 ? qsTr("結果看的是第 %1 輪那一格").arg(chart.chosen.round)
                                                : qsTr("結果看的是每個問題最近一輪那一格"))
                HoverHandler { id: listedHover }
                ToolTip.visible: listedHover.hovered && listedText.truncated
                ToolTip.delay: 300
                ToolTip.text: listedText.text
            }
        }

        // ---- 折線圖:每一輪的數量變化 ----
        ProgressLines {
            visible: chart.shape === "lines"
            x: 0
            y: chart.legendHeight
            width: parent.width
            height: parent.height - y
            rounds: chart.rounds
            total: chart.info.issues || 0
        }

        // ---- 左上角(不會動):欄位名稱 ----
        Item {
            id: corner
            visible: chart.shape === "table"
            y: chart.legendHeight
            width: chart.leftWidth
            height: chart.headerHeight
            Txt {
                x: 24
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 8
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: qsTr("問題(依分類)")
            }
            Txt {
                anchors.right: parent.right
                anchors.rightMargin: 12
                anchors.bottom: parent.bottom
                anchors.bottomMargin: 8
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: qsTr("現在的狀態")
            }
            Txt {
                anchors.right: parent.right
                anchors.rightMargin: 12
                y: 18
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: qsTr("時間軸 →")
            }
        }

        // ---- 上面的時間軸:只跟著左右捲 ----
        Flickable {
            id: header
            visible: chart.shape === "table"
            x: chart.leftWidth
            y: chart.legendHeight
            width: parent.width - chart.leftWidth
            height: chart.headerHeight
            clip: true
            interactive: false
            contentWidth: chart.gridWidth
            contentX: body.contentX

            // 連接各輪的線
            Rectangle {
                x: chart.cellWidth / 2
                y: 34
                width: Math.max(0, (chart.rounds.length - 1) * chart.cellWidth)
                height: 2
                color: Constants.tint(Constants.primary, 0.4)
            }
            Repeater {
                model: chart.rounds
                delegate: Item {
                    id: node
                    required property var modelData
                    required property int index
                    readonly property int sent: Math.max(1, modelData.sent)
                    x: index * chart.cellWidth
                    width: chart.cellWidth
                    height: chart.headerHeight

                    Txt {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 2
                        text: qsTr("第 %1 輪").arg(node.modelData.round)
                        font.weight: Font.Bold
                        font.pixelSize: Constants.sizeSmall
                    }
                    Rectangle {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 26
                        width: 18; height: 18; radius: 9
                        color: Constants.card
                        border.width: 2
                        border.color: Constants.primary
                        Rectangle { anchors.centerIn: parent; width: 8; height: 8; radius: 4; color: Constants.primary }
                    }
                    // 日期與時間分兩行,一格放得下
                    Txt {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 48
                        text: (node.modelData.dateText || "").replace(" ", "\n")
                        horizontalAlignment: Text.AlignHCenter
                        lineHeight: 1.05
                        muted: true
                        font.pixelSize: 11
                    }
                    Rectangle {
                        id: bar
                        x: 10
                        y: 82
                        width: parent.width - 20
                        height: 10
                        radius: 4
                        color: Constants.track
                        clip: true
                        Row {
                            height: parent.height
                            Rectangle { width: bar.width * node.modelData.solved / node.sent; height: parent.height; color: Constants.phaseAct }
                            Rectangle { width: bar.width * node.modelData.back / node.sent; height: parent.height; color: Constants.phaseFollow }
                            Rectangle { width: bar.width * node.modelData.waiting / node.sent; height: parent.height; color: Constants.phaseCheck }
                            Rectangle { width: bar.width * node.modelData.pending / node.sent; height: parent.height; color: Constants.phaseDo }
                        }
                    }
                    Txt {
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: 96
                        width: parent.width - 8
                        horizontalAlignment: Text.AlignHCenter
                        elide: Text.ElideRight
                        font.pixelSize: 11
                        text: qsTr("派 %1 · 解決 %2 · 累計 %3").arg(node.modelData.sent).arg(node.modelData.solved).arg(node.modelData.solvedTotal)
                        ToolTip.visible: nodeHover.hovered
                        ToolTip.delay: 200
                        ToolTip.text: qsTr("第 %1 輪:派出 %2 個,這一輪解決 %3 個,沒解決 %4 個,等重新檢測 %5 個,還沒回報 %6 個;累計解決 %7 個")
                                          .arg(node.modelData.round).arg(node.modelData.sent).arg(node.modelData.solved).arg(node.modelData.back)
                                          .arg(node.modelData.waiting).arg(node.modelData.pending).arg(node.modelData.solvedTotal)
                        HoverHandler { id: nodeHover }
                    }
                }
            }
        }
        Rectangle { visible: chart.shape === "table"; x: 0; y: chart.legendHeight + chart.headerHeight - 1; width: parent.width; height: 1; color: Constants.line }

        // ---- 左邊的問題名稱:只跟著上下捲 ----
        Flickable {
            id: names
            visible: chart.shape === "table"
            x: 0
            y: chart.legendHeight + chart.headerHeight
            width: chart.leftWidth
            height: parent.height - y
            clip: true
            interactive: false
            contentHeight: chart.bodyHeight
            contentY: body.contentY
            // 滑鼠在左邊滾輪時,捲的是右邊的格子(兩邊一起動)
            WheelHandler {
                onWheel: function (event) {
                    var top = Math.max(0, body.contentHeight - body.height)
                    body.contentY = Math.max(0, Math.min(top, body.contentY - event.angleDelta.y))
                }
            }

            Item {
                width: names.width
                height: chart.bodyHeight
                Repeater {
                    model: chart.pool                    // 只建立看得到的那幾列(見上面 pool 的說明)
                    delegate: AbstractButton {
                        id: line
                        required property int index
                        readonly property int rowIndex: chart.slotRow(index)
                        readonly property var modelData: chart.rows[rowIndex] || chart.blankRow
                        readonly property bool group: modelData.kind === "group"
                        visible: modelData.kind !== "none"
                        y: chart.layout.tops[rowIndex] || 0
                        width: names.width
                        height: group ? chart.groupHeight : chart.rowHeight
                        enabled: !group
                        hoverEnabled: true
                        Accessible.name: group ? modelData.label : modelData.title
                        activeFocusOnTab: false              // 鍵盤走右邊那一列(同一個問題),不用停兩次
                        onHoveredChanged: chart.hoveredRow = hovered ? rowIndex : (chart.hoveredRow === rowIndex ? -1 : chart.hoveredRow)
                        onClicked: popup.show(modelData.fingerprint)
                        background: Rectangle {
                            radius: 6
                            color: !line.group && chart.hoveredRow === line.rowIndex ? Constants.raised : "transparent"
                            border.width: line.visualFocus ? 2 : 0
                            border.color: Constants.focus
                        }
                        contentItem: Item {
                            // 分類的標題
                            Txt {
                                visible: line.group
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 6
                                font.weight: Font.Bold
                                text: line.group ? line.modelData.label : ""
                            }
                            Txt {
                                visible: line.group
                                anchors.right: parent.right
                                anchors.rightMargin: 12
                                anchors.bottom: parent.bottom
                                anchors.bottomMargin: 7
                                font.pixelSize: Constants.sizeTiny
                                color: Constants.phaseAct
                                text: line.group ? qsTr("%1 / %2 已解決").arg(line.modelData.solved).arg(line.modelData.count) : ""
                            }
                            // 一個問題
                            Rectangle {
                                id: dot
                                visible: !line.group
                                x: 6
                                anchors.verticalCenter: parent.verticalCenter
                                width: 8; height: 8; radius: 4
                                color: Constants.severityColor(line.modelData.severity)
                                opacity: line.modelData.phase === "act" ? 0.45 : 1
                            }
                            Txt {
                                visible: !line.group
                                anchors.left: dot.right
                                anchors.leftMargin: 10
                                anchors.right: nowText.left
                                anchors.rightMargin: 10
                                anchors.verticalCenter: parent.verticalCenter
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                                color: line.modelData.phase === "act" ? Constants.inkMuted : Constants.ink
                                text: line.modelData.title
                            }
                            Txt {
                                id: nowText
                                visible: !line.group
                                anchors.right: parent.right
                                anchors.rightMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                width: chart.nowWidth
                                horizontalAlignment: Text.AlignRight
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeTiny
                                color: line.modelData.phase === "act" ? Constants.phaseAct
                                     : line.modelData.followup ? Constants.phaseFollow : Constants.phaseColor(line.modelData.phase || "plan")
                                text: line.modelData.now
                            }
                        }
                    }
                }
            }
        }
        Rectangle { visible: chart.shape === "table"; x: chart.leftWidth - 1; y: chart.legendHeight; width: 1; height: parent.height - y; color: Constants.line }

        // ---- 右下的格子:上下左右都可以捲 ----
        Flickable {
            id: body
            visible: chart.shape === "table"
            x: chart.leftWidth
            y: chart.legendHeight + chart.headerHeight
            width: parent.width - chart.leftWidth
            height: parent.height - y
            clip: true
            contentWidth: chart.gridWidth
            contentHeight: chart.bodyHeight
            boundsBehavior: Flickable.StopAtBounds
            flickableDirection: Flickable.HorizontalAndVerticalFlick
            ScrollBar.vertical: ScrollBar {}
            ScrollBar.horizontal: ScrollBar { policy: body.contentWidth > body.width ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded }

            Item {
                width: chart.gridWidth
                height: chart.bodyHeight
                Repeater {
                    id: strips
                    model: chart.pool                    // 只建立看得到的那幾列(見上面 pool 的說明)
                    delegate: Item {
                        id: strip
                        required property int index
                        readonly property int rowIndex: chart.slotRow(index)
                        readonly property var modelData: chart.rows[rowIndex] || chart.blankRow
                        visible: modelData.kind !== "none"
                        y: chart.layout.tops[rowIndex] || 0
                        width: chart.gridWidth
                        height: modelData.kind === "group" ? chart.groupHeight : chart.rowHeight
                        // 鍵盤:Tab 走到這張表,上下鍵換問題,Enter 或空白鍵看這個問題每一輪的經過
                        objectName: "progressStrip"
                        activeFocusOnTab: strip.modelData.kind === "issue" && strip.rowIndex === chart.tabRow
                        Accessible.role: Accessible.ListItem
                        Accessible.name: strip.modelData.title || strip.modelData.label || ""
                        onActiveFocusChanged: {
                            if (activeFocus) {
                                chart.keyRow = strip.rowIndex
                                chart.hoveredRow = strip.rowIndex
                                Constants.revealInFlickable(strip)
                            } else if (chart.hoveredRow === strip.rowIndex) {
                                chart.hoveredRow = -1
                            }
                        }
                        // 捲動之後這個項目換成顯示別的列:焦點不能留在已經不是原本那個問題的列上
                        onRowIndexChanged: if (activeFocus && rowIndex !== chart.keyRow) body.forceActiveFocus()
                        Keys.onPressed: function (event) {
                            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
                                popup.show(strip.modelData.fingerprint)
                                event.accepted = true
                            } else if (event.key === Qt.Key_Down || event.key === Qt.Key_Up) {
                                chart.focusRow(strip.rowIndex, event.key === Qt.Key_Down ? 1 : -1)
                                event.accepted = true
                            }
                        }
                        Rectangle {
                            anchors.fill: parent
                            visible: strip.modelData.kind === "issue" && chart.hoveredRow === strip.rowIndex
                            color: Constants.raised
                            border.width: strip.activeFocus ? 2 : 0
                            border.color: Constants.focus
                        }
                        Repeater {
                            model: strip.modelData.kind === "issue" ? chart.rounds.length : 0     // 格子的數量固定,換列時只換內容
                            delegate: Rectangle {
                                required property int index
                                readonly property string modelData: strip.modelData.cells[index] || ""
                                x: index * chart.cellWidth + 5
                                anchors.verticalCenter: parent.verticalCenter
                                width: chart.cellWidth - 10
                                height: 22
                                radius: 5
                                color: modelData === "" ? Constants.tint(Constants.ink, 0.03)
                                                        : Constants.tint(chart.cellColor(modelData), modelData === "done" ? 1 : 0.22)
                                border.width: modelData === "" || modelData === "done" ? 0 : 1
                                border.color: chart.cellColor(modelData)
                                Txt {
                                    anchors.centerIn: parent
                                    font.pixelSize: 11
                                    color: parent.modelData === "done" ? Constants.phaseAct : chart.cellColor(parent.modelData)
                                    text: chart.cellText(parent.modelData)
                                }
                            }
                        }
                        MouseArea {
                            Accessible.role: Accessible.Button
                            Accessible.name: qsTr("進程圖的這一格")
                            anchors.fill: parent
                            enabled: strip.modelData.kind === "issue"
                            hoverEnabled: true
                            cursorShape: enabled ? Qt.PointingHandCursor : Qt.ArrowCursor
                            onEntered: chart.hoveredRow = strip.rowIndex
                            onExited: if (chart.hoveredRow === strip.rowIndex) chart.hoveredRow = -1
                            onClicked: popup.show(strip.modelData.fingerprint)
                        }
                    }
                }
            }
        }

        // 篩選後沒有任何問題:說清楚,不要只留一片空白
        Column {
            visible: chart.rows.length === 0 && chart.shape === "table"
            anchors.horizontalCenter: parent.horizontalCenter
            y: chart.legendHeight + chart.headerHeight + 70
            spacing: 10
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                font.pixelSize: Constants.sizeLead
                text: chart.filterText() !== "" ? qsTr("「%1」目前是 0 個,沒有問題可以顯示。").arg(chart.filterText())
                                               : qsTr("沒有可以顯示的問題。")
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                muted: true
                font.pixelSize: Constants.sizeSmall
                text: qsTr("上面的時間軸是全部問題的統計,不受篩選影響。")
            }
            ActionButton {
                glyph: Constants.icoTabFindings
                anchors.horizontalCenter: parent.horizontalCenter
                visible: chart.filterText() !== ""
                text: qsTr("看全部的問題")
                onClicked: { Backend.setView(""); if (Backend.filterPhase !== "") Backend.setPhase(Backend.filterPhase); Backend.setFilter("", "", "", "") }
            }
        }
    }

    IssuePopup { id: popup }
}
