import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 按鈕。primary:這一頁最主要的動作(實心鋼筆藍);否則是一般動作(白底細框,靜止時就看得出是按鈕)。
// 按下與滑過的顏色變化約 150ms;實心按鈕滑過時只加深一階,不換成別的顏色。
Button {
    id: control

    property bool primary: false
    property bool danger: false
    property string glyph: ""
    // 字比按鈕長時折成兩行,按鈕跟著變高(第 37 代)。只用在寬度是外面給定的按鈕(例如 width: parent.width)
    property bool wrap: false
    // 只畫圖示(窄的時候):字仍是按鈕的名字,滑過去看得到(R7-1)
    property bool iconOnly: false
    // 字全部放得下時要多寬(不管現在是不是只畫圖示):外面排版時用來決定要不要收成圖示
    readonly property real fullWidth: leftPadding + rightPadding + (mark.visible ? mark.implicitWidth + 8 : 0) + label.implicitWidth
    readonly property color tone: danger ? Constants.critical : Constants.primary

    implicitHeight: wrap ? Math.max(36, label.implicitHeight + 14) : 36
    // 自然寬度照字的完整長度算(不是收起來之後的寬度),外面沒給寬度時永遠放得下整個字
    implicitWidth: leftPadding + rightPadding + (mark.visible ? mark.implicitWidth : 0)
                   + (mark.visible && label.visible ? 8 : 0) + (label.visible ? label.implicitWidth : 0)
    leftPadding: 14
    rightPadding: 14
    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeBody
    font.weight: Font.Bold
    hoverEnabled: true
    ToolTip.visible: hovered && (label.truncated || (iconOnly && text !== ""))
    ToolTip.delay: 400
    ToolTip.text: text

    contentItem: Row {
        spacing: 8
        Icon {
            id: mark
            visible: control.glyph !== ""
            glyph: control.glyph
            size: 14
            anchors.verticalCenter: parent.verticalCenter
            color: label.color
        }
        Text {
            textFormat: Text.PlainText
            id: label
            visible: control.text !== "" && !control.iconOnly     // 只有圖示的按鈕(窄的時候):圖示置中,不多留間距
            text: control.text
            font: control.font
            // 外面給的寬度比字窄時(字長的語言):不折行的按鈕用 … 收起來,滑過去看完整的字,不會跑出按鈕(R7-1)
            width: control.wrap ? control.availableWidth - (mark.visible ? mark.width + 8 : 0)
                                : Math.max(0, Math.min(implicitWidth, control.availableWidth - (mark.visible ? mark.implicitWidth + 8 : 0)))
            elide: control.wrap ? Text.ElideNone : Text.ElideRight
            wrapMode: control.wrap ? Text.WordWrap : Text.NoWrap
            renderType: Text.NativeRendering
            anchors.verticalCenter: parent.verticalCenter
            color: !control.enabled ? Constants.inkGhost
                 : control.primary ? Constants.primaryText
                 : control.danger ? Constants.critical : Constants.ink
            Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
        }
    }

    // 鍵盤:Tab 移到按鈕,Enter 或空白鍵按下
    Keys.onReturnPressed: control.clicked()
    Keys.onEnterPressed: control.clicked()
    onActiveFocusChanged: if (activeFocus && focusReason !== Qt.MouseFocusReason) Constants.revealInFlickable(control)

    background: Rectangle {
        radius: Constants.radius
        color: control.primary
               ? (!control.enabled ? Constants.raised
                  : control.down ? Qt.darker(control.tone, 1.3)
                  : control.hovered ? Qt.lighter(control.tone, 1.15) : control.tone)
               : (control.down ? Constants.selected : control.hovered && control.enabled ? Constants.hover : Constants.raised)
        border.width: control.primary ? 0 : 1
        border.color: control.danger && control.enabled ? Constants.tint(Constants.critical, 0.45) : Constants.line
        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }

        Rectangle {
            // 鍵盤焦點外框
            anchors.fill: parent
            anchors.margins: -3
            radius: Constants.radius + 3
            color: "transparent"
            border.width: 2
            border.color: Constants.focus
            visible: control.visualFocus
        }
    }
}
