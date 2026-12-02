import QtQuick
import CodeReview

// 檔案位置(src/a/b/c.py:12):放不下時只省略資料夾那一段,檔名與行號一定看得到。
// suffix 是接在後面的補充(例如函式名稱),放不下時先省略它的結尾,再省略資料夾。
Item {
    id: box

    property string text: ""
    property string suffix: ""
    property bool muted: true
    property string family: Constants.codeFamily
    property int pixelSize: Constants.sizeTiny
    property color color: muted ? Constants.inkMuted : Constants.ink

    readonly property int cut: Math.max(text.lastIndexOf("/"), text.lastIndexOf("\\")) + 1
    readonly property string folder: text.slice(0, cut)
    readonly property string name: text.slice(cut)
    readonly property bool elided: dirPart.truncated || namePart.truncated || suffixPart.truncated

    implicitWidth: dirPart.implicitWidth + namePart.implicitWidth + suffixPart.implicitWidth
    implicitHeight: namePart.implicitHeight

    // 檔名先拿到它要的寬度;剩下的空間裡補充最多拿一半,其餘給資料夾
    readonly property real rest: Math.max(0, width - namePart.implicitWidth)
    readonly property real suffixRoom: Math.min(suffixPart.implicitWidth,
                                                Math.max(rest - Math.min(dirPart.implicitWidth, rest / 2), 0))

    // 省略過的字比給它的寬度短一點(一次省略兩個字):下一段接在實際的字後面,中間不留空白
    Item {
        anchors.verticalCenter: parent.verticalCenter
        width: parent.width
        height: namePart.implicitHeight
        Txt {
            id: dirPart
            objectName: "pathFolder"
            width: Math.min(implicitWidth, box.rest - box.suffixRoom)
            visible: width > 0 && box.folder !== ""
            text: box.folder
            elide: Text.ElideMiddle
            color: box.color
            font.family: box.family
            font.pixelSize: box.pixelSize
        }
        Txt {
            id: namePart
            objectName: "pathName"
            x: dirPart.visible ? dirPart.contentWidth : 0
            width: Math.min(implicitWidth, box.width)
            text: box.name
            elide: Text.ElideMiddle
            color: box.color
            font.family: box.family
            font.pixelSize: box.pixelSize
        }
        Txt {
            id: suffixPart
            objectName: "pathSuffix"
            x: namePart.x + namePart.contentWidth
            width: box.suffixRoom
            visible: box.suffix !== "" && width > 0
            text: box.suffix
            elide: Text.ElideRight
            color: box.color
            font.family: box.family
            font.pixelSize: box.pixelSize
        }
    }
}
