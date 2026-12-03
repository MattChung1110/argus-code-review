import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 修改流程:照使用者實際的做法排成五格。
//   待處理 → 匯出修改包;修改中 → 匯入回報;需要延伸 → 寫延伸指示、匯出延伸修改包(再回到修改中);
//   都改完了 → 等重新檢測 → 確認修改的檢測;已解決。只算「確認的問題」,僅供參考的推測不在這裡面。
// 每一格顯示有幾個問題,點一格只看那些問題,再點一次取消。
Item {
    id: strip

    readonly property var counts: Backend.loopCounts
    readonly property int gap: 22
    readonly property real tileWidth: (width - gap * 4) / 5
    // 格子窄(視窗窄、或日文、德文的字長)時(R7-1):每一格高一點,說明可以折成兩行,
    // 「每批幾個」的選單移到數字下面、用整格的寬度,不會被擠成「2…」
    readonly property bool narrowTiles: tileWidth < 240

    implicitHeight: narrowTiles ? 128 : 112

    readonly property var stages: [
        { "key": "fresh", "kind": "view", "step": "1", "name": qsTr("待處理"), "tone": Constants.phasePlan,
          "hint": qsTr("還沒派給代理"), "action": qsTr("匯出修改包") },
        { "key": "do", "kind": "phase", "step": "2", "name": qsTr("修改中"), "tone": Constants.phaseDo,
          "hint": qsTr("代理在改,等回報"), "action": qsTr("匯入回報") },
        { "key": "followup", "kind": "view", "step": "3", "name": qsTr("需要延伸"), "tone": Constants.phaseFollow,
          "hint": qsTr("沒解決,再交給代理"), "action": qsTr("匯出延伸修改包") },
        { "key": "check", "kind": "phase", "step": "4", "name": qsTr("等重新檢測"), "tone": Constants.phaseCheck,
          "hint": qsTr("都改完後,確認修改"), "action": qsTr("確認修改的檢測") },
        { "key": "resolved", "kind": "view", "step": "✓", "name": qsTr("已解決"), "tone": Constants.phaseAct,
          "hint": qsTr("修好或已標記"), "action": "" }
    ]

    function actionGlyph(key) {
        return key === "fresh" || key === "followup" ? Constants.icoExport : key === "do" ? Constants.icoDown
             : key === "check" ? Constants.icoPlay : ""
    }
    function tally(key) {
        return key === "resolved" ? (counts.act || 0) : (counts[key] || 0)
    }
    function run(key) {
        if (key === "fresh") Backend.exportFixPlan()
        else if (key === "do") Backend.importFixReport()
        else if (key === "check") Backend.startVerifyScan()
        else if (key === "followup") Backend.exportFollowupPlan()
    }
    function isActive(stage) {
        return stage.kind === "phase" ? Backend.filterPhase === stage.key : Backend.filterView === stage.key
    }
    function pick(stage) {
        if (stage.kind === "phase")
            Backend.setPhase(stage.key)
        else
            Backend.setView(Backend.filterView === stage.key ? "" : stage.key)
    }

    // 底下一條流動的光:問題沿著流程往前走
    Rectangle {
        id: rail
        anchors.bottom: parent.bottom
        width: parent.width
        height: 2
        radius: 1
        color: Constants.line
        clip: true
        Rectangle {
            id: comet
            width: 180
            height: parent.height
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "transparent" }
                GradientStop { position: 0.8; color: Constants.tint(Constants.primary, 0.8) }
                GradientStop { position: 1; color: Constants.primaryStrong }
            }
            // 有原因才動:有問題正在代理手上(修改中)或等重新檢測時,代表流程正在進行
            visible: (strip.counts["do"] || 0) + (strip.counts.check || 0) > 0
            NumberAnimation on x {
                running: !Backend.reduceMotion && strip.visible && comet.visible
                from: -comet.width; to: rail.width
                duration: 4200
                loops: Animation.Infinite
            }
        }
    }

    Repeater {
        model: strip.stages
        delegate: AbstractButton {
            id: tile
            required property var modelData
            required property int index
            readonly property color tone: modelData.tone
            readonly property bool active: strip.isActive(modelData)
            readonly property int count: strip.tally(modelData.key)

            x: index * (strip.tileWidth + strip.gap)
            width: strip.tileWidth
            height: strip.height - 12
            hoverEnabled: true
            Accessible.name: modelData.name + " " + count
            onClicked: strip.pick(modelData)
            // 名稱或說明被 … 收起來時(字長的語言),滑過這一格看完整的字(R7-1)
            ToolTip.visible: hovered && (hintText.truncated || nameText.truncated)
            ToolTip.delay: 500
            ToolTip.text: modelData.name + (hintText.visible ? "\n" + hintText.text : "")

            background: Rectangle {
                radius: Constants.cardRadius
                color: tile.active ? Constants.tint(tile.tone, 0.12) : tile.hovered ? Constants.raised : Constants.card
                border.width: tile.visualFocus ? 2 : 1
                border.color: tile.visualFocus ? Constants.focus : tile.active ? tile.tone : Constants.tint(tile.tone, 0.22)
                Behavior on color { ColorAnimation { duration: Constants.quick } }
                Rectangle {
                    x: 0; y: 12
                    width: 3; height: parent.height - 24
                    radius: 2
                    color: tile.tone
                    opacity: tile.count > 0 ? 1 : 0.35
                }
            }

            contentItem: Item {
                Rectangle {
                    id: badge
                    x: 14; y: 14
                    width: 30; height: 30
                    radius: 15
                    color: Constants.tint(tile.tone, 0.14)
                    border.width: 1
                    border.color: Constants.tint(tile.tone, 0.6)
                    Text {
                        textFormat: Text.PlainText
                        anchors.centerIn: parent
                        text: tile.modelData.step
                        font.family: Constants.numberFamily
                        font.pixelSize: 15
                        font.weight: Font.Bold
                        color: tile.tone
                    }
                    Rectangle {                                   // 有問題等著處理時,外圈慢慢呼吸
                        anchors.centerIn: parent
                        width: parent.width + 10; height: width
                        radius: width / 2
                        color: "transparent"
                        border.width: 1
                        border.color: tile.tone
                        opacity: 0
                        visible: tile.count > 0 && tile.modelData.key !== "resolved"
                        SequentialAnimation on opacity {
                            // 看得到才呼吸(R5-1):問題頁藏起來之後也一直在跑,整個視窗每一格都要重畫
                            running: !Backend.reduceMotion && strip.visible && tile.count > 0 && tile.modelData.key !== "resolved"
                            loops: Animation.Infinite
                            NumberAnimation { from: 0; to: 0.55; duration: 1100; easing.type: Easing.OutQuad }
                            NumberAnimation { from: 0.55; to: 0; duration: 1500; easing.type: Easing.InQuad }
                        }
                    }
                }
                Column {
                    anchors.left: badge.right
                    anchors.leftMargin: 10
                    anchors.right: number.left
                    anchors.rightMargin: 6
                    y: 12
                    spacing: 2
                    Txt {
                        id: nameText
                        width: parent.width
                        elide: Text.ElideRight
                        text: tile.modelData.name
                        font.weight: Font.Bold
                        font.pixelSize: Constants.sizeLead
                        fontSizeMode: Text.HorizontalFit          // 放不下時先把字縮小一點(最小 13),再不夠才 …
                        minimumPixelSize: Constants.sizeSmall
                    }
                    Txt {
                        id: hintText
                        width: parent.width
                        visible: tile.modelData.key !== "fresh"        // 待處理那一格:這裡放「每批幾個」的選單
                        text: tile.modelData.key === "followup" && ((strip.counts.stuck || 0) > 0 || (strip.counts.parked || 0) > 0)
                              ? qsTr("檢測後還在。%1 個超過兩輪沒解決,擱置 %2 個").arg(strip.counts.stuck || 0).arg(strip.counts.parked || 0)
                              : tile.modelData.hint
                        elide: Text.ElideRight
                        wrapMode: strip.narrowTiles ? Text.Wrap : Text.NoWrap
                        maximumLineCount: strip.narrowTiles ? 2 : 1
                        muted: true
                        font.pixelSize: Constants.sizeTiny
                    }
                }
                Text {
                    textFormat: Text.PlainText
                    id: number
                    anchors.right: parent.right
                    anchors.rightMargin: 14
                    y: 8
                    text: tile.count
                    font.family: Constants.numberFamily
                    font.pixelSize: 32
                    font.weight: Font.DemiBold
                    color: tile.count > 0 ? Constants.ink : Constants.inkFaint
                }

                ActionButton {
                    id: actionButton
                    glyph: strip.actionGlyph(tile.modelData.key)
                    visible: tile.modelData.action !== ""
                    x: 14
                    width: Math.min(implicitWidth, tile.width - 28)       // 不超出這一格(德文、日文的字比較長)
                    // 分批的完整說明放不下時,按鈕寫短的「匯出第 1 批」,完整的放在滑鼠提示
                    readonly property string fullText: tile.modelData.key === "fresh" && (Backend.exportBatches.count || 0) > 1
                          ? Constants.plural(qsTr("匯出第 1 批(%1 個,共 %2 批)").arg(Backend.exportBatches.first).arg(Backend.exportBatches.count))
                          : tile.modelData.action
                    readonly property bool shortened: tile.modelData.key === "fresh" && (Backend.exportBatches.count || 0) > 1
                          && buttonMetrics.font.pixelSize > 0 && buttonMetrics.advanceWidth(fullText) + 14 * 2 + 22 > tile.width - 28
                    FontMetrics { id: buttonMetrics; font: actionButton.font }
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 10
                    implicitHeight: 28
                    font.pixelSize: Constants.sizeTiny
                    primary: tile.count > 0
                    enabled: Backend.state !== "scanning" && (tile.modelData.key !== "followup" || tile.count > 0)
                    // 修改包會分批時(第 6 代):按之前就看得到這次是第幾批、共幾批
                    text: shortened ? qsTr("匯出第 1 批") : fullText
                    onClicked: strip.run(tile.modelData.key)
                    // 第 16 代:滑過去先看這一批有什麼(幾個問題、幾個檔案、最嚴重的是什麼)
                    ToolTip.visible: hovered && ((tile.modelData.key === "fresh" && (Backend.exportBatches.first || 0) > 0) || truncatedText)
                    ToolTip.delay: 400
                    readonly property bool truncatedText: implicitWidth > width + 1
                    ToolTip.text: tile.modelData.key !== "fresh" ? text : (shortened ? fullText + "\n" : "") + Constants.plural(qsTr("這一批:%1 個問題、%2 個檔案,最嚴重的是%3。同一個檔案的問題放在一起,最嚴重的先。")
                                  .arg(Backend.exportBatches.first || 0).arg(Backend.exportBatches.firstFiles || 0)
                                  .arg(Constants.tx(Backend.exportBatches.firstWorst || "")))
                }
                // 每批幾個(第 14 代):25、50、100、200、500 或全部一次;專案設定裡可以填任何數字
                Picker {
                    id: batchPicker
                    objectName: "batchPicker"
                    visible: tile.modelData.key === "fresh"
                    anchors.left: badge.right
                    anchors.leftMargin: 10
                    // 標題下面(原本說明文字的位置),不和匯出按鈕擠在一起;格子窄時移到數字下面,用整格的寬度
                    y: strip.narrowTiles ? 49 : 36
                    // 選項多長就多寬,但不蓋到右上角的數字
                    width: Math.min(fitWidth, tile.width - x - 14 - (strip.narrowTiles ? 0 : number.implicitWidth + 6))
                    implicitHeight: 26
                    font.pixelSize: Constants.sizeTiny
                    readonly property var choices: [25, 50, 100, 200, 500]
                    model: {
                        var out = []
                        var current = Backend.batchLimit
                        if (current > 0 && choices.indexOf(current) < 0)
                            out.push({ "value": current, "text": qsTr("每批 %1 個").arg(current) })
                        for (var i = 0; i < choices.length; i++)
                            out.push({ "value": choices[i], "text": qsTr("每批 %1 個").arg(choices[i]) })
                        out.push({ "value": 0, "text": qsTr("全部一次") })
                        out.push({ "value": -1, "text": qsTr("自訂…") })
                        return out
                    }
                    Component.onCompleted: pick(Backend.batchLimit)
                    Connections {
                        target: Backend
                        function onChanged() { batchPicker.pick(Backend.batchLimit) }
                    }
                    onActivated: {
                        if (currentValue === -1) {                   // 自己填一個數字
                            pick(Backend.batchLimit)
                            customBatch.open()
                        } else {
                            Backend.setBatchLimit(currentValue)
                        }
                    }
                    ToolTip.visible: hovered
                    ToolTip.delay: 400
                    ToolTip.text: qsTr("修改包一次交給 AI 代理幾個問題。一次太多,代理可能做不完或草草帶過;要匯出的範圍跟著問題頁的篩選")
                }
                // 已解決:比例與第幾輪
                Item {
                    visible: tile.modelData.key === "resolved"
                    x: 14
                    width: parent.width - 28
                    height: 28
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 10
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - pct.width - 10
                        height: 6
                        radius: 3
                        color: Constants.track
                        Rectangle {
                            width: parent.width * (strip.counts.percent || 0) / 100
                            height: parent.height
                            radius: 3
                            color: Constants.phaseAct
                            Behavior on width { NumberAnimation { duration: Backend.reduceMotion ? 0 : 600; easing.type: Easing.OutCubic } }
                        }
                    }
                    Txt {
                        id: pct
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("%1%").arg(strip.counts.percent || 0) + (Backend.loopRound > 0 ? qsTr(" · 第 %1 輪").arg(Backend.loopRound) : "")
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.phaseAct
                    }
                }
            }
        }
    }

    // 數字怎麼算的
    Popup {
        id: explainPopup
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(760, parent.width - 120)
        modal: true
        focus: true
        padding: 26
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        contentItem: Column {
            spacing: 10
            Txt { text: qsTr("這些數字是怎麼算的"); font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }
            Repeater {
                model: Backend.loopExplain
                delegate: Txt {
                    required property string modelData
                    width: explainPopup.availableWidth
                    wrapMode: Text.WordWrap
                    lineHeight: 1.45
                    text: modelData
                }
            }
            ActionButton { glyph: Constants.icoCheck; anchors.right: parent.right; primary: true; text: qsTr("知道了"); onClicked: explainPopup.close() }
        }
    }
    function explain() { explainPopup.open() }

    Repeater {
        model: 4
        delegate: Text {
            required property int index
            x: (index + 1) * (strip.tileWidth + strip.gap) - strip.gap / 2 - width / 2
            y: (strip.height - 12) / 2 - height / 2
            text: "›"
            font.pixelSize: 24
            color: Constants.inkFaint
        }
    }

    // 修改包每批幾個:自己填(第 14 代)
    Popup {
        id: customBatch
        objectName: "customBatch"
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 360
        modal: true
        focus: true
        padding: 20
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius; color: Constants.card; border.width: 1; border.color: Constants.line }
        onOpened: { batchField.text = Backend.batchLimit > 0 ? String(Backend.batchLimit) : ""; batchField.forceActiveFocus() }
        function apply() {
            var value = parseInt(batchField.text, 10)
            if (!isNaN(value) && value > 0) {
                Backend.setBatchLimit(value)
                customBatch.close()
            }
        }
        contentItem: Column {
            spacing: 12
            Txt { text: qsTr("修改包每批最多幾個問題"); font.weight: Font.Bold }
            Txt {
                width: 320
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeSmall
                text: qsTr("填 1 到 100000。要一次全部匯出,在選單選「全部一次」。")
            }
            Field {
                id: batchField
                objectName: "batchField"
                width: 320
                inputMethodHints: Qt.ImhDigitsOnly
                validator: IntValidator { bottom: 1; top: 100000 }
                placeholderText: qsTr("例如 80")
                onAccepted: customBatch.apply()
            }
            SharpCheck {
                // 第 14 代的突變,第 25 代轉正:同一批只放同一個負責人的問題(負責人看 CODEOWNERS,沒有的用最近修改者)
                objectName: "batchByOwner"
                width: 320
                checked: Backend.byOwnerBatches
                text: qsTr("同一批只放同一個負責人的問題,可以整批交給那個人")
                onToggled: Backend.setBatchByOwner(checked)
            }
            Row {
                spacing: 8
                ActionButton { glyph: Constants.icoCheck; text: qsTr("套用"); enabled: batchField.acceptableInput; onClicked: customBatch.apply() }
                ActionButton { glyph: Constants.icoCancel; primary: false; text: qsTr("取消"); onClicked: customBatch.close() }
            }
        }
    }
}
