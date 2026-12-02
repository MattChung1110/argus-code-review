import QtQuick
import CodeReview
import CodeReviewBackend

// 檢測完成時的登場:包住一個區塊,依 order(閱讀順序)錯開 60ms,從下方 8px 移入並淡入。
// 只在「檢測完成」這個原因發生時播放;平常換頁不會播。播完就停住。
Item {
    id: reveal

    property int order: 0
    default property alias content: holder.data

    Item {
        id: holder
        width: parent.width
        height: parent.height
    }

    Connections {
        target: Backend
        ignoreUnknownSignals: true
        function onScanFinished() {
            if (Backend.reduceMotion || !reveal.visible)
                return
            enter.restart()
        }
    }

    SequentialAnimation {
        id: enter
        PropertyAction { target: holder; property: "opacity"; value: 0 }
        PropertyAction { target: holder; property: "y"; value: Constants.rise + 4 }
        PauseAnimation { duration: 120 + reveal.order * Constants.stagger }
        ParallelAnimation {
            NumberAnimation { target: holder; property: "opacity"; to: 1; duration: 360 }
            NumberAnimation {
                target: holder; property: "y"; to: 0; duration: Constants.arrive
                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve
            }
        }
    }
}
