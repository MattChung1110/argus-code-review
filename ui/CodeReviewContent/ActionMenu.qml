import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 右鍵選單(問題清單的每一列…)。名稱不能叫 ContextMenu:Qt 6.9 起那是 QtQuick.Controls 的附加型別。items:[{ text, glyph, action }],action 是按下時要做的函式。
Menu {
    id: menu

    property var items: []

    width: 300
    padding: 4
    background: Rectangle {
        radius: Constants.radius + 2
        color: Constants.raised
        border.width: 1
        border.color: Constants.line
    }

    Instantiator {
        model: menu.items
        delegate: MenuItem {
            id: choice
            required property var modelData
            height: 36
            text: modelData.text
            Accessible.name: modelData.text
            contentItem: Row {
                spacing: 10
                leftPadding: 8
                Icon {
                    anchors.verticalCenter: parent.verticalCenter
                    glyph: choice.modelData.glyph
                    size: 14
                    color: Constants.inkMuted
                }
                Txt {
                    anchors.verticalCenter: parent.verticalCenter
                    text: choice.text
                }
            }
            background: Rectangle {
                radius: 6
                color: choice.highlighted ? Constants.hover : "transparent"
            }
            onTriggered: modelData.action()
        }
        onObjectAdded: function(index, object) { menu.insertItem(index, object) }
        onObjectRemoved: function(index, object) { menu.removeItem(object) }
    }
}
