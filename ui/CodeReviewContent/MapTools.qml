import QtQuick
import QtQuick.Controls
import CodeReview

// 平面圖的工具列:搜尋(按 Enter 跳過去)、縮小、回到 100%、放大、符合畫面。
// 架構 2D 與資料庫平面圖共用(R7-1,第 37 代):圖自己管縮放,這裡只送出要求。
//   compact:畫面窄時搜尋框短一點、「符合畫面」只留圖示(滑過有說明)
Row {
    id: tools

    property real zoom: 1
    property bool compact: false
    property string placeholder: qsTr("搜尋檔案,按 Enter 跳過去")
    readonly property alias query: search.text
    signal zoomRequested(real value)
    signal fitRequested()
    signal jumpRequested()

    spacing: 8

    Field {
        id: search
        objectName: "mapSearch"
        width: tools.compact ? 150 : 190
        implicitHeight: 34
        placeholderText: tools.placeholder
        Accessible.name: tools.placeholder
        onAccepted: tools.jumpRequested()
    }
    ActionButton {
        objectName: "mapZoomOut"
        glyph: Constants.icoZoomOut
        implicitHeight: 34
        Accessible.name: qsTr("縮小")
        ToolTip.visible: hovered
        ToolTip.delay: 500
        ToolTip.text: qsTr("縮小")
        onClicked: tools.zoomRequested(tools.zoom / 1.2)
    }
    ActionButton {
        objectName: "mapZoomReset"
        glyph: Constants.icoZoom
        implicitHeight: 34
        text: Math.round(tools.zoom * 100) + "%"
        ToolTip.visible: hovered
        ToolTip.delay: 500
        ToolTip.text: qsTr("回到 100%")
        onClicked: tools.zoomRequested(1)
    }
    ActionButton {
        objectName: "mapZoomIn"
        glyph: Constants.icoZoomIn
        implicitHeight: 34
        Accessible.name: qsTr("放大")
        ToolTip.visible: hovered
        ToolTip.delay: 500
        ToolTip.text: qsTr("放大")
        onClicked: tools.zoomRequested(tools.zoom * 1.2)
    }
    ActionButton {
        objectName: "mapFit"
        glyph: Constants.icoFit
        implicitHeight: 34
        text: tools.compact ? "" : qsTr("符合畫面")
        Accessible.name: qsTr("符合畫面")
        ToolTip.visible: tools.compact && hovered
        ToolTip.delay: 500
        ToolTip.text: qsTr("符合畫面")
        onClicked: tools.fitRequested()
    }
}
