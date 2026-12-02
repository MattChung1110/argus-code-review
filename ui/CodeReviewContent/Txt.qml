import QtQuick
import CodeReview

// 內文文字。muted 是次要文字;其餘照一般 Text 使用。
Text {
    property bool muted: false

    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeBody
    color: muted ? Constants.inkMuted : Constants.ink
    textFormat: Text.PlainText
    renderType: Text.NativeRendering      // 用 Windows 自己的文字繪製,小字比較清楚
}
