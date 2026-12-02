import QtQuick
import CodeReview

// 單色圖示(Windows:Segoe Fluent Icons;其他系統:Phosphor Icons)。glyph 取自 Constants.icoXxx。
Text {
    textFormat: Text.PlainText
    property string glyph: ""
    property int size: 16

    text: Constants.iconGlyph(glyph)
    font.family: Constants.iconFamily
    font.pixelSize: size
    color: Constants.inkMuted
    horizontalAlignment: Text.AlignHCenter
    verticalAlignment: Text.AlignVCenter
}
