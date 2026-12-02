import QtQuick
import QtQuick.Controls
import CodeReview
import CodeReviewBackend

// 命令面板(Ctrl+K):打字找頁面、動作、專案、這個專案的問題與檔案,上下鍵選,Enter 前往,Esc 關閉。
// 頁面與動作的清單在這裡(要翻譯);專案、問題、檔案由後端搜尋(Backend.paletteSearch)。
Popup {
    id: palette

    signal helpRequested()

    readonly property var pages: [
        { "page": "launch", "label": qsTr("檢測台"), "glyph": Constants.icoTabLaunch },
        { "page": "overview", "label": qsTr("總覽"), "glyph": Constants.icoTabOverview },
        { "page": "features", "label": qsTr("功能地圖"), "glyph": Constants.icoSearch },
        { "page": "findings", "label": qsTr("問題"), "glyph": Constants.icoTabFindings },
        { "page": "checks", "label": qsTr("檢查項目"), "glyph": Constants.icoTabChecks },
        { "page": "architecture", "label": qsTr("架構圖"), "glyph": Constants.icoTabArchitecture },
        { "page": "dataflow", "label": qsTr("資料流"), "glyph": Constants.icoTabDataflow },
        { "page": "database", "label": qsTr("資料庫"), "glyph": Constants.icoTabDatabase },
        { "page": "trial", "label": qsTr("測試"), "glyph": Constants.icoTabTrial },
        { "page": "trust", "label": qsTr("可信度"), "glyph": Constants.icoTabTrust },
        { "page": "ask", "label": qsTr("問答"), "glyph": Constants.icoTabAsk },
        { "page": "history", "label": qsTr("歷史"), "glyph": Constants.icoTabHistory },
        { "page": "usage", "label": qsTr("費用"), "glyph": Constants.icoTabUsage },
        { "page": "project-settings", "label": qsTr("專案設定"), "glyph": Constants.icoTabProject }
    ]
    readonly property var actions: [
        { "action": "projects", "label": qsTr("所有專案"), "glyph": Constants.icoFolder },
        { "action": "settings", "label": qsTr("設定"), "glyph": Constants.icoSettings },
        { "action": "add", "label": qsTr("新增專案(選資料夾)"), "glyph": Constants.icoAdd },
        { "action": "sidebar", "label": qsTr("收起或展開側欄"), "glyph": Constants.icoLines },
        { "action": "help", "label": qsTr("這份快捷鍵清單"), "glyph": Constants.icoKeyboard },
        { "action": "summary", "label": qsTr("複製 Markdown 摘要"), "glyph": Constants.icoCopy, "results": true },
        { "action": "weekly", "label": qsTr("複製這一週的週報"), "glyph": Constants.icoCopy, "results": true }
    ]
    property var results: []

    function matches(label, words) {
        var hay = label.toLowerCase()
        for (var i = 0; i < words.length; i++)
            if (hay.indexOf(words[i]) < 0)
                return false
        return true
    }
    function refresh() {
        var text = query.text.trim()
        var words = text.toLowerCase().split(/\s+/).filter(function (w) { return w !== "" })
        var out = []
        if (Backend.hasProject)
            palette.pages.forEach(function (p) {
                if (matches(p.label, words))
                    out.push({ "kind": "page", "label": p.label, "detail": qsTr("頁面"), "key": p.page, "glyph": p.glyph, "severity": "" })
            })
        palette.actions.forEach(function (a) {
            if (a.results && !Backend.hasResults)            // 要有檢測結果才有意義的動作
                return
            if (matches(a.label, words))
                out.push({ "kind": "action", "label": a.label, "detail": qsTr("動作"), "key": a.action, "glyph": a.glyph, "severity": "" })
        })
        if (words.length > 0) {
            var found = Backend.paletteSearch(text) || []
            for (var i = 0; i < found.length; i++) {
                var f = found[i]
                out.push({ "kind": f.kind, "label": f.label, "detail": f.detail, "key": f.key, "severity": f.severity,
                           "glyph": f.kind === "project" ? Constants.icoFolder : f.kind === "finding" ? Constants.icoTabFindings
                                                                                   : Constants.icoCode })
            }
        }
        results = out
        list.currentIndex = out.length > 0 ? 0 : -1
    }
    function run(item) {
        if (!item)
            return
        close()
        if (item.kind === "page")
            Backend.setPage(item.key)
        else if (item.kind === "project")
            Backend.openProjectSmooth(item.key)
        else if (item.kind === "finding")
            Backend.showFinding(item.key)
        else if (item.kind === "file")
            Backend.showFile(item.key)
        else if (item.key === "projects")
            Backend.setPage("projects")
        else if (item.key === "settings")
            Backend.setPage("settings")
        else if (item.key === "add")
            Backend.addProject()
        else if (item.key === "sidebar")
            Backend.setSidebarCollapsed(!Backend.sidebarCollapsed)
        else if (item.key === "help")
            palette.helpRequested()
        else if (item.key === "summary")
            Backend.copyMarkdownSummary()
        else if (item.key === "weekly")
            Backend.copyWeeklyReport()
    }

    parent: Overlay.overlay
    x: parent ? Math.round((parent.width - width) / 2) : 0
    y: 90
    width: Math.min(620, parent ? parent.width - 80 : 620)
    modal: true
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    padding: 14
    onOpened: { query.text = ""; refresh(); query.forceActiveFocus() }

    background: Rectangle {
        radius: Constants.cardRadius
        color: Constants.card
        border.width: 1
        border.color: Constants.line
    }
    contentItem: Column {
        spacing: 10
        Field {
            id: query
            objectName: "paletteQuery"
            width: parent.width
            placeholderText: qsTr("找頁面、動作、專案、問題或檔案…")
            Accessible.name: qsTr("命令面板")
            onTextChanged: searchDelay.restart()
            Keys.onDownPressed: list.currentIndex = Math.min(list.count - 1, list.currentIndex + 1)
            Keys.onUpPressed: list.currentIndex = Math.max(0, list.currentIndex - 1)
            Keys.onReturnPressed: palette.run(palette.results[list.currentIndex])
            Keys.onEnterPressed: palette.run(palette.results[list.currentIndex])
        }
        Timer { id: searchDelay; interval: 120; onTriggered: palette.refresh() }
        Txt {
            visible: list.count === 0
            width: parent.width
            muted: true
            wrapMode: Text.WordWrap
            text: qsTr("沒有符合「%1」的頁面、動作、專案、問題或檔案。換個字試試,或只打檔名的一部分。").arg(query.text.trim())
        }
        ListView {
            id: list
            objectName: "paletteList"
            width: parent.width
            height: Math.min(contentHeight, 380)
            clip: true
            model: palette.results
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            onCurrentIndexChanged: positionViewAtIndex(currentIndex, ListView.Contain)
            delegate: AbstractButton {
                id: entry
                required property var modelData
                required property int index
                width: ListView.view.width
                height: 40
                hoverEnabled: true
                focusPolicy: Qt.NoFocus                 // 焦點留在輸入框:邊打字邊用上下鍵選
                Accessible.role: Accessible.ListItem
                Accessible.name: modelData.label
                onClicked: palette.run(modelData)
                background: Rectangle {
                    radius: Constants.radius
                    color: entry.ListView.isCurrentItem ? Constants.selected : entry.hovered ? Constants.hover : "transparent"
                }
                contentItem: Row {
                    leftPadding: 10
                    spacing: 10
                    Icon {
                        anchors.verticalCenter: parent.verticalCenter
                        glyph: entry.modelData.glyph
                        size: 14
                        color: entry.modelData.severity !== "" ? Constants.severityColor(entry.modelData.severity) : Constants.inkMuted
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, entry.width * 0.55)
                        elide: Text.ElideRight
                        text: entry.modelData.label
                    }
                    Txt {
                        anchors.verticalCenter: parent.verticalCenter
                        width: entry.width * 0.4 - 40
                        elide: Text.ElideMiddle
                        muted: true
                        font.pixelSize: Constants.sizeSmall
                        text: entry.modelData.detail
                    }
                }
            }
        }
        Txt {
            muted: true
            font.pixelSize: Constants.sizeTiny
            text: qsTr("上下鍵選擇,Enter 前往,Esc 關閉")
        }
    }
}
