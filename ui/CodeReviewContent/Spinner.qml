import QtQuick
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend

// 進行中的轉圈:一條軌道、一段圓頭的弧。出現之前就已經在轉,淡出時也繼續轉。
// 系統關閉動畫時不轉,只顯示靜止的弧。
Item {
    id: spinner

    property color tone: Constants.primary
    property real thickness: 2.5

    implicitWidth: 20
    implicitHeight: 20

    Shape {
        id: shape
        anchors.fill: parent
        preferredRendererType: Shape.CurveRenderer

        ShapePath {
            strokeColor: Constants.tint(spinner.tone, 0.25)
            strokeWidth: spinner.thickness
            fillColor: "transparent"
            PathAngleArc {
                centerX: spinner.width / 2; centerY: spinner.height / 2
                radiusX: spinner.width / 2 - spinner.thickness; radiusY: spinner.height / 2 - spinner.thickness
                startAngle: 0; sweepAngle: 360
            }
        }
        ShapePath {
            strokeColor: spinner.tone
            strokeWidth: spinner.thickness
            fillColor: "transparent"
            capStyle: ShapePath.RoundCap
            PathAngleArc {
                centerX: spinner.width / 2; centerY: spinner.height / 2
                radiusX: spinner.width / 2 - spinner.thickness; radiusY: spinner.height / 2 - spinner.thickness
                startAngle: -90; sweepAngle: 100
            }
        }

        // 看不到的轉圈不轉(R5-1):每一頁都有「正在打開這一頁…」的轉圈,原本藏起來也一直在轉,
        // 一個在轉,整個視窗每一格都要重畫(閒著也每秒 130 格以上)
        RotationAnimation on rotation {
            running: !Backend.reduceMotion && spinner.visible
            from: 0; to: 360
            duration: 900
            loops: Animation.Infinite
        }
    }
}
