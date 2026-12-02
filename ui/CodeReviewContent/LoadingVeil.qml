import QtQuick
import CodeReview
import CodeReviewBackend

// 圖或頁面還在準備時,蓋在上面的轉圈、百分比與說明,讓人知道程式沒有當住。
// 百分比有兩種:
//   知道進度的(progress 0 到 1,例如分批建立、載入頁面、整理關係):顯示真的進度。
//   不知道進度的(progress 小於 0,例如背景統計、啟動另一個行程):依 expected(大約要幾秒)估計,
//   越接近越慢,最多停在 95%,做完才到 100%;下面註明「估計」,不假裝是真的進度。
Item {
    id: veil

    property bool busy: false
    property string text: qsTr("正在畫出圖…")
    property real progress: -1          // 0 到 1;小於 0 表示不知道進度
    property real expected: 3           // 不知道進度時,大約要幾秒(拿來估計百分比)
    property string detail: ""          // 現在在做哪一步(顯示在進度條下面)
    property real elapsed: 0
    readonly property bool estimated: progress < 0
    readonly property real shown: estimated ? 0.95 * (1 - Math.exp(-elapsed / Math.max(0.5, expected)))
                                            : Math.max(0, Math.min(1, progress))

    anchors.fill: parent
    visible: opacity > 0.01
    opacity: busy ? 1 : 0
    Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : 160 } }
    z: 50
    onBusyChanged: elapsed = 0

    Timer {
        interval: 100
        repeat: true
        running: veil.busy && veil.estimated
        onTriggered: veil.elapsed += 0.1
    }

    Rectangle {
        anchors.fill: parent
        color: Constants.alpha(Constants.bg, 0.35)
    }
    Column {
        anchors.centerIn: parent
        spacing: 12
        Item {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 64; height: 64
            Spinner {
                anchors.fill: parent
                thickness: 3.5
            }
            Txt {                                   // 圈的中間:百分比
                anchors.centerIn: parent
                text: Math.round(veil.shown * 100) + "%"
                font.pixelSize: Constants.sizeSmall
                font.weight: Font.Bold
                color: Constants.ink
            }
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            text: veil.text
            muted: true
            font.pixelSize: Constants.sizeSmall
        }
        // 進度條:長度跟著百分比慢慢長
        Rectangle {
            anchors.horizontalCenter: parent.horizontalCenter
            width: 300; height: 6; radius: 3
            color: Constants.track
            Rectangle {
                width: parent.width * veil.shown
                height: parent.height
                radius: 3
                color: veil.estimated ? Constants.tint(Constants.primary, 0.6) : Constants.primary
                Behavior on width { NumberAnimation { duration: Backend.reduceMotion ? 0 : 280; easing.type: Easing.OutCubic } }
            }
        }
        Txt {
            visible: veil.detail !== "" || veil.estimated
            anchors.horizontalCenter: parent.horizontalCenter
            width: Math.min(implicitWidth, veil.width - 40)
            elide: Text.ElideRight
            text: veil.detail !== "" ? veil.detail : qsTr("百分比是依經驗估計的(這一步沒辦法知道確實的進度);請再等一下,做完會自己關掉。")
            muted: true
            font.pixelSize: Constants.sizeTiny
        }
    }
    MouseArea { anchors.fill: parent; enabled: veil.busy; hoverEnabled: true }   // 建立期間先不要點到半成品
}
