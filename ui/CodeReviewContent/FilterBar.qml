import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 問題篩選:嚴重度、狀態、來源、關鍵字。目前的篩選值存在 Backend,別的頁面也能設定。
Item {
    id: bar

    height: 38

    // 字長的語言(日文、德文)或視窗窄時(R7-1):選單照最長的選項排寬度;搜尋框至少留 searchMin,
    // 不夠時「匯入回報」「匯出」只留圖示(滑過去看字),再不夠選單才縮小、用 … 收起來
    readonly property real searchMin: 160
    readonly property real buttonsFull: importButton.fullWidth + 8 + exportButton.fullWidth
    readonly property real buttonsCompact: (14 * 2 + 14) * 2 + 8
    readonly property real statusFit: Math.min(statusBox.fitWidth, 220)
    readonly property real sourceFit: Math.min(sourceBox.fitWidth, 200)
    readonly property real authorFit: authorBox.visible ? Math.min(authorBox.fitWidth, 200) : 0
    readonly property real pickersFit: statusFit + 8 + sourceFit + (authorBox.visible ? 8 + authorFit : 0)
    readonly property real leftFixed: chips.width + 14
    readonly property bool compact: width - leftFixed - pickersFit - 8 - 12 - buttonsFull < searchMin
    readonly property real pickerScale: Math.max(0.55, Math.min(1, (width - leftFixed - 8 - 12 - searchMin
                                                                 - (compact ? buttonsCompact : buttonsFull)) / pickersFit))

    function apply(severity, text, status, source) {
        Backend.setFilter(severity, text, status, source, Backend.filterAuthor)
    }

    Row {
        id: chips
        spacing: 6
        anchors.verticalCenter: parent.verticalCenter

        Repeater {
            model: [
                { "key": "", "label": qsTr("全部") },
                { "key": "critical", "label": qsTr("嚴重") },
                { "key": "high", "label": qsTr("高") },
                { "key": "medium", "label": qsTr("中") },
                { "key": "low", "label": qsTr("低") }
            ]

            delegate: AbstractButton {
                Accessible.role: Accessible.RadioButton
                Accessible.name: chip.modelData.label
                id: chip

                required property var modelData
                readonly property bool active: Backend.filterSeverity === modelData.key
                readonly property int tally: modelData.key === "" ? Backend.countedTotal
                                                                   : Backend.severityCounts[modelData.key]

                implicitHeight: 34
                leftPadding: 12
                rightPadding: 12
                hoverEnabled: true

                contentItem: Row {
                    spacing: 7
                    Rectangle {
                        visible: chip.modelData.key !== ""
                        width: 8; height: 8; radius: 4
                        anchors.verticalCenter: parent.verticalCenter
                        color: Constants.severityColor(chip.modelData.key)
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        text: chip.modelData.label
                        font.pixelSize: Constants.sizeSmall
                        font.weight: chip.active ? Font.DemiBold : Font.Normal
                        color: chip.active ? Constants.ink : Constants.inkMuted
                    }
                    Text {
                        textFormat: Text.PlainText
                        anchors.verticalCenter: parent.verticalCenter
                        text: chip.tally
                        font.family: Constants.numberFamily
                        font.pixelSize: Constants.sizeSmall
                        color: chip.active ? Constants.ink : Constants.inkFaint
                    }
                }

                background: Rectangle {
                    radius: 17
                    color: chip.active ? Constants.primarySoft
                         : chip.hovered ? Constants.hover : Constants.card
                    border.width: chip.visualFocus ? 2 : 1
                    border.color: chip.visualFocus ? Constants.focus
                                : chip.active ? Constants.tint(Constants.primary, 0.35) : Constants.line
                }

                onClicked: bar.apply(modelData.key, Backend.filterText, Backend.filterStatus, Backend.filterSource)
            }
        }
    }

    Picker {
        id: statusBox
        anchors.left: chips.right
        anchors.leftMargin: 14
        anchors.verticalCenter: parent.verticalCenter
        width: Math.floor(bar.statusFit * bar.pickerScale)
        model: [
            { "value": "", "text": qsTr("所有狀態") },
            { "value": "new", "text": Constants.tx("新增") },
            { "value": "recent", "text": qsTr("最近三版出現") },
            { "value": "overdue", "text": qsTr("放太久") },
            { "value": "snoozed", "text": qsTr("暫緩中") },
            { "value": "review", "text": qsTr("該複查的接受風險") },
            { "value": "reappeared", "text": qsTr("復發") },
            { "value": "persisting", "text": qsTr("還沒處理") },
            { "value": "marked", "text": qsTr("已標記") }
        ]
        onActivated: bar.apply(Backend.filterSeverity, Backend.filterText, currentValue, Backend.filterSource)
        Connections {
            target: Backend
            function onFilterChanged() { statusBox.pick(Backend.filterStatus) }
        }
        Component.onCompleted: pick(Backend.filterStatus)
    }

    Picker {
        id: sourceBox
        anchors.left: statusBox.right
        anchors.leftMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        width: Math.floor(bar.sourceFit * bar.pickerScale)
        model: Backend.sourceOptions.map(function (o) { return { "value": o.value, "text": Constants.tx(o.text) } })
        onActivated: bar.apply(Backend.filterSeverity, Backend.filterText, Backend.filterStatus, currentValue)
        onModelChanged: pick(Backend.filterSource)
        Connections {
            target: Backend
            function onFilterChanged() { sourceBox.pick(Backend.filterSource) }
        }
    }

    Picker {
        id: authorBox
        visible: Backend.gitAvailable && Backend.authorOptions.length > 1
        anchors.left: sourceBox.right
        anchors.leftMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        width: visible ? Math.floor(bar.authorFit * bar.pickerScale) : 0
        model: Backend.authorOptions.map(function (o) { return { "value": o.value, "text": o.value === "" ? Constants.tx(o.text) : o.text } })
        onActivated: Backend.setFilter(Backend.filterSeverity, Backend.filterText, Backend.filterStatus,
                                       Backend.filterSource, currentValue)
        onModelChanged: pick(Backend.filterAuthor)
        Connections {
            target: Backend
            function onFilterChanged() { authorBox.pick(Backend.filterAuthor) }
        }
    }

    Field {
        id: search
        anchors.left: authorBox.visible ? authorBox.right : sourceBox.right
        anchors.leftMargin: 8
        anchors.right: importButton.left
        anchors.rightMargin: 12
        anchors.verticalCenter: parent.verticalCenter
        leftPadding: 36
        background: Rectangle {
            radius: Constants.radius
            color: Constants.card
            border.width: search.activeFocus ? 2 : 1
            border.color: search.activeFocus ? Constants.focus : Constants.line
        }
        placeholderText: qsTr("搜尋檔案、函式或規則")
        onTextEdited: bar.apply(Backend.filterSeverity, text, Backend.filterStatus, Backend.filterSource)

        // 其他頁面設定了關鍵字(例如點了某個檔案)時,同步顯示
        Connections {
            target: Backend
            function onFilterChanged() {
                if (!search.activeFocus && search.text !== Backend.filterText)
                    search.text = Backend.filterText
            }
        }
        Component.onCompleted: text = Backend.filterText

        Icon {
            x: 12
            anchors.verticalCenter: parent.verticalCenter
            glyph: Constants.icoSearch
            size: 14
        }
    }

    // 匯入 AI 代理的修改回報:和匯出分開,是修改循環「檢查」那一步的入口
    ActionButton {
        id: importButton
        anchors.right: exportButton.left
        anchors.rightMargin: 8
        anchors.verticalCenter: parent.verticalCenter
        primary: false
        glyph: Constants.icoDown
        text: qsTr("匯入回報")
        iconOnly: bar.compact
        onClicked: Backend.importFixReport()
    }

    ActionButton {
        id: exportButton
        anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        primary: false
        glyph: Constants.icoExport
        text: qsTr("匯出")
        iconOnly: bar.compact
        onClicked: exportMenu.open()

        Menu {
            id: exportMenu
            y: parent.height + 4
            width: 320
            padding: 4
            background: Rectangle {
                radius: Constants.radius + 2
                color: Constants.raised
                border.width: 1
                border.color: Constants.line
            }
            component Choice: MenuItem {
                id: choice
                height: 36
                contentItem: Txt {
                    leftPadding: 8
                    text: choice.text
                    verticalAlignment: Text.AlignVCenter
                }
                background: Rectangle {
                    radius: 6
                    color: choice.highlighted ? Constants.hover : "transparent"
                }
            }
            Choice { text: qsTr("Excel 問題清單(.xlsx)"); onTriggered: Backend.exportXlsx() }
            Choice { text: qsTr("CSV 問題清單(.csv)"); onTriggered: Backend.exportCsv() }
            Choice { text: qsTr("PDF 摘要(.pdf)"); onTriggered: Backend.exportPdf() }
            Choice { text: qsTr("JSON,給其他工具用(.json)"); onTriggered: Backend.exportJson() }
            Choice { text: qsTr("給 AI 代理的修改工作單與回報範本(.md)"); onTriggered: Backend.exportFixPlan() }
            Choice {
                // 第 14 代:全部批次一次匯出,每批一份
                visible: (Backend.exportBatches.count || 0) > 1
                height: visible ? 36 : 0
                text: Constants.plural(qsTr("全部 %1 批修改包,每批各一份(.md)").arg(Backend.exportBatches.count || 0))
                onTriggered: Backend.exportAllBatches()
            }
            MenuSeparator { contentItem: Rectangle { implicitHeight: 1; color: Constants.line } }
            Choice { text: qsTr("報表:修改進度總表(.md)"); onTriggered: Backend.exportLoopReport("progress") }
            Choice { text: qsTr("報表:未解決問題清單(.md)"); onTriggered: Backend.exportLoopReport("open") }
            Choice { text: qsTr("報表:問題追蹤全紀錄(.md)"); onTriggered: Backend.exportLoopReport("trace") }
            Choice { text: qsTr("報表:標記清冊,誤報與接受風險(.md)"); onTriggered: Backend.exportLoopReport("marks") }
            Choice { text: qsTr("報表:追蹤總表,可用 Excel 開(.csv)"); onTriggered: Backend.exportLoopReport("csv") }
            // 第 7 代的突變,第 25 代轉正:匯入其他工具的 SARIF 結果(一律僅供參考,不算分數)
            MenuSeparator { contentItem: Rectangle { implicitHeight: 1; color: Constants.line } }
            Choice { enabled: Backend.hasProject; text: qsTr("匯入其他工具的 SARIF 結果(僅供參考)"); onTriggered: Backend.importSarif() }
            Choice {
                visible: Backend.importedCount > 0
                height: visible ? 36 : 0
                text: Constants.plural(qsTr("清掉匯入的 %1 個問題").arg(Backend.importedCount))
                onTriggered: Backend.clearImported()
            }
        }
    }

    FixReportDialog {}
    StuckDialog {}
}
