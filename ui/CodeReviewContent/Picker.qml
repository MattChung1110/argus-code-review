import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 下拉選單。model 是 [{ value, text }]。pick(value) 會選到指定的值。
// 選單在第一格畫面前就已經排好大小,從按鈕下緣往下出現,位置固定不漂移。
ComboBox {
    id: picker

    textRole: "text"
    valueRole: "value"
    implicitHeight: 36
    font.family: Constants.textFamily
    font.pixelSize: Constants.sizeBody
    hoverEnabled: true

    // 最長的選項放得下要多寬(左右留白與箭頭都算進去):外面排版時用 Math.min(fitWidth, 上限),
    // 字短的語言不佔位置,字長的語言(日文、德文)也不會被 … 收起來(R7-1)
    readonly property real fitWidth: {
        var widest = 0
        var options = model
        if (!(metrics.font.pixelSize > 0))           // 讀 metrics.font:字型設好之後重算(advanceWidth 是函式,不會自己更新)
            return 0
        if (options && options.length !== undefined) {
            for (var i = 0; i < options.length; i++) {
                var label = options[i] && options[i].text !== undefined ? String(options[i].text) : String(options[i])
                widest = Math.max(widest, metrics.advanceWidth(label))
            }
        }
        return Math.ceil(widest) + 12 + 28 + 4
    }
    FontMetrics { id: metrics; font: picker.font }
    // 被 … 收起來時,滑過去看得到完整的選項(外面自己設了提示時用外面的)
    ToolTip.visible: hovered && shown.truncated && !popup.visible
    ToolTip.delay: 400
    ToolTip.text: displayText

    function pick(value) {
        var found = indexOfValue(value)
        if (found >= 0)
            currentIndex = found
    }

    contentItem: Text {
        id: shown
        leftPadding: 12
        rightPadding: 28
        text: picker.displayText
        font: picker.font
        renderType: Text.NativeRendering
        color: Constants.ink
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    indicator: Icon {
        x: picker.width - width - 10
        y: (picker.height - height) / 2
        glyph: Constants.icoChevronDown
        size: 10
        color: Constants.inkMuted
    }

    background: Rectangle {
        radius: Constants.radius
        color: picker.popup.visible ? Constants.selected : picker.hovered ? Constants.hover : Constants.raised
        border.width: picker.visualFocus ? 2 : 1
        border.color: picker.visualFocus ? Constants.focus : Constants.line
        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
    }

    delegate: ItemDelegate {
        id: option
        required property var modelData
        required property int index
        width: picker.popup.width - 8
        height: 34
        highlighted: picker.highlightedIndex === index
        contentItem: Text {
            leftPadding: 6
            text: option.modelData.text
            font: picker.font
            renderType: Text.NativeRendering
            color: Constants.ink
            verticalAlignment: Text.AlignVCenter
            elide: Text.ElideRight
        }
        background: Rectangle {
            radius: 6
            color: option.highlighted ? Constants.hover : "transparent"
        }
    }

    popup: Popup {
        y: picker.height + 4
        width: Math.max(picker.width, Math.min(picker.fitWidth, 420), 180)
        implicitHeight: Math.min(contentItem.implicitHeight + 8, 300)
        padding: 4
        contentItem: ListView {
            clip: true
            implicitHeight: contentHeight
            model: picker.popup.visible ? picker.delegateModel : null
            currentIndex: picker.highlightedIndex
        }
        background: Rectangle {
            radius: Constants.radius + 2
            color: Constants.raised
            border.width: 1
            border.color: Constants.line
        }
        enter: Transition {
            ParallelAnimation {
                NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Backend.reduceMotion ? 0 : Constants.quick }
                NumberAnimation {
                    property: "y"; from: picker.height - 2; to: picker.height + 4
                    duration: Backend.reduceMotion ? 0 : Constants.swap
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve
                }
            }
        }
        exit: Transition {
            NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Backend.reduceMotion ? 0 : 100 }
        }
    }
}
