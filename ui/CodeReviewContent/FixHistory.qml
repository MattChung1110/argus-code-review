import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 修改紀錄:每一次匯出的修改包(修改批次)。看得到匯出與匯入的檔案和時間、確認的結果、重新檢測的結果、到現在解決了幾個。
// 「看這一批的問題」到問題頁只列這一批;每個問題的詳細內容裡有完整的修改過程。「匯出修改結果報告」可以當作變更紀錄。
Card {
    id: history
    title: qsTr("每一次的修改包")
    note: Constants.plural(qsTr("%1 批").arg(Backend.fixBatches.length))

    Txt {
        visible: Backend.fixBatches.length === 0
        width: parent.width
        wrapMode: Text.WordWrap
        muted: true
        lineHeight: 1.45
        text: qsTr("還沒有匯出過修改包。到「問題」頁按「匯出修改包」,交給 AI 代理修改;改完後「匯入回報」,這裡會記下每一批的過程與結果。")
    }

    ListView {
        id: list
        anchors.fill: parent
        clip: true
        spacing: 10
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動
        objectName: "fixHistoryList"
        activeFocusOnTab: true
        Accessible.role: Accessible.List
        Accessible.name: qsTr("修改紀錄")
        Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, list) }
        ScrollFocus { area: list }
        model: Backend.fixBatches
        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property var results: modelData.results || {}
            readonly property var rescan: modelData.rescan || {}
            readonly property real solvedRatio: modelData.tasks > 0 ? modelData.solved / modelData.tasks : 0
            width: list.width - 12
            height: column.height + 28
            radius: Constants.radius
            color: Constants.raised

            Column {
                id: column
                x: 18; y: 14
                width: parent.width - 36
                spacing: 8

                Item {
                    width: parent.width
                    height: 26
                    Rectangle {
                        id: roundBadge
                        width: roundText.implicitWidth + 18
                        height: 24
                        radius: 12
                        color: Constants.primarySoft
                        Txt {
                            id: roundText
                            anchors.centerIn: parent
                            text: qsTr("第 %1 輪").arg(row.modelData.round)
                            font.pixelSize: Constants.sizeTiny
                            font.weight: Font.Bold
                            color: Constants.primaryStrong
                        }
                    }
                    Txt {
                        anchors.left: roundBadge.right
                        anchors.leftMargin: 10
                        anchors.verticalCenter: roundBadge.verticalCenter
                        text: row.modelData.batch
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeSmall
                    }
                    Row {
                        anchors.right: parent.right
                        anchors.verticalCenter: roundBadge.verticalCenter
                        spacing: 8
                        ActionButton {
                            glyph: Constants.icoTabFindings
                            implicitHeight: 28
                            font.pixelSize: Constants.sizeTiny
                            text: qsTr("看這一批的問題")
                            onClicked: Backend.showBatch(row.modelData.batch)
                        }
                        ActionButton {
                            implicitHeight: 28
                            font.pixelSize: Constants.sizeTiny
                            glyph: Constants.icoExport
                            text: qsTr("匯出修改結果報告")
                            onClicked: Backend.exportBatchReport(row.modelData.batch)
                        }
                    }
                }

                // 時間線:匯出 → 匯入 → 重新檢測
                Txt {
                    width: parent.width
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    color: Constants.inkMuted
                    text: Constants.plural(qsTr("%1 匯出 %2 個任務(%3)").arg(row.modelData.exportedAt).arg(row.modelData.tasks).arg(row.modelData.worksheet))
                          + (row.modelData.importedAt ? qsTr(";%1 匯入回報 %2").arg(row.modelData.importedAt).arg(row.modelData.reportFile)
                                                      : qsTr(";還沒有匯入回報"))
                          + (row.modelData.importedAt ? (row.modelData.ack ? qsTr(";開工確認:%1").arg(row.modelData.ack)
                                                                             : qsTr(";沒有開工確認")) : "")
                }
                Flow {
                    width: parent.width
                    spacing: 8
                    visible: row.modelData.importedAt !== ""
                    Repeater {
                        model: [
                            { "label": qsTr("標記誤報、接受風險 %1").arg(row.results.marked || 0), "tone": Constants.phaseAct },
                            { "label": qsTr("需要延伸 %1").arg(row.results.back || 0), "tone": Constants.phaseFollow },
                            { "label": qsTr("等重新檢測 %1").arg(row.results.waiting || 0), "tone": Constants.phaseCheck },
                            { "label": qsTr("證據不足 %1").arg(row.results.weak || 0), "tone": Constants.high },
                            { "label": row.rescan.scan ? qsTr("重新檢測:修好 %1、還在 %2").arg(row.rescan.gone || 0).arg(row.rescan.still || 0) : "",
                              "tone": Constants.primary }
                        ]
                        delegate: Rectangle {
                            required property var modelData
                            visible: modelData.label !== ""
                            width: chipText.implicitWidth + 16
                            height: 24
                            radius: 12
                            color: Constants.tint(modelData.tone, 0.14)
                            Txt {
                                id: chipText
                                anchors.centerIn: parent
                                text: parent.modelData.label
                                font.pixelSize: Constants.sizeTiny
                                color: parent.modelData.tone
                            }
                        }
                    }
                }
                // 到現在解決了幾個
                Item {
                    width: parent.width
                    height: 18
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: parent.width - solvedText.width - 12
                        height: 6
                        radius: 3
                        color: Constants.track
                        Rectangle {
                            width: parent.width * row.solvedRatio
                            height: parent.height
                            radius: 3
                            color: Constants.phaseAct
                        }
                    }
                    Txt {
                        id: solvedText
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: Constants.sizeTiny
                        color: Constants.phaseAct
                        text: qsTr("到現在已解決 %1 / %2").arg(row.modelData.solved).arg(row.modelData.tasks)
                              + (row.modelData.followup > 0 ? qsTr(",需要延伸 %1").arg(row.modelData.followup) : "")
                    }
                }
            }
        }
    }
}
