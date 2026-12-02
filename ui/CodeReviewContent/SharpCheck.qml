import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 核取方框:直角的方框(不是圓角),勾選時填滿主色、白色的勾。用法和 CheckBox 一樣。
CheckBox {
    id: box

    palette.windowText: Constants.ink
    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeSmall
    hoverEnabled: true
    spacing: 10

    indicator: Rectangle {
        implicitWidth: 18
        implicitHeight: 18
        x: box.leftPadding
        y: box.topPadding + (box.availableHeight - height) / 2
        radius: 1                                         // 直角(留 1 像素讓邊緣不鋸齒)
        color: box.checked ? Constants.primary : "transparent"
        border.width: box.checked ? 0 : 1.5
        border.color: box.hovered ? Constants.ink : Constants.inkFaint
        opacity: box.enabled ? 1 : 0.4
        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
        // 勾:兩段直線
        Canvas {
            anchors.fill: parent
            visible: box.checked
            onPaint: {
                var ctx = getContext("2d")
                ctx.reset()
                ctx.strokeStyle = Constants.checkInk
                ctx.lineWidth = 2.2
                ctx.lineCap = "square"
                ctx.lineJoin = "miter"
                ctx.beginPath()
                ctx.moveTo(width * 0.22, height * 0.52)
                ctx.lineTo(width * 0.42, height * 0.72)
                ctx.lineTo(width * 0.78, height * 0.30)
                ctx.stroke()
            }
        }
        Rectangle {                                       // 鍵盤焦點
            visible: box.visualFocus
            anchors.fill: parent
            anchors.margins: -3
            radius: 0
            color: "transparent"
            border.width: 2
            border.color: Constants.focus
        }
    }
    contentItem: Text {
        leftPadding: box.indicator.width + box.spacing
        verticalAlignment: Text.AlignVCenter
        text: box.text
        font: box.font
        elide: Text.ElideRight                            // 寬度被限制時(長的語言)用 … 收起來,不會超出卡片
        renderType: Text.NativeRendering
        color: box.enabled ? Constants.ink : Constants.inkGhost
    }
}
