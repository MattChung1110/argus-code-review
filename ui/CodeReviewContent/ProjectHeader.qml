import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 專案的頁首:名稱、路徑、開始或取消檢測,以及頁籤。頁籤下的底線在頁籤之間滑動。
Item {
    id: header

    signal startRequested()
    signal versionsRequested()
    signal helpRequested()

    height: Constants.headerHeight

    readonly property bool scanning: Backend.state === "scanning"
    readonly property var tabs: [
        { "page": "launch", "label": qsTr("檢測台"), "glyph": Constants.icoTabLaunch, "count": -1, "alert": false, "needsScan": false },
        { "page": "overview", "label": qsTr("總覽"), "glyph": Constants.icoTabOverview, "count": -1, "alert": false, "needsScan": false },
        { "page": "features", "label": qsTr("功能地圖"), "glyph": Constants.icoSearch, "count": -1, "alert": false, "needsScan": true },
        { "page": "findings", "label": qsTr("問題"), "glyph": Constants.icoTabFindings, "count": Backend.diffSummary.open || 0, "alert": false, "needsScan": true },
        { "page": "checks", "label": qsTr("檢查項目"), "glyph": Constants.icoTabChecks, "count": -1, "alert": false, "needsScan": true },
        { "page": "architecture", "label": qsTr("架構圖"), "glyph": Constants.icoTabArchitecture, "count": -1, "alert": false, "needsScan": true },
        { "page": "dataflow", "label": qsTr("資料流"), "glyph": Constants.icoTabDataflow, "count": Backend.taintedCount, "alert": true, "needsScan": true },
        { "page": "database", "label": qsTr("資料庫"), "glyph": Constants.icoTabDatabase, "count": -1, "alert": false, "needsScan": true },
        { "page": "trial", "label": qsTr("測試"), "glyph": Constants.icoTabTrial, "count": -1, "alert": false, "needsScan": true },
        { "page": "trust", "label": qsTr("可信度"), "glyph": Constants.icoTabTrust, "count": -1, "alert": false, "needsScan": true },
        { "page": "ask", "label": qsTr("問答"), "glyph": Constants.icoTabAsk, "count": -1, "alert": false, "needsScan": true },
        { "page": "history", "label": qsTr("歷史"), "glyph": Constants.icoTabHistory, "count": Backend.projectScanCount, "alert": false, "needsScan": true },
        { "page": "usage", "label": qsTr("費用"), "glyph": Constants.icoTabUsage, "count": -1, "alert": false, "needsScan": true },
        { "page": "project-settings", "label": qsTr("專案設定"), "glyph": Constants.icoTabProject, "count": -1, "alert": false, "needsScan": false }
    ]

    Txt {
        id: name
        x: Constants.side
        y: 22
        width: Math.min(implicitWidth, parent.width - Constants.side * 2 - actions.width - versionChip.width - 60)
        text: Backend.projectName
        elide: Text.ElideRight
        font.pixelSize: Constants.sizeHero
        font.weight: Font.Bold
    }
    // 目前看的是第幾版;按一下從右邊滑出所有版次
    AbstractButton {
        Accessible.role: Accessible.Button
        Accessible.name: versionChip.shownVersion ? qsTr("第 %1 版").arg(versionChip.shownVersion.version) : ""
        id: versionChip
        readonly property var shownVersion: {
            for (var i = 0; i < Backend.history.length; i++)
                if (Backend.history[i].current)
                    return Backend.history[i]
            return null
        }
        visible: Backend.hasResults && !header.scanning && shownVersion !== null
        anchors.left: name.right
        anchors.leftMargin: 14
        anchors.verticalCenter: name.verticalCenter
        width: visible ? chipRow.width + 24 : 0
        height: 28
        hoverEnabled: true
        background: Rectangle {
            radius: 14
            color: versionChip.hovered ? Constants.hover : Constants.raised
            border.width: versionChip.visualFocus ? 2 : 1
            border.color: versionChip.visualFocus ? Constants.focus : Constants.line
            Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
        }
        contentItem: Item {
            Row {
                id: chipRow
                anchors.centerIn: parent
                spacing: 8
                Txt {
                    text: versionChip.shownVersion ? qsTr("第 %1 版").arg(versionChip.shownVersion.version) : ""
                    font.pixelSize: Constants.sizeSmall
                    font.weight: Font.Bold
                }
                Txt {
                    text: versionChip.shownVersion ? versionChip.shownVersion.finishedAt : ""
                    color: Constants.inkMuted
                    font.pixelSize: Constants.sizeTiny
                    anchors.verticalCenter: parent.verticalCenter
                }
                Icon {
                    glyph: Constants.icoChevronDown
                    size: 9
                    color: Constants.inkMuted
                    anchors.verticalCenter: parent.verticalCenter
                }
            }
        }
        onClicked: header.versionsRequested()
    }
    Txt {
        anchors.left: versionChip.visible ? versionChip.right : name.right
        anchors.leftMargin: 14
        anchors.right: actions.left
        anchors.rightMargin: 20
        anchors.baseline: name.baseline
        text: Backend.projectPath
        elide: Text.ElideMiddle
        color: Constants.inkFaint
        font.family: Constants.codeFamily
        font.pixelSize: Constants.sizeTiny
    }

    Row {
        id: actions
        anchors.right: parent.right
        anchors.rightMargin: Constants.side
        y: 20
        spacing: 8

        ActionButton {
            glyph: Constants.icoInfo
            text: qsTr("說明")
            Accessible.name: qsTr("這一頁的說明與快捷鍵(F1)")
            ToolTip.visible: hovered
            ToolTip.delay: 400
            ToolTip.text: qsTr("這一頁是什麼、什麼時候用,以及快捷鍵(F1)")
            onClicked: header.helpRequested()
        }
        ActionButton {
            visible: Backend.hasResults && !header.scanning
            glyph: Constants.icoReport
            text: qsTr("HTML 報告")
            onClicked: Backend.openReport()
        }
        ActionButton {
            visible: Backend.hasResults && !header.scanning
            glyph: Constants.icoCopy
            text: qsTr("複製摘要")
            Accessible.name: qsTr("複製 Markdown 摘要")
            ToolTip.visible: hovered
            ToolTip.delay: 400
            ToolTip.text: qsTr("把這次檢測的摘要(分數、門檻、最需要先看的問題)用 Markdown 複製下來,貼到 PR 或聊天室")
            onClicked: Backend.copyMarkdownSummary()
        }
        ActionButton {
            // 同一顆按鈕在兩種狀態間切換:平常是「檢測台」(到檢測台選範圍與方式再開始),檢測中是「取消檢測」。
            // 已經在檢測台上時不顯示(那一頁自己有開始的按鈕)
            visible: header.scanning || Backend.page !== "launch"
            primary: !header.scanning
            danger: header.scanning
            glyph: header.scanning ? Constants.icoCancel : Constants.icoTabLaunch
            // 按了取消之後馬上換成「正在取消…」並停用,看得出按到了;幾秒內檢測會停下來
            enabled: !(header.scanning && Backend.cancelling)
            text: header.scanning ? (Backend.cancelling ? qsTr("正在取消…") : qsTr("取消檢測")) : qsTr("檢測台")
            onClicked: header.scanning ? Backend.cancelScan() : header.startRequested()
        }
    }

    // ---- 頁籤 ----
    Item {
        id: tabBar
        x: Constants.side
        anchors.bottom: parent.bottom
        width: parent.width - Constants.side * 2
        height: 40

        property real markX: 0
        property real markW: 0
        // 分頁多、視窗窄的時候:先縮小間距,再收掉圖示,一排還是放得下
        property real natural: 0
        readonly property int level: natural <= 0 ? 0 : natural <= width ? 0 : natural * 0.86 <= width ? 1 : 2
        property bool markShown: false

        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: Constants.line
        }
        Rectangle {
            anchors.bottom: parent.bottom
            x: tabBar.markX
            width: tabBar.markW
            height: 2
            radius: 1
            color: Constants.ink
            visible: tabBar.markShown && !header.scanning
            Behavior on x {
                NumberAnimation {
                    duration: Backend.reduceMotion ? 0 : Constants.travel - 60
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                }
            }
            Behavior on width {
                NumberAnimation {
                    duration: Backend.reduceMotion ? 0 : Constants.travel - 60
                    easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve
                }
            }
        }

        Row {
            id: tabRow
            height: parent.height
            spacing: tabBar.level === 0 ? 4 : 0
            onImplicitWidthChanged: if (tabBar.level === 0) tabBar.natural = implicitWidth

            Repeater {
                model: header.tabs

                delegate: AbstractButton {
                    id: tab

                    required property var modelData
                    required property int index
                    readonly property bool current: Backend.page === modelData.page && !header.scanning
                    readonly property bool usable: !header.scanning && (!modelData.needsScan || Backend.hasResults)

                    height: tabRow.height
                    leftPadding: tabBar.level === 0 ? 9 : 5
                    rightPadding: tabBar.level === 0 ? 9 : 5
                    hoverEnabled: true
                    enabled: usable
                    Accessible.name: modelData.label
                    ToolTip.visible: hovered
                    ToolTip.delay: 500
                    ToolTip.text: index < 9 ? qsTr("%1(Ctrl+%2)").arg(modelData.label).arg(index + 1) : modelData.label

                    function mark() {
                        tabBar.markX = tab.x + 10
                        tabBar.markW = tab.width - 20
                        tabBar.markShown = true
                    }
                    onCurrentChanged: if (current) mark()
                    onXChanged: if (current) mark()
                    onWidthChanged: if (current) mark()
                    Component.onCompleted: if (current) mark()

                    background: Rectangle {
                        y: 4
                        height: parent.height - 10
                        radius: 6
                        color: tab.hovered && !tab.current ? Constants.hover : "transparent"
                        border.width: tab.visualFocus ? 2 : 0
                        border.color: Constants.focus
                    }
                    contentItem: Row {
                        spacing: 6
                        Icon {
                            anchors.verticalCenter: parent.verticalCenter
                            visible: tabBar.level < 2
                            glyph: tab.modelData.glyph
                            size: 15
                            color: !tab.usable ? Constants.inkGhost : tab.current ? Constants.primary : Constants.inkFaint
                            Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                        }
                        Txt {
                            anchors.verticalCenter: parent.verticalCenter
                            text: tab.modelData.label
                            font.weight: tab.current ? Font.Bold : Font.Normal
                            color: !tab.usable ? Constants.inkGhost : tab.current ? Constants.ink : Constants.inkMuted
                            Behavior on color { ColorAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }
                        }
                        Text {
                            textFormat: Text.PlainText
                            anchors.verticalCenter: parent.verticalCenter
                            visible: tab.modelData.count > 0 && Backend.hasResults
                            text: tab.modelData.count
                            font.family: Constants.numberFamily
                            font.pixelSize: Constants.sizeSmall
                            font.weight: Font.DemiBold
                            color: tab.modelData.alert ? Constants.critical : Constants.inkFaint
                        }
                    }
                    onClicked: Backend.setPage(modelData.page)
                }
            }
        }
    }
}
