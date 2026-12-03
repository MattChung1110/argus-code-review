import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 依賴矩陣:列和欄是同一串檔案。第 i 列第 j 欄有一格,表示第 i 列的檔案依賴第 j 欄的檔案。
// 檔案排成「被依賴的排後面」,所以正常的依賴都在對角線的右上方(藍色)。
// 落在左下方的(橘色)是底層反過來依賴上層;桃紅色是循環依賴。一張圖看出架構哪裡不乾淨。
Item {
    id: chart

    readonly property var info: Backend.depMatrix
    readonly property int count: info.size || 0
    readonly property int labelW: 190
    readonly property int headH: 34
    readonly property real cell: count > 0 ? Math.max(6, Math.min(26, Math.min((width - labelW - 60) / count, (height - headH - 90) / count))) : 10
    property int hotRow: -1
    property int hotColumn: -1

    onInfoChanged: grid.requestPaint()
    // 方向鍵移動格子、Enter 打開那一列的檔案。回傳有沒有處理這個按鍵
    function moveCell(event) {
        if (count === 0)
            return false
        if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) {
            Backend.showFile(info.labels[Math.max(0, hotRow)].path)
            return true
        }
        var dr = event.key === Qt.Key_Down ? 1 : event.key === Qt.Key_Up ? -1 : 0
        var dc = event.key === Qt.Key_Right ? 1 : event.key === Qt.Key_Left ? -1 : 0
        if (dr === 0 && dc === 0)
            return false
        hotRow = Math.max(0, Math.min(count - 1, Math.max(0, hotRow) + dr))
        hotColumn = Math.max(0, Math.min(count - 1, Math.max(0, hotColumn) + dc))
        return true
    }
    onCellChanged: grid.requestPaint()
    onHotRowChanged: grid.requestPaint()
    onHotColumnChanged: grid.requestPaint()

    Txt {
        anchors.centerIn: parent
        visible: chart.count === 0
        muted: true
        text: qsTr("這個專案的檔案之間沒有依賴關係可以畫。")
    }

    Item {
        x: 24
        y: 18
        visible: chart.count > 0

        // 列的名稱
        Repeater {
            model: chart.info.labels || []
            delegate: Txt {
                required property var modelData
                required property int index
                x: 0
                y: chart.headH + index * chart.cell + (chart.cell - height) / 2
                width: chart.labelW - 30
                visible: chart.cell >= 11
                elide: Text.ElideMiddle
                horizontalAlignment: Text.AlignRight
                text: modelData.label
                font.family: Constants.codeFamily
                font.pixelSize: Math.min(12, chart.cell - 1)
                color: index === chart.hotRow || index === chart.hotColumn ? Constants.ink
                     : modelData.issues > 0 ? Constants.severityColor(modelData.severity) : Constants.inkMuted
            }
        }
        // 欄的編號(名稱太長放不下,用和列一樣的順序)
        Repeater {
            model: chart.count
            delegate: Txt {
                required property int index
                x: chart.labelW + index * chart.cell
                y: chart.headH - 16
                width: chart.cell
                visible: chart.cell >= 16
                horizontalAlignment: Text.AlignHCenter
                text: index + 1
                font.family: Constants.numberFamily
                font.pixelSize: 10
                color: index === chart.hotColumn ? Constants.ink : Constants.inkFaint
            }
        }
        Repeater {
            model: chart.count
            delegate: Txt {
                required property int index
                x: chart.labelW - 26
                y: chart.headH + index * chart.cell + (chart.cell - height) / 2
                width: 20
                visible: chart.cell >= 16
                horizontalAlignment: Text.AlignRight
                text: index + 1
                font.family: Constants.numberFamily
                font.pixelSize: 10
                color: Constants.inkFaint
            }
        }

        Canvas {
            id: grid
            x: chart.labelW
            y: chart.headH
            width: chart.count * chart.cell + 1
            height: chart.count * chart.cell + 1
            // 鍵盤:Tab 到矩陣,方向鍵移動格子,Enter 看那一列檔案的問題
            activeFocusOnTab: true
            Accessible.role: Accessible.Table
            Accessible.name: qsTr("依賴矩陣:方向鍵移動,Enter 看那一列檔案的問題")
            onActiveFocusChanged: if (activeFocus && chart.hotRow < 0) { chart.hotRow = 0; chart.hotColumn = 0 }
            Keys.onPressed: function (event) { event.accepted = chart.moveCell(event) }
            Rectangle {
                anchors.fill: parent
                anchors.margins: -3
                visible: grid.activeFocus
                color: "transparent"
                border.width: 2
                border.color: Constants.focus
                radius: 3
            }
            onPaint: {
                var ctx = getContext("2d"), n = chart.count, c = chart.cell
                ctx.reset()
                ctx.fillStyle = Constants.matrixBg
                ctx.fillRect(0, 0, n * c, n * c)
                // 左下方那一半:不該有東西的區域,底色稍微不同
                ctx.fillStyle = Constants.matrixLower
                ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, n * c); ctx.lineTo(n * c, n * c); ctx.closePath(); ctx.fill()
                if (chart.hotRow >= 0) {
                    ctx.fillStyle = "rgba(255,255,255,0.06)"
                    ctx.fillRect(0, chart.hotRow * c, n * c, c)
                    ctx.fillRect(chart.hotColumn * c, 0, c, n * c)
                }
                ctx.strokeStyle = "rgba(255,255,255,0.05)"
                ctx.lineWidth = 1
                for (var i = 0; i <= n && c >= 9; i++) {
                    ctx.beginPath(); ctx.moveTo(i * c + 0.5, 0); ctx.lineTo(i * c + 0.5, n * c); ctx.stroke()
                    ctx.beginPath(); ctx.moveTo(0, i * c + 0.5); ctx.lineTo(n * c, i * c + 0.5); ctx.stroke()
                }
                ctx.fillStyle = Constants.matrixSelf
                for (var d = 0; d < n; d++)
                    ctx.fillRect(d * c + 1, d * c + 1, c - 1, c - 1)
                var cells = chart.info.cells || []
                for (var k = 0; k < cells.length; k++) {
                    var e = cells[k]
                    ctx.fillStyle = e.kind === "cycle" ? Constants.linkCycle : e.kind === "back" ? Constants.high : Constants.linkNormal
                    var pad = Math.max(1, c * 0.14)
                    ctx.fillRect(e.column * c + pad, e.row * c + pad, c - pad * 2 + 1, c - pad * 2 + 1)
                }
            }
            MouseArea {
                Accessible.role: Accessible.Button
                Accessible.name: qsTr("依賴矩陣的格子")
                anchors.fill: parent
                hoverEnabled: true
                onPositionChanged: function (mouse) {
                    chart.hotColumn = Math.max(0, Math.min(chart.count - 1, Math.floor(mouse.x / chart.cell)))
                    chart.hotRow = Math.max(0, Math.min(chart.count - 1, Math.floor(mouse.y / chart.cell)))
                }
                onExited: { chart.hotRow = -1; chart.hotColumn = -1 }
                onClicked: if (chart.hotRow >= 0) Backend.showFile(chart.info.labels[chart.hotRow].path)
            }
        }
    }

    Column {
        x: 24
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 12
        spacing: 6
        visible: chart.count > 0
        Txt {
            font.pixelSize: Constants.sizeSmall
            color: chart.hotRow >= 0 ? Constants.ink : Constants.inkMuted
            text: {
                if (chart.hotRow < 0)
                    return Constants.plural(qsTr("%1 個檔案。%2 格在左下方(底層反過來依賴上層),%3 格是循環依賴。%4")
                        .arg(chart.count).arg(chart.info.back).arg(chart.info.cycles)
                        .arg(chart.info.hidden > 0 ? qsTr("另外 %1 個依賴較少的檔案沒有畫。").arg(chart.info.hidden) : ""))
                var a = chart.info.labels[chart.hotRow], b = chart.info.labels[chart.hotColumn], kind = ""
                var cells = chart.info.cells
                for (var k = 0; k < cells.length; k++)
                    if (cells[k].row === chart.hotRow && cells[k].column === chart.hotColumn)
                        kind = cells[k].kind
                if (chart.hotRow === chart.hotColumn)
                    return a.path
                return kind === "" ? qsTr("%1 沒有依賴 %2").arg(a.path).arg(b.path)
                     : qsTr("%1 依賴 %2").arg(a.path).arg(b.path)
                       + (kind === "cycle" ? qsTr("(循環依賴的一部分)") : kind === "back" ? qsTr("(方向和其他依賴相反)") : "")
            }
        }
        Row {
            spacing: 16
            Repeater {
                model: [{ "c": Constants.linkNormal, "t": qsTr("正常的依賴(右上方)") }, { "c": Constants.high, "t": qsTr("方向相反(左下方)") },
                        { "c": Constants.linkCycle, "t": qsTr("循環依賴") }]
                delegate: Row {
                    required property var modelData
                    spacing: 6
                    Rectangle { width: 12; height: 12; radius: 2; color: modelData.c; anchors.verticalCenter: parent.verticalCenter }
                    Txt { text: modelData.t; font.pixelSize: Constants.sizeTiny; muted: true }
                }
            }
            Txt {
                font.pixelSize: Constants.sizeTiny
                color: Constants.inkFaint
                text: qsTr("每一列的檔案依賴哪些欄的檔案。排在越後面的越底層。點一格看那一列檔案的問題。")
            }
        }
    }
}
