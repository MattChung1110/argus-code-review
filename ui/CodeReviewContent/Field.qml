import QtQuick
import QtQuick.Controls
import CodeReview

// 輸入框:凹陷的淺灰底,取得焦點時出現鋼筆藍的框。
TextField {
    id: field

    implicitHeight: 36
    leftPadding: 12
    rightPadding: 12
    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeBody
    renderType: Text.NativeRendering
    color: Constants.ink
    placeholderTextColor: Constants.inkFaint
    selectionColor: Constants.primary
    selectedTextColor: Constants.primaryText
    selectByMouse: true

    background: Rectangle {
        radius: Constants.radius
        color: field.enabled ? Constants.raised : Constants.hover
        border.width: field.activeFocus ? 2 : 0
        border.color: Constants.focus
    }
}
