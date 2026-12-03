import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 點修改進程圖上的一個問題:它大概是怎樣(位置、說明、風險)、現在的狀態、每一輪的過程。
// 「到清單看完整內容」會回到清單並選到這個問題。
Popup {
    id: popup

    property var card: ({})
    function show(fingerprint) {
        card = Backend.issueCard(fingerprint)
        if (card.fingerprint !== undefined)
            open()
    }

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(820, parent.width - 120)
    height: Math.min(760, parent.height - 100)
    modal: true
    focus: true
    padding: 26
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Constants.scrim }
    background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }

    readonly property color tone: card.phase === "act" ? Constants.phaseAct : card.followup ? Constants.phaseFollow
                                                       : Constants.phaseColor(card.phase || "plan")

    contentItem: Item {
        Row {
            id: tags
            spacing: 8
            Repeater {
                model: [{ "t": qsTr("%1風險").arg(Constants.tx(popup.card.severityLabel)), "c": Constants.severityColor(popup.card.severity || "low") },
                        { "t": popup.card.categoryLabel || "", "c": Constants.inkMuted },
                        { "t": (popup.card.sourceLabel || "") + "  " + (popup.card.ruleId || ""), "c": Constants.inkMuted },
                        { "t": popup.card.now || "", "c": popup.tone }]
                delegate: Rectangle {
                    required property var modelData
                    visible: modelData.t.trim() !== ""
                    width: tagText.implicitWidth + 18
                    height: 24
                    radius: 12
                    color: Constants.tint(modelData.c, 0.15)
                    Txt { id: tagText; anchors.centerIn: parent; text: parent.modelData.t; font.pixelSize: Constants.sizeTiny; font.weight: Font.DemiBold; color: parent.modelData.c }
                }
            }
        }
        Txt {
            id: title
            anchors.top: tags.bottom
            anchors.topMargin: 12
            width: parent.width
            wrapMode: Text.WordWrap
            text: popup.card.title || ""
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        FileLocation {
            id: where
            anchors.top: title.bottom
            anchors.topMargin: 6
            width: parent.width
            height: implicitHeight
            pixelSize: Constants.sizeSmall
            text: popup.card.location || ""
            suffix: popup.card.symbol ? "   " + popup.card.symbol : ""
        }

        Flickable {
            id: body
            anchors.top: where.bottom
            anchors.topMargin: 14
            anchors.bottom: buttons.top
            anchors.bottomMargin: 14
            width: parent.width
            clip: true
            contentHeight: column.height
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}

            Column {
                id: column
                width: body.width - 14
                spacing: 12

                Repeater {
                    model: [{ "h": qsTr("發生什麼事"), "k": "message" }, { "h": qsTr("為什麼要處理"), "k": "risk" },
                            { "h": qsTr("建議的修法"), "k": "suggestion" }]
                    delegate: Column {
                        required property var modelData
                        width: column.width
                        spacing: 3
                        visible: (popup.card[modelData.k] || "") !== ""
                        Txt { text: parent.modelData.h; font.pixelSize: Constants.sizeTiny; font.weight: Font.DemiBold; color: Constants.primary }
                        Txt { width: parent.width; wrapMode: Text.WordWrap; lineHeight: 1.4; text: popup.card[parent.modelData.k] || "" }
                    }
                }
                Rectangle {
                    width: column.width
                    height: snippetText.implicitHeight + 20
                    radius: Constants.radius
                    color: Constants.codeBg
                    visible: (popup.card.snippet || "") !== ""
                    Text {
                        id: snippetText
                        x: 12; y: 10
                        width: parent.width - 24
                        text: popup.card.snippet || ""
                        textFormat: Text.PlainText
                        wrapMode: Text.WrapAnywhere
                        maximumLineCount: 8
                        elide: Text.ElideRight
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.codeInk
                    }
                }

                Txt {
                    text: qsTr("修改過程") + ((popup.card.round || 0) > 0 ? Constants.plural(qsTr("(已經 %1 輪)").arg(popup.card.round)) : "")
                    font.weight: Font.Bold
                    color: popup.tone
                }
                Txt {
                    width: column.width
                    visible: (popup.card.thread || []).length === 0
                    muted: true
                    wrapMode: Text.WordWrap
                    text: popup.card.gone ? qsTr("重新檢測後這個問題已經不在了。") : qsTr("還沒有派給代理。")
                }
                Repeater {
                    model: popup.card.thread || []
                    delegate: Item {
                        id: step
                        required property var modelData
                        required property int index
                        readonly property color tone: modelData.role === "task" ? Constants.phaseDo
                            : modelData.role === "agent" ? Constants.ink
                            : modelData.role === "ai" ? (modelData.kind === "disagree" ? Constants.high : Constants.primary)
                            : modelData.role === "rescan" ? (modelData.kind === "gone" ? Constants.phaseAct : Constants.phaseFollow)
                            : modelData.role === "followup" ? Constants.phaseFollow
                            : modelData.kind === "marked" ? Constants.phaseAct
                            : modelData.kind === "back" ? Constants.phaseFollow : Constants.phaseCheck
                        width: column.width
                        height: stepText.y + stepText.height + 6
                        Rectangle { x: 5; y: 14; width: 1; height: parent.height - 6; color: Constants.line; visible: step.index < (popup.card.thread || []).length - 1 }
                        Rectangle { x: 1; y: 5; width: 9; height: 9; radius: 5; color: step.tone }
                        Txt {
                            id: stepHead
                            x: 20
                            font.pixelSize: Constants.sizeTiny
                            font.weight: Font.DemiBold
                            color: step.tone
                            text: qsTr("第 %1 輪 · %2").arg(step.modelData.round).arg(Constants.tx(step.modelData.roleLabel)) + (step.modelData.at ? "  " + step.modelData.at : "")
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
                    }
                }
            }
        }

        Row {
            id: buttons
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            spacing: 10
            ActionButton {
                glyph: Constants.icoTabFindings
                text: qsTr("到清單看完整內容")
                onClicked: { var fp = popup.card.fingerprint; popup.close(); Backend.openFinding(fp) }
            }
            ActionButton {
                glyph: Constants.icoCancel
                primary: true
                text: qsTr("關閉")
                onClicked: popup.close()
            }
        }
    }
}
