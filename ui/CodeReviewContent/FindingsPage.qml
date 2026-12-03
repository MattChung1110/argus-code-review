import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 問題頁:最上方是修改流程(待處理、修改中、等重新檢測、需要延伸、已解決),接著是篩選;
// 左邊是清單或狀態圖,右邊是詳細內容、修改紀錄與延伸指示。
Item {
    id: page

    readonly property int side: Constants.side

    Txt {
        id: title
        x: page.side
        y: 20
        font.pixelSize: Constants.sizeSmall
        muted: true
        text: qsTr("清單列出 %1 個").arg(Backend.findings.count)
    }
    AbstractButton {
        id: checkChip
        visible: Backend.filterCheck !== ""
        anchors.left: title.right
        anchors.leftMargin: 12
        anchors.verticalCenter: title.verticalCenter
        height: 26
        leftPadding: 10
        rightPadding: 8
        hoverEnabled: true
        Accessible.name: qsTr("取消檢查項目篩選")
        background: Rectangle {
            radius: 13
            color: checkChip.hovered ? Constants.selected : Constants.primarySoft
            border.width: checkChip.visualFocus ? 2 : 0
            border.color: Constants.focus
        }
        contentItem: Row {
            spacing: 6
            Txt {
                anchors.verticalCenter: parent.verticalCenter
                text: qsTr("檢查項目:%1").arg(Backend.filterCheckName)
                font.pixelSize: Constants.sizeTiny
                color: Constants.primaryStrong
            }
            Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoCancel; size: 9; color: Constants.primaryStrong }
        }
        onClicked: Backend.clearCheckFilter()
    }
    // 這次有工具執行失敗:清單可能不完整,說原因與下一步
    readonly property var failedTools: (Backend.tools || []).filter(function (t) { return t.state === "failed" })
    AbstractButton {
        id: failChip
        objectName: "findingsToolFailure"
        visible: page.failedTools.length > 0
        anchors.left: checkChip.visible ? checkChip.right : title.right
        anchors.leftMargin: 12
        anchors.verticalCenter: title.verticalCenter
        height: 26
        leftPadding: 10
        rightPadding: 10
        hoverEnabled: true
        Accessible.role: Accessible.Button
        Accessible.name: failChipText.text
        ToolTip.visible: hovered
        ToolTip.text: qsTr("%1 執行失敗,這些工具的檢查沒有結果。點一下到「檢查項目」看原因;確認工具裝好之後再檢測一次。")
                      .arg(page.failedTools.map(function (t) { return t.label }).join(Constants.listSep))
        background: Rectangle {
            radius: 13
            color: failChip.hovered ? Constants.tint(Constants.high, 0.22) : Constants.tint(Constants.high, 0.12)
            border.width: failChip.visualFocus ? 2 : 0
            border.color: Constants.focus
        }
        contentItem: Row {
            spacing: 6
            Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoWarning; size: 11; color: Constants.high }
            Txt {
                id: failChipText
                anchors.verticalCenter: parent.verticalCenter
                text: Constants.plural(qsTr("%1 個工具失敗,清單可能不完整").arg(page.failedTools.length))
                font.pixelSize: Constants.sizeTiny
                color: Constants.high
            }
        }
        onClicked: Backend.setPage("checks")
    }

    // 數字怎麼算的
    AbstractButton {
        Accessible.role: Accessible.Button
        Accessible.name: qsTr("這些數字怎麼算的?")
        id: explainLink
        anchors.left: failChip.visible ? failChip.right : checkChip.visible ? checkChip.right : title.right
        anchors.leftMargin: 14
        anchors.verticalCenter: title.verticalCenter
        hoverEnabled: true
        // 右上的切換放不下時(日文、德文):先換成短的「怎麼算的?」,再不夠才用 … 收起來;滑過去看完整的字(R7-1)
        readonly property real room: topRight.x - 14 - x
        readonly property bool brief: explainMetrics.font.pixelSize > 0 && explainMetrics.advanceWidth(qsTr("這些數字怎麼算的?")) > room
        width: Math.max(0, Math.min(implicitWidth, room))
        visible: room > 24
        FontMetrics { id: explainMetrics; font.family: Constants.textFamily; font.pixelSize: Constants.sizeTiny }
        ToolTip.visible: hovered && (brief || explainText.truncated)
        ToolTip.delay: 400
        ToolTip.text: qsTr("這些數字怎麼算的?")
        contentItem: Txt {
            id: explainText
            text: explainLink.brief ? qsTr("怎麼算的?") : qsTr("這些數字怎麼算的?")
            elide: Text.ElideRight
            font.pixelSize: Constants.sizeTiny
            font.underline: explainLink.hovered
            color: Constants.primary
        }
        background: Item {}
        onClicked: strip.explain()
    }

    // 右上:顯示全部、未解決或已解決;清單或循環圖
    Row {
        id: topRight
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.verticalCenter: title.verticalCenter
        spacing: 12
        // 左邊(清單列出幾個、篩選的標籤、「怎麼算的?」的短字)要留的寬度;切換放不下時縮小
        readonly property real leftNeed: (failChip.visible ? failChip.x + failChip.width : checkChip.visible ? checkChip.x + checkChip.width
                                          : title.x + title.width) + 14 + (explainMetrics.font.pixelSize > 0 ? explainMetrics.advanceWidth(qsTr("怎麼算的?")) : 0) + 16
        // 只看某一個修改批次(從歷史頁點進來)
        AbstractButton {
            id: batchChip
            visible: Backend.batchFilter !== ""
            anchors.verticalCenter: parent.verticalCenter
            height: 30
            leftPadding: 12
            rightPadding: 10
            hoverEnabled: true
            Accessible.name: qsTr("取消只看這個批次")
            background: Rectangle { radius: 15; color: batchChip.hovered ? Constants.selected : Constants.primarySoft }
            contentItem: Row {
                spacing: 6
                Txt { anchors.verticalCenter: parent.verticalCenter; text: qsTr("批次 %1").arg(Backend.batchFilter); font.pixelSize: Constants.sizeTiny; color: Constants.primaryStrong }
                Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoCancel; size: 9; color: Constants.primaryStrong }
            }
            onClicked: Backend.clearBatchFilter()
        }
        Segmented {
            id: viewSwitch
            segmentWidth: 98
            maxWidth: page.width - page.side - topRight.leftNeed - modeSwitch.width - 12
                      - (batchChip.visible ? batchChip.width + 12 : 0)
            options: [{ "key": "", "label": qsTr("全部 %1").arg((Backend.loopCounts.total || 0) + (Backend.loopCounts.reference || 0)) },
                      { "key": "open", "label": qsTr("未解決 %1").arg(Backend.loopCounts.open || 0) },
                      { "key": "followup", "label": qsTr("需要延伸 %1").arg(Backend.loopCounts.followup || 0) },
                      { "key": "resolved", "label": qsTr("已解決 %1").arg(Backend.loopCounts.act || 0) },
                      { "key": "parked", "label": qsTr("已擱置 %1").arg(Backend.loopCounts.parked || 0) },
                      { "key": "reference", "label": qsTr("僅供參考 %1").arg(Backend.loopCounts.reference || 0) }]
            value: Backend.filterView
            onChosen: function(key) { Backend.setView(key) }
        }
        Segmented {
            id: modeSwitch
            segmentWidth: 84
            options: [{ "key": "list", "label": qsTr("清單") }, { "key": "progress", "label": qsTr("進程圖") },
                      { "key": "orbit", "label": qsTr("狀態圖") }]
            value: Backend.findingsMode
            onChosen: function(key) { Backend.setFindingsMode(key) }
        }
    }

    WorkflowStrip {
        id: strip
        x: page.side
        width: parent.width - page.side * 2
        height: implicitHeight
        anchors.top: title.bottom
        anchors.topMargin: 16
    }

    FilterBar {
        id: filterBar
        x: page.side
        width: parent.width - page.side * 2
        anchors.top: strip.bottom
        anchors.topMargin: 14
    }

    Rectangle {
        id: listFrame
        x: page.side
        anchors.top: filterBar.bottom
        anchors.topMargin: 14
        anchors.bottom: parent.bottom
        anchors.bottomMargin: page.side
        width: Backend.findingsMode === "progress" ? parent.width - page.side * 2
             : Backend.findingsMode === "orbit" ? Math.max(560, parent.width * 0.56)
                                                : Math.max(420, Math.min(520, parent.width * 0.38))
        Behavior on width {
            NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel
                              easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.travelCurve }
        }
        color: Constants.card
        radius: Constants.cardRadius
        clip: true

        PdcaOrbit {
            anchors.fill: parent
            visible: Backend.findingsMode === "orbit"
        }
        Loader {
            anchors.fill: parent
            active: Backend.findingsMode === "progress"
            visible: active
            source: "ProgressChart.qml"
        }

        ListView {
            id: findingList
            visible: Backend.findingsMode === "list"
            anchors.fill: parent
            anchors.margins: 1
            anchors.topMargin: 8
            anchors.bottomMargin: 8
            clip: true
            model: Backend.findings
            currentIndex: Backend.selectedIndex
            highlightFollowsCurrentItem: false
            keyNavigationEnabled: false
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            delegate: FindingRow {}
            focus: true
            Keys.onDownPressed: Backend.selectFinding(Math.min(count - 1, Backend.selectedIndex + 1))
            Keys.onUpPressed: Backend.selectFinding(Math.max(0, Backend.selectedIndex - 1))
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
        }

        // 三種狀態:正在載入(開專案中)、沒有符合的問題(可以清除篩選)、這次有工具失敗(清單可能不完整,見上方)
        Column {
            objectName: "findingsEmpty"
            anchors.centerIn: parent
            width: Math.min(parent.width - 32, 360)
            spacing: 12
            visible: findingList.count === 0 && findingList.visible
            Row {
                visible: Backend.opening !== ""
                anchors.horizontalCenter: parent.horizontalCenter
                spacing: 8
                Spinner { width: 16; height: 16; anchors.verticalCenter: parent.verticalCenter }
                Txt { anchors.verticalCenter: parent.verticalCenter; muted: true; text: qsTr("正在載入問題…") }
            }
            Txt {
                visible: Backend.opening === ""
                width: parent.width
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                muted: true
                text: qsTr("這個篩選條件下沒有問題。")
            }
            ActionButton {
                visible: Backend.opening === "" && (Backend.filterSeverity !== "" || Backend.filterCheck !== ""
                                                    || Backend.filterText !== "" || Backend.filterStatus !== "")
                anchors.horizontalCenter: parent.horizontalCenter
                glyph: Constants.icoClearSelection
                text: qsTr("清除篩選")
                onClicked: { Backend.clearCheckFilter(); Backend.setFilter("", "", "", "") }
            }
        }
    }

    FindingDetail {
        visible: Backend.findingsMode !== "progress"
        anchors.left: listFrame.right
        anchors.leftMargin: Constants.gutter
        anchors.right: parent.right
        anchors.rightMargin: page.side
        anchors.top: listFrame.top
        anchors.bottom: listFrame.bottom
    }
}
