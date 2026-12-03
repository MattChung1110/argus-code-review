import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 評級說明:五個評級各代表什麼、怎麼決定的,以及現在這個評級是怎麼算出來的。
// 從總覽「健康評級」旁邊的 i 打開。
Popup {
    id: info

    readonly property var current: Backend.grade
    readonly property var parts: Backend.scoreBreakdown

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(860, parent.width - 120)
    height: Math.min(column.implicitHeight + 56, parent.height - 80)
    modal: true
    focus: true
    padding: 28
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    Overlay.modal: Rectangle { color: Constants.scrim }
    background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }

    contentItem: Flickable {
        clip: true
        contentHeight: column.implicitHeight
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}

        Column {
            id: column
            width: parent.width - 12
            spacing: 14

            Txt { text: qsTr("健康評級怎麼看"); font.pixelSize: Constants.sizeTitle; font.weight: Font.Bold }

            // 五個評級
            Column {
                width: parent.width
                spacing: 6
                Repeater {
                    model: Backend.gradeTable
                    delegate: Rectangle {
                        id: row
                        required property var modelData
                        readonly property bool mine: info.current.letter === modelData.letter
                        readonly property color tone: Constants.gradeColor(modelData.letter)
                        width: column.width
                        height: Math.max(58, texts.height + 20)
                        radius: Constants.radius
                        color: mine ? Constants.tint(tone, 0.12) : Constants.raised
                        border.width: mine ? 1 : 0
                        border.color: tone
                        Text {
                            textFormat: Text.PlainText
                            id: letter
                            x: 18
                            anchors.verticalCenter: parent.verticalCenter
                            text: row.modelData.letter
                            font.family: Constants.numberFamily
                            font.pixelSize: 34
                            font.weight: Font.DemiBold
                            color: row.tone
                        }
                        Column {
                            id: texts
                            x: 64
                            anchors.verticalCenter: parent.verticalCenter
                            width: parent.width - 64 - 110
                            spacing: 2
                            Txt {
                                text: row.modelData.title + (row.mine ? qsTr("  ← 現在") : "")
                                font.weight: Font.Bold
                                color: row.mine ? row.tone : Constants.ink
                            }
                            Txt { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: Constants.sizeSmall; text: row.modelData.meaning }
                            Txt { width: parent.width; wrapMode: Text.WordWrap; font.pixelSize: Constants.sizeSmall; muted: true; text: qsTr("建議:") + row.modelData.action }
                        }
                        Txt {
                            anchors.right: parent.right
                            anchors.rightMargin: 16
                            anchors.verticalCenter: parent.verticalCenter
                            muted: true
                            font.pixelSize: Constants.sizeTiny
                            text: row.modelData.min > 0 ? Constants.plural(qsTr("%1 分以上").arg(row.modelData.min)) : qsTr("40 分以下")
                        }
                    }
                }
            }

            Txt { text: qsTr("評級怎麼決定"); font.weight: Font.Bold }
            Column {
                width: parent.width
                spacing: 4
                Repeater {
                    model: Backend.gradeRules
                    delegate: Txt {
                        required property string modelData
                        required property int index
                        width: column.width
                        wrapMode: Text.WordWrap
                        lineHeight: 1.4
                        font.pixelSize: Constants.sizeSmall
                        text: (index + 1) + ". " + modelData
                    }
                }
            }

            Txt { text: qsTr("現在這個評級是怎麼來的"); font.weight: Font.Bold }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.45
                font.pixelSize: Constants.sizeSmall
                text: Constants.plural(qsTr("健康分數 %1:還沒解決的確認問題 %2 個,加權 %3,每千行 %4(程式 %5 千行),這一部分得 %6 分;架構折扣:循環依賴 %7、過於複雜的函式 %8。")
                          .arg(Number(info.parts.score || 0).toFixed(1)).arg(info.parts.counted || 0).arg(info.parts.weighted || 0)
                          .arg(info.parts.density || 0).arg(info.parts.kloc || 0).arg(info.parts.densityScore || 0)
                          .arg(info.parts.cyclePenalty || 0).arg(info.parts.complexityPenalty || 0))
                      + "\n" + Constants.plural(qsTr("還沒解決的嚴重問題 %1 個、高風險問題 %2 個。").arg(info.parts.openCritical || 0).arg(info.parts.openHigh || 0))
                      + (info.current.capped ? "\n" + info.current.capped + qsTr("(只看分數的話是 %1)。").arg(info.current.byScore) : "")
                      + (info.current.live && (info.current.changedSinceScan || 0) !== 0
                         ? "\n" + qsTr("檢測當時是 %1 分;之後的標記讓分數變成現在的 %2 分。").arg(Number(info.current.stored).toFixed(1)).arg(Number(info.parts.score || 0).toFixed(1)) : "")
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                lineHeight: 1.4
                muted: true
                font.pixelSize: Constants.sizeTiny
                text: info.parts.formula || ""
            }
            ActionButton { glyph: Constants.icoCheck; anchors.right: parent.right; primary: true; text: qsTr("知道了"); onClicked: info.close() }
        }
    }
}
