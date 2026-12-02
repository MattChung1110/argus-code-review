import QtQuick
import CodeReview
import CodeReviewBackend

// 評級的變化:每次檢測一個點。縱軸分成 A 到 E 五個區間,點落在哪一區就是哪一級;
// 點上面的字母是那一次的評級(有嚴重或高風險問題沒處理時會被壓低,所以以字母為準)。目前檢視的那次是實心大點。
Item {
    id: chart

    property var points: Backend.history       // [{ id, score, grade, finishedAt, current }]
    readonly property int padLeft: 34
    readonly property int padBottom: 24
    readonly property int padTop: 10
    readonly property int padRight: 14

    function px(i) {
        var n = Math.max(points.length - 1, 1)
        var usable = width - padLeft - padRight
        return points.length === 1 ? padLeft + usable / 2 : padLeft + usable * i / n
    }
    function py(score) {
        return padTop + (height - padTop - padBottom) * (1 - score / 100)
    }

    onPointsChanged: canvas.requestPaint()
    onWidthChanged: canvas.requestPaint()
    onHeightChanged: canvas.requestPaint()

    Canvas {
        id: canvas
        anchors.fill: parent

        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            var pts = chart.points
            var i

            // 格線與刻度
            ctx.font = "11px '" + Constants.numberFamily + "'"
            ctx.textAlign = "right"
            ctx.textBaseline = "middle"
            var bands = [["A", 90, 100], ["B", 75, 90], ["C", 60, 75], ["D", 40, 60], ["E", 0, 40]]
            for (var k = 0; k < bands.length; k++) {
                var top = chart.py(bands[k][2]), bottom = chart.py(bands[k][1])
                ctx.fillStyle = Constants.tint(Constants.gradeColor(bands[k][0]), k % 2 === 0 ? 0.07 : 0.035)
                ctx.fillRect(chart.padLeft, top, width - chart.padLeft - chart.padRight, bottom - top)
                ctx.strokeStyle = Constants.line
                ctx.lineWidth = 1
                ctx.beginPath()
                ctx.moveTo(chart.padLeft, bottom)
                ctx.lineTo(width - chart.padRight, bottom)
                ctx.stroke()
                ctx.fillStyle = Constants.gradeColor(bands[k][0])
                ctx.font = "bold 12px '" + Constants.numberFamily + "'"
                ctx.fillText(bands[k][0], chart.padLeft - 10, (top + bottom) / 2)
            }
            ctx.font = "11px '" + Constants.numberFamily + "'"
            if (!pts || pts.length === 0)
                return

            // 線下的漸層
            if (pts.length > 1) {
                var fill = ctx.createLinearGradient(0, chart.padTop, 0, height - chart.padBottom)
                fill.addColorStop(0, Constants.tint(Constants.ink, 0.10))
                fill.addColorStop(1, Constants.tint(Constants.ink, 0.0))
                ctx.fillStyle = fill
                ctx.beginPath()
                ctx.moveTo(chart.px(0), height - chart.padBottom)
                for (i = 0; i < pts.length; i++)
                    ctx.lineTo(chart.px(i), chart.py(pts[i].score))
                ctx.lineTo(chart.px(pts.length - 1), height - chart.padBottom)
                ctx.closePath()
                ctx.fill()

                ctx.strokeStyle = Constants.inkMuted
                ctx.lineWidth = 2
                ctx.lineJoin = "round"
                ctx.beginPath()
                for (i = 0; i < pts.length; i++) {
                    if (i === 0)
                        ctx.moveTo(chart.px(i), chart.py(pts[i].score))
                    else
                        ctx.lineTo(chart.px(i), chart.py(pts[i].score))
                }
                ctx.stroke()
            }

            // 點與檢測編號(點太多時只標頭尾與目前這次)
            ctx.textAlign = "center"
            ctx.textBaseline = "top"
            for (i = 0; i < pts.length; i++) {
                var cx = chart.px(i), cy = chart.py(pts[i].score)
                ctx.beginPath()
                ctx.arc(cx, cy, pts[i].current ? 6 : 3.5, 0, 2 * Math.PI)
                var tone = Constants.gradeColor(pts[i].grade || Constants.gradeLetter(pts[i].score))
                ctx.fillStyle = pts[i].current ? tone : Constants.card
                ctx.fill()
                ctx.strokeStyle = tone
                ctx.lineWidth = 2
                ctx.stroke()
                if (pts.length <= 16 || i === 0 || i === pts.length - 1 || pts[i].current) {
                    ctx.textBaseline = "bottom"
                    ctx.font = "bold 12px '" + Constants.numberFamily + "'"
                    ctx.fillStyle = tone
                    ctx.fillText(pts[i].grade || "", cx, cy - 8)
                    ctx.font = "11px '" + Constants.numberFamily + "'"
                    ctx.textBaseline = "top"
                }
                if (pts.length <= 12 || i === 0 || i === pts.length - 1 || pts[i].current) {
                    ctx.fillStyle = pts[i].current ? Constants.ink : Constants.inkFaint
                    ctx.fillText("#" + (pts[i].version || pts[i].id), cx, height - chart.padBottom + 8)
                }
            }
        }
    }

    Txt {
        anchors.centerIn: parent
        anchors.verticalCenterOffset: -8
        visible: chart.points.length === 1
        muted: true
        font.pixelSize: Constants.sizeSmall
        text: qsTr("再檢測一次,這裡就會畫出評級的變化。")
    }
}
