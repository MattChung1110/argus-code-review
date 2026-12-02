import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 信任這個專案嗎?實測模式、測試頁、功能地圖的介面會執行被檢測專案的程式;第一次之前問一次,答案記在專案設定裡。
Popup {
    id: dialog

    readonly property var request: Backend.trustRequest
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent ? parent.width - 80 : 560)
    modal: true
    visible: (request.kind || "") !== ""
    closePolicy: Popup.CloseOnEscape
    padding: 24
    onClosed: if ((request.kind || "") !== "") Backend.declineTrust()

    background: Rectangle {
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.high
    }
    contentItem: Column {
        spacing: 14
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            text: qsTr("信任「%1」嗎?").arg(dialog.request.project || "")
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.4
            text: dialog.request.reason || ""
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            lineHeight: 1.4
            muted: true
            font.pixelSize: Constants.sizeSmall
            text: qsTr("Argus 會在專案的副本、另一個行程裡執行,並把資料庫、網路、系統指令換成只記錄的替身;但這不是真正的沙箱,"
                       + "惡意的程式仍然可能做到替身沒有攔住的事。只對你知道來源的專案按「信任」。"
                       + "不信任的話,快速檢測(只讀檔案、不執行程式)照樣可以用。這個決定可以在「專案設定」改回來。")
        }
        Row {
            spacing: 10
            ActionButton {
                glyph: Constants.icoShield
                primary: true
                text: qsTr("信任並繼續")
                onClicked: Backend.trustProject()
            }
            ActionButton {
                glyph: Constants.icoCancel
                text: qsTr("不要執行")
                onClicked: Backend.declineTrust()
            }
        }
    }
}
