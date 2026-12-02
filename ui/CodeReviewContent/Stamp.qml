import QtQuick
import CodeReview
import CodeReviewBackend

// 判定章:通過、警告、失敗。像蓋在報告上的印章,微微傾斜。
// 這是整個介面唯一比較有表情的東西:檢測完成時它整個落下來,稍微壓過頭再回正,然後就不動了。
Item {
    id: stamp

    property string result: Backend.gate.result      // pass / warn / fail
    property string label: Backend.gate.label
    readonly property color tone: Constants.gateColor(result)

    implicitWidth: Math.max(112, word.implicitWidth + 44)
    implicitHeight: 64
    visible: label !== ""

    function land() {
        if (Backend.reduceMotion) {
            mark.scale = 1
            mark.opacity = 1
            return
        }
        drop.restart()
    }

    Rectangle {
        id: mark
        anchors.fill: parent
        radius: 12
        rotation: -6
        color: Constants.tint(stamp.tone, 0.10)
        border.width: 3
        border.color: stamp.tone
        antialiasing: true

        Rectangle {
            anchors.fill: parent
            anchors.margins: 6
            radius: 7
            color: "transparent"
            border.width: 1
            border.color: stamp.tone
            antialiasing: true
        }
        Text {
            textFormat: Text.PlainText
            id: word
            anchors.centerIn: parent
            text: Constants.tx(stamp.label)
            font.family: Constants.textFamily
            font.pixelSize: 26
            font.weight: Font.Bold
            font.letterSpacing: 6
            // 字距會讓字偏左,往右補回半個字距
            leftPadding: 6
            color: stamp.tone
        }
    }

    SequentialAnimation {
        id: drop
        PropertyAction { target: mark; property: "opacity"; value: 0 }
        PropertyAction { target: mark; property: "scale"; value: 1.45 }
        PauseAnimation { duration: 520 }              // 等分數滾完再蓋章:結果跟在原因後面
        ParallelAnimation {
            NumberAnimation { target: mark; property: "opacity"; to: 1; duration: 120 }
            NumberAnimation { target: mark; property: "scale"; to: 1; duration: 360; easing.type: Easing.OutBack; easing.overshoot: 1.6 }
        }
    }
}
