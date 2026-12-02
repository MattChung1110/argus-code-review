import QtQuick

// make_mark.py 用的畫框:晶體佔中間 1/1.6,外面留給背後的光暈與繞著它的小水晶(側欄也照這個比例放大顯示)
Item {
    id: frame
    property alias manual: scene.manual
    property alias turn: scene.turn
    property alias sway: scene.sway
    MarkScene {
        id: scene
        anchors.centerIn: parent
        width: parent.width / 1.6
        height: parent.height / 1.6
    }
}
