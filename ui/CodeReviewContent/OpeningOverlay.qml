import QtQuick
import QtQuick.Shapes
import CodeReview
import CodeReviewBackend

// 切換專案時的載入畫面:蓋在內容上面,中間一個會轉的圓環、百分比,下面寫正在做什麼。
// 進度是真的:後端每做完一段(讀取檢測紀錄、整理問題、建立網狀圖、更新畫面…)才往前走。
// 轉的那一圈用 RotationAnimator,它在繪圖的執行緒上跑:後端正在做一段比較久的工作、主執行緒忙著的時候,
// 圓環仍然會轉,不會看起來像當掉;百分比的數字要等那一段做完才會更新。
// 載入完成後停在 100% 一下再淡出。載入中蓋住的地方不能點,避免點到還沒換好的畫面。
// 出現時不做淡入、百分比也不做滑動:載入期間主執行緒很忙,這類動畫會跟不上,反而顯示落後的數字。
Item {
    id: overlay

    readonly property bool active: Backend.opening !== ""
    property real shown: 0                                  // 畫面上的百分比(收起來時停在最後的數字,不會跳回 0)
    readonly property string name: {
        var parts = Backend.opening.replace(/\\/g, "/").split("/")
        return parts.length > 0 ? parts[parts.length - 1] : ""
    }

    visible: opacity > 0.01
    opacity: active ? 1 : 0
    Behavior on opacity {
        enabled: !overlay.active                    // 出現時立刻出現;收起來時才淡出
        NumberAnimation { duration: Backend.reduceMotion ? 0 : 220 }
    }
    Binding {
        target: overlay; property: "shown"
        value: Backend.openingProgress
        when: overlay.active
        restoreMode: Binding.RestoreNone
    }

    // 擋住底下的操作
    MouseArea { anchors.fill: parent; hoverEnabled: true; acceptedButtons: Qt.AllButtons; onWheel: function (wheel) { wheel.accepted = true } }
    Rectangle { anchors.fill: parent; color: Constants.alpha(Constants.bg, 0.62) }

    Rectangle {
        id: card
        anchors.centerIn: parent
        width: 340
        height: 206
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.line

        Item {
            id: dial
            width: 104
            height: 104
            anchors.horizontalCenter: parent.horizontalCenter
            y: 26

            // 底圈
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: Constants.line
                    strokeWidth: 6
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    PathAngleArc { centerX: 52; centerY: 52; radiusX: 46; radiusY: 46; startAngle: 0; sweepAngle: 360 }
                }
            }
            // 進度:從正上方順時針補到現在的百分比
            Shape {
                anchors.fill: parent
                preferredRendererType: Shape.CurveRenderer
                ShapePath {
                    strokeColor: Constants.primary
                    strokeWidth: 6
                    fillColor: "transparent"
                    capStyle: ShapePath.RoundCap
                    PathAngleArc { centerX: 52; centerY: 52; radiusX: 46; radiusY: 46; startAngle: -90; sweepAngle: 360 * Math.max(0.01, overlay.shown) }
                }
            }
            // 一直在轉的那一小段光:在繪圖的執行緒上轉,主執行緒忙的時候也不會停
            Item {
                id: spinner
                anchors.fill: parent
                Shape {
                    anchors.fill: parent
                    preferredRendererType: Shape.CurveRenderer
                    ShapePath {
                        strokeWidth: 3
                        fillColor: "transparent"
                        capStyle: ShapePath.RoundCap
                        strokeColor: Constants.primaryStrong
                        PathAngleArc { centerX: 52; centerY: 52; radiusX: 36; radiusY: 36; startAngle: 0; sweepAngle: 70 }
                    }
                }
                RotationAnimator {
                    target: spinner
                    from: 0; to: 360
                    duration: 900
                    loops: Animation.Infinite
                    running: overlay.visible && !Backend.reduceMotion
                }
            }
            Txt {
                anchors.centerIn: parent
                text: Math.round(overlay.shown * 100) + "%"
                font.pixelSize: 24
                font.weight: Font.Bold
                font.family: Constants.numberFamily
            }
        }

        Txt {
            id: heading
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: dial.bottom
            anchors.topMargin: 18
            width: parent.width - 40
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideMiddle
            text: qsTr("正在開啟 %1").arg(overlay.name)
            font.weight: Font.DemiBold
        }
        Txt {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.top: heading.bottom
            anchors.topMargin: 6
            width: parent.width - 40
            horizontalAlignment: Text.AlignHCenter
            elide: Text.ElideRight
            text: Backend.openingStep
            muted: true
            font.pixelSize: Constants.sizeSmall
        }
    }
}
