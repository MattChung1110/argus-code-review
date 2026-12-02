import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 問題清單的一列。左側色條代表嚴重度;已標記或低信心的問題變淡。
ItemDelegate {
    id: row

    required property int index
    required property string fingerprint
    required property string severity
    required property string severityLabel
    required property string title
    required property string location
    required property string symbol
    required property string sourceLabel
    required property string status
    required property string statusLabel
    required property string markLabel
    required property bool counted
    required property string phase
    required property string phaseLabel
    required property string resolutionLabel
    required property string waiting
    required property int round
    required property bool gone
    required property bool followup
    required property bool reference
    required property bool parked

    readonly property bool current: Backend.selectedIndex === index

    width: ListView.view ? ListView.view.width : 440
    height: 72
    padding: 0
    hoverEnabled: true

    // 右鍵:這一列常用的動作,不用先點開右邊的詳細內容。鍵盤:選到這一列時按選單鍵或 Shift+F10
    TapHandler {
        acceptedButtons: Qt.RightButton
        onTapped: {
            Backend.selectFinding(row.index)
            rowMenu.popup()
        }
    }
    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_Menu || (event.key === Qt.Key_F10 && (event.modifiers & Qt.ShiftModifier))) {
            Backend.selectFinding(row.index)
            rowMenu.popup(row, 24, row.height / 2)
            event.accepted = true
        }
    }
    ActionMenu {
        id: rowMenu
        objectName: "findingRowMenu"
        items: [
            { "text": qsTr("複製位置"), "glyph": Constants.icoCopy, "action": function() { Backend.copySelectedLocation() } },
            { "text": qsTr("開啟檔案"), "glyph": Constants.icoOpen, "action": function() { Backend.openSelectedFile() } },
            { "text": qsTr("用模擬資料測"), "glyph": Constants.icoRunTrial, "action": function() { Backend.trialSelectedFinding() } },
            { "text": qsTr("複製給 AI 代理的修改指令"), "glyph": Constants.icoCode, "action": function() { Backend.copyFixPrompt() } }
        ]
    }

    background: Rectangle {
        color: row.current ? Constants.raised : row.hovered ? Constants.tint(Constants.ink, 0.04) : "transparent"

        Rectangle {
            width: 4
            height: parent.height
            color: Constants.severityColor(row.severity)
            opacity: row.counted ? 1 : 0.4
        }
        Rectangle {
            anchors.bottom: parent.bottom
            width: parent.width
            height: 1
            color: Constants.line
        }
        Rectangle {
            anchors.fill: parent
            color: "transparent"
            border.width: row.visualFocus ? 2 : 0
            border.color: Constants.focus
        }
    }

    contentItem: Item {
        opacity: row.counted ? 1 : 0.55

        Rectangle {
            id: level
            x: 16
            y: 13
            width: Math.max(34, levelText.implicitWidth + 12); height: 22; radius: 6
            color: Constants.tint(Constants.severityColor(row.severity), 0.16)
            Txt {
                id: levelText
                anchors.centerIn: parent
                text: Constants.tx(row.severityLabel)
                font.pixelSize: Constants.sizeTiny
                font.weight: Font.Bold
                color: Constants.severityColor(row.severity)
            }
        }
        Txt {
            anchors.left: level.right
            anchors.leftMargin: 12
            anchors.right: parent.right
            anchors.rightMargin: 14
            y: 12
            text: row.title
            elide: Text.ElideRight
            font.weight: row.current ? Font.DemiBold : Font.Normal
            font.strikeout: row.gone
        }
        FileLocation {
            id: where
            anchors.left: level.right
            anchors.leftMargin: 12
            y: 41
            width: Math.max(40, Math.min(implicitWidth, tagRow.x - x - 10))       // 不壓到右邊的標籤(英文標籤比較長)
            height: implicitHeight
            text: row.location                                                   // 放不下時只省略資料夾,檔名一定看得到
        }
        Row {
            id: tagRow
            anchors.right: parent.right
            anchors.rightMargin: 14
            anchors.verticalCenter: where.verticalCenter
            spacing: 6

            // 修改流程的狀態:待處理、修改中、等重新檢測、需要延伸、已解決
            Rectangle {
                readonly property color tone: row.reference || row.parked ? Constants.inkFaint
                                            : row.followup ? Constants.phaseFollow : Constants.phaseColor(row.phase)
                width: phaseTag.implicitWidth + 12
                height: 18
                radius: 9
                color: Constants.tint(tone, 0.14)
                border.width: 1
                border.color: Constants.tint(tone, 0.35)
                Txt {
                    id: phaseTag
                    anchors.centerIn: parent
                    text: row.phase === "act" ? qsTr("已解決 · %1").arg(Constants.tx(row.resolutionLabel) || qsTr("已修好"))
                                                : Constants.tx(row.waiting || row.phaseLabel)
                          + (row.round > 0 && row.phase !== "act" ? qsTr(" · 第%1輪").arg(row.round) : "")
                    font.pixelSize: 11
                    color: parent.tone
                }
            }
            Txt { text: Constants.tx(row.sourceLabel); muted: true; font.pixelSize: Constants.sizeTiny }
            Rectangle {
                visible: !row.gone && row.markLabel === ""
                readonly property color tone: row.markLabel !== "" ? Constants.inkMuted
                                            : row.status === "new" ? Constants.high
                                            : row.status === "reappeared" ? Constants.critical : Constants.inkFaint
                width: tag.implicitWidth + 12
                height: 18
                radius: 9
                color: Constants.tint(tone, 0.16)
                Txt {
                    id: tag
                    anchors.centerIn: parent
                    text: Constants.tx(row.markLabel || row.statusLabel)
                    font.pixelSize: 11
                    color: parent.tone
                }
            }
        }
    }

    onClicked: Backend.selectFinding(index)
}
