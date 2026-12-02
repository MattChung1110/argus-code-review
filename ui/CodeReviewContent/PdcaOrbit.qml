import QtQuick
import QtQuick.Controls
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend

// 狀態圖:一個圓盤分成四個象限,順著修改流程排(順時針:待處理在左上、修改中在右上、等重新檢測在右下、已解決在左下)。
// 每個問題是一個光點,離中心越近越嚴重;問題換到下一段時,光點會沿著圓盤走過去。
// 「立體」把圓盤放倒,光點升起成光柱,越嚴重越高。點一個光點,右邊顯示它的詳細內容與修改紀錄。
Item {
    id: orbit

    property bool solid: true                                   // 立體或平面
    property real tilt: solid ? 1 : 0                           // 0 平面、1 立體
    Behavior on tilt { NumberAnimation { duration: Backend.reduceMotion ? 0 : 700; easing.type: Easing.InOutCubic } }

    readonly property real theta: tilt * 60 * Math.PI / 180
    readonly property real squash: Math.cos(theta)
    readonly property real lift: Math.sin(theta)
    readonly property real cx: width / 2
    readonly property real cy: height / 2 + tilt * height * 0.08
    readonly property real ring: Math.max(60, Math.min(width / 2 - 70, (height / 2 - 56) / Math.max(0.45, squash)))
    readonly property var counts: Backend.loopCounts
    readonly property string chosen: Backend.selected && Backend.selected.fingerprint ? Backend.selected.fingerprint : ""
    property string hovered: ""

    readonly property var quadrants: [
        { "key": "plan", "start": 270, "name": qsTr("待處理"), "en": "1" },
        { "key": "do", "start": 0, "name": qsTr("修改中"), "en": "2" },
        { "key": "check", "start": 90, "name": qsTr("等重新檢測"), "en": "3" },
        { "key": "act", "start": 180, "name": qsTr("已解決"), "en": "✓" }
    ]
    readonly property var bands: [0.36, 0.52, 0.68, 0.84, 1.0]

    function rank(severity) { return severity === "critical" ? 0 : severity === "high" ? 1 : severity === "medium" ? 2 : 3 }
    function px(angle, r) { return cx + r * ring * Math.sin(angle * Math.PI / 180) }
    function py(angle, r) { return cy - r * ring * Math.cos(angle * Math.PI / 180) * squash }

    // ---- 光點的資料:用指紋對上,狀態變了就從原本的位置移到新的位置,它才會沿著圓盤移動 ----
    // 問題有幾千個時,一個問題建立一組 QML 項目(光點、光柱、影子、滑鼠範圍…)要好幾秒:
    // 改成全部畫在同一張 Canvas 上,滑鼠指到哪一個由位置算出來。
    property var points: []                      // [{fp, phase, severity, title, location, a0, r0, a1, r1}]
    property var placed: []                      // 畫出來的位置(畫的時候記下,滑鼠用它找光點):[{i, x, y, size}]
    property real morph: 1                       // 0 → 1:光點從原本的位置走到新的位置
    property int hoverIndex: -1
    NumberAnimation { id: travel; target: orbit; property: "morph"; from: 0; to: 1; duration: 900; easing.type: Easing.InOutCubic }

    function angleNow(d) { return d.a0 + (d.a1 - d.a0) * morph }
    function radiusNow(d) { return d.r0 + (d.r1 - d.r0) * morph }
    function sync() {
        if (!visible) {                           // 沒在看:資料放掉,不然每次篩選都會白畫一次
            travel.stop()
            hoverIndex = -1
            hovered = ""
            if (points.length > 0)
                points = []
            return
        }
        var list = Backend.loopDots || []
        var where = {}
        for (var k = 0; k < points.length; k++)
            where[points[k].fp] = points[k]
        var next = [], moved = false
        for (var i = 0; i < list.length; i++) {
            var d = list[i], old = where[d.fingerprint]
            var a = d.angle, from = a, fromR = d.radius
            if (old !== undefined) {
                from = angleNow(old)
                fromR = radiusNow(old)
                while (a < from - 180) a += 360
                while (a > from + 180) a -= 360
                moved = moved || Math.abs(a - from) > 0.01 || Math.abs(d.radius - fromR) > 0.0001
            }
            next.push({ "fp": d.fingerprint, "phase": d.phase, "severity": d.severity, "title": d.title, "location": d.location,
                        "a0": from, "r0": fromR, "a1": a, "r1": d.radius })
        }
        travel.stop()
        hoverIndex = -1
        hovered = ""
        points = next
        if (moved && !Backend.reduceMotion)
            travel.restart()
        else
            morph = 1
    }
    function spot(fp) {                          // 這個問題的光點現在在哪裡(沒有就是 null)
        if (fp === "")
            return null
        for (var i = 0; i < points.length; i++) {
            if (points[i].fp === fp) {
                var d = points[i], level = rank(d.severity)
                var a = angleNow(d), r = radiusNow(d)
                return { "x": px(a, r), "y": py(a, r) - [64, 44, 28, 16][level] * lift, "size": [15, 12, 9, 7][level] }
            }
        }
        return null
    }
    function dotAt(x, y) {                       // 滑鼠在哪一個光點上(最上面的那個);沒有就是 -1
        for (var k = placed.length - 1; k >= 0; k--) {
            var s = placed[k], reach = s.size / 2 + 5
            if (Math.abs(x - s.x) <= reach && Math.abs(y - s.y) <= reach)
                return s.i
        }
        return -1
    }
    Connections { target: Backend; function onFilterChanged() { orbit.sync() } }
    onVisibleChanged: sync()
    Component.onCompleted: sync()

    // ---- 圓盤:立體時沿垂直方向壓扁,看起來像放倒的盤面 ----
    Item {
        id: plate
        anchors.fill: parent
        transform: Scale { origin.x: orbit.cx; origin.y: orbit.cy; yScale: orbit.squash }

        // 中心的光暈
        Rectangle {
            x: orbit.cx - width / 2
            y: orbit.cy - height / 2
            width: orbit.ring * 2.3; height: width
            radius: width / 2
            gradient: Gradient {
                GradientStop { position: 0; color: Constants.tint(Constants.primary, 0.0) }
                GradientStop { position: 0.5; color: Constants.tint(Constants.primary, 0.05) }
                GradientStop { position: 1; color: Constants.tint(Constants.primary, 0.0) }
            }
            opacity: 0.8
        }

        // 嚴重度的同心圓
        Repeater {
            model: orbit.bands
            delegate: Rectangle {
                required property real modelData
                required property int index
                x: orbit.cx - width / 2
                y: orbit.cy - height / 2
                width: orbit.ring * modelData * 2; height: width
                radius: width / 2
                color: "transparent"
                border.width: 1
                border.color: index === orbit.bands.length - 1 ? Constants.tint(Constants.primary, 0.35)
                                                               : Constants.tint(Constants.primary, 0.12)
            }
        }
        // 十字分隔
        Rectangle { x: orbit.cx - 0.5; y: orbit.cy - orbit.ring; width: 1; height: orbit.ring * 2; color: Constants.tint(Constants.primary, 0.14) }
        Rectangle { x: orbit.cx - orbit.ring; y: orbit.cy - 0.5; width: orbit.ring * 2; height: 1; color: Constants.tint(Constants.primary, 0.14) }

        // 雷達掃描
        Shape {
            id: sweep
            anchors.fill: parent
            visible: !Backend.reduceMotion
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                strokeWidth: -1
                fillGradient: ConicalGradient {
                    centerX: orbit.cx; centerY: orbit.cy; angle: 90
                    GradientStop { position: 0.0; color: Constants.tint(Constants.primary, 0.16) }
                    GradientStop { position: 0.12; color: Constants.tint(Constants.primary, 0.0) }
                    GradientStop { position: 1.0; color: Constants.tint(Constants.primary, 0.0) }
                }
                startX: orbit.cx; startY: orbit.cy
                PathAngleArc { centerX: orbit.cx; centerY: orbit.cy; radiusX: orbit.ring; radiusY: orbit.ring; startAngle: -90; sweepAngle: -44; moveToStart: false }
                PathLine { x: orbit.cx; y: orbit.cy }
            }
            transform: Rotation { id: sweepTurn; origin.x: orbit.cx; origin.y: orbit.cy }
            NumberAnimation {
                target: sweepTurn; property: "angle"
                running: sweep.visible && orbit.visible
                from: 0; to: 360; duration: 6000; loops: Animation.Infinite
            }
        }

        // 外圈四段弧:各段的顏色,虛線往順時針方向流動
        Repeater {
            model: orbit.quadrants
            delegate: Shape {
                id: arcShape
                required property var modelData
                readonly property bool active: Backend.filterPhase === modelData.key
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    id: arc
                    fillColor: "transparent"
                    strokeColor: Constants.phaseColor(modelData.key)
                    strokeWidth: arcShape.active ? 5 : 3
                    capStyle: ShapePath.RoundCap
                    strokeStyle: ShapePath.DashLine
                    dashPattern: [6, 3]
                    PathAngleArc {
                        centerX: orbit.cx; centerY: orbit.cy
                        radiusX: orbit.ring + 16; radiusY: orbit.ring + 16
                        startAngle: modelData.start - 90 + 4; sweepAngle: 82
                    }
                    NumberAnimation on dashOffset {
                        running: !Backend.reduceMotion && orbit.visible
                        from: 9; to: 0; duration: 900; loops: Animation.Infinite
                    }
                }
                // 段尾的箭頭,指向下一段
                ShapePath {
                    fillColor: Constants.phaseColor(modelData.key)
                    strokeWidth: -1
                    startX: orbit.cx + (orbit.ring + 23) * Math.sin(arcShape.back); startY: orbit.cy - (orbit.ring + 23) * Math.cos(arcShape.back)
                    PathLine { x: orbit.cx + (orbit.ring + 16) * Math.sin(arcShape.tip); y: orbit.cy - (orbit.ring + 16) * Math.cos(arcShape.tip) }
                    PathLine { x: orbit.cx + (orbit.ring + 9) * Math.sin(arcShape.back); y: orbit.cy - (orbit.ring + 9) * Math.cos(arcShape.back) }
                }
                readonly property real tip: (modelData.start + 89) * Math.PI / 180
                readonly property real back: (modelData.start + 84) * Math.PI / 180
            }
        }

        // 核心
        Rectangle {
            x: orbit.cx - width / 2
            y: orbit.cy - height / 2
            width: orbit.ring * 0.56; height: width
            radius: width / 2
            color: Constants.tint(Constants.phaseAct, 0.06)
            border.width: 2
            border.color: Constants.tint(Constants.phaseAct, 0.5)
        }
        // 核心外圈:解決的比例
        Shape {
            anchors.fill: parent
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
                fillColor: "transparent"
                strokeColor: Constants.phaseAct
                strokeWidth: 4
                capStyle: ShapePath.RoundCap
                PathAngleArc {
                    centerX: orbit.cx; centerY: orbit.cy
                    radiusX: orbit.ring * 0.28 + 7; radiusY: orbit.ring * 0.28 + 7
                    startAngle: -90; sweepAngle: 360 * (orbit.counts.percent || 0) / 100
                }
            }
        }
    }

    // ---- 立起來的東西(不壓扁):光柱、光點 ----
    Canvas {
        id: sky
        anchors.fill: parent
        // 會影響畫面的東西變了就重畫
        readonly property var watch: [orbit.points, orbit.morph, orbit.tilt, orbit.width, orbit.height, orbit.hoverIndex,
                                      Backend.filterPhase, Constants.card, Constants.ink]
        onWatchChanged: if (orbit.visible) requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            if (!orbit.visible)
                return
            var pts = orbit.points, lift = orbit.lift, squash = orbit.squash, filter = Backend.filterPhase
            var order = []
            for (var i = 0; i < pts.length; i++) {
                var d = pts[i], a = orbit.angleNow(d), r = orbit.radiusNow(d)
                order.push({ "i": i, "x": orbit.px(a, r), "base": orbit.py(a, r) })
            }
            order.sort(function (p, q) { return p.base - q.base })          // 後面的先畫
            var heights = [64, 44, 28, 16], sizes = [15, 12, 9, 7], spots = []
            var edge = Constants.tint(Constants.ink, 0.5)
            for (var k = 0; k < order.length; k++) {
                var o = order[k], dot = pts[o.i], level = orbit.rank(dot.severity)
                var solved = dot.phase === "act"
                var tone = solved ? Constants.phaseAct : Constants.severityColor(dot.severity)
                var size = sizes[level] * (o.i === orbit.hoverIndex ? 1.35 : 1), tall = heights[level] * lift
                var top = o.base - tall, alpha = filter === "" || filter === dot.phase ? 1 : 0.18
                if (lift > 0.05) {                                          // 地面的影子
                    ctx.globalAlpha = alpha * lift
                    ctx.fillStyle = Constants.tint(tone, 0.35)
                    ctx.beginPath()
                    ctx.ellipse(o.x - sizes[level] * 0.8, o.base - sizes[level] * 0.8 * squash, sizes[level] * 1.6, sizes[level] * 1.6 * squash)
                    ctx.fill()
                }
                if (tall > 1) {                                             // 光柱:上面亮、下面淡
                    var beam = ctx.createLinearGradient(0, top, 0, o.base)
                    beam.addColorStop(0, tone)
                    beam.addColorStop(1, Constants.tint(tone, 0.05))
                    ctx.globalAlpha = alpha * (solved ? 0.5 : 0.9)
                    ctx.fillStyle = beam
                    ctx.fillRect(o.x - 1, top, 2, tall)
                }
                ctx.globalAlpha = alpha
                ctx.fillStyle = Constants.tint(tone, solved ? 0.08 : 0.2)   // 光暈
                ctx.beginPath()
                ctx.ellipse(o.x - size * 1.2, top - size * 1.2, size * 2.4, size * 2.4)
                ctx.fill()
                ctx.beginPath()                                             // 光點
                ctx.ellipse(o.x - size / 2, top - size / 2, size, size)
                if (!solved) {
                    ctx.fillStyle = tone
                    ctx.fill()
                }
                ctx.lineWidth = solved ? 2 : 1
                ctx.strokeStyle = solved ? Constants.phaseAct : edge
                ctx.stroke()
                spots.push({ "i": o.i, "x": o.x, "y": top, "size": sizes[level] })
            }
            ctx.globalAlpha = 1
            orbit.placed = spots
        }
    }
    MouseArea {
        id: pointer
        Accessible.role: Accessible.Button
        Accessible.name: qsTr("修改循環上的問題")
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton
        cursorShape: orbit.hoverIndex >= 0 ? Qt.PointingHandCursor : Qt.ArrowCursor
        function track(x, y) {
            var at = orbit.dotAt(x, y)
            orbit.hoverIndex = at
            orbit.hovered = at >= 0 ? orbit.points[at].fp : ""
        }
        onPositionChanged: function (mouse) { track(mouse.x, mouse.y) }
        onExited: { orbit.hoverIndex = -1; orbit.hovered = "" }
        onClicked: function (mouse) {
            track(mouse.x, mouse.y)
            if (orbit.hoverIndex >= 0)
                Backend.selectFindingByFingerprint(orbit.points[orbit.hoverIndex].fp)
        }
    }
    // 選到的光點:外圈脈動
    Rectangle {
        readonly property var at: orbit.spot(orbit.chosen)
        visible: at !== null
        x: (at ? at.x : 0) - width / 2
        y: (at ? at.y : 0) - height / 2
        width: (at ? at.size : 0) + 18; height: width
        radius: width / 2
        color: "transparent"
        border.width: 2
        border.color: Constants.primaryStrong
        SequentialAnimation on scale {
            running: orbit.chosen !== "" && orbit.visible && !Backend.reduceMotion
            loops: Animation.Infinite
            NumberAnimation { from: 0.9; to: 1.25; duration: 800; easing.type: Easing.OutQuad }
            NumberAnimation { from: 1.25; to: 0.9; duration: 800; easing.type: Easing.InQuad }
        }
    }
    // 滑鼠指著的光點:標題與位置
    Item {
        readonly property var at: orbit.spot(orbit.hovered)
        readonly property var info: orbit.hoverIndex >= 0 && orbit.hoverIndex < orbit.points.length ? orbit.points[orbit.hoverIndex] : null
        x: at ? at.x : 0
        y: at ? at.y - at.size : 0
        width: 1; height: 1
        ToolTip.visible: info !== null && at !== null
        ToolTip.delay: 150
        ToolTip.text: info ? info.title + "\n" + info.location : ""
    }

    // 四個象限的名字
    Repeater {
        model: orbit.quadrants
        delegate: AbstractButton {
            Accessible.role: Accessible.RadioButton
            Accessible.name: label.modelData.name
            id: label
            required property var modelData
            readonly property real mid: (modelData.start + 45) * Math.PI / 180
            readonly property color tone: Constants.phaseColor(modelData.key)
            x: orbit.cx + (orbit.ring + 50) * Math.sin(mid) - width / 2
            y: orbit.cy - (orbit.ring + 50) * Math.cos(mid) * orbit.squash - height / 2
            z: 5000
            hoverEnabled: true
            onClicked: Backend.setPhase(modelData.key)
            background: Rectangle {
                radius: 8
                color: Backend.filterPhase === label.modelData.key ? Constants.tint(label.tone, 0.18) : label.hovered ? Constants.raised : "transparent"
                border.width: Backend.filterPhase === label.modelData.key ? 1 : 0
                border.color: label.tone
            }
            contentItem: Column {
                spacing: 0
                Text {
                    textFormat: Text.PlainText
                    anchors.horizontalCenter: parent.horizontalCenter
                    text: label.modelData.name + "  " + (orbit.counts[label.modelData.key] || 0)
                    font.family: Constants.numberFamily
                    font.pixelSize: 15
                    font.weight: Font.Bold
                    color: label.tone
                }
                Txt {
                    anchors.horizontalCenter: parent.horizontalCenter
                    visible: label.modelData.key === "plan" && (orbit.counts.followup || 0) > 0
                    text: qsTr("其中 %1 個需要延伸").arg(orbit.counts.followup || 0)
                    font.pixelSize: Constants.sizeTiny
                    color: Constants.phaseFollow
                }
            }
            padding: 6
        }
    }

    // 核心的數字(浮在盤面上)
    Column {
        z: 4000
        x: orbit.cx - width / 2
        y: orbit.cy - height / 2 - orbit.lift * 26
        spacing: 0
        Text {
            textFormat: Text.PlainText
            anchors.horizontalCenter: parent.horizontalCenter
            text: (orbit.counts.percent || 0) + "%"
            font.family: Constants.numberFamily
            font.pixelSize: Math.max(22, orbit.ring * 0.17)
            font.weight: Font.DemiBold
            color: Constants.phaseAct
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            text: qsTr("已解決 %1 / %2").arg(orbit.counts.act || 0).arg(orbit.counts.total || 0)
            font.pixelSize: Constants.sizeTiny
            muted: true
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            visible: Backend.loopRound > 0
            text: qsTr("第 %1 輪").arg(Backend.loopRound)
            font.pixelSize: Constants.sizeTiny
            color: Constants.primary
        }
    }

    // 圖例與切換
    Row {
        z: 6000
        anchors.left: parent.left
        anchors.leftMargin: 16
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        spacing: 14
        Repeater {
            model: [{ "k": "critical", "t": qsTr("嚴重") }, { "k": "high", "t": qsTr("高") },
                    { "k": "medium", "t": qsTr("中") }, { "k": "low", "t": qsTr("低") }]
            delegate: Row {
                required property var modelData
                required property int index
                spacing: 5
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: [15, 12, 9, 7][index]; height: width; radius: width / 2
                    color: Constants.severityColor(modelData.k)
                }
                Txt { anchors.verticalCenter: parent.verticalCenter; text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
        Row {
            spacing: 5
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: 10; height: 10; radius: 5; color: "transparent"; border.width: 2; border.color: Constants.phaseAct }
            Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("已解決"); font.pixelSize: Constants.sizeTiny; muted: true }
        }
        Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("越靠近中心越嚴重,點光點看詳細"); font.pixelSize: Constants.sizeTiny; color: Constants.inkFaint }
        Txt {
            anchors.verticalCenter: parent.verticalCenter
            visible: Backend.loopDotsHidden > 0
            text: qsTr("問題太多,只畫出最要緊的 %1 個;另外 %2 個請用上面的篩選或清單查看").arg(orbit.points.length).arg(Backend.loopDotsHidden)
            font.pixelSize: Constants.sizeTiny
            color: Constants.phaseFollow
        }
    }
    Segmented {
        z: 6000
        anchors.right: parent.right
        anchors.rightMargin: 14
        anchors.top: parent.top
        anchors.topMargin: 14
        segmentWidth: 64
        options: [{ "key": "flat", "label": qsTr("平面") }, { "key": "solid", "label": qsTr("立體") }]
        value: orbit.solid ? "solid" : "flat"
        onChosen: function(key) { orbit.solid = key === "solid" }
    }

    Txt {
        anchors.centerIn: parent
        visible: orbit.points.length === 0
        z: 7000
        muted: true
        text: qsTr("這個篩選條件下沒有問題。")
    }
}
