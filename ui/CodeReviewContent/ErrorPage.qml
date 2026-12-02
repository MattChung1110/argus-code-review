import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 檢測失敗:說明發生什麼事、發生在哪一步哪個檔案、怎麼處理。
// 完整的細節(呼叫堆疊、檢測過程的最後幾百行)存在一個文字檔,也記在歷史頁的「每一次執行」。
Item {
    id: page

    readonly property var detail: Backend.errorDetail
    readonly property bool memoryIssue: (detail.message || Backend.errorText).indexOf("記憶體") >= 0

    Card {
        anchors.centerIn: parent
        width: Math.min(860, parent.width - 48)
        height: Math.min(column.implicitHeight + 48, page.height - 40)

        Column {
            id: column
            width: parent.width
            spacing: 14

            Row {
                spacing: 10
                Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: Constants.icoWarning
                    size: 22
                    color: Constants.critical
                }
                Txt {
                    text: qsTr("檢測沒有完成")
                    font.pixelSize: Constants.sizeHero
                    font.weight: Font.Bold
                }
            }
            Txt {
                width: parent.width
                visible: (page.detail.stage || "") !== ""
                wrapMode: Text.WordWrap
                text: qsTr("停在:%1").arg(page.detail.stage || "")
                      + ((page.detail.item || "") !== "" ? qsTr(",正在處理 %1").arg(page.detail.item) : "")
            }
            Rectangle {
                width: parent.width
                height: message.implicitHeight + 24
                radius: Constants.radius
                color: Constants.codeBg
                Txt {
                    id: message
                    x: 12; y: 12
                    width: parent.width - 24
                    text: page.detail.message || Backend.errorText
                    wrapMode: Text.WrapAnywhere
                    font.family: Constants.codeFamily
                    font.pixelSize: Constants.sizeSmall
                }
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                muted: true
                lineHeight: 1.4
                text: page.memoryIssue
                      ? qsTr("記憶體不足時,Argus 會先停下來,保留一部分記憶體給系統,不會讓電腦當住。可以改用「按模組」只檢測一部分,"
                             + "或勾選「略過已經沒問題、也沒有改過的檔案」,或先關掉其他吃記憶體的程式再試一次。")
                      : qsTr("下面是出錯時的呼叫堆疊,可以複製下來修正或交給別人看。如果是 AI 連線失敗,可以先改用快速檢測,或到「設定」檢查 AI 的設定。")
            }

            Rectangle {
                width: parent.width
                visible: (page.detail.traceback || "") !== ""
                height: Math.min(260, trace.implicitHeight + 24)
                radius: Constants.radius
                color: Constants.codeBg
                clip: true
                Flickable {
                    anchors.fill: parent
                    anchors.margins: 12
                    contentHeight: trace.implicitHeight
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    Txt {
                        id: trace
                        width: parent.width - 14
                        text: page.detail.traceback || ""
                        wrapMode: Text.WrapAnywhere
                        color: Constants.codeInk
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                    }
                }
            }
            Txt {
                width: parent.width
                visible: (page.detail.logPath || "") !== ""
                wrapMode: Text.WrapAnywhere
                color: Constants.inkFaint
                font.pixelSize: Constants.sizeTiny
                text: qsTr("完整的紀錄存在:%1").arg(page.detail.logPath || "")
            }

            Row {
                spacing: 10
                ActionButton {
                    glyph: Constants.icoBack
                    primary: false
                    text: Backend.hasResults ? qsTr("回到上一次的結果") : qsTr("回到開始畫面")
                    onClicked: Backend.backToSetup()
                }
                ActionButton {
                    visible: (page.detail.message || "") !== ""
                    glyph: Constants.icoCopy
                    text: qsTr("複製錯誤內容")
                    onClicked: Backend.copyErrorDetail()
                }
                ActionButton {
                    visible: (page.detail.logPath || "") !== ""
                    glyph: Constants.icoOpen
                    text: qsTr("打開紀錄檔")
                    onClicked: Backend.openErrorLog(page.detail.logPath)
                }
            }
        }
    }
}
