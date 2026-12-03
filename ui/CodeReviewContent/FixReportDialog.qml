import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 匯入 AI 代理的修改回報之後:每個任務代理說了什麼、工具確認的結果、接下來會做什麼。
// 按「套用」才會真的標記誤報與接受風險;說已修正的,要重新檢測一次才算數。
Popup {
    id: dialog

    readonly property var report: Backend.importReport
    readonly property var counts: report.counts || {}
    // 「用 AI 檢查」的按鈕在不在:下方的說明跟著它,沒有按鈕就不提
    readonly property bool aiOffered: report.aiReady === true && report.applied !== true && report.aiDone !== true && (counts.reviewable || 0) > 0
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(1180, parent.width - 80)
    height: Math.min(820, parent.height - 80)
    modal: true
    focus: true
    padding: 28
    visible: report.open === true
    closePolicy: Popup.CloseOnEscape
    onClosed: if (report.open) Backend.closeFixReport()
    Overlay.modal: Rectangle { color: Constants.scrim }
    background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }

    property string show: ""                       // 只看某一類;空的是全部
    readonly property var groupOrder: ["hold", "rejected", "weak", "skip", "recheck", "nochange", "confirmed", "invalid"]
    function groupOf(item) {
        if (item.action === "mark_accepted_risk" && report.acceptRisk !== true && report.applied !== true) return "hold"
        if (item.action === "mark_no_change") return "nochange"      // 不值得修改:問題成立但不影響功能、改了風險更大,直接結案
        if (item.verdict === "recheck" && (item.gaps || []).length > 0) return "weak"
        if (item.verdict === "skip" && (item.claimed || "") !== "open" && (item.claimed || "") !== "") return "invalid"
        return item.verdict
    }
    function groupLabel(g) {
        return g === "hold" ? qsTr("待你決定(代理建議接受風險)") : g === "rejected" ? qsTr("說法不成立,需要延伸")
             : g === "weak" ? qsTr("等重新檢測,但證據不足") : g === "skip" ? qsTr("代理沒有處理,需要延伸")
             : g === "recheck" ? qsTr("等重新檢測") : g === "nochange" ? qsTr("不值得修改,直接結案")
             : g === "confirmed" ? qsTr("說法成立,會標記") : qsTr("不處理或格式有誤")
    }
    function groupTone(g) {
        return g === "hold" || g === "rejected" || g === "skip" ? Constants.phaseFollow : g === "weak" ? Constants.high
             : g === "recheck" ? Constants.phaseCheck : g === "confirmed" || g === "nochange" ? Constants.phaseAct : Constants.inkFaint
    }
    readonly property var groupCounts: {
        var out = {}, items = report.items || []
        for (var i = 0; i < items.length; i++) { var g = groupOf(items[i]); out[g] = (out[g] || 0) + 1 }
        return out
    }
    readonly property var shownItems: {
        var items = report.items || [], out = []
        for (var k = 0; k < groupOrder.length; k++) {
            var g = groupOrder[k]
            if (show !== "" && show !== g) continue
            var part = items.filter(function (it) { return dialog.groupOf(it) === g })
            if (part.length === 0) continue
            out.push({ "kind": "head", "group": g, "label": groupLabel(g), "count": part.length, "task": "", "title": "", "verdict": "",
                       "claimedLabel": "", "location": "", "note": "", "outcome": "", "reason": "", "ai": "", "applied": false,
                       "categoryLabel": "", "adviceLabel": "", "adviceNote": "", "attempts": 0 })
            for (var j = 0; j < part.length; j++) out.push(part[j])
        }
        return out
    }

    function verdictTone(v) {
        return v === "confirmed" ? Constants.ok : v === "rejected" ? Constants.high : v === "recheck" ? Constants.primary
             : v === "hold" ? Constants.phaseFollow : v === "invalid" ? Constants.critical : Constants.inkFaint
    }
    function verdictLabel(v) {
        return v === "confirmed" ? qsTr("說法成立") : v === "rejected" ? qsTr("說法不成立") : v === "recheck" ? qsTr("要重新檢測")
             : v === "hold" ? qsTr("待你決定") : v === "invalid" ? qsTr("格式有誤") : qsTr("不處理")
    }

    contentItem: Item {
        Txt {
            id: heading
            text: qsTr("修改回報的確認結果")
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        Txt {
            id: sub
            anchors.top: heading.bottom
            anchors.topMargin: 6
            width: parent.width
            wrapMode: Text.WordWrap
            muted: true
            font.pixelSize: Constants.sizeSmall
            text: (dialog.report.fileName || "") + "  ·  "
                  + Constants.plural(qsTr("共 %1 個任務:說法成立 %2、說法不成立 %3、要重新檢測 %4、不處理 %5%6")
                      .arg(dialog.counts.total || 0).arg(dialog.counts.confirmed || 0).arg(dialog.counts.rejected || 0)
                      .arg(dialog.counts.recheck || 0).arg(dialog.counts.skip || 0)
                      .arg((dialog.counts.invalid || 0) > 0 ? qsTr("、格式有誤 %1").arg(dialog.counts.invalid) : ""))
        }
        Txt {
            id: problemText
            anchors.top: sub.bottom
            anchors.topMargin: 6
            width: parent.width
            visible: (dialog.report.problems || []).length > 0
            wrapMode: Text.WordWrap
            color: Constants.high
            font.pixelSize: Constants.sizeSmall
            text: (dialog.report.problems || []).join(" ")
        }

        // 只看某一類
        Flow {
            id: chips
            anchors.top: problemText.visible ? problemText.bottom : sub.bottom
            anchors.topMargin: 12
            width: parent.width
            spacing: 8
            Repeater {
                model: [""].concat(dialog.groupOrder.filter(function (g) { return (dialog.groupCounts[g] || 0) > 0 }))
                delegate: AbstractButton {
                    Accessible.role: Accessible.RadioButton
                    Accessible.name: chip.modelData === "" ? qsTr("全部 %1").arg((dialog.report.items || []).length) : chip.modelData
                    id: chip
                    required property string modelData
                    readonly property bool on: dialog.show === modelData
                    readonly property color tone: modelData === "" ? Constants.primary : dialog.groupTone(modelData)
                    height: 28
                    leftPadding: 12
                    rightPadding: 12
                    hoverEnabled: true
                    onClicked: dialog.show = modelData
                    background: Rectangle {
                        radius: 14
                        color: chip.on ? Constants.tint(chip.tone, 0.2) : chip.hovered ? Constants.hover : Constants.raised
                        border.width: chip.visualFocus ? 2 : 1
                        border.color: chip.visualFocus ? Constants.focus : chip.on ? chip.tone : Constants.line
                    }
                    contentItem: Txt {
                        verticalAlignment: Text.AlignVCenter
                        font.pixelSize: Constants.sizeTiny
                        color: chip.on ? chip.tone : Constants.inkMuted
                        text: chip.modelData === "" ? qsTr("全部 %1").arg((dialog.report.items || []).length)
                                                    : dialog.groupLabel(chip.modelData) + " " + (dialog.groupCounts[chip.modelData] || 0)
                    }
                }
            }
        }

        ListView {
            id: list
            anchors.top: chips.bottom
            anchors.topMargin: 12
            anchors.bottom: progressRow.visible ? progressRow.top : riskToggle.visible ? riskToggle.top : footer.top
            anchors.bottomMargin: 14
            width: parent.width
            clip: true
            spacing: 8
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: dialog.shownItems
            delegate: Rectangle {
                id: row
                required property var modelData
                readonly property bool head: modelData.kind === "head"
                width: list.width - 12
                height: head ? 30 : rowColumn.height + 24
                radius: Constants.radius
                color: head ? "transparent" : Constants.raised
                border.width: head ? 0 : 1
                border.color: Constants.tint(dialog.verdictTone(modelData.verdict), 0.35)
                Rectangle { visible: !row.head; width: 4; height: parent.height; radius: 2; color: dialog.verdictTone(row.modelData.verdict) }
                // 這一類的標題
                Txt {
                    visible: row.head
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 2
                    font.weight: Font.Bold
                    color: row.head ? dialog.groupTone(row.modelData.group) : Constants.ink
                    text: row.head ? qsTr("%1(%2 個)").arg(row.modelData.label).arg(row.modelData.count) : ""
                }
                Column {
                    id: rowColumn
                    visible: !row.head
                    x: 18; y: 12
                    width: parent.width - 36
                    spacing: 4
                    Item {
                        width: parent.width
                        height: 22
                        Txt {
                            id: taskText
                            text: row.modelData.task
                            font.family: Constants.codeFamily
                            font.weight: Font.Bold
                        }
                        Txt {
                            anchors.left: taskText.right
                            anchors.leftMargin: 12
                            anchors.right: badges.left
                            anchors.rightMargin: 12
                            elide: Text.ElideRight
                            text: row.modelData.title || qsTr("(這次的問題清單裡沒有這個指紋)")
                        }
                        Row {
                            id: badges
                            anchors.right: parent.right
                            spacing: 8
                            Txt {
                                anchors.verticalCenter: parent.verticalCenter
                                muted: true
                                font.pixelSize: Constants.sizeTiny
                                text: (Constants.tx(row.modelData.categoryLabel) ? Constants.tx(row.modelData.categoryLabel) + "  ·  " : "")
                                      + ((row.modelData.attempts || 0) > 0 ? Constants.plural(qsTr("已經 %1 輪沒解決  ·  ").arg(row.modelData.attempts)) : "")
                                      + qsTr("代理說:%1").arg(Constants.tx(row.modelData.claimedLabel) || "—")
                            }
                            Rectangle {
                                width: verdictText.implicitWidth + 16
                                height: 22
                                radius: 11
                                color: Constants.tint(dialog.verdictTone(row.modelData.verdict), 0.18)
                                Txt {
                                    id: verdictText
                                    anchors.centerIn: parent
                                    font.pixelSize: Constants.sizeTiny
                                    font.weight: Font.Bold
                                    color: dialog.verdictTone(row.modelData.verdict)
                                    text: dialog.verdictLabel(row.modelData.verdict) + (row.modelData.applied ? qsTr(" · 已套用") : "")
                                }
                            }
                        }
                    }
                    Txt {
                        width: parent.width
                        visible: (row.modelData.location || "") !== ""
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                        muted: true
                        text: row.modelData.location
                    }
                    // 第 17 代的突變(第 25 代轉正):照建議的提交訊息,在 git 裡找到的這個任務的提交
                    Txt {
                        width: parent.width
                        visible: (row.modelData.commits || []).length > 0
                        elide: Text.ElideRight
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                        muted: true
                        text: visible ? qsTr("提交 %1  %2  %3").arg(row.modelData.commits[0].commit)
                                          .arg(row.modelData.commits[0].date).arg(row.modelData.commits[0].summary)
                                        + (row.modelData.commits.length > 1 ? qsTr("(還有 %1 個)").arg(row.modelData.commits.length - 1) : "")
                                      : ""
                    }
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        text: row.modelData.note
                    }
                    Txt {
                        width: parent.width
                        visible: (row.modelData.outcome || "") !== ""
                        wrapMode: Text.WordWrap
                        maximumLineCount: 3
                        elide: Text.ElideRight
                        color: Constants.inkMuted
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("代理說:") + (row.modelData.outcome || "")
                    }
                    Txt {
                        width: parent.width
                        visible: (row.modelData.reason || "") !== "" && (row.modelData.change || "") !== ""     // 沒寫怎麼改時,理由已經在「代理說」裡
                        wrapMode: Text.WordWrap
                        maximumLineCount: 4
                        elide: Text.ElideRight
                        color: Constants.inkMuted
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("代理的理由:") + row.modelData.reason
                    }
                    Txt {
                        width: parent.width
                        visible: (Constants.tx(row.modelData.adviceLabel) || "") !== ""
                        wrapMode: Text.WordWrap
                        color: Constants.phaseFollow
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("代理的建議:%1").arg(Constants.tx(row.modelData.adviceLabel) || "")
                              + ((row.modelData.adviceNote || "") !== "" ? qsTr("(%1)").arg(row.modelData.adviceNote) : "")
                    }
                    Txt {
                        width: parent.width
                        visible: (row.modelData.ai || "") !== ""
                        wrapMode: Text.WordWrap
                        color: (row.modelData.ai || "").indexOf("不同意") >= 0 || (row.modelData.ai || "").indexOf("AI disagrees") === 0 ? Constants.high : Constants.primary
                        font.pixelSize: Constants.sizeSmall
                        text: row.modelData.ai || ""
                    }
                }
            }
        }

        // 接受風險是人的決定:代理提出的,預設不替你標記
        AbstractButton {
            id: riskToggle
            visible: (dialog.counts.risk || 0) > 0 && dialog.report.applied !== true && dialog.report.applying !== true
            anchors.bottom: footer.top
            anchors.bottomMargin: 10
            width: parent.width
            height: 26
            checkable: true
            checked: dialog.report.acceptRisk === true
            onClicked: Backend.setAcceptRisk(checked)
            Accessible.name: qsTr("也接受代理提出的接受風險")
            contentItem: Row {
                spacing: 10
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: 18; radius: 4
                    color: riskToggle.checked ? Constants.primary : "transparent"
                    border.width: riskToggle.visualFocus ? 2 : 1
                    border.color: riskToggle.checked ? Constants.primary : Constants.inkFaint
                    Icon { anchors.centerIn: parent; visible: riskToggle.checked; glyph: Constants.icoCheck; size: 11; color: Constants.primaryText }
                }
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    font.pixelSize: Constants.sizeSmall
                    color: riskToggle.checked ? Constants.ink : Constants.phaseFollow
                    text: riskToggle.checked
                          ? qsTr("也接受代理提出的 %1 個「接受風險」(會直接標記;理由寫進稽核紀錄)").arg(dialog.counts.risk || 0)
                          : qsTr("代理提出 %1 個「接受風險」。接受風險是你的決定,預設不替你標記:會列進需要延伸,由你一個一個決定。要照單全收請打勾。").arg(dialog.counts.risk || 0)
                }
            }
            background: Item {}
        }

        // 套用中的進度
        Item {
            id: progressRow
            visible: dialog.report.applying === true
            anchors.bottom: footer.top
            anchors.bottomMargin: 10
            width: parent.width
            height: 22
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - progressText.width - 14
                height: 8
                radius: 4
                color: Constants.track
                Rectangle {
                    width: parent.width * (dialog.report.progress || 0)
                    height: parent.height
                    radius: 4
                    color: Constants.primary
                    Behavior on width { NumberAnimation { duration: 120 } }
                }
            }
            Txt {
                id: progressText
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                font.pixelSize: Constants.sizeTiny
                color: Constants.primary
                text: qsTr("套用中 %1 / %2").arg(dialog.report.done || 0).arg((dialog.report.items || []).length)
            }
        }

        Item {
            id: footer
            anchors.bottom: parent.bottom
            width: parent.width
            height: 58
            Txt {
                anchors.left: parent.left
                anchors.right: buttons.left
                anchors.rightMargin: 16
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                lineHeight: 1.35
                text: dialog.report.applied
                      ? Constants.plural(qsTr("已套用,%1 個需要延伸(確認結果已放進延伸指示)。說已修正的 %2 個問題請重新檢測:消失的算已解決,還在的會變成需要延伸。")
                            .arg(dialog.report.backCount || 0).arg(dialog.counts.claimedFixed || 0))
                      : dialog.report.aiBusy ? qsTr("AI 正在打開程式,逐一檢查代理的回答有沒有真的解決問題…")
                      : qsTr("按「套用」:標記 %1 個(誤報、接受風險);說法不成立與沒處理的變成「需要延伸」;說已修正的等重新檢測(證據不足 %3 個也會列進需要延伸)。%2")
                            .arg(dialog.report.acceptRisk === true ? (dialog.counts.marks || 0)
                                                                    : (dialog.counts.marks || 0) - (dialog.counts.risk || 0))
                            .arg(dialog.report.aiDone ? (dialog.report.aiSummary || "") + qsTr("(約 US$%1)").arg((dialog.report.aiCost || 0).toFixed(3))
                                 : dialog.aiOffered ? qsTr("「用 AI 檢查」:AI 看現在的程式,判斷每個回答有沒有真的解決問題;按了才會執行,會花一點費用。") : "")
                            .arg(dialog.counts.weak || 0)
            }
            Row {
                id: buttons
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 10
                ActionButton {
                    glyph: Constants.icoSetAi
                    visible: dialog.aiOffered
                    enabled: dialog.report.aiBusy !== true
                    text: dialog.report.aiBusy ? qsTr("AI 檢查中…") : qsTr("用 AI 檢查是否真的解決")
                    onClicked: Backend.reviewFixReportWithAi()
                }
                ActionButton {
                    glyph: Constants.icoCancel
                    text: dialog.report.applied ? qsTr("關閉") : qsTr("先不要")
                    onClicked: Backend.closeFixReport()
                }
                ActionButton {
                    glyph: Constants.icoCheck
                    visible: dialog.report.applied !== true
                    enabled: dialog.report.aiBusy !== true && dialog.report.applying !== true
                    primary: true
                    text: qsTr("套用")
                    onClicked: Backend.applyFixReport()
                }
                ActionButton {
                    glyph: Constants.icoPlay
                    visible: dialog.report.applied === true && (dialog.counts.claimedFixed || 0) > 0
                    primary: true
                    text: qsTr("重新檢測")
                    onClicked: { Backend.closeFixReport(); Backend.startScan("") }
                }
            }
        }
    }
}
