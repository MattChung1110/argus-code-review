import QtQuick
import CodeReview

// 唯讀捲動區的鍵盤焦點外框:放在捲動區裡,area 指向那個捲動區(Flickable、ListView,或 ScrollView 的 contentItem)。
// 捲動區自己要設 activeFocusOnTab 與 Keys.onPressed: Constants.scrollKeys(event, 捲動區)。
Rectangle {
    id: frame

    required property Item area
    property Item focusItem: area
    readonly property bool shown: !!(frame.focusItem && frame.focusItem.activeFocus)

    parent: area
    anchors.fill: parent
    color: "transparent"
    radius: Constants.radius
    border.width: frame.shown ? 2 : 0
    border.color: Constants.focus
    z: 10
}
