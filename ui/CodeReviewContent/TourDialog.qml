import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 第一次使用的導覽:五步說明怎麼開始。看完或按「略過」就記下來;設定 → 關於與維護可以重新看。
Popup {
    id: tour

    property int step: 0
    readonly property var steps: [
        { "title": qsTr("歡迎使用 Argus"),
          "body": qsTr("Argus 幫你檢查程式碼的品質與資安問題。它只讀取你選的資料夾,不會修改任何檔案;檢測紀錄存在這台電腦上。") },
        { "title": qsTr("1. 新增專案"),
          "body": qsTr("按左下角的「新增專案」選一個資料夾。左側欄會列出所有專案,旁邊的字母是目前的等級。") },
        { "title": qsTr("2. 在檢測台開始檢測"),
          "body": qsTr("快速檢測只讀檔案,幾秒就好,而且不會執行專案的程式。標準與深度會用 AI 審查;實測會在副本裡執行程式,第一次會先問你是否信任這個專案。") },
        { "title": qsTr("3. 看問題、標記、修正"),
          "body": qsTr("「問題」分頁列出每一個發現,附上位置、原因與修法。可以標記成已修正、誤報或接受風險,下一次檢測會比對是否真的修好了。") },
        { "title": qsTr("4. 設定 AI 與資料"),
          "body": qsTr("在「設定」選 Claude(雲端,需要金鑰)或 Ollama(這台電腦上執行,不花錢)。可以按「測試連線」確認,不會產生費用。也可以在這裡備份資料、匯出診斷包。") }
    ]

    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(560, parent ? parent.width - 80 : 560)
    modal: true
    visible: !Backend.tourDone
    closePolicy: Popup.CloseOnEscape
    padding: 28
    onClosed: if (!Backend.tourDone) Backend.setTourDone(true)
    onVisibleChanged: if (visible) step = 0
    onOpened: nextButton.forceActiveFocus(Qt.TabFocusReason)   // 鍵盤:一打開就能按 Enter 下一步,Esc 略過

    background: Rectangle {
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.primary
    }
    contentItem: Column {
        spacing: 16
        Row {
            spacing: 6
            Repeater {
                model: tour.steps.length
                delegate: Rectangle {
                    required property int index
                    width: index === tour.step ? 22 : 8
                    height: 8
                    radius: 4
                    color: index <= tour.step ? Constants.primary : Constants.line
                    Behavior on width { NumberAnimation { duration: 160 } }
                }
            }
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            text: tour.steps[tour.step].title
            font.pixelSize: Constants.sizeTitle
            font.weight: Font.Bold
        }
        Txt {
            width: parent.width
            height: 96
            wrapMode: Text.WordWrap
            lineHeight: 1.45
            text: tour.steps[tour.step].body
        }
        Item {
            width: parent.width
            height: nextButton.height
            ActionButton {
                glyph: Constants.icoCancel
                text: qsTr("略過")
                onClicked: Backend.setTourDone(true)
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                ActionButton {
                    glyph: Constants.icoBack
                    visible: tour.step > 0
                    text: qsTr("上一步")
                    onClicked: tour.step -= 1
                }
                ActionButton {
                    id: nextButton
                    glyph: Constants.icoNext
                    primary: true
                    text: tour.step < tour.steps.length - 1 ? qsTr("下一步") : qsTr("開始使用")
                    onClicked: tour.step < tour.steps.length - 1 ? tour.step += 1 : Backend.setTourDone(true)
                }
            }
        }
    }
}
