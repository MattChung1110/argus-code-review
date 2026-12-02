import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 背景工作(匯出、修改包、備份…)進行中:右下角的進度卡,做完自己消失。
// 資料多的時候可能要好幾秒到幾十秒;這段時間畫面不會卡住,可以照常切換頁面。
Popup {
    id: popup

    readonly property var job: Backend.job
    readonly property bool busy: (job.label || "") !== ""
    property real progress: -1

    parent: Overlay.overlay
    x: parent ? parent.width - width - 24 : 0
    y: parent ? parent.height - height - 24 : 0
    width: 340
    height: 190
    modal: false
    visible: busy
    closePolicy: Popup.NoAutoClose
    padding: 0
    onBusyChanged: progress = -1

    Timer {                                 // 背景執行緒只寫一個數字,這裡定時讀
        interval: 200
        repeat: true
        running: popup.busy
        onTriggered: popup.progress = Backend.jobProgress()
    }

    background: Rectangle {
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.primary
    }
    contentItem: Item {
        clip: true
        LoadingVeil {
            busy: popup.busy
            text: popup.job.label || ""
            progress: popup.progress
            expected: popup.job.expected || 3
            detail: qsTr("在背景處理,可以照常切換頁面;做完會自動關掉。")
        }
    }
}
