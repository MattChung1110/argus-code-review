import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 風險矩陣:一個點是一個檔案。往右:越多檔案依賴它(出錯時影響越大);往上:問題越多越嚴重。
// 右上角是最該先修的。點的大小是行數,顏色是最嚴重的問題等級。點一下看這個檔案的問題。
Item {
    id: chart

    readonly property var info: Backend.riskMatrix
    readonly property var points: info.points || []
    readonly property int padL: 64
    readonly property int padB: 56
    readonly property int padT: 26
    readonly property int padR: 30
    readonly property real plotW: width - padL - padR
    readonly property real plotH: height - padT - padB
    property var hot: null

    // 兩個軸都用平方根:大部分檔案擠在左下角,這樣才分得開
    function px(v) { return padL + Math.sqrt(v / Math.max(1, info.maxX)) * plotW }
    function py(v) { return padT + plotH - Math.sqrt(v / Math.max(1, info.maxY)) * plotH }
    function tone(level) { return level === "" ? Constants.nodeClean : level === "low" ? Constants.lowBright : Constants.severityColor(level) }

    Txt {
        anchors.centerIn: parent
        visible: chart.points.length === 0
        muted: true
        text: qsTr("還沒有檢測結果。")
    }

    Item {
        anchors.fill: parent
        visible: chart.points.length > 0

        // 四個區塊
        Repeater {
            model: [
                { "k": "fix", "t": qsTr("先修這裡"), "s": qsTr("問題多,而且很多檔案依賴它"), "left": false, "top": true, "c": Constants.critical },
                { "k": "contain", "t": qsTr("問題多,影響小"), "s": qsTr("可以排在後面,但別讓別人開始依賴它"), "left": true, "top": true, "c": Constants.high },
                { "k": "careful", "t": qsTr("改它要小心"), "s": qsTr("目前乾淨,但很多檔案依賴它"), "left": false, "top": false, "c": Constants.primary },
                { "k": "low", "t": qsTr("優先順序低"), "s": qsTr("問題少,也沒什麼人依賴"), "left": true, "top": false, "c": Constants.inkFaint }
            ]
            delegate: Rectangle {
                required property var modelData
                readonly property real sx: chart.px(chart.info.splitX || 1)
                readonly property real sy: chart.py(chart.info.splitY || 1)
                x: modelData.left ? chart.padL : sx
                y: modelData.top ? chart.padT : sy
                width: modelData.left ? sx - chart.padL : chart.padL + chart.plotW - sx
                height: modelData.top ? sy - chart.padT : chart.padT + chart.plotH - sy
                color: Qt.rgba(modelData.c.r, modelData.c.g, modelData.c.b, modelData.k === "fix" ? 0.07 : 0.03)
                border.width: 1
                border.color: Constants.line
                Column {
                    x: modelData.left ? 12 : parent.width - width - 12
                    y: modelData.top ? 10 : parent.height - height - 10
                    spacing: 2
                    Txt {
                        anchors.right: modelData.left ? undefined : parent.right
                        text: modelData.t + "  " + (chart.info.counts ? chart.info.counts[modelData.k] : 0)
                        color: modelData.c
                        font.weight: Font.Bold
                        font.pixelSize: Constants.sizeSmall
                    }
                    Txt {
                        anchors.right: modelData.left ? undefined : parent.right
                        text: modelData.s
                        color: Constants.inkFaint
                        font.pixelSize: 11
                    }
                }
            }
        }
        // 軸
        Txt {
            x: chart.padL + chart.plotW / 2 - width / 2
            y: chart.height - 30
            text: qsTr("被幾個檔案依賴(越右邊,出錯時影響越大)")
            muted: true
            font.pixelSize: Constants.sizeTiny
        }
        Txt {
            x: 14
            y: chart.padT + chart.plotH / 2 + width / 2
            rotation: -90
            transformOrigin: Item.TopLeft
            text: qsTr("問題的加權分數(越上面,問題越多越嚴重)")
            muted: true
            font.pixelSize: Constants.sizeTiny
        }
        Repeater {
            model: [0, 0.25, 0.5, 1]
            delegate: Txt {
                required property real modelData
                readonly property real v: Math.round(chart.info.maxX * modelData)
                x: chart.px(v) - width / 2
                y: chart.padT + chart.plotH + 6
                text: v
                color: Constants.inkFaint
                font.family: Constants.numberFamily
                font.pixelSize: 11
            }
        }
        Repeater {
            model: [0.25, 0.5, 1]
            delegate: Txt {
                required property real modelData
                readonly property real v: Math.round(chart.info.maxY * modelData)
                x: chart.padL - width - 8
                y: chart.py(v) - height / 2
                text: v
                color: Constants.inkFaint
                font.family: Constants.numberFamily
                font.pixelSize: 11
            }
        }
        // 點
        Repeater {
            model: chart.points
            delegate: Rectangle {
                id: dot
                required property var modelData
                required property int index
                readonly property color hue: chart.tone(modelData.severity)
                readonly property real size: 9 + 26 * Math.sqrt(modelData.loc / Math.max(1, chart.info.maxLoc))
                readonly property bool on: chart.hot === modelData
                // 同一個位置的點稍微錯開(用編號算出固定的偏移),不會完全疊在一起
                x: chart.px(modelData.usedBy) - size / 2 + ((index * 37) % 11 - 5)
                y: chart.py(modelData.risk) - size / 2 + ((index * 53) % 11 - 5)
                z: on ? 2 : 1
                width: size
                height: size
                radius: size / 2
                color: Qt.rgba(hue.r, hue.g, hue.b, on ? 0.9 : modelData.issues > 0 ? 0.55 : 0.28)
                border.width: on || activeFocus ? 2 : 1
                border.color: activeFocus ? Constants.focus : on ? Constants.white : hue
                // 鍵盤:Tab 或方向鍵換點,Enter 看它的問題;有焦點的點會顯示下面的說明
                activeFocusOnTab: true
                Accessible.role: Accessible.Button
                Accessible.name: modelData.path
                onActiveFocusChanged: if (activeFocus) chart.hot = modelData; else if (chart.hot === modelData) chart.hot = null
                Keys.onPressed: function (event) { event.accepted = Constants.pointKeys(event, dot, function () { Backend.showFile(dot.modelData.path) }) }
                MouseArea {
                    Accessible.role: Accessible.Button
                    Accessible.name: dot.modelData.path
                    anchors.fill: parent
                    anchors.margins: -3
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: chart.hot = dot.modelData
                    onExited: if (chart.hot === dot.modelData) chart.hot = null
                    onClicked: Backend.showFile(dot.modelData.path)
                }
            }
        }
        // 最該先修的幾個直接標出名字
        Repeater {
            model: chart.points.filter(function (p) { return p.quadrant === "fix" }).slice(0, 8)
            delegate: Txt {
                required property var modelData
                x: Math.min(chart.px(modelData.usedBy) + 14, chart.width - width - 8)
                y: chart.py(modelData.risk) - 8
                text: modelData.label
                font.family: Constants.codeFamily
                font.pixelSize: 11
                color: Constants.inkMuted
                style: Text.Outline
                styleColor: Constants.card
            }
        }
        // 游標指到的檔案
        Rectangle {
            visible: chart.hot !== null
            x: chart.padL + 10
            y: chart.padT + chart.plotH - height - 10
            width: tipText.width + 24
            height: tipText.height + 16
            radius: Constants.radius
            color: Constants.tipGlass
            border.width: 1
            border.color: Constants.line
            z: 5
            Txt {
                id: tipText
                x: 12; y: 8
                font.pixelSize: Constants.sizeSmall
                text: chart.hot ? chart.hot.path + "\n" + Constants.plural(qsTr("%1 行,%2 個問題(加權 %3),被 %4 個檔案依賴。點一下看它的問題。")
                                      .arg(chart.hot.loc).arg(chart.hot.issues).arg(chart.hot.risk).arg(chart.hot.usedBy)) : ""
            }
        }
    }
}
