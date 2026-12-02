import QtQuick
import QtQuick.Controls
import CodeReview

// 一列橫條:名稱、長條、數字。clickable 時整列可以按。
AbstractButton {
    Accessible.role: Accessible.ListItem
    Accessible.name: row.label + " " + row.value
    id: row

    property string label: ""
    property string value: ""
    property real ratio: 0
    property color tone: Constants.primary
    property bool clickable: false
    property bool mono: false

    height: 38
    hoverEnabled: clickable
    enabled: clickable

    background: Rectangle {
        radius: Constants.radius
        color: row.hovered ? Constants.tint(Constants.ink, 0.05) : "transparent"
        border.width: row.visualFocus ? 2 : 0
        border.color: Constants.focus
    }

    contentItem: Item {
        Txt {
            id: name
            x: 6
            y: 3
            width: parent.width - amount.width - 20
            text: row.label
            elide: Text.ElideMiddle
            font.family: row.mono ? Constants.codeFamily : Constants.textFamily
            font.pixelSize: Constants.sizeSmall
        }
        Text {
            textFormat: Text.PlainText
            id: amount
            anchors.right: parent.right
            anchors.rightMargin: 6
            anchors.baseline: name.baseline
            text: row.value
            font.family: Constants.numberFamily
            font.pixelSize: Constants.sizeBody
            font.weight: Font.DemiBold
            color: Constants.ink
        }
        Rectangle {
            x: 6
            y: 27
            width: parent.width - 12
            height: 4
            radius: 2
            color: Constants.raised
            Rectangle {
                width: Math.max(4, parent.width * row.ratio)
                height: parent.height
                radius: 2
                color: row.tone
            }
        }
    }
}
