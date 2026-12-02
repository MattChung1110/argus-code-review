import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 底部的短訊息(例如「已匯出」「已複製」)。出現後 5 秒自動收起,也可以按一下關掉。
AbstractButton {
    Accessible.role: Accessible.Button
    Accessible.name: Backend.notice
    id: toast

    readonly property bool shown: Backend.notice !== ""

    anchors.horizontalCenter: parent ? parent.horizontalCenter : undefined
    y: parent ? parent.height - (shown ? height + 24 : -8) : 0
    width: Math.min(label.implicitWidth + 48, parent ? parent.width - 48 : 600)
    height: 44
    opacity: shown ? 1 : 0
    visible: opacity > 0

    Behavior on y { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve } }
    Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }

    background: Rectangle {
        radius: 22
        color: Constants.ink
    }
    contentItem: Txt {
        id: label
        text: Backend.notice
        elide: Text.ElideMiddle
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        font.pixelSize: Constants.sizeSmall
        color: Constants.bg
    }

    onClicked: Backend.dismissNotice()
    onShownChanged: if (shown) timer.restart()

    Timer {
        id: timer
        interval: 5000
        onTriggered: Backend.dismissNotice()
    }
}
