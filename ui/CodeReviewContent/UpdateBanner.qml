import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 有新版本時,畫面右下角的提示(啟動後背景檢查 GitHub Releases 發現的;一天最多查一次)。
// 「下載」打開這台電腦該下載的檔案;「略過這個版本」之後這一版不再提示;× 這次先不要。不會自動下載或安裝。
Rectangle {
    id: banner
    objectName: "updateBanner"
    readonly property bool shown: (Backend.updateOffer.state || "") === "newer"

    anchors.right: parent ? parent.right : undefined
    anchors.rightMargin: 24
    y: parent ? parent.height - (shown ? height + 24 : -8) : 0
    width: Math.min(Math.max(buttons.implicitWidth, 380) + 40, parent ? parent.width - 48 : 520)
    height: column.implicitHeight + 28
    radius: 12
    color: Constants.raised
    border.color: Constants.primary
    border.width: 1
    opacity: shown ? 1 : 0
    visible: opacity > 0
    Accessible.role: Accessible.AlertMessage
    Accessible.name: title.text

    Behavior on y { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.travel; easing.type: Easing.BezierSpline; easing.bezierCurve: Constants.arriveCurve } }
    Behavior on opacity { NumberAnimation { duration: Backend.reduceMotion ? 0 : Constants.quick } }

    Column {
        id: column
        x: 20
        y: 14
        spacing: 10
        Row {
            spacing: 8
            Icon { glyph: Constants.icoCloud; size: 16; color: Constants.primary; anchors.verticalCenter: parent.verticalCenter }
            Txt {
                id: title
                text: qsTr("有新版本 %1").arg(Backend.updateOffer.version || "")
                font.weight: Font.Bold
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Txt {
            width: banner.width - 40
            wrapMode: Text.WordWrap
            muted: true
            font.pixelSize: Constants.sizeSmall
            text: qsTr("目前是 %1。下載安裝新版之後,檢測紀錄與設定都會保留。").arg(Backend.versionInfo.version || "")
        }
        Row {
            id: buttons
            spacing: 8
            ActionButton {
                objectName: "downloadUpdate"
                glyph: Constants.icoCloud
                text: qsTr("下載")
                onClicked: Backend.openUpdate()
            }
            ActionButton {
                objectName: "skipUpdate"
                glyph: Constants.icoWontFix
                primary: false
                text: qsTr("略過這個版本")
                onClicked: Backend.skipUpdate()
            }
            ActionButton {
                objectName: "dismissUpdate"
                glyph: Constants.icoCancel
                primary: false
                text: qsTr("稍後")
                onClicked: Backend.dismissUpdate()
            }
        }
    }
}
