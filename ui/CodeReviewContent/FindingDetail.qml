import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 選取問題的完整內容:位置、程式片段、說明、風險、建議、標記。
// 切換問題時內容往上移入定位並淡入,讓人看出內容換了。
Rectangle {
    id: detail

    readonly property var f: Backend.selected
    readonly property bool hasFinding: f !== undefined && f !== null && f.fingerprint !== undefined
    readonly property color tone: hasFinding ? Constants.severityColor(f.severity) : Constants.inkMuted
    property string shownFingerprint: ""

    color: Constants.card
    radius: Constants.cardRadius

    component Tag: Rectangle {
        property string label: ""
        property color tagTone: Constants.inkMuted
        visible: label !== ""
        width: tagText.implicitWidth + 18
        height: 24
        radius: 12
        color: Constants.tint(tagTone, 0.15)
        Txt {
            id: tagText
            anchors.centerIn: parent
            text: parent.label
            font.pixelSize: Constants.sizeTiny
            font.weight: Font.DemiBold
            color: parent.tagTone
        }
    }

    Txt {
        anchors.centerIn: parent
        visible: !detail.hasFinding
        text: qsTr("沒有符合篩選條件的問題。")
        muted: true
    }

    ScrollView {
        id: scroller
        anchors.fill: parent
        anchors.margins: 1
        visible: detail.hasFinding
        clip: true
        contentWidth: availableWidth
        // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動問題的說明
        objectName: "findingDetailScroll"
        activeFocusOnTab: true
        Accessible.role: Accessible.Pane
        Accessible.name: qsTr("問題的說明")
        Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, scroller.contentItem) }
        ScrollFocus { area: scroller; focusItem: scroller }

        Column {
            id: body
            width: scroller.availableWidth
            padding: 24
            spacing: 16

            readonly property int textWidth: width - 48
            transform: Translate { id: bodyShift }

            // 標籤列:嚴重度、類型、來源、CWE、AI 信心、狀態
            Flow {
                width: body.textWidth
                spacing: 8

                Tag { label: detail.hasFinding ? qsTr("%1風險").arg(Constants.tx(detail.f.severityLabel)) : ""; tagTone: detail.tone }
                // 審查意見的標籤(第 2 代):必須修、應該修、小地方
                Tag { label: detail.hasFinding && detail.f.reviewLabel ? Constants.tx(detail.f.reviewLabel) : "" }
                Tag {
                    label: detail.hasFinding && detail.f.tierLabel ? Constants.tx(detail.f.tierLabel) : ""
                    tagTone: !detail.hasFinding || detail.f.tier === "review" ? Constants.inkMuted : Constants.primary
                }
                Tag { label: detail.hasFinding ? Constants.tx(detail.f.categoryLabel) : "" }
                // 同一行另一個工具也回報的規則合進來了(第 38 代 R4-1):兩個規則代號都列出,例如「資料流分析  TAINT-CMD + Bandit B602」
                Tag { label: detail.hasFinding ? Constants.tx(detail.f.sourceLabel) + "  " + detail.f.ruleId + (detail.f.alsoReported ? " + " + detail.f.alsoReported : "") : "" }
                Tag { label: detail.hasFinding ? detail.f.cwe : "" }
                Tag {
                    label: detail.hasFinding && detail.f.source === "ai"
                           ? qsTr("AI 信心 %1%").arg(Math.round(detail.f.confidence * 100)) : ""
                    tagTone: Constants.primary
                }
                Tag {
                    label: detail.hasFinding && detail.f.streak >= 2 ? Constants.plural(qsTr("連續 %1 次檢測都在").arg(detail.f.streak)) : ""
                    tagTone: detail.hasFinding && detail.f.streak >= 3 ? Constants.high : Constants.inkMuted
                }
                Tag { label: detail.hasFinding && detail.f.firstVersion > 0 ? qsTr("第 %1 版出現").arg(detail.f.firstVersion) : "" }
                Tag {
                    label: detail.hasFinding && detail.f.reviewDue ? Constants.plural(qsTr("接受風險 %1 天了,該複查").arg(detail.f.markDays)) : ""
                    tagTone: Constants.medium
                }
                Tag {
                    label: detail.hasFinding && detail.f.ageDays > 0 ? (detail.f.overdue ? Constants.plural(qsTr("已放 %1 天,超過期限").arg(detail.f.ageDays)) : Constants.plural(qsTr("已放 %1 天").arg(detail.f.ageDays))) : ""
                    tagTone: detail.hasFinding && detail.f.overdue ? Constants.high : Constants.inkMuted
                }
                Tag { label: detail.hasFinding && detail.f.owner ? qsTr("負責人:%1").arg(detail.f.owner) : "" }
                Tag { label: detail.hasFinding && detail.f.author ? qsTr("最近修改:%1").arg(detail.f.author) : "" }
                Tag {
                    label: detail.hasFinding ? Constants.tx(detail.f.markLabel || detail.f.statusLabel) : ""
                    tagTone: !detail.hasFinding || detail.f.markLabel !== "" ? Constants.inkMuted
                           : detail.f.status === "new" ? Constants.high
                           : detail.f.status === "reappeared" ? Constants.critical : Constants.inkMuted
                }
            }

            Txt {
                width: body.textWidth
                text: detail.hasFinding ? detail.f.title : ""
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
                lineHeight: 1.25
            }

            // 位置與動作
            Item {
                id: placeRow
                // 按鈕的字有多長(日文、德文比較長)就留多寬:位置和按鈕放不進一行時,位置放一行、按鈕放下一行,
                // 按鈕本身也會換行,不會跑出右邊(R7-1)
                readonly property real actionsNatural: {
                    var total = 0, shown = 0
                    for (var i = 0; i < actions.children.length; i++) {
                        var child = actions.children[i]
                        if (child.visible) { total += child.implicitWidth; shown++ }
                    }
                    return total + Math.max(0, shown - 1) * actions.spacing
                }
                readonly property bool narrow: width < actionsNatural + 12 + 240
                width: body.textWidth
                height: narrow ? place.implicitHeight + 10 + actions.implicitHeight : 34

                FileLocation {
                    id: place
                    anchors.left: parent.left
                    anchors.right: placeRow.narrow ? parent.right : actions.left
                    anchors.rightMargin: placeRow.narrow ? 0 : 12
                    y: placeRow.narrow ? 0 : (34 - height) / 2
                    height: implicitHeight
                    text: detail.hasFinding ? detail.f.location : ""                // 放不下時先省略函式名稱的結尾,再省略資料夾
                    suffix: detail.hasFinding && detail.f.symbol ? "   " + detail.f.symbol : ""
                    pixelSize: Constants.sizeSmall
                }
                Flow {
                    id: actions
                    // 兩種排法都用 anchors 定位:只拿掉 anchors.right 時 x 會停在舊的位置(按鈕跑出右邊)
                    anchors.left: placeRow.narrow ? parent.left : undefined
                    anchors.right: placeRow.narrow ? undefined : parent.right
                    anchors.bottom: parent.bottom
                    width: placeRow.narrow ? parent.width : placeRow.actionsNatural + 1
                    visible: detail.hasFinding && !detail.f.gone
                    spacing: 8
                    ActionButton {
                        implicitHeight: 32
                        glyph: Constants.icoRunTrial
                        text: qsTr("用模擬資料測")
                        onClicked: Backend.trialSelectedFinding()
                    }
                    ActionButton {
                        primary: false
                        implicitHeight: 32
                        glyph: Constants.icoCopy
                        text: qsTr("複製位置")
                        onClicked: Backend.copySelectedLocation()
                    }
                    ActionButton {
                        primary: false
                        implicitHeight: 32
                        glyph: Constants.icoOpen
                        text: qsTr("開啟檔案")
                        onClicked: Backend.openSelectedFile()
                    }
                    ActionButton {
                        // Ruff 能自動修的問題:只產生 diff 給你看,不會改到專案
                        visible: detail.hasFinding && detail.f.source === "ruff"
                        implicitHeight: 32
                        glyph: Constants.icoCode
                        text: qsTr("建議的修補")
                        ToolTip.visible: hovered
                        ToolTip.delay: 400
                        ToolTip.text: qsTr("用 Ruff 算出會怎麼改,只顯示 diff,不會寫回專案")
                        onClicked: Backend.suggestFix()
                    }
                    ActionButton {
                        // 第 3 代的突變(參考 Trail of Bits 的 variant-analysis),第 25 代轉正:找同樣寫法的其他地方
                        objectName: "findVariants"
                        primary: false
                        implicitHeight: 32
                        glyph: Constants.icoSearch
                        text: qsTr("找相似的地方")
                        onClicked: Backend.findVariants(detail.f.fingerprint)
                    }
                }
            }

            // 這個檔案的問答筆記(第 5 代)
            Column {
                objectName: "fileNotes"
                readonly property var notes: detail.hasFinding ? Backend.notesForFile(detail.f.filePath) : []
                visible: notes.length > 0
                width: body.textWidth
                spacing: 6
                Txt { text: qsTr("這個檔案的問答筆記"); font.pixelSize: Constants.sizeSmall; font.weight: Font.DemiBold; color: Constants.primary }
                Repeater {
                    model: parent.notes
                    delegate: Column {
                        required property var modelData
                        width: body.textWidth
                        spacing: 2
                        Txt { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: Constants.sizeSmall; text: modelData.question }
                        Txt { width: parent.width; wrapMode: Text.WordWrap; muted: true; font.pixelSize: Constants.sizeTiny
                              maximumLineCount: 4; elide: Text.ElideRight; text: modelData.answer }
                        Txt { font.pixelSize: 11; color: Constants.inkFaint; text: modelData.at }
                    }
                }
            }

            // 找相似的地方(第 25 代轉正):先找一模一樣的寫法,再一次放寬一個條件
            Rectangle {
                id: variantCard
                objectName: "variantCard"
                readonly property var v: Backend.variants
                width: body.textWidth
                height: variantColumn.height + 24
                radius: Constants.radius
                visible: detail.hasFinding && v.active === true && v.fingerprint === detail.f.fingerprint
                color: Constants.raised
                border.width: 1
                border.color: Constants.line
                Column {
                    id: variantColumn
                    x: 14; y: 12
                    width: parent.width - 28
                    spacing: 6
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.DemiBold
                        color: Constants.primary
                        text: variantCard.v.loading ? qsTr("正在找相似的地方…")
                            : variantCard.v.total === 0 ? qsTr("專案裡沒有找到相似的寫法")
                            : Constants.plural(qsTr("找到 %1 個相似的地方(越後面的越可能不是問題,要人判斷)").arg(variantCard.v.total))
                    }
                    Txt {
                        visible: (variantCard.v.byLevel || []).length > 0
                        width: parent.width
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                        text: (variantCard.v.byLevel || []).map(function (b) { return b.text + " " + b.count }).join(";")
                    }
                    Repeater {
                        model: (variantCard.v.items || []).slice(0, 15)
                        delegate: Column {
                            required property var modelData
                            width: variantColumn.width
                            Txt {
                                width: parent.width
                                elide: Text.ElideMiddle
                                font.family: Constants.codeFamily
                                font.pixelSize: Constants.sizeTiny
                                color: modelData.flagged ? Constants.inkFaint : Constants.ink
                                text: modelData.path + ":" + modelData.line + "   " + modelData.levelText
                                      + (modelData.flagged ? qsTr("(已經列為問題)") : "")
                            }
                            Txt {
                                width: parent.width
                                elide: Text.ElideRight
                                font.family: Constants.codeFamily
                                font.pixelSize: 11
                                color: Constants.inkFaint
                                text: modelData.text
                            }
                        }
                    }
                }
            }

            // 建議的修補(diff):只顯示,不套用
            Rectangle {
                id: diffCard
                readonly property var d: Backend.fixDiff
                width: body.textWidth
                height: diffColumn.height + 24
                radius: Constants.radius
                visible: detail.hasFinding && d.asked === true
                color: Constants.raised
                border.width: 1
                border.color: Constants.line
                Column {
                    id: diffColumn
                    x: 14; y: 12
                    width: parent.width - 28
                    spacing: 8
                    Item {
                        width: parent.width
                        height: 32
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            text: diffCard.d.loading ? qsTr("正在算建議的修補…") : qsTr("建議的修補(只顯示,不會改到專案)")
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                            color: Constants.primary
                        }
                        ActionButton {
                            anchors.right: parent.right
                            visible: diffCard.d.diff !== ""
                            implicitHeight: 32
                            glyph: Constants.icoCopy
                            text: qsTr("複製 diff")
                            onClicked: Backend.copyFixDiff()
                        }
                    }
                    Txt {
                        visible: diffCard.d.note !== ""
                        width: parent.width
                        wrapMode: Text.WordWrap
                        muted: true
                        text: diffCard.d.note
                    }
                    Txt {
                        visible: diffCard.d.diff !== ""
                        width: parent.width
                        wrapMode: Text.WrapAnywhere
                        textFormat: Text.PlainText
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeSmall
                        text: diffCard.d.diff
                    }
                }
            }

            // 修改紀錄:這個問題現在的狀態,以及每一輪的過程(派工、代理回答、AI 答覆、確認結果、延伸指示、重新檢測)
            Rectangle {
                id: loopCard
                readonly property color tone: !detail.hasFinding ? Constants.inkMuted
                                            : detail.f.followup ? Constants.phaseFollow : Constants.phaseColor(detail.f.phase)
                readonly property var thread: Backend.selectedThread || []
                width: body.textWidth
                height: loopColumn.height + 24
                radius: Constants.radius
                visible: detail.hasFinding
                color: Constants.tint(tone, 0.06)
                border.width: 1
                border.color: Constants.tint(tone, 0.3)

                Column {
                    id: loopColumn
                    x: 14; y: 12
                    width: parent.width - 28
                    spacing: 8

                    Row {
                        spacing: 10
                        Rectangle {
                            width: 26; height: 26; radius: 13
                            color: Constants.tint(loopCard.tone, 0.18)
                            border.width: 1
                            border.color: loopCard.tone
                            Text {
                                textFormat: Text.PlainText
                                anchors.centerIn: parent
                                text: !detail.hasFinding ? "" : detail.f.followup && detail.f.phase !== "check" ? "3" : Constants.phaseLetter(detail.f.phase)
                                font.family: Constants.numberFamily
                                font.weight: Font.Bold
                                color: loopCard.tone
                            }
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            font.weight: Font.DemiBold
                            color: loopCard.tone
                            text: !detail.hasFinding ? ""
                                  : detail.f.phase === "act" ? qsTr("已解決(%1)").arg(Constants.tx(detail.f.resolutionLabel) || qsTr("已修好"))
                                  : Constants.tx(detail.f.waiting || detail.f.phaseLabel)
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            visible: detail.hasFinding && detail.f.round > 0
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                            text: detail.hasFinding ? Constants.plural(qsTr("已經過 %1 輪").arg(detail.f.round)) : ""
                        }
                    }
                    Txt {
                        width: parent.width
                        visible: loopCard.thread.length === 0
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                        text: detail.hasFinding && detail.f.gone
                              ? qsTr("重新檢測後這個問題已經不在了。")
                              : qsTr("還沒有修改紀錄。按上方「匯出修改包」交給 AI 代理,改完後「匯入回報」,這裡會留下每一輪的過程。")
                    }
                    Repeater {
                        id: threadSteps
                        model: loopCard.thread
                        delegate: Item {
                            id: step
                            required property var modelData
                            required property int index
                            readonly property color tone: modelData.role === "task" ? Constants.phaseDo
                                : modelData.role === "agent" ? Constants.ink
                                : modelData.role === "ai" ? (modelData.kind === "disagree" ? Constants.high : Constants.primary)
                                : modelData.role === "rescan" ? (modelData.kind === "gone" ? Constants.phaseAct : Constants.high)
                                : modelData.role === "followup" ? Constants.phaseFollow
                                : modelData.kind === "marked" ? Constants.phaseAct
                                : modelData.kind === "back" ? Constants.phaseFollow : Constants.phaseCheck
                            width: loopColumn.width
                            height: (diffBox.visible ? diffBox.y + diffBox.height : stepText.y + stepText.height) + 4
                            // 時間軸
                            Rectangle {
                                x: 5; y: 14
                                width: 1
                                height: parent.height - 6
                                visible: step.index < loopCard.thread.length - 1
                                color: Constants.line
                            }
                            Rectangle { x: 1; y: 5; width: 9; height: 9; radius: 5; color: step.tone }
                            Txt {
                                id: stepHead
                                x: 20
                                font.pixelSize: Constants.sizeTiny
                                font.weight: Font.DemiBold
                                color: step.tone
                                text: qsTr("第 %1 輪 · %2").arg(step.modelData.round).arg(Constants.tx(step.modelData.roleLabel))
                                      + (step.modelData.at ? "  " + step.modelData.at : "")
                            }
                            Txt {
                                id: stepText
                                x: 20
                                anchors.top: stepHead.bottom
                                anchors.topMargin: 2
                                width: parent.width - 20
                                wrapMode: Text.WordWrap
                                font.pixelSize: Constants.sizeSmall
                                lineHeight: 1.3
                                color: step.modelData.role === "agent" ? Constants.ink : Constants.inkMuted
                                text: step.modelData.text
                            }
                            // 代理附上的修改前後
                            Rectangle {
                                id: diffBox
                                visible: (step.modelData.diff || "") !== ""
                                x: 20
                                anchors.top: stepText.bottom
                                anchors.topMargin: 6
                                width: parent.width - 20
                                height: diffText.implicitHeight + 16
                                radius: Constants.radius
                                color: Constants.codeBg
                                Text {
                                    id: diffText
                                    x: 10; y: 8
                                    width: parent.width - 20
                                    text: step.modelData.diff || ""
                                    textFormat: Text.PlainText
                                    wrapMode: Text.WrapAnywhere
                                    font.family: Constants.codeFamily
                                    font.pixelSize: Constants.sizeTiny
                                    color: Constants.codeInk
                                }
                            }
                        }
                    }
                }
            }

            // 僅供參考:工具只是推測。確認真的是問題,才列入待處理、匯出給代理
            Rectangle {
                width: body.textWidth
                height: referenceColumn.height + 24
                radius: Constants.radius
                visible: detail.hasFinding && detail.f.reference === true
                color: Constants.raised
                Column {
                    id: referenceColumn
                    x: 14; y: 12
                    width: parent.width - 28
                    spacing: 8
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        lineHeight: 1.4
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("這是「僅供參考」的推測:工具沒有足夠的證據確認它是問題,所以不算進待處理,也不會匯出給代理。你看過之後認為真的要處理,按下面的按鈕;認為不是問題,用最下面的標記。")
                    }
                    ActionButton {
                        glyph: Constants.icoCheck
                        implicitHeight: 32
                        text: qsTr("確認是問題,列入待處理")
                        onClicked: Backend.confirmFinding(detail.f.fingerprint)
                    }
                }
            }

            // 延伸指示:根據代理的回答與確認結果,寫下一輪要代理做什麼。匯出下一輪的修改包時會放在這個任務的最上面。
            Column {
                id: followupBox
                width: body.textWidth
                spacing: 8
                visible: detail.hasFinding && !detail.f.gone && detail.f.phase !== "act" && loopCard.thread.length > 0
                Txt {
                    width: parent.width
                    visible: detail.hasFinding && (detail.f.stuck === true || detail.f.parked === true)
                    wrapMode: Text.WordWrap
                    lineHeight: 1.4
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.high
                    text: detail.hasFinding && detail.f.parked
                          ? Constants.plural(qsTr("這個問題已經擱置(%1 輪沒有解決),不會再匯出給代理。要再試一次,寫下延伸指示並存起來;或用最下面的標記結案。").arg(detail.f.attempts || 0))
                          : Constants.plural(qsTr("這個問題已經 %1 輪沒有解決。下一輪的工作單會要求代理除了修改,還要寫出「建議」(繼續修改、需要你決定、建議接受風險、建議標記誤報、需要重新設計、做不到);匯入時會跳出視窗讓你決定。").arg(detail.hasFinding ? (detail.f.attempts || 0) : 0))
                }
                Txt {
                    text: qsTr("下一輪的延伸指示")
                    font.weight: Font.DemiBold
                    color: Constants.phaseFollow
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeTiny
                    text: detail.hasFinding && detail.f.instruction
                          ? qsTr("已經存了延伸指示。可以修改後再存一次;匯出延伸修改包時會用最新的那一則。")
                          : qsTr("已經先放了上一輪的確認結果。改成你要代理做的事(例如要補哪個測試、哪個呼叫端要一起改),存起來後到上方「需要延伸」匯出下一輪。")
                }
                Rectangle {
                    width: parent.width
                    height: Math.max(84, followupText.implicitHeight + 20)
                    radius: Constants.radius
                    color: Constants.raised
                    border.width: followupText.activeFocus ? 2 : 1
                    border.color: followupText.activeFocus ? Constants.focus : Constants.line
                    TextEdit {
                        id: followupText
                        x: 10; y: 10
                        width: parent.width - 20
                        wrapMode: TextEdit.Wrap
                        color: Constants.ink
                        selectionColor: Constants.primarySoft
                        font.family: Constants.textFamily
                        font.pixelSize: Constants.sizeSmall
                        text: detail.hasFinding ? (detail.f.instruction || detail.f.reply || "") : ""
                        Accessible.name: qsTr("延伸指示")
                    }
                }
                Row {
                    spacing: 8
                    ActionButton {
                        glyph: Constants.icoSave
                        primary: true
                        implicitHeight: 32
                        text: qsTr("存延伸指示")
                        enabled: followupText.text.trim().length > 0
                        onClicked: Backend.setFollowup(detail.f.fingerprint, followupText.text)
                    }
                    ActionButton {
                        glyph: Constants.icoExport
                        implicitHeight: 32
                        visible: (Backend.loopCounts.followup || 0) > 0
                        text: qsTr("匯出延伸修改包(%1)").arg(Backend.loopCounts.followup || 0)
                        onClicked: Backend.exportFollowupPlan()
                    }
                }
            }

            // 程式片段(含行號)
            Rectangle {
                width: body.textWidth
                height: codeLines.height + 24
                radius: Constants.radius
                color: Constants.codeBg
                visible: detail.hasFinding && detail.f.snippet !== ""
                clip: true

                Rectangle {
                    width: 3
                    height: parent.height
                    color: detail.tone
                }
                Column {
                    id: codeLines
                    x: 14
                    y: 12
                    width: parent.width - 28
                    Repeater {
                        model: detail.hasFinding ? detail.f.snippet.split("\n").slice(0, 40) : []
                        delegate: Row {
                            required property string modelData
                            required property int index
                            spacing: 14
                            Text {
                                textFormat: Text.PlainText
                                width: 34
                                horizontalAlignment: Text.AlignRight
                                text: detail.hasFinding && detail.f.source !== "architecture" ? detail.f.line + index : ""
                                font.family: Constants.codeFamily
                                font.pixelSize: 13
                                color: Constants.inkFaint
                            }
                            Text {
                                width: codeLines.width - 48
                                text: modelData
                                wrapMode: Text.WrapAnywhere
                                textFormat: Text.PlainText
                                font.family: Constants.codeFamily
                                font.pixelSize: 13
                                color: Constants.codeInk
                            }
                        }
                    }
                }
            }

            // 憑什麼這樣判斷:分級的依據
            Column {
                width: body.textWidth
                spacing: 6
                visible: detail.hasFinding && (detail.f.tierBasis || []).length > 0
                Txt {
                    text: qsTr("憑什麼這樣判斷:") + (detail.hasFinding ? Constants.tx(detail.f.tierLabel) : "")
                    font.weight: Font.Bold
                    font.pixelSize: Constants.sizeSmall
                }
                Repeater {
                    model: detail.hasFinding ? (detail.f.tierBasis || []) : []
                    delegate: Txt {
                        required property string modelData
                        width: body.textWidth
                        wrapMode: Text.WordWrap
                        muted: true
                        lineHeight: 1.45
                        font.pixelSize: Constants.sizeSmall
                        text: modelData
                    }
                }
            }

            Repeater {
                model: [
                    { "label": qsTr("發生什麼事"), "key": "message" },
                    { "label": qsTr("為什麼危險"), "key": "risk" },
                    { "label": qsTr("怎麼修(只是建議,這個工具不會改你的程式)"), "key": "suggestion" }
                ]
                delegate: Column {
                    required property var modelData
                    width: body.textWidth
                    spacing: 6
                    visible: detail.hasFinding && (detail.f[modelData.key] || "") !== ""

                    Txt {
                        text: modelData.label
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.DemiBold
                        color: Constants.primary
                    }
                    Txt {
                        width: parent.width
                        text: detail.hasFinding ? (detail.f[modelData.key] || "") : ""
                        wrapMode: Text.WordWrap
                        lineHeight: 1.45
                    }
                }
            }

            // 給 AI 代理的修改指令:這個工具不改程式,但把怎麼改、改完怎麼查核整理成可以直接貼給 AI 的指令
            Column {
                id: fixBlock
                property bool open: false
                width: body.textWidth
                spacing: 8
                visible: detail.hasFinding && Backend.fixPrompt !== ""

                Item {
                    width: parent.width
                    height: 34
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("給 AI 代理的修改指令")
                        font.pixelSize: Constants.sizeSmall
                        font.weight: Font.DemiBold
                        color: Constants.primary
                    }
                    Row {
                        anchors.right: parent.right
                        spacing: 8
                        ActionButton {
                            glyph: fixBlock.open ? Constants.icoChevronUp : Constants.icoChevronDown
                            implicitHeight: 32
                            text: fixBlock.open ? qsTr("收起內容") : qsTr("看內容")
                            onClicked: fixBlock.open = !fixBlock.open
                        }
                        ActionButton {
                            primary: true
                            implicitHeight: 32
                            glyph: Constants.icoCopy
                            text: qsTr("複製修改指令")
                            onClicked: Backend.copyFixPrompt()
                        }
                    }
                }
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    lineHeight: 1.4
                    muted: true
                    font.pixelSize: Constants.sizeTiny
                    text: qsTr("貼給 Claude Code、Cursor 這類 AI 編程代理就能用。內容有:問題與位置、改它會影響哪些模組、修改時不能做的事、步驟,以及改完必須做的查核(既有測試、新增測試、逐一檢查呼叫端、依問題類型的驗證),避免修好這個卻引出別的問題。")
                }
                Rectangle {
                    visible: fixBlock.open
                    width: parent.width
                    height: Math.min(340, promptText.implicitHeight + 24)
                    radius: Constants.radius
                    color: Constants.codeBg
                    clip: true
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 12
                        clip: true
                        contentHeight: promptText.implicitHeight
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar {}
                        Text {
                            id: promptText
                            width: parent.width - 10
                            text: fixBlock.open ? Backend.fixPrompt : ""
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            font.family: Constants.textFamily
                            font.pixelSize: 13
                            lineHeight: 1.4
                            color: Constants.codeInk
                        }
                    }
                }
            }

            Rectangle { width: body.textWidth; height: 1; color: Constants.line }

            // 已標記:顯示狀態與取消
            Item {
                width: body.textWidth
                height: 38
                visible: detail.hasFinding && detail.f.mark !== "" && !detail.f.gone
                Txt {
                    anchors.left: parent.left
                    anchors.right: undo.left
                    anchors.rightMargin: 12
                    anchors.verticalCenter: parent.verticalCenter
                    wrapMode: Text.WordWrap
                    muted: true
                    text: detail.hasFinding ? Constants.tx(detail.f.markLabel) + qsTr(",不再算進待處理的問題。") : ""
                }
                ActionButton {
                    id: undo
                    glyph: Constants.icoUndo
                    anchors.right: parent.right
                    primary: false
                    text: qsTr("取消標記")
                    onClicked: Backend.clearMark(detail.f.fingerprint)
                }
            }

            // 未標記:寫理由後標記
            Column {
                width: body.textWidth
                spacing: 10
                visible: detail.hasFinding && detail.f.mark === "" && !detail.f.gone

                Txt {
                    width: parent.width
                    text: qsTr("這不是問題,或決定先不處理?寫下理由再標記。標記後不再算進待處理的問題,下次檢測的分數也不會扣。")
                    wrapMode: Text.WordWrap
                    muted: true
                    font.pixelSize: Constants.sizeSmall
                    lineHeight: 1.35
                }
                Field {
                    id: reason
                    width: parent.width
                    placeholderText: qsTr("理由,例如:測試用資料,不會上線")
                }
                // 這條規則在這個專案常被標成誤報(第 4 代):建議停用,要人按才會停用
                Row {
                    id: noisyRule
                    objectName: "noisyRule"
                    readonly property var hint: detail.hasFinding ? Backend.ruleNoiseHint(detail.f.fingerprint) : ({ "noisy": false })
                    visible: hint.noisy === true
                    spacing: 10
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, body.textWidth - 180)
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.medium
                        text: Constants.plural(qsTr("%1 在這個專案已經被標誤報 %2 次(共 %3 個)").arg(noisyRule.hint.rule || "")
                              .arg(noisyRule.hint.falsePositive || 0).arg(noisyRule.hint.total || 0))
                    }
                    ActionButton {
                        glyph: Constants.icoFlag
                        primary: false
                        implicitHeight: 30
                        text: qsTr("停用這條規則")
                        onClicked: Backend.disableRule(noisyRule.hint.rule,
                                                       Constants.plural(qsTr("在這個專案被標誤報 %1 次(共 %2 個)").arg(noisyRule.hint.falsePositive).arg(noisyRule.hint.total)))
                    }
                }
                // 這段程式的歷史(第 11 代,已轉正):這一行最後是誰改的(git blame)與這個檔案最近的提交放在一起;
                // 改這一行的那次提交在清單裡時標粗
                Column {
                    objectName: "codeHistory"
                    readonly property var blame: detail.hasFinding ? Backend.lineBlame : ({})
                    readonly property var items: detail.hasFinding ? Backend.fileHistory : []
                    visible: (blame.author || "") !== "" || items.length > 0
                    width: parent.width
                    spacing: 2
                    Txt { text: qsTr("這段程式的歷史"); font.pixelSize: Constants.sizeSmall; muted: true }
                    Txt {
                        visible: (parent.blame.author || "") !== ""
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("這一行:%1 在 %2 改的「%3」").arg(parent.blame.author || "").arg(parent.blame.date || "").arg(parent.blame.summary || "")
                    }
                    // 能力地圖 L2(第 26 代):從「這一行是誰改的」直接依人篩選(負責人或最近修改者是他的問題)
                    ActionButton {
                        objectName: "filterByBlameAuthor"
                        readonly property string who: parent.blame.author || ""
                        visible: who !== "" && Backend.filterAuthor !== who
                                 && Backend.authorOptions.some(function (o) { return o.value === who })
                        primary: false
                        implicitHeight: 28
                        glyph: Constants.icoFilter
                        text: qsTr("只看 %1 的問題").arg(who)
                        onClicked: Backend.setFilter(Backend.filterSeverity, Backend.filterText, Backend.filterStatus, Backend.filterSource, who)
                    }
                    Repeater {
                        model: parent.items
                        delegate: Txt {
                            required property var modelData
                            width: parent.width
                            elide: Text.ElideRight
                            font.pixelSize: Constants.sizeSmall
                            font.weight: (parent.blame.commit || "") !== "" && (parent.blame.commit || "").indexOf(modelData.commit) === 0 ? Font.Bold : Font.Normal
                            text: qsTr("%1 %2:%3(%4)").arg(modelData.date).arg(modelData.author).arg(modelData.summary).arg(modelData.commit)
                        }
                    }
                }
                // 暫緩到某一天(第 7 代):到期自動回到清單
                Row {
                    objectName: "snoozeRow"
                    spacing: 8
                    readonly property bool snoozed: detail.hasFinding && (detail.f.snoozedUntil || "") !== ""
                    visible: detail.hasFinding && detail.f.gone !== true
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: Constants.sizeSmall
                        color: Constants.inkMuted
                        text: parent.snoozed ? qsTr("暫緩到 %1").arg(detail.f.snoozedUntil) : qsTr("先不處理:")
                    }
                    ActionButton {
                        glyph: Constants.icoTimeline
                        primary: false
                        implicitHeight: 30
                        visible: !parent.snoozed
                        text: qsTr("暫緩 7 天")
                        onClicked: Backend.snoozeFinding(detail.f.fingerprint, 7)
                    }
                    ActionButton {
                        glyph: Constants.icoTimeline
                        primary: false
                        implicitHeight: 30
                        visible: !parent.snoozed
                        text: qsTr("暫緩 30 天")
                        onClicked: Backend.snoozeFinding(detail.f.fingerprint, 30)
                    }
                    ActionButton {
                        glyph: Constants.icoUndo
                        primary: false
                        implicitHeight: 30
                        visible: parent.snoozed
                        text: qsTr("取消暫緩")
                        onClicked: Backend.snoozeFinding(detail.f.fingerprint, 0)
                    }
                }
                // 同一條規則的其他問題一起標(第 4 代):同一個理由,Ctrl+Z 一次復原整批
                SharpCheck {
                    id: alsoSimilar
                    objectName: "markSimilar"
                    readonly property int others: detail.hasFinding ? Backend.similarCount(detail.f.fingerprint) : 0
                    visible: others > 0
                    checked: false
                    text: Constants.plural(qsTr("同一條規則(%1)還沒標記的其他 %2 個也一起標").arg(detail.hasFinding ? detail.f.ruleId : "").arg(others))
                }
                Row {
                    spacing: 8
                    ActionButton {
                        glyph: Constants.icoFlag
                        primary: false
                        text: qsTr("標記為誤報")
                        enabled: reason.text.trim().length > 0
                        onClicked: { if (alsoSimilar.visible && alsoSimilar.checked) Backend.markSimilar(detail.f.fingerprint, "false_positive", reason.text)
                                     else Backend.markFinding(detail.f.fingerprint, "false_positive", reason.text)
                                     reason.clear(); alsoSimilar.checked = false }
                    }
                    ActionButton {
                        glyph: Constants.icoAcceptRisk
                        primary: false
                        text: qsTr("接受這個風險")
                        enabled: reason.text.trim().length > 0
                        onClicked: { if (alsoSimilar.visible && alsoSimilar.checked) Backend.markSimilar(detail.f.fingerprint, "accepted_risk", reason.text)
                                     else Backend.markFinding(detail.f.fingerprint, "accepted_risk", reason.text)
                                     reason.clear(); alsoSimilar.checked = false }
                    }
                    ActionButton {
                        glyph: Constants.icoWontFix
                        primary: false
                        text: qsTr("不值得修改")
                        enabled: reason.text.trim().length > 0
                        ToolTip.visible: hovered
                        ToolTip.delay: 400
                        ToolTip.text: qsTr("問題是真的,但不影響功能,而且改它可能帶出更多問題。標記後直接結案,不再派給代理。")
                        onClicked: { if (alsoSimilar.visible && alsoSimilar.checked) Backend.markSimilar(detail.f.fingerprint, "no_change", reason.text)
                                     else Backend.markFinding(detail.f.fingerprint, "no_change", reason.text)
                                     reason.clear(); alsoSimilar.checked = false }
                    }
                }
            }
        }
    }

    onFChanged: {
        var next = hasFinding ? (f.fingerprint || "") : ""
        if (next === shownFingerprint)
            return
        shownFingerprint = next
        scroller.ScrollBar.vertical.position = 0
        if (!Backend.reduceMotion)
            arrive.restart()
    }

    ParallelAnimation {
        id: arrive
        NumberAnimation { target: body; property: "opacity"; from: 0; to: 1; duration: Constants.quick; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve }
        NumberAnimation { target: bodyShift; property: "y"; from: 8; to: 0; duration: Constants.travel; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve }
    }
}
