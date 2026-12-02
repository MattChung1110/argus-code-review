import QtQuick
import CodeReview

Window {
    width: Constants.width
    height: Constants.height
    minimumWidth: 1280
    minimumHeight: 760

    visible: true
    title: Constants.appName
    color: Constants.bg

    // 內建控制項(捲軸、核取方塊)跟著黑色主題
    palette.window: Constants.bg
    palette.windowText: Constants.ink
    palette.base: Constants.raised
    palette.text: Constants.ink
    palette.button: Constants.raised
    palette.buttonText: Constants.ink
    palette.mid: Constants.thumb
    palette.dark: Constants.inkMuted
    palette.highlight: Constants.primary
    palette.highlightedText: Constants.primaryText

    Screen01 {
        id: mainScreen
        anchors.fill: parent
    }
}
