import QtQuick
import CodeReview
import CodeReviewBackend

// 會滾動的數字。值改變時只有變了的那幾位數滾動,從最後一位開始;沒變的位數不動。
// 停住之後就是完整的值,不會再動。
Row {
    id: roll

    property string value: "0"                    // 要顯示的文字,例如 "72.5"、"28"
    property int pixelSize: Constants.sizeBody
    property int weight: Font.DemiBold
    property color color: Constants.ink
    property string family: Constants.numberFamily
    property bool animated: true

    // 目前畫面上的字,和上一次的字(滾動時從舊的滾到新的)
    property string shown: value
    property string previous: value

    onValueChanged: {
        previous = shown
        shown = value
    }

    spacing: 0

    Repeater {
        model: roll.shown.length

        delegate: Item {
            id: slot

            required property int index
            // 位數由右邊對齊:長度不同時,比較的是同一個「個位、十位」
            readonly property int fromEnd: roll.shown.length - 1 - index
            readonly property string now: roll.shown.charAt(index)
            readonly property string before: fromEnd < roll.previous.length
                                             ? roll.previous.charAt(roll.previous.length - 1 - fromEnd) : ""
            property real shift: 0                 // 0 = 顯示新字;1 = 顯示舊字

            width: face.implicitWidth
            height: face.implicitHeight
            clip: true

            onNowChanged: {
                if (!roll.animated || Backend.reduceMotion || before === now)
                    return
                run.stop()
                shift = 1
                pause.duration = fromEnd * 45        // 最後一位先動
                run.start()
            }

            SequentialAnimation {
                id: run
                PauseAnimation { id: pause }
                NumberAnimation {
                    target: slot; property: "shift"; to: 0
                    duration: Constants.travel + 140
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                }
            }

            Text {
                textFormat: Text.PlainText
                id: face
                y: -slot.shift * height
                text: slot.now
                font.family: roll.family
                font.pixelSize: roll.pixelSize
                font.weight: roll.weight
                color: roll.color
            }
            Text {
                textFormat: Text.PlainText
                y: (1 - slot.shift) * face.height
                visible: slot.shift > 0
                text: slot.before
                font: face.font
                color: roll.color
            }
        }
    }
}
