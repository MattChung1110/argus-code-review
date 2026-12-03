import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 所有專案:每個專案一列,顯示最近一次檢測的評級、判定、待處理數量與走勢。
Item {
    id: page

    readonly property var rows: Backend.projects
    property var pending: ({})          // 準備移除的專案

    Txt {
        id: title
        x: Constants.side
        y: 26
        text: qsTr("所有專案")
        font.pixelSize: Constants.sizeHero
        font.weight: Font.Bold
    }
    Txt {
        anchors.left: title.right
        anchors.leftMargin: 14
        anchors.baseline: title.baseline
        visible: page.rows.length > 0
        color: Constants.inkFaint
        font.pixelSize: Constants.sizeSmall
        text: qsTr("%1 個").arg(page.rows.length)
    }
    ActionButton {
        anchors.right: parent.right
        anchors.rightMargin: Constants.side
        y: 22
        primary: true
        glyph: Constants.icoAdd
        text: qsTr("新增專案")
        onClicked: Backend.addProject()
    }

    // ---- 還沒有專案 ----
    Column {
        visible: page.rows.length === 0
        x: Constants.side
        y: 150
        width: Math.min(640, parent.width - Constants.side * 2)
        spacing: 16

        Txt {
            width: parent.width
            text: qsTr("先新增一個專案:選一個程式碼資料夾。")
            wrapMode: Text.WordWrap
            font.pixelSize: 30
            font.weight: Font.Bold
            lineHeight: 1.25
        }
        Txt {
            width: parent.width
            wrapMode: Text.WordWrap
            color: Constants.inkMuted
            font.pixelSize: Constants.sizeLead
            lineHeight: 1.5
            text: qsTr("每個資料夾是一個專案。之後的每次檢測、標記和設定都記在這個專案底下,下次檢測會和上一次比較。檢測只讀取檔案,不會修改你的程式。")
        }
        ActionButton {
            primary: true
            implicitHeight: 42
            glyph: Constants.icoFolder
            text: qsTr("選擇資料夾")
            onClicked: Backend.addProject()
        }
    }

    // ---- 專案表 ----
    Rectangle {
        id: sheet
        visible: page.rows.length > 0
        x: Constants.side
        anchors.top: title.bottom
        anchors.topMargin: 22
        width: parent.width - Constants.side * 2
        height: Math.min(parent.height - y - Constants.side, 44 + page.rows.length * 72 + 8)
        radius: Constants.cardRadius
        color: Constants.card
        clip: true

        // 欄位位置:全部列共用,數字欄靠右
        readonly property int colScore: Math.round(width * 0.40)
        readonly property int colGate: Math.round(width * 0.49)
        readonly property int colCounts: Math.round(width * 0.58)
        property real countsWidth: 0                  // 最寬的一列「嚴重 … 低 …」有多寬(每一列量好回報)
        readonly property int colTrend: Math.max(Math.round(width * 0.76), colCounts + Math.ceil(countsWidth) + 24)
        readonly property int colWhen: Math.max(Math.round(width * 0.87), colTrend + 96)

        Item {
            id: head
            width: parent.width
            height: 44
            Repeater {
                model: [
                    { "x": Constants.pad, "label": qsTr("專案") },
                    { "x": sheet.colScore, "label": qsTr("評級") },
                    { "x": sheet.colGate, "label": qsTr("判定") },
                    { "x": sheet.colCounts, "label": qsTr("待處理的問題") },
                    { "x": sheet.colTrend, "label": qsTr("走勢") },
                    { "x": sheet.colWhen, "label": qsTr("上次檢測") }
                ]
                delegate: Txt {
                    required property var modelData
                    x: modelData.x
                    anchors.verticalCenter: parent.verticalCenter
                    text: modelData.label
                    color: Constants.inkFaint
                    font.pixelSize: Constants.sizeTiny
                    font.weight: Font.Bold
                }
            }
            Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: Constants.line }
        }

        ListView {
            anchors.top: head.bottom
            anchors.bottom: parent.bottom
            width: parent.width
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            model: page.rows

            delegate: AbstractButton {
                Accessible.role: Accessible.ListItem
                Accessible.name: row.modelData.name
                Keys.onPressed: function (event) { event.accepted = Constants.rowKeys(event, row, row.ListView.view, row.index) }
                id: row

                required property var modelData
                required property int index

                width: ListView.view.width
                height: 72
                hoverEnabled: true

                background: Item {
                    Rectangle {
                        anchors.fill: parent
                        anchors.leftMargin: 8
                        anchors.rightMargin: 8
                        anchors.topMargin: 4
                        anchors.bottomMargin: 4
                        radius: Constants.radius
                        color: row.hovered ? Constants.raised : "transparent"
                        border.width: row.visualFocus ? 2 : 0
                        border.color: Constants.focus
                        Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                    }
                }

                contentItem: Item {
                    Txt {
                        id: projectName
                        x: Constants.pad
                        y: 15
                        width: sheet.colScore - Constants.pad - 24
                        text: row.modelData.name
                        elide: Text.ElideRight
                        font.pixelSize: Constants.sizeLead
                        font.weight: Font.Bold
                    }
                    Row {
                        // 正在開啟這個專案(大型專案要讀一下):這一列直接顯示,不用猜是不是按到了
                        objectName: "projectOpening"
                        visible: Backend.opening !== "" && Backend.opening === row.modelData.rootPath
                        x: Constants.pad + Math.min(projectName.implicitWidth, projectName.width) + 12
                        y: 18
                        spacing: 6
                        Spinner { width: 14; height: 14; anchors.verticalCenter: parent.verticalCenter }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            text: qsTr("正在開啟…")
                            color: Constants.inkMuted
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                    Txt {
                        x: Constants.pad
                        y: 40
                        width: projectName.width
                        text: row.modelData.exists ? row.modelData.rootPath : qsTr("找不到資料夾:%1(可能被移走或刪除,可以從清單移除)").arg(row.modelData.rootPath)
                        elide: Text.ElideMiddle
                        color: row.modelData.exists ? Constants.inkFaint : Constants.critical
                        font.family: Constants.codeFamily
                        font.pixelSize: Constants.sizeTiny
                    }

                    Txt {
                        visible: !row.modelData.scanned
                        x: sheet.colScore
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("還沒檢測過。點這一列開啟專案,再按「開始檢測」。")
                        color: Constants.inkFaint
                        font.pixelSize: Constants.sizeSmall
                    }

                    Text {
                        textFormat: Text.PlainText
                        visible: row.modelData.scanned
                        x: sheet.colScore
                        anchors.verticalCenter: parent.verticalCenter
                        text: row.modelData.grade || Constants.gradeLetter(row.modelData.score)
                        font.family: Constants.numberFamily
                        font.pixelSize: 26
                        font.weight: Font.Bold
                        color: Constants.gradeColor(row.modelData.grade || Constants.gradeLetter(row.modelData.score))
                    }
                    Txt {
                        visible: row.modelData.scanned
                        x: sheet.colGate
                        anchors.verticalCenter: parent.verticalCenter
                        text: Constants.tx(row.modelData.gateLabel)
                        font.weight: Font.Bold
                        color: Constants.gateColor(row.modelData.gate)
                    }
                    Row {
                        visible: row.modelData.scanned
                        x: sheet.colCounts
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 14
                        onImplicitWidthChanged: if (visible) sheet.countsWidth = Math.max(sheet.countsWidth, implicitWidth)
                        Repeater {
                            model: [
                                { "key": "critical", "label": qsTr("嚴重") }, { "key": "high", "label": qsTr("高") },
                                { "key": "medium", "label": qsTr("中") }, { "key": "low", "label": qsTr("低") }
                            ]
                            delegate: Row {
                                required property var modelData
                                readonly property int n: row.modelData.counts[modelData.key]
                                spacing: 4
                                Txt {
                                    anchors.baseline: amount.baseline
                                    text: modelData.label
                                    color: Constants.inkFaint
                                    font.pixelSize: Constants.sizeTiny
                                }
                                Text {
                                    textFormat: Text.PlainText
                                    id: amount
                                    text: n
                                    font.family: Constants.numberFamily
                                    font.pixelSize: Constants.sizeLead
                                    font.weight: Font.DemiBold
                                    // 紅字只給真的有的異常
                                    color: n === 0 ? Constants.inkGhost : Constants.severityColor(modelData.key)
                                }
                            }
                        }
                    }
                    Canvas {
                        id: spark
                        visible: row.modelData.scanned && row.modelData.trend.length > 1
                        x: sheet.colTrend
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.max(60, sheet.colWhen - sheet.colTrend - 28)
                        height: 30
                        property var points: row.modelData.trend
                        onPointsChanged: requestPaint()
                        onPaint: {
                            var ctx = getContext("2d")
                            ctx.reset()
                            var pts = points
                            if (!pts || pts.length < 2)
                                return
                            ctx.strokeStyle = Constants.inkMuted
                            ctx.lineWidth = 1.6
                            ctx.lineJoin = "round"
                            ctx.beginPath()
                            for (var i = 0; i < pts.length; i++) {
                                var px = 3 + (width - 6) * i / (pts.length - 1)
                                var py = 3 + (height - 6) * (1 - pts[i] / 100)
                                if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py)
                            }
                            ctx.stroke()
                            ctx.fillStyle = Constants.ink
                            ctx.beginPath()
                            ctx.arc(width - 3, 3 + (height - 6) * (1 - pts[pts.length - 1] / 100), 3, 0, 2 * Math.PI)
                            ctx.fill()
                        }
                    }
                    Txt {
                        visible: row.modelData.scanned && row.modelData.trend.length <= 1
                        x: sheet.colTrend
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("只有一次")
                        color: Constants.inkGhost
                        font.pixelSize: Constants.sizeTiny
                    }
                    Column {
                        visible: row.modelData.scanned
                        x: sheet.colWhen
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 2
                        Txt { text: row.modelData.finishedAt.slice(0, 10); font.pixelSize: Constants.sizeSmall }
                        Txt {
                            text: qsTr("共 %1 次").arg(row.modelData.scanCount)
                            color: Constants.inkFaint
                            font.pixelSize: Constants.sizeTiny
                        }
                    }

                    AbstractButton {
                        id: removeButton
                        anchors.right: parent.right
                        anchors.rightMargin: 16
                        anchors.verticalCenter: parent.verticalCenter
                        width: 32
                        height: 32
                        hoverEnabled: true
                        opacity: row.hovered || visualFocus ? 1 : 0
                        Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                        ToolTip.visible: hovered
                        ToolTip.delay: 400
                        ToolTip.text: qsTr("從清單移除")
                        Accessible.name: qsTr("移除專案 %1").arg(row.modelData.name)
                        background: Rectangle {
                            radius: 6
                            color: removeButton.hovered ? Constants.tint(Constants.critical, 0.12) : "transparent"
                            border.width: removeButton.visualFocus ? 2 : 0
                            border.color: Constants.focus
                        }
                        contentItem: Icon {
                            glyph: Constants.icoDelete
                            size: 14
                            color: removeButton.hovered ? Constants.critical : Constants.inkFaint
                        }
                        onClicked: { page.pending = row.modelData; confirm.open() }
                    }
                }
                onClicked: Backend.openProjectSmooth(modelData.rootPath)
            }
        }
    }

    // ---- 確認移除 ----
    Popup {
        id: confirm
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: 460
        modal: true
        focus: true
        padding: 28
        closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
        Overlay.modal: Rectangle { color: Constants.scrim }
        background: Rectangle { radius: Constants.cardRadius + 2; color: Constants.card; border.width: 1; border.color: Constants.line }
        enter: Transition {
            NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Backend.reduceMotion ? 0 : Constants.quick }
        }
        exit: Transition {
            NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Backend.reduceMotion ? 0 : 110 }
        }
        contentItem: Column {
            spacing: 14
            Txt {
                width: parent.width
                text: qsTr("移除專案 %1?").arg(page.pending.name || "")
                wrapMode: Text.WordWrap
                font.pixelSize: Constants.sizeTitle
                font.weight: Font.Bold
            }
            Txt {
                width: parent.width
                wrapMode: Text.WordWrap
                color: Constants.inkMuted
                lineHeight: 1.45
                text: Constants.plural(qsTr("會刪除它在這個工具裡的 %1 次檢測紀錄和所有標記,刪除後無法復原。專案資料夾裡的檔案不會被更動。")
                          .arg(page.pending.scanCount || 0))
            }
            Row {
                anchors.right: parent.right
                spacing: 10
                ActionButton { glyph: Constants.icoCancel; text: qsTr("取消"); onClicked: confirm.close() }
                ActionButton {
                    glyph: Constants.icoDelete
                    primary: true
                    danger: true
                    text: qsTr("移除專案")
                    onClicked: { confirm.close(); Backend.removeProject(page.pending.rootPath) }
                }
            }
        }
    }
}
