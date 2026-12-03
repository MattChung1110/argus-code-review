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
    // 可以用的最大寬度(0 是不限):放不下時先拿掉每一格的最小寬度,只留字的寬度;還是放不下,
    // 整個換成下拉選單(collapsed),選項一個都不會被切掉(R7-1:日文、德文的選項比較長,會蓋到左邊的字)
    property real maxWidth: 0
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
    // advanceWidth 是函式,字型設好之前算的值不會自己更新:讀一次 metrics.font,字型一變就重算
    readonly property var natural: metrics.font.pixelSize > 0
        ? options.map(function (o) { return Math.ceil(metrics.advanceWidth(o.label || "")) }) : []
    readonly property var roomy: natural.map(function (w) { return Math.max(control.segmentWidth, w + 22) })
    // 不受 maxWidth 影響的自然寬度:外面排版時用(例如決定旁邊的工具列要不要縮短)
    readonly property real naturalWidth: roomy.reduce(function (a, b) { return a + b }, 0) + 6
    readonly property bool tight: maxWidth > 0 && roomy.reduce(function (a, b) { return a + b }, 0) + 6 > maxWidth
    readonly property var snug: natural.map(function (w) { return w + 16 })
    readonly property bool collapsed: tight && snug.reduce(function (a, b) { return a + b }, 0) + 6 > maxWidth
    readonly property var widths: tight ? snug : roomy
    readonly property var offsets: {
        var out = [], at = 3
        for (var i = 0; i < widths.length; i++) { out.push(at); at += widths[i] }
        return out
    }

    implicitWidth: collapsed ? Math.min(dropdown.fitWidth, maxWidth) : widths.reduce(function (a, b) { return a + b }, 0) + 6
    implicitHeight: 34
    radius: Constants.radius
    color: collapsed ? "transparent" : Constants.track

    Picker {
        id: dropdown
        objectName: "segmentedDropdown"
        visible: control.collapsed
        anchors.fill: parent
        font.pixelSize: Constants.sizeSmall
        model: control.options.map(function (o) { return { "value": o.key, "text": o.label } })
        onActivated: control.chosen(currentValue)
        Component.onCompleted: currentIndex = control.current
    }
    onCurrentChanged: dropdown.currentIndex = current          // 別的地方換了選項(或選單選的被外面改回去)
    onOptionsChanged: Qt.callLater(function () { dropdown.currentIndex = control.current })

    Rectangle {
        visible: !control.collapsed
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
            visible: !control.collapsed
            x: control.offsets[index] || 3
            width: control.widths[index] || control.segmentWidth
            height: control.height
            ToolTip.visible: hovered && segmentText.truncated
            ToolTip.delay: 400
            ToolTip.text: segment.modelData.label
            hoverEnabled: true
            leftPadding: 4
            rightPadding: 4
            contentItem: Txt {
                id: segmentText
                text: segment.modelData.label
                elide: Text.ElideRight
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
