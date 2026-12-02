import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 修改進程的折線圖:橫軸是每一輪,縱軸是問題的數量。
//   累計解決   到這一輪為止總共解決了幾個(應該一路往上)
//   還沒解決   追蹤中的問題扣掉累計解決(應該一路往下,到 0 就是全部解決)
//   這一輪派出 這一輪交給代理幾個
//   這一輪解決 這一輪解決了幾個(和派出的差距越大,代表這一輪越沒效率)
// 滑鼠移到某一輪上面,右上角顯示那一輪的數字。
Item {
    id: lines

    property var rounds: []
    property int total: 0                       // 追蹤中的問題總數
    property int hovered: -1

    readonly property int padLeft: 56
    readonly property int padRight: 28
    readonly property int padTop: 46
    readonly property int padBottom: 54
    readonly property real plotWidth: Math.max(10, width - padLeft - padRight)
    readonly property real plotHeight: Math.max(10, height - padTop - padBottom)
    readonly property var series: [
        { "key": "solvedTotal", "label": qsTr("累計解決"), "color": Constants.phaseAct, "dash": false, "width": 3 },
        { "key": "remaining", "label": qsTr("還沒解決"), "color": Constants.phaseFollow, "dash": false, "width": 3 },
        { "key": "sent", "label": qsTr("這一輪派出"), "color": Constants.phaseDo, "dash": true, "width": 2 },
        { "key": "solved", "label": qsTr("這一輪解決"), "color": Constants.primaryStrong, "dash": true, "width": 2 }
    ]
    readonly property int highest: {
        var best = Math.max(1, total)
        for (var i = 0; i < rounds.length; i++)
            best = Math.max(best, rounds[i].sent, rounds[i].solvedTotal)
        return best
    }
    // 縱軸的刻度取整數:最多六格
    readonly property int tickStep: {
        var choices = [1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000]
        for (var i = 0; i < choices.length; i++)
            if (highest / choices[i] <= 6)
                return choices[i]
        return 10000
    }
    readonly property int ceiling: Math.ceil(highest / tickStep) * tickStep
    function valueOf(round, key) {
        return key === "remaining" ? Math.max(0, total - round.solvedTotal) : (round[key] || 0)
    }
    function px(index) { return padLeft + (rounds.length <= 1 ? plotWidth / 2 : plotWidth * index / (rounds.length - 1)) }
    function py(value) { return padTop + plotHeight * (1 - value / ceiling) }

    onRoundsChanged: canvas.requestPaint()
    onTotalChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()
    onHoveredChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            if (lines.rounds.length === 0)
                return
            // 橫的格線與縱軸的數字
            ctx.font = "11px 'Segoe UI'"
            ctx.textAlign = "right"
            ctx.textBaseline = "middle"
            for (var g = 0; g * lines.tickStep <= lines.ceiling; g++) {
                var value = g * lines.tickStep
                var y = lines.py(value)
                ctx.strokeStyle = Constants.alpha(Constants.white, g === 0 ? 0.22 : 0.07)
                ctx.lineWidth = 1
                ctx.setLineDash([])
                ctx.beginPath(); ctx.moveTo(lines.padLeft, y); ctx.lineTo(lines.width - lines.padRight, y); ctx.stroke()
                ctx.fillStyle = Constants.inkFaint
                ctx.fillText(Math.round(value), lines.padLeft - 10, y)
            }
            // 滑鼠所在的那一輪
            if (lines.hovered >= 0) {
                ctx.strokeStyle = Constants.alpha(Constants.white, 0.25)
                ctx.setLineDash([4, 4])
                ctx.beginPath(); ctx.moveTo(lines.px(lines.hovered), lines.padTop); ctx.lineTo(lines.px(lines.hovered), lines.padTop + lines.plotHeight); ctx.stroke()
            }
            // 四條線
            for (var s = 0; s < lines.series.length; s++) {
                var one = lines.series[s]
                ctx.strokeStyle = one.color
                ctx.lineWidth = one.width
                ctx.lineJoin = "round"
                ctx.setLineDash(one.dash ? [6, 5] : [])
                ctx.beginPath()
                for (var i = 0; i < lines.rounds.length; i++) {
                    var x = lines.px(i), yy = lines.py(lines.valueOf(lines.rounds[i], one.key))
                    if (i === 0) ctx.moveTo(x, yy); else ctx.lineTo(x, yy)
                }
                ctx.stroke()
                ctx.setLineDash([])
                for (var k = 0; k < lines.rounds.length; k++) {
                    ctx.fillStyle = one.color
                    ctx.beginPath()
                    ctx.arc(lines.px(k), lines.py(lines.valueOf(lines.rounds[k], one.key)), k === lines.hovered ? 5.5 : 3.5, 0, Math.PI * 2)
                    ctx.fill()
                }
            }
        }
    }

    // 橫軸:第幾輪與時間
    Repeater {
        model: lines.rounds
        delegate: Column {
            required property var modelData
            required property int index
            // 輪數很多時隔幾個才標一次,避免疊在一起
            readonly property int every: Math.max(1, Math.ceil(lines.rounds.length * 74 / lines.plotWidth))
            visible: index % every === 0 || index === lines.rounds.length - 1
            x: lines.px(index) - width / 2
            y: lines.padTop + lines.plotHeight + 8
            spacing: 1
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                text: qsTr("第 %1 輪").arg(modelData.round)
                font.pixelSize: 11
                font.weight: index === lines.hovered ? Font.Bold : Font.Normal
                color: index === lines.hovered ? Constants.ink : Constants.inkMuted
            }
            Txt {
                anchors.horizontalCenter: parent.horizontalCenter
                text: (modelData.dateText || "").slice(5)
                font.pixelSize: 10
                color: Constants.inkFaint
            }
        }
    }

    // 圖例
    Row {
        x: lines.padLeft
        y: 8
        spacing: 18
        Repeater {
            model: lines.series
            delegate: Row {
                required property var modelData
                spacing: 6
                Rectangle {
                    anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: modelData.dash ? 2 : 3
                    color: modelData.color
                }
                Txt { anchors.verticalCenter: parent.verticalCenter; text: modelData.label; font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
    }

    // 滑鼠所在那一輪的數字
    Rectangle {
        visible: lines.hovered >= 0
        anchors.right: parent.right
        anchors.rightMargin: lines.padRight
        y: 4
        width: tip.implicitWidth + 24
        height: tip.implicitHeight + 16
        radius: Constants.radius
        color: Constants.raised
        border.width: 1
        border.color: Constants.line
        Txt {
            id: tip
            anchors.centerIn: parent
            font.pixelSize: Constants.sizeTiny
            lineHeight: 1.35
            text: {
                if (lines.hovered < 0 || lines.hovered >= lines.rounds.length) return ""
                var r = lines.rounds[lines.hovered]
                return qsTr("第 %1 輪  %2").arg(r.round).arg(r.dateText || "") + "\n"
                     + qsTr("派出 %1 · 解決 %2 · 沒解決 %3 · 等重新檢測 %4 · 還沒回報 %5").arg(r.sent).arg(r.solved).arg(r.back).arg(r.waiting).arg(r.pending) + "\n"
                     + qsTr("累計解決 %1 · 還沒解決 %2").arg(r.solvedTotal).arg(Math.max(0, lines.total - r.solvedTotal))
            }
        }
    }

    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.NoButton
        onPositionChanged: function (mouse) {
            if (lines.rounds.length === 0) { lines.hovered = -1; return }
            var best = 0, gap = 1e9
            for (var i = 0; i < lines.rounds.length; i++) {
                var d = Math.abs(lines.px(i) - mouse.x)
                if (d < gap) { gap = d; best = i }
            }
            lines.hovered = best
        }
        onExited: lines.hovered = -1
    }
}
