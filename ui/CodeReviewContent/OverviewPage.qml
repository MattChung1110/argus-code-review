import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 總覽:這個專案的健檢報告首頁。
// 第一張紙是結論:一個大數字(健康分數)、一枚判定章、一段總評;其餘資訊都是一般大小的文字。
// 檢測完成時,各區塊依閱讀順序錯開進場、分數滾到定位、判定章落下,然後整頁停住。
Flickable {
    id: page

    readonly property int inner: width - Constants.side * 2
    readonly property var levels: [
        { "key": "critical", "label": qsTr("嚴重") },
        { "key": "high", "label": qsTr("高") },
        { "key": "medium", "label": qsTr("中") },
        { "key": "low", "label": qsTr("低") }
    ]

    contentWidth: width
    contentHeight: lastRow.y + lastRow.height + Constants.side
    boundsBehavior: Flickable.StopAtBounds
    clip: true
    ScrollBar.vertical: ScrollBar {}

    Connections {
        target: Backend
        ignoreUnknownSignals: true
    }

    // ================= 這次有工具執行失敗:結果可能不完整 =================
    readonly property var failedTools: (Backend.tools || []).filter(function (t) { return t.state === "failed" })
    Rectangle {
        id: failNotice
        objectName: "overviewToolFailure"
        visible: page.failedTools.length > 0
        x: Constants.side
        y: 20
        width: page.inner
        height: visible ? failRow.implicitHeight + 24 : 0
        radius: Constants.cardRadius
        color: Constants.tint(Constants.high, 0.12)
        border.width: 1
        border.color: Constants.tint(Constants.high, 0.45)
        Accessible.role: Accessible.AlertMessage
        Accessible.name: failText.text

        Row {
            id: failRow
            x: Constants.pad
            anchors.verticalCenter: parent.verticalCenter
            spacing: 12
            Icon { glyph: Constants.icoWarning; size: 16; color: Constants.high; anchors.verticalCenter: parent.verticalCenter }
            Txt {
                id: failText
                width: page.inner - Constants.pad * 2 - 16 - 24 - checksButton.width
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.WordWrap
                text: Constants.plural(qsTr("這次有 %1 個工具執行失敗(%2),結果可能不完整。到「檢查項目」看是哪些檢查沒有結果;確認工具裝好之後再檢測一次。")
                      .arg(page.failedTools.length)
                      .arg(page.failedTools.map(function (t) { return t.label }).join(Constants.listSep)))
            }
            ActionButton {
                id: checksButton
                glyph: Constants.icoCheck
                text: qsTr("看檢查項目")
                anchors.verticalCenter: parent.verticalCenter
                onClicked: Backend.setPage("checks")
            }
        }
    }

    // ================= 結論 =================
    Reveal {
        id: verdictBlock
        order: 0
        x: Constants.side
        y: failNotice.visible ? failNotice.y + failNotice.height + 16 : 20
        width: page.inner
        height: verdictSheet.height

        Rectangle {
            id: verdictSheet
            width: parent.width
            height: Math.max(leftColumn.y + leftColumn.height + 24, summaryColumn.y + summaryColumn.height + 28)
            radius: Constants.cardRadius
            color: Constants.card

            // ---- 左:分數與判定 ----
            Txt {
                id: gradeHeading
                x: Constants.pad
                y: 22
                text: qsTr("健康評級")
                font.weight: Font.Bold
            }
            // 小小的 i:五個評級各代表什麼、現在這個是怎麼算出來的
            AbstractButton {
                id: gradeInfoButton
                anchors.left: gradeHeading.right
                anchors.leftMargin: 8
                anchors.verticalCenter: gradeHeading.verticalCenter
                width: 20; height: 20
                hoverEnabled: true
                Accessible.name: qsTr("評級說明")
                ToolTip.visible: hovered
                ToolTip.delay: 300
                ToolTip.text: qsTr("看五個評級各代表什麼")
                background: Rectangle {
                    radius: 10
                    color: gradeInfoButton.hovered ? Constants.primarySoft : "transparent"
                    border.width: gradeInfoButton.visualFocus ? 2 : 1
                    border.color: gradeInfoButton.hovered || gradeInfoButton.visualFocus ? Constants.primary : Constants.inkFaint
                }
                contentItem: Text {
                    text: "i"
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    font.family: "Georgia"
                    font.italic: true
                    font.pixelSize: 13
                    font.weight: Font.Bold
                    color: gradeInfoButton.hovered ? Constants.primary : Constants.inkMuted
                }
                onClicked: gradeInfo.open()
            }
            GradeInfo { id: gradeInfo }
            Text {
                textFormat: Text.PlainText
                id: score
                x: Constants.pad - 2
                y: 34
                text: Backend.grade.letter || "—"
                font.family: Constants.numberFamily
                font.pixelSize: Constants.sizeScore + 8
                font.weight: Font.DemiBold
                color: Constants.gradeColor(Backend.grade.letter || "")
            }
            Column {
                anchors.left: score.right
                anchors.leftMargin: 16
                anchors.bottom: score.bottom
                anchors.bottomMargin: 26
                spacing: 2
                Txt {
                    text: Constants.tx(Backend.grade.title)
                    font.pixelSize: Constants.sizeLead
                    font.weight: Font.Bold
                    color: Constants.gradeColor(Backend.grade.letter || "")
                }
                Txt {
                    text: Constants.plural(qsTr("%1 分").arg(Backend.healthScore.toFixed(1)))
                    color: Constants.inkMuted
                    font.family: Constants.numberFamily
                    font.pixelSize: Constants.sizeLead
                }
            }
            // 這裡原本蓋一個「通過/不通過」的章。現在只看評級(A 到 E);門檻的原因仍然列在下面
            // 分數下面:判定的原因,然後是待處理的問題數與和上次的差異。這一欄填滿,不留空白
            Column {
                id: leftColumn
                x: Constants.pad
                y: 160
                width: 420
                spacing: 12

                // 評級代表的狀況
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    lineHeight: 1.35
                    text: Constants.tx(Backend.grade.meaning)
                }
                Txt {
                    width: parent.width
                    visible: (Backend.grade.capped || "") !== ""
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.high
                    text: (Backend.grade.capped || "") + qsTr("(只看分數的話是 %1)").arg(Backend.grade.byScore || "")
                }
                Row {
                    spacing: 12
                    Txt {
                        id: scoreWord
                        text: qsTr("建議:") + Constants.tx(Backend.grade.action)
                        width: Math.min(implicitWidth, leftColumn.width)
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.inkMuted
                    }
                }
                Row {
                    spacing: 12
                    Txt {
                        visible: Backend.grade.live === true && (Backend.grade.changedSinceScan || 0) !== 0
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.primary
                        text: qsTr("檢測當時 %1 分,標記之後 %2 分").arg(Number(Backend.grade.stored || 0).toFixed(1)).arg(Backend.healthScore.toFixed(1))
                    }
                    Txt {
                        font.pixelSize: Constants.sizeSmall
                        visible: Backend.hasPrevious
                        color: Constants.inkMuted
                        text: Backend.scoreDelta === 0 ? qsTr("和上次一樣")
                            : (Backend.scoreDelta > 0 ? qsTr("比上次高 %1 分") : qsTr("比上次低 %1 分"))
                                  .arg(Math.abs(Backend.scoreDelta).toFixed(1))
                    }
                }
                Column {
                    width: parent.width
                    spacing: 3
                    visible: Backend.gate.reasons.length > 0
                    Repeater {
                        model: Backend.gate.reasons
                        delegate: Txt {
                            required property var modelData
                            width: parent.width
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            lineHeight: 1.3
                            text: modelData.text
                            color: modelData.level === "fail" ? Constants.critical
                                 : modelData.level === "warn" ? Constants.high : Constants.inkMuted
                        }
                    }
                }

                Rectangle { width: parent.width; height: 1; color: Constants.line }

                Txt {
                    text: qsTr("待處理的問題")
                    font.weight: Font.Bold
                }
                Row {
                    x: -10
                    spacing: 2
                    Repeater {
                        model: page.levels
                        delegate: AbstractButton {
                            Accessible.role: Accessible.Button
                            Accessible.name: tally.modelData.label + " " + tally.n
                            Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, tally, null, -1) }
                            id: tally
                            required property var modelData
                            readonly property int n: Backend.severityCounts[modelData.key]
                            height: 40
                            leftPadding: 10
                            rightPadding: 12
                            hoverEnabled: true
                            background: Rectangle {
                                radius: Constants.radius
                                color: tally.hovered ? Constants.hover : "transparent"
                                border.width: tally.visualFocus ? 2 : 0
                                border.color: Constants.focus
                                Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                            }
                            contentItem: Row {
                                spacing: 8
                                Txt {
                                    anchors.verticalCenter: parent.verticalCenter
                                    anchors.verticalCenterOffset: 4
                                    text: tally.modelData.label
                                    color: Constants.inkMuted
                                }
                                RollNumber {
                                    anchors.verticalCenter: parent.verticalCenter
                                    value: String(tally.n)
                                    pixelSize: 28
                                    // 紅字只給真的有的異常
                                    color: tally.n === 0 ? Constants.inkGhost : Constants.severityColor(tally.modelData.key)
                                }
                            }
                            onClicked: { Backend.setFilter(modelData.key, "", "", ""); Backend.setPage("findings") }
                        }
                    }
                }
                // 佔比條:只是輔助,細細一條
                Row {
                    id: shareBar
                    width: parent.width
                    height: 6
                    spacing: 2
                    visible: Backend.countedTotal > 0
                    Repeater {
                        model: page.levels
                        delegate: Rectangle {
                            required property var modelData
                            readonly property int n: Backend.severityCounts[modelData.key]
                            visible: n > 0
                            width: Math.max(6, (shareBar.width - 6) * n / Math.max(Backend.countedTotal, 1))
                            height: parent.height
                            radius: 3
                            color: Constants.severityColor(modelData.key)
                        }
                    }
                }
                // 技術債:全部修完大約要多久(依嚴重度粗估;滑過看怎麼估、最花時間的規則)
                Txt {
                    id: debtLine
                    visible: Backend.countedTotal > 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkMuted
                    font.pixelSize: Constants.sizeSmall
                    text: Backend.debtEstimate.hours >= 8
                          ? Constants.plural(qsTr("全部修完大約要 %1 小時(約 %2 個工作天)").arg(Backend.debtEstimate.hours).arg(Backend.debtEstimate.days))
                          : Constants.plural(qsTr("全部修完大約要 %1 小時").arg(Backend.debtEstimate.hours))
                    HoverHandler { id: debtHover }
                    ToolTip.visible: debtHover.hovered
                    ToolTip.delay: 300
                    ToolTip.text: qsTr("粗估:嚴重 60 分鐘、高 30 分鐘、中 15 分鐘、低 5 分鐘一個;循環依賴、重複的程式碼、太複雜的函式另外估。只用來排工作量。")
                                  + (Backend.debtEstimate.rules.length > 0
                                     ? "\n" + qsTr("最花時間的規則:") + Backend.debtEstimate.rules.map(function (r) { return r.rule + " " + r.hours + "h" }).join(Constants.listSep)
                                     : "")
                }
                Txt {
                    visible: Backend.hasDiff
                    topPadding: 2
                    text: qsTr("和上次比(只算確認的問題)")
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    font.weight: Font.Bold
                }
                Row {
                    x: -8
                    spacing: 0
                    visible: Backend.hasDiff
                    Repeater {
                        model: [
                            { "key": "new", "label": Constants.tx("新增"), "tone": Constants.high, "status": "new" },
                            { "key": "reappeared", "label": qsTr("復發"), "tone": Constants.critical, "status": "reappeared" },
                            { "key": "persisting", "label": qsTr("還沒解決"), "tone": Constants.inkMuted, "status": "persisting" },
                            { "key": "fixed", "label": qsTr("已修好"), "tone": Constants.ok, "status": "" }
                        ]
                        delegate: AbstractButton {
                            Accessible.role: Accessible.Button
                            Accessible.name: diffItem.modelData.label + " " + diffItem.n
                            Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, diffItem, null, -1) }
                            id: diffItem
                            required property var modelData
                            readonly property int n: Backend.diffSummary[modelData.key]
                            height: 34
                            leftPadding: 8
                            rightPadding: 8
                            hoverEnabled: true
                            background: Rectangle {
                                radius: Constants.radius
                                color: diffItem.hovered ? Constants.hover : "transparent"
                                border.width: diffItem.visualFocus ? 2 : 0
                                border.color: Constants.focus
                            }
                            contentItem: Row {
                                spacing: 6
                                Txt {
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: diffItem.modelData.label
                                    color: Constants.inkMuted
                                    font.pixelSize: Constants.sizeSmall
                                }
                                RollNumber {
                                    anchors.verticalCenter: parent.verticalCenter
                                    value: String(diffItem.n)
                                    pixelSize: Constants.sizeLead + 2
                                    color: diffItem.n === 0 ? Constants.inkGhost : diffItem.modelData.tone
                                }
                            }
                            onClicked: {
                                if (modelData.key === "fixed") {
                                    Backend.setPage("history")
                                } else {
                                    Backend.showStatus(modelData.status)
                                }
                            }
                        }
                    }
                }
                Txt {
                    width: parent.width
                    visible: !Backend.hasDiff
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeSmall
                    text: qsTr("這是第一次檢測。下次檢測時,這裡會列出哪些是新的、哪些修好了。")
                }
            }

            Rectangle {
                x: 472
                y: 24
                width: 1
                height: parent.height - 48
                color: Constants.line
            }

            // ---- 右:總評 ----
            Column {
                id: summaryColumn
                x: 500
                y: 22
                width: parent.width - x - Constants.pad
                spacing: 10

                Txt {
                    // 總評是檢測當時寫的;之後的標記改變了分數時,在標題上說清楚,不然內文的數字會和左邊對不起來
                    text: (Backend.summary.by_ai ? qsTr("總評(AI 撰寫)") : qsTr("總評"))
                          + (Backend.grade.live === true && (Backend.grade.changedSinceScan || 0) !== 0
                             ? qsTr(" · 檢測當時寫的,還沒有反映之後的標記") : "")
                    font.weight: Font.Bold
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeLead - 1
                    lineHeight: 1.55
                    text: Constants.joinText(Backend.summary.summary, Backend.summary.diff_note || "")
                }
                Column {
                    width: parent.width
                    spacing: 6
                    visible: Backend.summary.priorities.length > 0
                    Txt {
                        topPadding: 4
                        text: qsTr("建議的處理順序")
                        color: Constants.inkFaint
                        font.pixelSize: Constants.sizeTiny
                        font.weight: Font.Bold
                    }
                    Repeater {
                        model: Backend.summary.priorities
                        delegate: Row {
                            required property string modelData
                            required property int index
                            spacing: 8
                            Text {
                                textFormat: Text.PlainText
                                width: 14
                                text: index + 1
                                font.family: Constants.numberFamily
                                font.pixelSize: Constants.sizeBody
                                font.weight: Font.DemiBold
                                color: Constants.inkFaint
                            }
                            Txt {
                                width: summaryColumn.width - 22
                                wrapMode: Text.WordWrap
                                lineHeight: 1.4
                                color: Constants.inkMuted
                                text: modelData
                            }
                        }
                    }
                }
            }
        }
    }

    // ---- 主動提醒(第 1 代的突變,第 25 代轉正):檢測完,說出依這次檢測最值得先問的一件事,按一下就去問 ----
    // 第 36 代:原本浮在右下角跟著捲動,會蓋住「這次的變化」的檔案路徑;改成放在結論下面、跟著版面排,不蓋任何內容。
    // 按 × 收起來,這一次檢測不再出現(收起來時高度是 0,下面的區塊往上接)
    property int hintDismissed: -1
    readonly property var proactive: (Backend.askSuggestions || []).filter(function (s) { return s.kind === "scan" })[0]
    Rectangle {
        id: proactiveHint
        objectName: "proactiveHint"
        visible: Backend.hasResults && page.proactive !== undefined
                 && page.hintDismissed !== Backend.history.length
        x: Constants.side
        anchors.top: verdictBlock.bottom
        anchors.topMargin: visible ? Constants.gutter : 0
        width: page.inner
        height: visible ? Math.max(hintColumn.implicitHeight, askHintButton.height) + 28 : 0
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.line
        Icon {
            id: hintIcon
            x: Constants.pad
            y: 16
            glyph: Constants.icoChat
            size: 16
            color: Constants.primary
        }
        Column {
            id: hintColumn
            anchors.left: hintIcon.right
            anchors.leftMargin: 12
            anchors.right: askHintButton.left
            anchors.rightMargin: 20
            y: 14
            spacing: 6
            Txt { text: qsTr("依這次檢測,建議你先問"); muted: true; font.pixelSize: Constants.sizeSmall }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                text: page.proactive ? page.proactive.question : ""
            }
            // AI 還不能用:先說原因與下一步(第 3 代,P34;和問答頁一樣)
            Txt {
                objectName: "hintNotReady"
                visible: Backend.askReady.length > 0
                width: parent.width
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeTiny
                color: Constants.medium
                text: Backend.askReady
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: page.proactive ? qsTr("依據:%1").arg(page.proactive.basis) : ""
            }
        }
        ActionButton {
            id: askHintButton
            anchors.right: hintClose.left
            anchors.rightMargin: 12
            anchors.verticalCenter: parent.verticalCenter
            glyph: Constants.icoChat
            implicitHeight: 32
            enabled: Backend.askReady.length === 0
            text: qsTr("問這個")
            onClicked: {
                var question = page.proactive.question
                page.hintDismissed = Backend.history.length
                Backend.setPage("ask")
                Backend.askQuestion(question)
            }
        }
        AbstractButton {
            id: hintClose
            anchors.right: parent.right
            anchors.top: parent.top
            anchors.margins: 8
            width: 28
            height: 28
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("收起這個提醒")
            ToolTip.visible: hovered
            ToolTip.delay: 300
            ToolTip.text: qsTr("收起這個提醒")
            contentItem: Icon { glyph: Constants.icoCancel; size: 12; color: Constants.inkMuted; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
            background: Rectangle { radius: 14; color: parent.hovered ? Constants.hover : "transparent" }
            hoverEnabled: true
            onClicked: page.hintDismissed = Backend.history.length
        }
    }

    // ================= 先處理什麼、分數走勢 =================
    // ================= 立體網狀圖:整個專案,以及「問題集中在哪」 =================
    // ================= 這次的變化:改了哪些檔案、因此多了哪些問題 =================
    Item {
        id: changesBlock
        readonly property var c: Backend.changes
        readonly property var risk: c.risk || ({ "known": false, "counts": {}, "files": [], "depthNote": "" })
        readonly property bool shown: c.known || c.newCount > 0 || c.recentCount > 0 || (c.overdueCount || 0) > 0
        x: Constants.side
        anchors.top: proactiveHint.bottom
        anchors.topMargin: shown ? Constants.gutter : 0
        width: page.inner
        height: !shown ? 0 : Math.max(c.newCount > 0 ? Math.min(c.newCount, 8) * 34 + 150 : 150,
                                    changedColumn.height + 94)
        visible: shown

        Card {
            anchors.fill: parent
            title: qsTr("這次的變化")
            note: changesBlock.c.scoreBefore >= 0
                  ? qsTr("健康分數 %1 → %2(%3%4)").arg(changesBlock.c.scoreBefore.toFixed(1)).arg(Backend.healthScore.toFixed(1))
                        .arg(Backend.healthScore - changesBlock.c.scoreBefore > 0 ? "+" : "").arg((Backend.healthScore - changesBlock.c.scoreBefore).toFixed(1))
                  : ""

            // 左邊:改了哪些檔案
            Column {
                id: changedColumn
                width: 330
                spacing: 6
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                    objectName: "changesFileHeading"
                    text: changesBlock.c.first ? qsTr("這是第一次檢測;下次檢測時會和這次比,列出改了哪些檔案。")
                        : !changesBlock.c.known ? qsTr("上一版沒有留下檔案內容的紀錄")
                        : changesBlock.c.fileCount === 0 ? qsTr("和上一版比,沒有檔案改過")
                        : Constants.plural(qsTr("和上一版比,%1 個檔案不一樣").arg(changesBlock.c.fileCount))
                }
                // 改動的風險分級(第 3 代,參考 Trail of Bits 的 differential-review)。
                // 第 10 輪選定「分級摘要」:原因與「先看哪幾個」直接寫出來;逐檔標示只多一個字,看不出為什麼,已移除
                Column {
                    objectName: "riskSummary"
                    visible: changesBlock.risk.known
                    width: parent.width
                    spacing: 3
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        color: (changesBlock.risk.counts.high || 0) > 0 ? Constants.high : Constants.ink
                        text: qsTr("依風險分級:高 %1、中 %2、低 %3").arg(changesBlock.risk.counts.high || 0)
                              .arg(changesBlock.risk.counts.medium || 0).arg(changesBlock.risk.counts.low || 0)
                    }
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                        text: changesBlock.risk.depthNote
                    }
                    Repeater {
                        model: changesBlock.risk.files.filter(function (f) { return f.tier === "high" }).slice(0, 5)
                        delegate: Column {
                            required property var modelData
                            width: changedColumn.width
                            topPadding: 2
                            Txt {
                                width: parent.width
                                elide: Text.ElideMiddle
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeTiny
                                text: modelData.path
                            }
                            Txt {
                                width: parent.width
                                elide: Text.ElideRight
                                font.pixelSize: 11
                                color: modelData.untested ? Constants.high : Constants.inkFaint
                                text: modelData.reasons
                            }
                        }
                    }
                }
                Repeater {
                    model: changesBlock.c.files.slice(0, Math.max(2, Math.min(8, changesBlock.c.newCount + 1)))
                    delegate: Item {
                        required property var modelData
                        width: changedColumn.width
                        height: 20
                        Txt {
                            id: kindTag
                            width: Math.max(34, implicitWidth)       // 英文的 Changed、Removed 比兩個中文字寬
                            text: Constants.tx(modelData.kindLabel)
                            font.pixelSize: Constants.sizeTiny
                            color: modelData.kind === "removed" ? Constants.inkFaint : Constants.primary
                        }
                        Txt {
                            x: kindTag.width + 6
                            width: parent.width - x
                            text: modelData.path
                            elide: Text.ElideMiddle
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeTiny
                            color: Constants.inkMuted
                        }
                    }
                }
                Txt {
                    visible: (changesBlock.c.linesNote || "") !== ""
                    width: parent.width
                    wrapMode: Text.Wrap
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.35
                    color: Constants.inkMuted
                    text: changesBlock.c.linesNote || ""
                }
                Txt {
                    visible: (changesBlock.c.unseenNote || "") !== ""
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.35
                    color: Constants.high
                    text: changesBlock.c.unseenNote || ""
                }
                Txt {
                    visible: changesBlock.c.recheck.length > 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeTiny
                    lineHeight: 1.35
                    color: Constants.inkFaint
                    text: Constants.plural(qsTr("另外 %1 個檔案自己沒改,但匯入了改過的檔案,AI 也重新看過。").arg(changesBlock.c.recheck.length))
                }
                // 改之前和改之後比:哪幾行改到了判斷或計算。不是說改錯了,是這幾行最該由人確認
                Txt {
                    visible: (changesBlock.c.riskyTotal || 0) > 0
                    width: parent.width
                    topPadding: 6
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    font.weight: Font.Bold
                    color: Constants.medium
                    text: Constants.plural(qsTr("有 %1 行改到了程式的判斷或計算,請確認是故意的").arg(changesBlock.c.riskyTotal || 0))
                }
                Repeater {
                    model: changesBlock.c.risky || []
                    delegate: Column {
                        required property var modelData
                        width: changedColumn.width
                        spacing: 1
                        Txt {
                            width: parent.width
                            elide: Text.ElideMiddle
                            font.pixelSize: Constants.sizeTiny
                            text: modelData.label + "  " + modelData.location
                        }
                        Txt {
                            width: parent.width
                            elide: Text.ElideRight
                            font.family: Constants.codeFamily
                            font.pixelSize: 11
                            color: Constants.inkFaint
                            text: modelData.before + "  →  " + modelData.after
                        }
                    }
                }
            }

            // 右邊:因此多了哪些問題
            Column {
                anchors.left: changedColumn.right
                anchors.leftMargin: 40
                anchors.right: parent.right
                spacing: 4
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                    color: changesBlock.c.newCount > 0 ? Constants.high : Constants.ink
                    // 數的是確認的問題(和左邊的嚴重度、「和上次比」同一批);僅供參考的推測另外寫出來,數字才對得起來
                    objectName: "freshTitle"
                    text: (changesBlock.c.first ? Constants.plural(qsTr("這次找到 %1 個待處理的問題").arg(changesBlock.c.newCount))
                           : changesBlock.c.newCount > 0 ? Constants.plural(qsTr("新出現 %1 個問題").arg(changesBlock.c.newCount))
                                                          : qsTr("沒有新出現的問題"))
                          + ((changesBlock.c.referenceCount || 0) > 0
                             ? qsTr("(另有 %1 個僅供參考的推測沒有算進來)").arg(changesBlock.c.referenceCount) : "")
                }
                Txt {
                    visible: changesBlock.c.note !== ""
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    lineHeight: 1.45
                    font.pixelSize: Constants.sizeSmall
                    text: Constants.tx(changesBlock.c.note)
                }
                Repeater {
                    model: changesBlock.c["new"]
                    delegate: AbstractButton {
                        Accessible.role: Accessible.ListItem
                        Accessible.name: newRow.modelData.title
                        Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, newRow, null, -1) }
                        id: newRow
                        required property var modelData
                        width: parent.width
                        height: 32
                        hoverEnabled: true
                        background: Rectangle {
                            radius: Constants.radius
                            color: newRow.hovered ? Constants.hover : "transparent"
                            border.width: newRow.visualFocus ? 2 : 0
                            border.color: Constants.focus
                        }
                        contentItem: Item {
                            Rectangle {
                                id: newDot
                                x: 6
                                anchors.verticalCenter: parent.verticalCenter
                                width: 8
                                height: 8
                                radius: 4
                                color: Constants.severityColor(newRow.modelData.severity)
                            }
                            Txt {
                                id: newLevel
                                anchors.left: newDot.right
                                anchors.leftMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                width: Math.max(34, implicitWidth)       // 英文的 Critical 比兩個中文字寬:寬度跟著字,不然會壓到標題(第 35 代 Medium 的做法)
                                text: Constants.tx(newRow.modelData.severityLabel)
                                font.pixelSize: Constants.sizeTiny
                                color: Constants.severityColor(newRow.modelData.severity)
                            }
                            Txt {
                                anchors.left: newLevel.right
                                anchors.right: newWhere.left
                                anchors.rightMargin: 12
                                anchors.verticalCenter: parent.verticalCenter
                                text: newRow.modelData.title
                                elide: Text.ElideRight
                                font.pixelSize: Constants.sizeSmall
                            }
                            Txt {
                                id: newWhere
                                anchors.right: parent.right
                                anchors.rightMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                width: Math.min(implicitWidth, 300)
                                text: newRow.modelData.location
                                elide: Text.ElideMiddle
                                muted: true
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeTiny
                            }
                        }
                        onClicked: Backend.showFinding(modelData.fingerprint)
                    }
                }
                Row {
                    spacing: 16
                    topPadding: 6
                    ActionButton {
                        glyph: Constants.icoTabFindings
                        visible: changesBlock.c.newCount > 8
                        implicitHeight: 30
                        text: Constants.plural(qsTr("看全部 %1 個新問題").arg(changesBlock.c.newCount))
                        onClicked: { Backend.setFilter("", "", "new", ""); Backend.setPage("findings") }
                    }
                    ActionButton {
                        glyph: Constants.icoTabFindings
                        visible: changesBlock.c.recentCount > 0
                        implicitHeight: 30
                        text: qsTr("前兩版出現、還沒處理的 %1 個").arg(changesBlock.c.recentCount)
                        onClicked: { Backend.setFilter("", "", "recent", ""); Backend.setPage("findings") }
                    }
                    ActionButton {
                        objectName: "overdueButton"
                        glyph: Constants.icoWarning
                        visible: (changesBlock.c.overdueCount || 0) > 0
                        implicitHeight: 30
                        text: Constants.plural(qsTr("放太久沒處理的 %1 個").arg(changesBlock.c.overdueCount || 0))
                        onClicked: { Backend.setFilter("", "", "overdue", ""); Backend.setPage("findings") }
                    }
                    ActionButton {
                        // 誰手上的待處理最多,點了只看他的(第 8 代的突變,第 12 代轉正)
                        objectName: "ownerLoadButton"
                        readonly property var leader: Backend.ownerLoad.length > 0 ? Backend.ownerLoad[0] : null
                        glyph: Constants.icoFilter
                        visible: leader !== null
                        implicitHeight: 30
                        text: leader ? qsTr("%1 手上最多:%2 個(嚴重與高 %3)").arg(leader.owner).arg(leader.open).arg(leader.severe) : ""
                        onClicked: { Backend.setFilter("", "", "", "", leader.owner); Backend.setPage("findings") }
                    }
                    ActionButton {
                        // 第 12 代的突變,第 17 代轉正:接受風險超過半年的,該再看一次
                        objectName: "reviewButton"
                        glyph: Constants.icoAcceptRisk
                        visible: (changesBlock.c.reviewCount || 0) > 0
                        implicitHeight: 30
                        text: Constants.plural(qsTr("接受風險超過半年的 %1 個,該複查了").arg(changesBlock.c.reviewCount || 0))
                        onClicked: { Backend.setFilter("", "", "review", ""); Backend.setPage("findings") }
                    }
                    ActionButton {
                        // 這週還沒看過週報時提醒一次,按了複製、這週不再出現(第 11 代的突變,第 13 代轉正)
                        objectName: "weeklyButton"
                        glyph: Constants.icoCopy
                        visible: Backend.weeklyDue
                        implicitHeight: 30
                        text: qsTr("複製這週的週報")
                        onClicked: Backend.copyWeeklyReport()
                    }
                }
            }
        }
    }

    Reveal {
        id: vizRow
        order: 1
        x: Constants.side
        anchors.top: changesBlock.bottom
        anchors.topMargin: Constants.gutter
        width: page.inner
        height: Math.max(560, page.height - 40)        // 和架構圖頁的立體圖一樣大

        Rectangle {
            id: neuroBox
            anchors.fill: parent
            radius: Constants.cardRadius
            color: Constants.space
            clip: true
            // 立體網狀圖很重(大型專案要將近一秒、佔兩三百 MB 記憶體,而且建過就不會還給系統),
            // 又在第一個畫面的下方:真的捲到看得見(露出 80 像素)才建立。沒往下捲的人不用付這份記憶體。
            readonly property bool near: page.contentY + page.height >= vizRow.y + 80
            // 有檢測結果、而且不是正在開專案時才算數:還沒有專案時總覽很短,不能因為「靠近」就先建立;
            // 開另一個專案時先收起來,開完捲到附近再建立(開專案時不用重建一張看不到的圖)
            readonly property bool ready: Backend.state === "results" && Backend.opening === ""
            // 開完專案時各區塊是依序出現的,一開始總覽還很短、看起來「靠近」:靠近之後停一下還在附近才建立
            property bool seen: false
            onNearChanged: settle.restart()
            onReadyChanged: { if (!ready) seen = false; settle.restart() }
            Component.onCompleted: settle.restart()
            Timer {
                id: settle
                interval: 900
                onTriggered: if (neuroBox.near && neuroBox.ready) neuroBox.seen = true
            }
            Loader {
                id: neuroSlot
                objectName: "overviewNeuro"
                anchors.fill: parent
                active: parent.seen
                asynchronous: true
                sourceComponent: NeuroGraph {}
            }
            LoadingVeil {
                busy: neuroSlot.status === Loader.Loading
                expected: 1.0
                text: qsTr("正在畫網狀圖…")
            }
        }
    }

    Item {
        id: secondRow
        x: Constants.side
        anchors.top: vizRow.bottom
        anchors.topMargin: Constants.gutter
        width: page.inner
        height: 332

        Reveal {
            id: priorityBlock
            order: 2
            width: parent.width - trendBlock.width - Constants.gutter
            height: parent.height

            Card {
                anchors.fill: parent
                title: qsTr("建議先處理")
                note: qsTr("嚴重度高、新出現的排前面")

                Column {
                    x: -Constants.rowPad
                    width: parent.width + Constants.rowPad * 2
                    Repeater {
                        model: Backend.priorityList.slice(0, 5)
                        delegate: AbstractButton {
                            Accessible.role: Accessible.ListItem
                            Accessible.name: item.modelData.title
                            Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, item, null, -1) }
                            id: item
                            required property var modelData
                            width: parent.width
                            height: 52
                            hoverEnabled: true
                            background: Rectangle {
                                radius: Constants.radius
                                color: item.hovered ? Constants.raised : "transparent"
                                border.width: item.visualFocus ? 2 : 0
                                border.color: Constants.focus
                                Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                            }
                            contentItem: Item {
                                Txt {
                                    id: level
                                    x: Constants.rowPad
                                    y: 8
                                    width: Math.max(36, implicitWidth + 6)    // 寬度跟著字:英文的 Critical 不會壓到標題
                                    text: Constants.tx(item.modelData.severityLabel)
                                    font.weight: Font.Bold
                                    color: Constants.severityColor(item.modelData.severity)
                                }
                                Txt {
                                    anchors.left: level.right
                                    anchors.right: when.left
                                    anchors.rightMargin: 12
                                    y: 8
                                    text: item.modelData.title
                                    elide: Text.ElideRight
                                }
                                Txt {
                                    anchors.left: level.right
                                    anchors.right: when.left
                                    anchors.rightMargin: 12
                                    y: 29
                                    text: item.modelData.location
                                    elide: Text.ElideMiddle
                                    color: Constants.inkFaint
                                    font.family: Constants.codeFamily
                                    font.pixelSize: Constants.sizeTiny
                                }
                                Txt {
                                    id: when
                                    anchors.right: parent.right
                                    anchors.rightMargin: Constants.rowPad
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: Constants.tx(item.modelData.statusLabel)
                                    color: Constants.inkFaint
                                    font.pixelSize: Constants.sizeTiny
                                }
                            }
                            onClicked: Backend.showFinding(modelData.fingerprint)
                        }
                    }
                }
                Txt {
                    visible: Backend.priorityList.length === 0
                    text: qsTr("目前沒有需要處理的問題。")
                    color: Constants.ok
                }
            }
        }

        Reveal {
            id: trendBlock
            order: 3
            anchors.right: parent.right
            width: Math.round(parent.width * 0.40)
            height: parent.height

            Card {
                anchors.fill: parent
                title: qsTr("分數走勢")
                note: Constants.plural(qsTr("共 %1 次檢測").arg(Backend.history.length))
                TrendChart { anchors.fill: parent }
            }
        }
    }

    // ================= 檔案、拖延、這次檢測 =================
    Item {
        id: lastRow
        x: Constants.side
        anchors.top: secondRow.bottom
        anchors.topMargin: Constants.gutter
        width: page.inner
        height: 318

        readonly property real third: (width - Constants.gutter * 2) / 3

        Reveal {
            order: 4
            width: lastRow.third
            height: parent.height

            Card {
                anchors.fill: parent
                title: qsTr("風險最高的檔案")
                Column {
                    x: -6
                    width: parent.width + 12
                    spacing: 2
                    Repeater {
                        model: Backend.topFiles.slice(0, 6)
                        delegate: BarRow {
                            required property var modelData
                            width: parent.width
                            label: modelData.path
                            value: qsTr("%1 個").arg(modelData.count)
                            ratio: modelData.ratio
                            tone: Constants.severityColor(modelData.severity)
                            mono: true
                            clickable: true
                            onClicked: Backend.showFile(modelData.path)
                        }
                    }
                }
                Txt { visible: Backend.topFiles.length === 0; text: qsTr("沒有檔案有待處理的問題。"); color: Constants.inkFaint }
            }
        }

        Reveal {
            order: 5
            x: lastRow.third + Constants.gutter
            width: lastRow.third
            height: parent.height

            Card {
                anchors.fill: parent
                title: qsTr("拖了很久的高風險問題")
                note: Backend.mttrDays >= 0 ? Constants.plural(qsTr("修好的問題平均放了 %1 天").arg(Backend.mttrDays.toFixed(1))) : ""
                Column {
                    x: -Constants.rowPad
                    width: parent.width + Constants.rowPad * 2
                    Repeater {
                        model: Backend.staleList.slice(0, 5)
                        delegate: AbstractButton {
                            Accessible.role: Accessible.ListItem
                            Accessible.name: staleRow.modelData.title
                            Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, staleRow, null, -1) }
                            id: staleRow
                            required property var modelData
                            width: parent.width
                            height: 50
                            hoverEnabled: true
                            background: Rectangle {
                                radius: Constants.radius
                                color: staleRow.hovered ? Constants.raised : "transparent"
                                border.width: staleRow.visualFocus ? 2 : 0
                                border.color: Constants.focus
                            }
                            contentItem: Item {
                                Txt {
                                    x: Constants.rowPad
                                    y: 7
                                    width: parent.width - times.width - Constants.rowPad * 3
                                    text: staleRow.modelData.title
                                    elide: Text.ElideRight
                                }
                                Txt {
                                    x: Constants.rowPad
                                    y: 28
                                    width: parent.width - times.width - Constants.rowPad * 3
                                    text: staleRow.modelData.location
                                    elide: Text.ElideMiddle
                                    color: Constants.inkFaint
                                    font.family: Constants.codeFamily
                                    font.pixelSize: Constants.sizeTiny
                                }
                                Txt {
                                    id: times
                                    anchors.right: parent.right
                                    anchors.rightMargin: Constants.rowPad
                                    anchors.verticalCenter: parent.verticalCenter
                                    text: qsTr("連續 %1 次").arg(staleRow.modelData.streak)
                                    font.pixelSize: Constants.sizeSmall
                                    font.weight: Font.Bold
                                    color: Constants.severityColor(staleRow.modelData.severity)
                                }
                            }
                            onClicked: Backend.showFinding(modelData.fingerprint)
                        }
                    }
                }
                Txt {
                    visible: Backend.staleList.length === 0
                    width: parent.width
                    wrapMode: Text.WordWrap
                    color: Constants.inkFaint
                    lineHeight: 1.45
                    text: qsTr("沒有連續三次檢測都沒處理的嚴重或高風險問題。")
                }
            }
        }

        Reveal {
            order: 6
            anchors.right: parent.right
            width: lastRow.third
            height: parent.height

            Card {
                anchors.fill: parent
                title: qsTr("這次檢測")
                note: qsTr("第 %1 次").arg(Backend.scanId)

                Column {
                    width: parent.width
                    spacing: 8

                    component Fact: Item {
                        property string label: ""
                        property string value: ""
                        width: parent.width
                        height: 20
                        Txt { text: parent.label; color: Constants.inkFaint; font.pixelSize: Constants.sizeSmall }
                        Txt {
                            anchors.right: parent.right
                            width: parent.width - 86
                            horizontalAlignment: Text.AlignRight
                            elide: Text.ElideRight
                            text: parent.value
                            font.pixelSize: Constants.sizeSmall
                        }
                    }

                    Fact { label: qsTr("完成時間"); value: Backend.finishedAt }
                    Fact {
                        label: qsTr("檢測方式")
                        value: ({ "quick": qsTr("快速(只讀檔案)"), "dynamic": qsTr("實測(有實際執行,沒有 AI)"), "standard": qsTr("標準(AI 審查)"),
                                  "deep": qsTr("深度(AI 加反方審查)"), "full": qsTr("完整(AI 加模擬資料與權限)") })[Backend.scanModeUsed] || ""
                    }
                    Fact {
                        label: qsTr("規模")
                        value: Constants.plural(qsTr("%1 個檔案,%2 行").arg(Backend.fileCount)
                                   .arg(Number(Backend.lineCount).toLocaleString(Qt.locale("zh_TW"), "f", 0)))
                    }
                    Fact {
                        label: qsTr("語言")
                        value: Backend.languages.map(function (l) { return l.label + " " + l.count }).join(Constants.listSep)
                    }
                    Fact {
                        label: qsTr("AI 用量")
                        value: Backend.aiTokens > 0
                               ? qsTr("約 US$%1").arg(Backend.aiCost.toFixed(2)) : qsTr("這次沒有用到")
                    }
                    Fact {
                        label: qsTr("檢查項目")
                        value: Constants.plural(qsTr("執行 %1 項,%2 項發現問題").arg(Backend.checkSummary.ran).arg(Backend.checkSummary.found))
                    }
                    // 審查的範圍(第 2 代;Google eng-practices:沒看完要說明看了哪些)
                    Fact {
                        label: qsTr("AI 看過")
                        value: !Backend.reviewScope.aiUsed ? qsTr("這次的檢測方式不用 AI;規則與資料流每個程式檔都有檢查")
                             : Backend.reviewScope.unseenTotal === 0 ? Constants.plural(qsTr("全部 %1 個程式檔").arg(Backend.reviewScope.total))
                             : Constants.plural(qsTr("%1 / %2 個程式檔(沒看的原因在可信度頁)").arg(Backend.reviewScope.aiSeen).arg(Backend.reviewScope.total))
                    }

                    Item { width: 1; height: 2 }
                    Row {
                        spacing: 8
                        Icon {
                            y: 2
                            glyph: Backend.readonlyOk ? Constants.icoShield : Constants.icoWarning
                            size: 15
                            color: Backend.readonlyOk ? Constants.ok : Constants.critical
                        }
                        Txt {
                            width: parent.parent.width - 24
                            wrapMode: Text.WordWrap
                            font.pixelSize: Constants.sizeSmall
                            lineHeight: 1.35
                            color: Backend.readonlyOk ? Constants.ok : Constants.critical
                            text: Backend.readonlyOk
                                  ? qsTr("原始碼沒有被修改:檢測前後每個檔案的內容完全相同。")
                                  : Constants.plural(qsTr("檢測期間有 %1 個檔案被其他程式修改:%2").arg(Backend.changedFiles.length)
                                        .arg(Backend.changedFiles.join(Constants.listSep)))
                        }
                    }
                }

                Row {
                    anchors.bottom: parent.bottom
                    spacing: 8
                    ActionButton { glyph: Constants.icoTimeline; text: qsTr("看檢測過程"); implicitHeight: 32; onClicked: Backend.setPage("process") }
                    ActionButton { glyph: Constants.icoExport; text: qsTr("匯出 PDF"); implicitHeight: 32; onClicked: Backend.exportPdf() }
                }
            }
        }
    }
}
