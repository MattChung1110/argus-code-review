import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 幾個選項選一個。選取的底色在選項之間滑動。options 是 [{ key, label }]。
// segmentWidth 是最小寬度;字比較長(例如英文介面)時,那一格會自己變寬,不會擠在一起。
Rectangle {
    id: control

    property var options: []
    property string value: ""
    property int segmentWidth: 92
    signal chosen(string key)

    // 鍵盤:左右鍵換到前一個、下一個選項(焦點跟著移);空白鍵或 Enter 選焦點所在的那一個
    function step(delta) {
        if (options.length === 0)
            return
        var next = Math.max(0, Math.min(options.length - 1, current + delta))
        if (next !== current)
            chosen(options[next].key)
        var target = segments.itemAt(next)
        if (target)
            target.forceActiveFocus(Qt.TabFocusReason)
    }

    readonly property int current: {
        for (var i = 0; i < options.length; i++)
            if (options[i].key === value)
                return i
        return 0
    }

    FontMetrics { id: metrics; font.family: Constants.textFamily; font.pixelSize: Constants.sizeSmall; font.bold: true }
    readonly property var widths: options.map(function (o) {
        return Math.max(control.segmentWidth, Math.ceil(metrics.advanceWidth(o.label || "")) + 22)
    })
    readonly property var offsets: {
        var out = [], at = 3
        for (var i = 0; i < widths.length; i++) { out.push(at); at += widths[i] }
        return out
    }

    implicitWidth: widths.reduce(function (a, b) { return a + b }, 0) + 6
    implicitHeight: 34
    radius: Constants.radius
    color: Constants.track

    Rectangle {
        x: control.offsets[control.current] || 3
        y: 3
        width: control.widths[control.current] || control.segmentWidth
        height: parent.height - 6
        radius: Constants.radius - 2
        color: Constants.thumb
        Behavior on x {
            NumberAnimation {
                duration: Backend.reduceMotion ? 0 : Constants.travel - 80
                easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
            }
        }
    }
    Repeater {
        id: segments
        model: control.options
        delegate: AbstractButton {
            Accessible.role: Accessible.RadioButton
            Accessible.name: segment.modelData.label
            Accessible.checkable: true
            Accessible.checked: control.current === segment.index
            Keys.onLeftPressed: control.step(-1)
            Keys.onRightPressed: control.step(1)
            Keys.onReturnPressed: segment.clicked()
            Keys.onEnterPressed: segment.clicked()
            id: segment
            required property var modelData
            required property int index
            x: control.offsets[index] || 3
            width: control.widths[index] || control.segmentWidth
            height: control.height
            contentItem: Txt {
                text: segment.modelData.label
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                font.pixelSize: Constants.sizeSmall
                font.weight: control.current === segment.index ? Font.Bold : Font.Normal
                color: control.current === segment.index ? Constants.ink : Constants.inkMuted
            }
            background: Rectangle {
                color: "transparent"
                radius: Constants.radius
                border.width: segment.visualFocus ? 2 : 0
                border.color: Constants.focus
            }
            onClicked: control.chosen(modelData.key)
        }
    }
}
