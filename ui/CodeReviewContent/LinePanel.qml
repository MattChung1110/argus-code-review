import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 網狀圖的「線」面板:要顯示哪幾種線(可以多選)、每一種用什麼顏色、最多畫幾條、選到檔案時是否只看它的線。
// 設定放在 Constants,總覽與架構圖的網狀圖共用。
Popup {
    id: panel

    width: 430
    padding: 16
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutsideParent
    readonly property var kinds: [
        { "key": "import", "name": qsTr("匯入關係"), "tip": qsTr("一個檔案匯入另一個檔案(功能上用到它)") },
        { "key": "both", "name": qsTr("匯入加資料流"), "tip": qsTr("功能上用到,資料也在這兩個檔案之間流動") },
        { "key": "data", "name": qsTr("只有資料流"), "tip": qsTr("沒有直接匯入,但資料透過同一張資料表或函式傳過來") },
        { "key": "cycle", "name": qsTr("循環依賴"), "tip": qsTr("兩個檔案互相匯入(要拆開的地方)") },
        { "key": "risk", "name": qsTr("通往高風險檔案"), "tip": qsTr("連到有嚴重或高等級問題的檔案") },
        { "key": "calls", "name": qsTr("函式呼叫"), "tip": qsTr("檔案裡的函式呼叫別的檔案的函式(要先顯示函式)") },
        { "key": "frame", "name": qsTr("球面外框"), "tip": qsTr("同一層相鄰檔案之間的細線,只是外框,不代表關係") }
    ]
    readonly property var swatches: Constants.lineSwatches
    readonly property var defaults: ({ "import": true, "cycle": true, "risk": true, "data": true, "both": true, "calls": true, "frame": true })
    readonly property var defaultColors: Constants.lineDefaults

    function setKind(key, on) {
        var next = Object.assign({}, Constants.graphLineKinds)
        next[key] = on
        Constants.graphLineKinds = next                 // 換一個新的物件,畫面才會更新
    }
    function setColor(key, color) {
        var next = Object.assign({}, Constants.graphLineColors)
        next[key] = color
        Constants.graphLineColors = next
    }
    function only(key) {
        var next = {}
        for (var i = 0; i < kinds.length; i++)
            next[kinds[i].key] = kinds[i].key === key
        Constants.graphLineKinds = next
    }

    background: Rectangle {
        radius: 8
        color: Constants.panelGlass
        border.width: 1
        border.color: Constants.line
    }

    contentItem: Column {
        spacing: 10
        Txt {
            text: qsTr("要顯示的線(可以多選)")
            font.weight: Font.Bold
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            font.pixelSize: Constants.sizeTiny
            muted: true
            text: qsTr("勾選要顯示的種類;右邊的色塊換這種線的顏色。按「只看這種」只留這一種線。")
        }
        Repeater {
            model: panel.kinds
            delegate: Item {
                id: row
                required property var modelData
                width: parent.width
                height: 30
                readonly property bool on: Constants.graphLineKinds[modelData.key] !== false
                readonly property string color: Constants.graphLineColors[modelData.key] || Constants.lineSwatches[7]
                Rectangle {                                     // 這種線現在的顏色
                    id: sample
                    x: 0
                    anchors.verticalCenter: parent.verticalCenter
                    width: 18; height: 3; radius: 1
                    color: row.color
                    opacity: row.on ? 1 : 0.3
                }
                SharpCheck {
                    x: 24
                    anchors.verticalCenter: parent.verticalCenter
                    checked: row.on
                    text: row.modelData.name
                    onToggled: panel.setKind(row.modelData.key, checked)
                    ToolTip.visible: hovered
                    ToolTip.delay: 300
                    ToolTip.text: row.modelData.tip
                }
                Row {
                    anchors.right: onlyButton.left
                    anchors.rightMargin: 8
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 3
                    Repeater {
                        model: panel.swatches
                        delegate: AbstractButton {
                            Accessible.role: Accessible.Button
                            Accessible.name: qsTr("顏色 %1").arg(modelData)
                            required property string modelData
                            width: 14; height: 14
                            hoverEnabled: true
                            onClicked: panel.setColor(row.modelData.key, modelData)
                            background: Rectangle {
                                radius: 7
                                color: parent.modelData
                                border.width: row.color.toUpperCase() === parent.modelData.toUpperCase() || parent.hovered ? 2 : 0
                                border.color: Constants.ink
                            }
                        }
                    }
                }
                AbstractButton {
                    Accessible.role: Accessible.Button
                    Accessible.name: qsTr("只看這種")
                    id: onlyButton
                    anchors.right: parent.right
                    anchors.verticalCenter: parent.verticalCenter
                    hoverEnabled: true
                    onClicked: panel.only(row.modelData.key)
                    contentItem: Txt {
                        text: qsTr("只看這種")
                        font.pixelSize: Constants.sizeTiny
                        color: parent.hovered ? Constants.primaryStrong : Constants.primary
                    }
                    background: Item {}
                }
            }
        }
        Rectangle { width: parent.width; height: 1; color: Constants.line }
        Row {
            spacing: 8
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("最多畫")
                font.pixelSize: Constants.sizeSmall
            }
            Segmented {
                segmentWidth: 62
                options: [{ "key": "0", "label": qsTr("全部") }, { "key": "500", "label": "500" },
                          { "key": "200", "label": "200" }, { "key": "80", "label": "80" }]
                value: String(Constants.graphLineLimit)
                onChosen: function (key) { Constants.graphLineLimit = Number(key) }
            }
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            font.pixelSize: Constants.sizeTiny
            muted: true
            text: qsTr("只畫最重要的幾條:循環、高風險、資料流的線先留,再來是兩端被依賴最多的(核心檔案之間的線)。選到的檔案的線一定會畫。")
        }
        SharpCheck {
            checked: Constants.graphLineFocus
            text: qsTr("選到或指著一個檔案時,只顯示它的線")
            onToggled: Constants.graphLineFocus = checked
        }
        ActionButton {
            glyph: Constants.icoReset
            text: qsTr("恢復預設")
            onClicked: {
                Constants.graphLineKinds = Object.assign({}, panel.defaults)
                Constants.graphLineColors = Object.assign({}, panel.defaultColors)
                Constants.graphLineLimit = 0
                Constants.graphLineFocus = false
            }
        }
    }
}
