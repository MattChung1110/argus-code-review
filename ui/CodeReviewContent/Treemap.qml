import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 樹狀地圖:整個專案攤平成一張圖。一塊是一個檔案,面積是行數;同一個資料夾的檔案排在一起,外面有一個框。
// 顏色是這個檔案最嚴重的問題等級,沒有問題的是暗色。一眼看出問題集中在哪個資料夾、哪些大檔案有問題。
Item {
    id: chart

    readonly property var info: Backend.treemap
    readonly property var tiles: info.tiles || []
    readonly property var groups: info.groups || []
    readonly property int pad: 18
    readonly property real kx: (width - pad * 2) / Math.max(0.1, info.aspect || 1.7)
    readonly property real ky: height - pad * 2 - 34
    property var hot: null
    // issues:顏色是最嚴重的問題;ran:顏色是這個檔案的函式有多少被實際執行過
    property string colorBy: "issues"
    function ranTone(percent) {
        return percent < 0 ? Constants.tileEmpty : percent >= 90 ? Constants.tileGood : percent >= 60 ? Constants.tileFair : percent >= 30 ? Constants.tileWeak : Constants.tileBad
    }

    function tone(level) { return level === "" ? Constants.tileEmpty : level === "low" ? Constants.tileLow : Constants.severityColor(level) }

    Txt {
        anchors.centerIn: parent
        visible: chart.tiles.length === 0
        muted: true
        text: qsTr("還沒有檢測結果。")
    }

    Item {
        x: chart.pad
        y: chart.pad
        visible: chart.tiles.length > 0

        Repeater {
            model: chart.tiles
            delegate: Rectangle {
                id: tile
                required property var modelData
                readonly property color hue: chart.tone(modelData.severity)
                readonly property bool on: chart.hot === modelData
                x: modelData.x * chart.kx + 1
                y: modelData.y * chart.ky + 1
                width: Math.max(1, modelData.w * chart.kx - 2)
                height: Math.max(1, modelData.h * chart.ky - 2)
                radius: 2
                color: chart.colorBy === "ran" ? (on ? Qt.lighter(chart.ranTone(modelData.ranPercent), 1.4) : chart.ranTone(modelData.ranPercent))
                     : modelData.severity === "" ? (on ? Constants.tileOn : hue) : Qt.rgba(hue.r, hue.g, hue.b, on ? 0.85 : 0.42 + Math.min(0.3, modelData.issues * 0.04))
                border.width: on || activeFocus ? 2 : 0
                border.color: activeFocus ? Constants.focus : Constants.white
                // 鍵盤:Tab 或方向鍵換方塊,Enter 看它的問題
                activeFocusOnTab: true
                Accessible.role: Accessible.Button
                Accessible.name: modelData.path
                onActiveFocusChanged: if (activeFocus) chart.hot = modelData; else if (chart.hot === modelData) chart.hot = null
                Keys.onPressed: function (event) { event.accepted = Constants.pointKeys(event, tile, function () { Backend.showFile(tile.modelData.path) }) }
                Txt {
                    visible: tile.width > 64 && tile.height > 24
                    x: 6; y: 4
                    width: tile.width - 12
                    elide: Text.ElideMiddle
                    text: tile.modelData.label
                    font.family: Constants.codeFamily
                    font.pixelSize: 11
                    color: tile.modelData.severity === "" ? Constants.inkFaint : Constants.ink
                }
                Txt {
                    visible: tile.width > 64 && tile.height > 44 && (chart.colorBy === "ran" ? tile.modelData.ranPercent >= 0 : tile.modelData.issues > 0)
                    x: 6; y: 20
                    text: chart.colorBy === "ran" ? (tile.modelData.ranPercent < 0 ? "" : qsTr("執行到 %1%").arg(tile.modelData.ranPercent))
                                                  : Constants.plural(qsTr("%1 個問題").arg(tile.modelData.issues))
                    font.pixelSize: 11
                    color: Constants.ink
                    opacity: 0.8
                }
                MouseArea {
                    Accessible.role: Accessible.Button
                    Accessible.name: tile.modelData.path
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onEntered: chart.hot = tile.modelData
                    onExited: if (chart.hot === tile.modelData) chart.hot = null
                    onClicked: Backend.showFile(tile.modelData.path)
                }
            }
        }
        // 資料夾的框與名稱
        Repeater {
            model: chart.groups
            delegate: Rectangle {
                id: frame
                required property var modelData
                x: modelData.x * chart.kx
                y: modelData.y * chart.ky
                width: modelData.w * chart.kx
                height: modelData.h * chart.ky
                color: "transparent"
                border.width: 1
                border.color: Constants.tileFocus
                Rectangle {
                    visible: frame.width > 90 && frame.height > 40
                    anchors.right: parent.right
                    anchors.bottom: parent.bottom
                    anchors.margins: 3
                    width: groupName.width + 12
                    height: 20
                    radius: 3
                    color: Constants.labelGlass
                    Txt {
                        id: groupName
                        anchors.centerIn: parent
                        text: (frame.modelData.name === "(根目錄)" ? qsTr("(根目錄)") : frame.modelData.name) + (frame.modelData.issues > 0 ? "  " + frame.modelData.issues : "")
                        font.pixelSize: 11
                        color: frame.modelData.issues > 0 ? Constants.ink : Constants.inkMuted
                    }
                }
            }
        }
    }

    Segmented {
        anchors.right: parent.right
        anchors.rightMargin: chart.pad
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 6
        visible: chart.tiles.length > 0
        segmentWidth: 110
        options: [{ "key": "issues", "label": qsTr("依問題上色") }, { "key": "ran", "label": qsTr("依實測比例") }]
        value: chart.colorBy
        onChosen: function (key) { chart.colorBy = key }
    }
    Row {
        x: chart.pad
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        spacing: 16
        visible: chart.tiles.length > 0 && chart.colorBy === "ran"
        Repeater {
            model: [{ "t": qsTr("沒有量到"), "p": -1 }, { "t": qsTr("不到 30%"), "p": 10 }, { "t": qsTr("30% 以上"), "p": 40 },
                    { "t": qsTr("60% 以上"), "p": 70 }, { "t": qsTr("90% 以上"), "p": 95 }]
            delegate: Row {
                required property var modelData
                spacing: 6
                Rectangle { width: 12; height: 12; radius: 2; color: chart.ranTone(modelData.p); anchors.verticalCenter: parent.verticalCenter }
                Txt { text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
        Txt {
            font.pixelSize: Constants.sizeTiny
            color: chart.hot ? Constants.ink : Constants.inkFaint
            text: !chart.info.measured ? qsTr("這次的檢測方式沒有實測,所以沒有數字。用「實測」以上的方式檢測一次。")
                : chart.hot ? chart.hot.path + (chart.hot.ranPercent < 0 ? qsTr(":沒有可以量的函式") : Constants.plural(qsTr(":%1 個函式裡 %2 個被執行到").arg(chart.hot.functions).arg(chart.hot.ran)))
                : qsTr("顏色是這個檔案的函式有多少被實際執行過。又大又紅的檔案:很多程式,而且幾乎沒有被實測過。")
        }
    }
    Row {
        x: chart.pad
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        spacing: 16
        visible: chart.tiles.length > 0 && chart.colorBy === "issues"
        Repeater {
            model: [{ "t": qsTr("沒有問題"), "l": "" }, { "t": qsTr("低"), "l": "low" }, { "t": qsTr("中"), "l": "medium" },
                    { "t": qsTr("高"), "l": "high" }, { "t": qsTr("嚴重"), "l": "critical" }]
            delegate: Row {
                required property var modelData
                spacing: 6
                Rectangle { width: 12; height: 12; radius: 2; color: chart.tone(modelData.l); anchors.verticalCenter: parent.verticalCenter }
                Txt { text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
            }
        }
        Txt {
            font.pixelSize: Constants.sizeTiny
            color: chart.hot ? Constants.ink : Constants.inkFaint
            text: chart.hot ? chart.hot.path + Constants.plural(qsTr(":%1 行,%2 個問題,被 %3 個檔案依賴").arg(chart.hot.loc).arg(chart.hot.issues).arg(chart.hot.usedBy))
                            : qsTr("面積是行數,框是資料夾(右下角的數字是這個資料夾的問題數)。點一塊看那個檔案的問題。")
        }
    }
}
