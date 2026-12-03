import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 卡住的問題:派出去兩輪以上還沒解決。套用回報之後跳出來,一個一個決定,不再一直循環。
// 每個問題顯示代理的建議(工作單要求它從六個選一個),使用者決定:再延伸一輪、接受風險、標記誤報,或先擱置。
Popup {
    id: dialog

    readonly property var report: Backend.importReport
    readonly property var items: report.stuck || []

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(980, parent.width - 120)
    height: Math.min(780, parent.height - 100)
    modal: true
    focus: true
    padding: 26
    visible: report.stuckOpen === true && report.open !== true && items.length > 0
    closePolicy: Popup.CloseOnEscape
    onClosed: if (report.stuckOpen === true) Backend.closeStuck()
    Overlay.modal: Rectangle { color: Constants.scrim }
    background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }

    function adviceTone(a) {
        return a === "accept_risk" || a === "false_positive" ? Constants.phaseCheck : a === "continue" ? Constants.phaseDo
             : a === "" ? Constants.inkFaint : Constants.phaseFollow
    }

    contentItem: Item {
        Txt {
            id: heading
            text: Constants.plural(qsTr("有 %1 個問題已經兩輪以上沒有解決").arg(dialog.items.length))
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        Txt {
            id: sub
            anchors.top: heading.bottom
            anchors.topMargin: 6
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.4
            muted: true
            font.pixelSize: Constants.sizeSmall
            text: qsTr("再照原樣交給代理,很可能還是一樣的結果。下面是代理對每個問題的建議,請一個一個決定。可以在輸入框寫你的理由或給代理的指示;沒寫的話會用代理的建議說明。")
        }

        ListView {
            id: list
            anchors.top: sub.bottom
            anchors.topMargin: 14
            anchors.bottom: footer.top
            anchors.bottomMargin: 12
            width: parent.width
            clip: true
            spacing: 10
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: dialog.items
            delegate: Rectangle {
                id: row
                required property var modelData
                readonly property color tone: dialog.adviceTone(modelData.advice)
                width: list.width - 12
                height: column.height + 26
                radius: Constants.radius
                color: Constants.raised
                border.width: 1
                border.color: Constants.tint(tone, 0.35)

                Column {
                    id: column
                    x: 18; y: 13
                    width: parent.width - 36
                    spacing: 6

                    Item {
                        width: parent.width
                        height: 24
                        Rectangle {
                            id: dot
                            anchors.verticalCenter: parent.verticalCenter
                            width: 9; height: 9; radius: 5
                            color: Constants.severityColor(row.modelData.severity || "low")
                        }
                        Txt {
                            anchors.left: dot.right
                            anchors.leftMargin: 10
                            anchors.right: tries.left
                            anchors.rightMargin: 12
                            anchors.verticalCenter: parent.verticalCenter
                            elide: Text.ElideRight
                            font.weight: Font.DemiBold
                            text: row.modelData.title
                        }
                        Txt {
                            id: tries
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            font.pixelSize: Constants.sizeTiny
                            color: Constants.high
                            text: Constants.plural(qsTr("%1 輪沒解決").arg(row.modelData.attempts))
                        }
                    }
                    Txt {
                        width: parent.width
                        elide: Text.ElideMiddle
                        muted: true
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                        text: row.modelData.location
                    }
                    Txt {
                        width: parent.width
                        wrapMode: Text.WordWrap
                        font.pixelSize: Constants.sizeSmall
                        color: row.tone
                        text: qsTr("代理的建議:%1").arg(Constants.tx(row.modelData.adviceLabel))
                              + ((row.modelData.adviceNote || "") !== "" ? "\n" + row.modelData.adviceNote : "")
                    }
                    Txt {
                        width: parent.width
                        visible: (row.modelData.note || "") !== ""
                        wrapMode: Text.WordWrap
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                        text: qsTr("這一輪的確認結果:") + (row.modelData.note || "")
                    }
                    Field {
                        id: reason
                        width: parent.width
                        placeholderText: qsTr("你的理由,或下一輪給代理的指示(可以不寫)")
                    }
                    Row {
                        spacing: 8
                        ActionButton {
                            glyph: Constants.icoNext
                            implicitHeight: 32
                            primary: row.modelData.advice === "continue" || row.modelData.advice === ""
                            text: qsTr("再延伸一輪")
                            onClicked: Backend.resolveStuck(row.modelData.fingerprint, "again", reason.text)
                        }
                        ActionButton {
                            glyph: Constants.icoAcceptRisk
                            implicitHeight: 32
                            primary: row.modelData.advice === "accept_risk"
                            text: qsTr("接受這個風險")
                            onClicked: Backend.resolveStuck(row.modelData.fingerprint, "accept_risk", reason.text)
                        }
                        ActionButton {
                            glyph: Constants.icoFlag
                            implicitHeight: 32
                            primary: row.modelData.advice === "false_positive"
                            text: qsTr("標記為誤報")
                            onClicked: Backend.resolveStuck(row.modelData.fingerprint, "false_positive", reason.text)
                        }
                        ActionButton {
                            glyph: Constants.icoPause
                            implicitHeight: 32
                            primary: row.modelData.advice === "decide" || row.modelData.advice === "redesign" || row.modelData.advice === "cannot"
                            text: qsTr("先擱置,我自己處理")
                            onClicked: Backend.resolveStuck(row.modelData.fingerprint, "park", reason.text)
                        }
                    }
                }
            }
        }

        Item {
            id: footer
            anchors.bottom: parent.bottom
            width: parent.width
            height: 38
            Txt {
                anchors.left: parent.left
                anchors.right: later.left
                anchors.rightMargin: 14
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.WordWrap
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: qsTr("每一個決定都會寫進這個問題的修改紀錄與稽核紀錄。擱置的問題不會再匯出給代理,之後可以在清單的「已擱置」找到。")
            }
            ActionButton {
                id: later
                glyph: Constants.icoCancel
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("之後再決定")
                onClicked: Backend.closeStuck()
            }
        }
    }
}
