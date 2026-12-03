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
    // 右上的按鈕字長(德文、法文)、視窗窄時(R7-1):專案名稱(加上一小段路徑)至少留 nameRoom;放不下時「說明」「HTML 報告」「複製摘要」
    // 只留圖示(滑過去看字),主要動作照樣寫字
    readonly property real nameRoom: Math.min(name.implicitWidth, 220) + 70
    readonly property real actionsFull: {
        var total = 0, shown = 0
        for (var i = 0; i < actions.children.length; i++) {
            var child = actions.children[i]
            if (child.visible && child.fullWidth !== undefined) { total += child.fullWidth; shown++ }
        }
        return total + Math.max(0, shown - 1) * actions.spacing
    }
    readonly property bool compactActions: width - Constants.side * 2 - actionsFull - versionChip.width - 28 < nameRoom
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
            iconOnly: header.compactActions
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
            iconOnly: header.compactActions
            ToolTip.visible: hovered && iconOnly
            ToolTip.delay: 400
            ToolTip.text: text
            text: qsTr("HTML 報告")
            onClicked: Backend.openReport()
        }
        ActionButton {
            visible: Backend.hasResults && !header.scanning
            glyph: Constants.icoCopy
            iconOnly: header.compactActions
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
        // 分頁多、視窗窄的時候:先縮小間距,再收掉圖示,一排還是放得下;字長的語言(日文、德文)
        // 收掉圖示還放不下時,放不下的頁籤收進最右邊的「更多」選單(R7-1),不會被切掉或跑出視窗
        property real natural: 0
        readonly property int level: natural <= 0 ? 0 : natural <= width ? 0 : natural * 0.86 <= width ? 1 : 2
        readonly property bool overflow: level === 2 && tabRow.implicitWidth > width
        readonly property real room: overflow ? width - more.width - 8 : width      // more 的寬度固定(圖示加「更多」),不跟著內容變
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
            visible: tabBar.markShown && !header.scanning && tabBar.markX + tabBar.markW <= tabBar.room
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
                id: tabRepeater
                model: header.tabs

                delegate: AbstractButton {
                    id: tab

                    required property var modelData
                    required property int index
                    readonly property bool current: Backend.page === modelData.page && !header.scanning
                    readonly property bool usable: !header.scanning && (!modelData.needsScan || Backend.hasResults)
                    // 放不下的頁籤不畫(位置照留,前面的頁籤不會跟著移動),改從「更多」選單開
                    readonly property bool folded: x + width > tabBar.room

                    objectName: "tab-" + modelData.page
                    height: tabRow.height
                    opacity: folded ? 0 : 1
                    focusPolicy: folded ? Qt.NoFocus : Qt.StrongFocus
                    Accessible.ignored: folded
                    leftPadding: tabBar.level === 0 ? 9 : 5
                    rightPadding: tabBar.level === 0 ? 9 : 5
                    hoverEnabled: true
                    enabled: usable
                    Accessible.name: modelData.label
                    ToolTip.visible: hovered
                    ToolTip.delay: 500
                    ToolTip.text: index < 9 ? Backend.keyText(qsTr("%1(Ctrl+%2)").arg(modelData.label).arg(index + 1)) : modelData.label   // macOS 寫成 ⌘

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
                    onClicked: if (!folded) Backend.setPage(modelData.page)
                }
            }
        }

        // 放不下的頁籤:收進這個選單;目前所在的頁籤收在裡面時,按鈕用目前頁籤的顏色並寫出它的名字
        AbstractButton {
            id: more
            objectName: "tabMore"
            readonly property var hidden: {
                var out = []
                for (var i = 0; i < tabRepeater.count; i++) {
                    var item = tabRepeater.itemAt(i)
                    if (item && item.folded)
                        out.push(header.tabs[i])
                }
                return out
            }
            readonly property var currentHidden: {
                for (var i = 0; i < hidden.length; i++)
                    if (hidden[i].page === Backend.page && !header.scanning)
                        return hidden[i]
                return null
            }
            visible: tabBar.overflow
            anchors.right: parent.right
            height: parent.height
            width: moreRow.implicitWidth + 18
            hoverEnabled: true
            Accessible.role: Accessible.Button
            Accessible.name: qsTr("更多頁籤")
            ToolTip.visible: hovered
            ToolTip.delay: 400
            ToolTip.text: currentHidden ? qsTr("目前在「%1」;其他放不下的頁籤在這裡").arg(currentHidden.label)
                                        : qsTr("放不下的頁籤:%1").arg(hidden.map(function(t) { return t.label }).join(", "))
            background: Rectangle {
                y: 4
                height: parent.height - 10
                radius: 6
                color: more.hovered || moreMenu.visible ? Constants.hover : "transparent"
                border.width: more.visualFocus ? 2 : 0
                border.color: Constants.focus
            }
            contentItem: Item {
                Row {
                    id: moreRow
                    anchors.centerIn: parent
                    spacing: 6
                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: Constants.icoMore
                        size: 15
                        color: more.currentHidden ? Constants.primary : Constants.inkFaint
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        text: qsTr("更多")
                        font.weight: more.currentHidden ? Font.Bold : Font.Normal
                        color: more.currentHidden ? Constants.ink : Constants.inkMuted
                    }
                }
                Rectangle {
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: -more.bottomPadding
                    x: 10
                    width: parent.width - 20
                    height: 2
                    radius: 1
                    color: Constants.ink
                    visible: more.currentHidden !== null
                }
            }
            onClicked: moreMenu.popup(more, 0, more.height)
            ActionMenu {
                id: moreMenu
                width: 240
                items: more.hidden.map(function(t) {
                    return { "text": t.label, "glyph": t.glyph,
                             "action": function() { if (!header.scanning) Backend.setPage(t.page) } }
                })
            }
        }
    }
}
