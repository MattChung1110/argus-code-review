import QtQuick
import CodeReview
import CodeReviewBackend

// 全程式的快捷鍵(按 F1 或 Ctrl+/ 看清單)。
// 同一組按鍵同時有兩個啟用的 Shortcut 時,Qt 兩個都不會觸發,所以頁面自己的快捷鍵(例如檢測台的 Ctrl+F)留在頁面裡,這裡不重複。
Item {
    id: keys

    // 專案的頁籤,順序和頁首一樣;Ctrl+1 到 Ctrl+9 依序跳過去
    readonly property var tabs: ["launch", "overview", "features", "findings", "checks", "architecture", "dataflow", "database",
                                 "trial", "trust", "ask", "history", "usage", "project-settings"]
    signal helpRequested()
    signal paletteRequested()

    function go(index) {
        if (Backend.hasProject && index >= 0 && index < tabs.length)
            Backend.setPage(tabs[index])
    }
    function step(delta) {
        if (!Backend.hasProject)
            return
        var at = tabs.indexOf(Backend.page)
        Backend.setPage(tabs[at < 0 ? 0 : (at + delta + tabs.length) % tabs.length])
    }

    Shortcut { sequence: "Ctrl+1"; onActivated: keys.go(0) }
    Shortcut { sequence: "Ctrl+2"; onActivated: keys.go(1) }
    Shortcut { sequence: "Ctrl+3"; onActivated: keys.go(2) }
    Shortcut { sequence: "Ctrl+4"; onActivated: keys.go(3) }
    Shortcut { sequence: "Ctrl+5"; onActivated: keys.go(4) }
    Shortcut { sequence: "Ctrl+6"; onActivated: keys.go(5) }
    Shortcut { sequence: "Ctrl+7"; onActivated: keys.go(6) }
    Shortcut { sequence: "Ctrl+8"; onActivated: keys.go(7) }
    Shortcut { sequence: "Ctrl+9"; onActivated: keys.go(8) }
    Shortcut { sequence: "Ctrl+Tab"; onActivated: keys.step(1) }
    Shortcut { sequences: ["Ctrl+Shift+Tab", "Ctrl+Backtab"]; onActivated: keys.step(-1) }
    Shortcut { sequence: "Ctrl+,"; onActivated: Backend.setPage("settings") }
    Shortcut { sequence: "Ctrl+Shift+A"; onActivated: Backend.setPage("projects") }
    Shortcut { sequence: "Ctrl+B"; onActivated: Backend.setSidebarCollapsed(!Backend.sidebarCollapsed) }
    Shortcut { sequence: "Ctrl+O"; onActivated: Backend.addProject() }
    Shortcut { sequences: ["F1", "Ctrl+/"]; onActivated: keys.helpRequested() }
    Shortcut { sequences: ["Ctrl+K", "Ctrl+P"]; onActivated: keys.paletteRequested() }
    // 復原:在檢測台復原範圍選取,其他頁復原上一次的標記。輸入框有焦點時 Ctrl+Z 留給輸入框自己(復原打的字)
    readonly property bool undoScope: Backend.page === "launch" && Backend.canUndoScope
    Shortcut {
        sequences: [StandardKey.Undo]
        enabled: keys.undoScope || Backend.canUndo
        onActivated: keys.undoScope ? Backend.undoScopeSelection() : Backend.undoMark()
    }
}
