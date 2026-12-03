import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 這次檢測有檔案的檢查出錯:圖可能少了那些檔案。說原因,點一下到「歷史 → 每一次執行」看是哪些檔案、出了什麼錯。
AbstractButton {
    id: notice

    readonly property var problems: Backend.analysisProblems || ({ "count": 0, "files": [], "checks": [] })

    objectName: "analysisNotice"
    visible: (problems.count || 0) > 0
    height: 26
    leftPadding: 10
    rightPadding: 10
    hoverEnabled: true
    Accessible.role: Accessible.Button
    Accessible.name: label.text
    ToolTip.visible: hovered
    ToolTip.delay: 300
    ToolTip.text: qsTr("這些檔案的檢查出錯,圖上可能少了它們的關係:%1。點一下到「歷史 → 每一次執行」看原因;修好之後再檢測一次。")
                  .arg((problems.files || []).join(Constants.listSep))
    background: Rectangle {
        radius: 13
        color: notice.hovered ? Constants.alpha(Constants.high, 0.22) : Constants.alpha(Constants.high, 0.12)
        border.width: notice.visualFocus ? 2 : 0
        border.color: Constants.focus
    }
    contentItem: Row {
        spacing: 6
        Icon { anchors.verticalCenter: parent.verticalCenter; glyph: Constants.icoWarning; size: 11; color: Constants.high }
        Txt {
            id: label
            anchors.verticalCenter: parent.verticalCenter
            text: Constants.plural(qsTr("%1 個檔案的檢查出錯,圖可能不完整").arg(notice.problems.count || 0))
            font.pixelSize: Constants.sizeTiny
            color: Constants.high
        }
    }
    onClicked: Backend.setPage("history")
}
