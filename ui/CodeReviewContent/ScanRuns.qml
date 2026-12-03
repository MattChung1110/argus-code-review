import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 每一次執行:每按一次「開始檢測」就有一筆,不管成功、失敗、取消,或程式被關掉而中斷。
// 記下檢測方式、範圍(全專案或哪些模組)、檢查了幾個檔案、花多久、結果;失敗的可以展開看出錯的步驟與呼叫堆疊。
Card {
    id: runs
    title: qsTr("每一次執行")
    note: Constants.plural(qsTr("%1 次,其中失敗 %2 次").arg(Backend.scanRuns.length)
              .arg(Backend.scanRuns.filter(function (r) { return r.outcome === "failed" || r.outcome === "interrupted" }).length))

    property int expanded: -1

    function tone(outcome) {
        if (outcome === "succeeded")
            return Constants.ok
        if (outcome === "partial" || outcome === "cancelled")
            return Constants.medium
        if (outcome === "running")
            return Constants.primary
        return Constants.critical
    }

    Txt {
        visible: Backend.scanRuns.length === 0
        width: parent.width
        wrapMode: Text.WordWrap
        muted: true
        lineHeight: 1.45
        text: qsTr("還沒有紀錄。之後每按一次「開始檢測」,這裡都會記下結果;失敗時可以展開看出錯的地方。")
    }

    ListView {
        id: list
        anchors.fill: parent
        clip: true
        spacing: 8
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        // 鍵盤:Tab 移到這裡,上下鍵、PageUp/PageDown、Home/End 捲動
        objectName: "scanRunsList"
        activeFocusOnTab: true
        Accessible.role: Accessible.List
        Accessible.name: qsTr("每一次執行")
        Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, list) }
        ScrollFocus { area: list }
        model: Backend.scanRuns

        delegate: Rectangle {
            id: row
            required property var modelData
            readonly property bool open: runs.expanded === modelData.id
            readonly property bool hasDetail: (modelData.error || "") !== "" || (modelData.detail || "") !== ""
            width: list.width - 12
            height: column.height + 24
            radius: Constants.radius
            color: Constants.raised

            Column {
                id: column
                x: 16; y: 12
                width: parent.width - 32
                spacing: 6

                Item {
                    width: parent.width
                    height: 26
                    Rectangle {
                        id: badge
                        anchors.verticalCenter: parent.verticalCenter
                        width: badgeText.implicitWidth + 18
                        height: 24
                        radius: 12
                        color: Constants.tint(runs.tone(row.modelData.outcome), 0.16)
                        Txt {
                            id: badgeText
                            anchors.centerIn: parent
                            text: Constants.tx(row.modelData.outcomeLabel)
                            color: runs.tone(row.modelData.outcome)
                            font.pixelSize: Constants.sizeTiny
                            font.weight: Font.Bold
                        }
                    }
                    Txt {
                        id: when
                        anchors.left: badge.right
                        anchors.leftMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        text: row.modelData.startedText
                        font.weight: Font.Bold
                    }
                    Txt {
                        anchors.left: when.right
                        anchors.leftMargin: 12
                        anchors.right: actions.left
                        anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        elide: Text.ElideRight
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                        text: Constants.tx(row.modelData.modeLabel) + qsTr("檢測,") + row.modelData.scopeText
                              + Constants.plural(qsTr(",%1 個檔案").arg(row.modelData.files))
                              + (row.modelData.duration !== "" ? qsTr(",花了 %1").arg(row.modelData.duration) : "")
                    }
                    Row {
                        id: actions
                        anchors.right: parent.right
                        anchors.verticalCenter: parent.verticalCenter
                        spacing: 8
                        ActionButton {
                            glyph: row.open ? Constants.icoChevronUp : Constants.icoChevronDown
                            visible: row.hasDetail
                            text: row.open ? qsTr("收起") : qsTr("看細節")
                            onClicked: runs.expanded = row.open ? -1 : row.modelData.id
                        }
                        ActionButton {
                            visible: row.hasDetail
                            glyph: Constants.icoCopy
                            text: qsTr("複製")
                            onClicked: Backend.copyRunDetail(row.modelData.id)
                        }
                    }
                }
                Txt {
                    width: parent.width
                    visible: row.modelData.scope === "modules" && row.modelData.moduleText !== ""
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeTiny
                    color: Constants.inkMuted
                    text: qsTr("檢測的模組:") + row.modelData.moduleText
                }
                Txt {
                    width: parent.width
                    visible: (row.modelData.error || "") !== ""
                    wrapMode: Text.WordWrap
                    font.pixelSize: Constants.sizeSmall
                    color: row.modelData.outcome === "failed" || row.modelData.outcome === "interrupted" ? Constants.critical : Constants.inkMuted
                    text: ((row.modelData.stage || "") !== "" ? qsTr("停在「%1」:").arg(row.modelData.stage) : "") + row.modelData.error
                }
                Rectangle {
                    width: parent.width
                    visible: row.open && (row.modelData.detail || "") !== ""
                    height: visible ? Math.min(320, detailText.implicitHeight + 20) : 0
                    radius: Constants.radius
                    color: Constants.codeBg
                    clip: true
                    Flickable {
                        anchors.fill: parent
                        anchors.margins: 10
                        contentHeight: detailText.implicitHeight
                        boundsBehavior: Flickable.StopAtBounds
                        ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                        Txt {
                            id: detailText
                            width: parent.width - 14
                            text: row.open ? row.modelData.detail : ""
                            wrapMode: Text.WrapAnywhere
                            color: Constants.codeInk
                            font.family: Constants.codeFamily
                            font.pixelSize: Constants.sizeTiny
                        }
                    }
                }
            }
        }
    }
}
