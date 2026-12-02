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
    readonly property color tone: danger ? Constants.critical : Constants.primary

    implicitHeight: 36
    leftPadding: 14
    rightPadding: 14
    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeBody
    font.weight: Font.Bold
    hoverEnabled: true

    contentItem: Row {
        spacing: 8
        Icon {
            visible: control.glyph !== ""
            glyph: control.glyph
            size: 14
            anchors.verticalCenter: parent.verticalCenter
            color: label.color
        }
        Text {
            textFormat: Text.PlainText
            id: label
            text: control.text
            font: control.font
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
