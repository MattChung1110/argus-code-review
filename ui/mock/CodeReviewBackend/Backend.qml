pragma Singleton
import QtQuick

// 只在 Qt Design Studio 預覽時使用的假 Backend。
// 屬性與函式名稱必須和 src/codereview/desktop/backend.py 的 Backend 一致。
// 想預覽其他畫面時,改這兩個值:
//   state: "empty" | "scanning" | "results" | "error"
//   page:  "projects" | "checks" | "project-settings" | "overview" | "findings" | "architecture" | "dataflow" | "database" | "ask" | "history" | "settings" | "process"
QtObject {
    id: mock

    signal changed()
    signal filterChanged()
    signal selectionChanged()
    signal scanFinished()

    property string state: "results"
    property string page: "overview"
    property bool hasResults: state !== "empty"

    property string projectPath: "C:\\Projects\\OrderService"
    property string projectName: "OrderService"
    property string stage: "AI 審查 3/12:app/db.py"
    property int stageIndex: 5
    property real stagePercent: 0.38
    property var stages: ["探索檔案", "解析程式", "建立架構圖", "規則引擎檢測", "資料流與資料庫分析", "AI 審查", "比較差異", "儲存結果"]
    property string scanMode: "standard"
    property string errorText: "NotADirectoryError: 找不到資料夾:C:\\Projects\\Missing"
    property string notice: ""
    property bool reduceMotion: false
    property var recentProjects: [
        { "root_path": "C:\\Projects\\OrderService", "name": "OrderService", "last_scan_id": 12 },
        { "root_path": "C:\\Projects\\Billing", "name": "Billing", "last_scan_id": 9 }
    ]

    property bool previewBusy: false
    property int previewFiles: 48
    property int previewLines: 6210

    property int scanId: 12
    property real healthScore: 72.5
    property int fileCount: 48
    property int lineCount: 6210
    property string finishedAt: "2026-11-22 21:40"
    property string scanModeUsed: "standard"
    property bool readonlyOk: true
    property var changedFiles: []
    property var scopeChanges: [{ "path": "app/db.py", "state": "changed", "label": "改過" }, { "path": "app/api/new.py", "state": "added", "label": "新增" }, { "path": "app/views.py", "state": "related", "label": "匯入了異動的檔案" }]
    property real aiCost: 0.42
    property int aiTokens: 86400
    property bool hasDiff: true
    property var diffSummary: { "new": 3, "persisting": 20, "reappeared": 1, "fixed": 4 }
    property var fixedList: [
        { "ruleId": "B608", "title": "以字串組合 SQL", "location": "app/report.py:41", "severity": "high" },
        { "ruleId": "E722", "title": "E722:Do not use bare `except`", "location": "app/mail.py:18", "severity": "medium" }
    ]
    property var severityCounts: { "critical": 1, "high": 4, "medium": 9, "low": 14 }
    property int countedTotal: 28
    property var categoryStats: [
        { "key": "security", "label": "資安", "count": 9, "ratio": 1.0 },
        { "key": "error-handling", "label": "錯誤處理", "count": 7, "ratio": 0.78 },
        { "key": "bug", "label": "程式錯誤", "count": 6, "ratio": 0.67 },
        { "key": "maintainability", "label": "可維護性", "count": 4, "ratio": 0.44 },
        { "key": "architecture", "label": "架構", "count": 2, "ratio": 0.22 }
    ]
    property var topFiles: [
        { "path": "app/db.py", "score": 21.5, "count": 6, "severity": "critical", "ratio": 1.0 },
        { "path": "app/service.py", "score": 14.0, "count": 5, "severity": "high", "ratio": 0.65 },
        { "path": "app/api/orders.py", "score": 9.0, "count": 4, "severity": "high", "ratio": 0.42 },
        { "path": "app/util.py", "score": 3.5, "count": 4, "severity": "medium", "ratio": 0.16 }
    ]
    property var priorityList: [
        { "fingerprint": "a1", "severity": "critical", "severityLabel": "嚴重", "title": "以字串組合 SQL,可能遭 SQL 注入", "location": "app/db.py:6", "statusLabel": "新增" },
        { "fingerprint": "a2", "severity": "high", "severityLabel": "高", "title": "例外被吞掉,呼叫端拿到 None", "location": "app/service.py:7", "statusLabel": "還沒處理" },
        { "fingerprint": "a5", "severity": "high", "severityLabel": "高", "title": "訂單金額沒有檢查負數", "location": "app/api/orders.py:52", "statusLabel": "新增" }
    ]
    property var history: [
        { "id": 8, "mode": "standard", "finishedAt": "2026-11-01 10:02", "score": 58.0, "grade": "D", "open": 30, "marked": 4, "reference": 6, "latest": false, "count": 41, "current": false, "version": 1, "newCount": 0, "fixedCount": 0, "first": true, "modeLabel": "標準" },
        { "id": 9, "mode": "standard", "finishedAt": "2026-11-08 09:47", "score": 63.5, "grade": "C", "open": 27, "marked": 4, "reference": 6, "latest": false, "count": 37, "current": false, "version": 2, "newCount": 2, "fixedCount": 6, "first": false, "modeLabel": "標準" },
        { "id": 10, "mode": "quick", "finishedAt": "2026-11-15 10:11", "score": 61.0, "grade": "C", "open": 29, "marked": 4, "reference": 6, "latest": false, "count": 39, "current": false, "version": 3, "newCount": 5, "fixedCount": 3, "first": false, "modeLabel": "快速" },
        { "id": 11, "mode": "standard", "finishedAt": "2026-11-20 16:30", "score": 69.0, "grade": "C", "open": 22, "marked": 4, "reference": 6, "latest": false, "count": 32, "current": false, "version": 4, "newCount": 0, "fixedCount": 7, "first": false, "modeLabel": "標準" },
        { "id": 12, "mode": "deep", "modeLabel": "深度", "finishedAt": "2026-11-22 21:40", "score": 72.5, "grade": "C", "open": 20, "marked": 4, "reference": 6, "latest": true, "count": 30, "current": true, "version": 5, "newCount": 3, "fixedCount": 4, "first": false, "modeLabel": "深度" }
    ]
    property bool hasPrevious: true
    property real scoreDelta: 3.5

    property var graph: {
        "columns": 3, "rows": 2,
        "nodes": [
            { "id": "app.api.orders", "label": "orders", "path": "app/api/orders.py", "package": "app.api", "risk": 9.0, "loc": 420, "issues": 4, "col": 0, "row": 0, "dependsOn": ["app.service"], "usedBy": [], "impact": [], "folder": "" },
            { "id": "app.cli", "label": "cli", "path": "app/cli.py", "package": "app", "risk": 0.0, "loc": 96, "issues": 0, "col": 0, "row": 1, "dependsOn": ["app.service"], "usedBy": [], "impact": [], "folder": "" },
            { "id": "app.db", "label": "db", "path": "app/db.py", "package": "app", "risk": 21.5, "loc": 310, "issues": 6, "col": 1, "row": 0, "dependsOn": ["app.service", "app.util"], "usedBy": ["app.service"], "impact": ["app.api.orders", "app.cli", "app.service"], "folder": "" },
            { "id": "app.service", "label": "service", "path": "app/service.py", "package": "app", "risk": 14.0, "loc": 540, "issues": 5, "col": 1, "row": 1, "dependsOn": ["app.db"], "usedBy": ["app.api.orders", "app.cli", "app.db"], "impact": ["app.api.orders", "app.cli", "app.db"], "folder": "" },
            { "id": "app.util", "label": "util", "path": "app/util.py", "package": "app", "risk": 3.5, "loc": 120, "issues": 4, "col": 2, "row": 0, "dependsOn": [], "usedBy": ["app.db"], "impact": ["app.api.orders", "app.cli", "app.db", "app.service"], "folder": "" }
        ],
        "edges": [
            { "source": 0, "target": 3, "cycle": false, "weight": 1 },
            { "source": 1, "target": 3, "cycle": false, "weight": 1 },
            { "source": 2, "target": 3, "cycle": true, "weight": 1 },
            { "source": 3, "target": 2, "cycle": true, "weight": 1 },
            { "source": 2, "target": 4, "cycle": false, "weight": 1 }
        ]
    }
    property var selectedNode: ({})

    property ListModel findings: ListModel {
        ListElement {
            fingerprint: "a1"; severity: "critical"; severityLabel: "嚴重"; ruleId: "B608"
            title: "以字串組合 SQL,可能遭 SQL 注入"; location: "app/db.py:6"; symbol: "app.db.get_user"
            sourceLabel: "Bandit"; status: "new"; statusLabel: "新增"; markLabel: ""; counted: true
            phase: "check"; phaseLabel: "檢查"; resolutionLabel: ""; waiting: "等重新檢測"; round: 2; gone: false; followup: false; reference: false; parked: false
        }
        ListElement {
            fingerprint: "a2"; severity: "high"; severityLabel: "高"; ruleId: "AI-error-handling"
            title: "例外被吞掉,呼叫端拿到 None"; location: "app/service.py:7"; symbol: "app.service.count_users"
            sourceLabel: "AI"; status: "persisting"; statusLabel: "還沒處理"; markLabel: ""; counted: true
            phase: "plan"; phaseLabel: "計畫"; resolutionLabel: ""; waiting: "退回,下一輪處理"; round: 1; gone: false; followup: true; reference: false; parked: false
        }
        ListElement {
            fingerprint: "a3"; severity: "medium"; severityLabel: "中"; ruleId: "ARCH001"
            title: "模組循環依賴"; location: "app/db.py:1"; symbol: "app.db"
            sourceLabel: "架構"; status: "persisting"; statusLabel: "還沒處理"; markLabel: "已接受風險"; counted: false
            phase: "act"; phaseLabel: "處置"; resolutionLabel: "接受風險"; waiting: ""; round: 1; gone: false; followup: false; reference: false; parked: false
        }
        ListElement {
            fingerprint: "a5"; severity: "high"; severityLabel: "高"; ruleId: "B105"
            title: "程式裡寫死了密碼"; location: "app/config.py:4"; symbol: "app.config"
            sourceLabel: "Bandit"; status: "persisting"; statusLabel: "還沒處理"; markLabel: ""; counted: false
            phase: "act"; phaseLabel: "處置"; resolutionLabel: "已修好"; waiting: ""; round: 2; gone: true; followup: false; reference: false; parked: false
        }
        ListElement {
            fingerprint: "a4"; severity: "low"; severityLabel: "低"; ruleId: "F401"
            title: "F401:`os` imported but unused"; location: "app/util.py:2"; symbol: "app.util"
            sourceLabel: "Ruff"; status: "new"; statusLabel: "新增"; markLabel: ""; counted: true
            phase: "do"; phaseLabel: "執行"; resolutionLabel: ""; waiting: "等代理回報"; round: 1; gone: false; followup: false; reference: false; parked: false
        }
    }

    property var selected: {
        "fingerprint": "a1", "severity": "critical", "severityLabel": "嚴重", "reviewLabel": "必須修", "ruleId": "B608",
        "title": "以字串組合 SQL,可能遭 SQL 注入", "filePath": "app/db.py", "line": 6,
        "location": "app/db.py:6", "symbol": "app.db.get_user",
        "message": "使用者輸入的 user_id 直接用 % 組進 SQL 字串。",
        "risk": "攻擊者可以在 user_id 放入 ' OR '1'='1,讀出或刪除整張資料表。",
        "suggestion": "改用參數化查詢:cur.execute(\"SELECT * FROM users WHERE id = ?\", (user_id,))",
        "cwe": "CWE-89", "source": "bandit", "sourceLabel": "Bandit", "confidence": 1.0,
        "status": "new", "statusLabel": "新增", "mark": "", "markLabel": "", "counted": true,
        "category": "security", "categoryLabel": "資安", "streak": 5, "author": "Ken", "owner": "@app-team", "ageDays": 12, "overdue": true, "snoozedUntil": "", "markDays": 0, "reviewDue": false,
        "firstVersion": 5, "recent": true, "tier": "confirmed", "tierLabel": "已確認", "tierSources": ["taint"],
        "tierBasis": ["Bandit 與資料流分析兩個獨立的來源都指到這一行。"],
        "snippet": "cur = conn.cursor()\ncur.execute(\"SELECT * FROM users WHERE id = '%s'\" % user_id)",
        "phase": "check", "phaseLabel": "檢查", "round": 2, "resolution": "", "resolutionLabel": "", "waiting": "等重新檢測",
        "reply": "", "gone": false, "followup": false, "instruction": "", "reference": false, "attempts": 0, "stuck": false, "parked": false
    }
    // 修改循環(PDCA)
    property var loopCounts: {"plan": 9, "do": 6, "check": 4, "act": 11, "total": 30, "resolved": 11, "open": 19, "percent": 37, "followup": 5, "fresh": 5, "reference": 12, "fixed": 8, "marked": 3, "parked": 1, "stuck": 2}
    property string batchFilter: ""
    property bool sidebarCollapsed: false
    property bool working: false       // 正在運算(檢測、AI 複核、實測…)
    signal poked()                     // 按下了任何一個按鈕
    // 知識庫:檢測方法
    property var knowledgeBase: ({ "problem": "",
        "entries": [
            { "id": "KB-R-undefined", "kind": "rule", "kindLabel": "規則檢查", "group": "正確性", "title": "使用未定義的名稱", "what": "用到沒有定義或拼錯的變數、函式。", "how": "由 ruff 執行。", "skip": "", "bad": "", "good": "", "rules": ["F821"], "languages": ["python"], "status": "adopted", "statusLabel": "已採用", "severity": "", "severityLabel": "", "cwe": "", "proposedBy": "", "review": "", "added": "內建", "editable": false },
            { "id": "KB-AI-107", "kind": "ai", "kindLabel": "AI 檢測方法", "group": "錯誤處理", "title": "出錯了卻回報成功", "what": "except 裡回傳和成功一樣的值。", "how": "except 區塊的回傳值代表成功。", "skip": "本來就不用做的情況。", "bad": "except Exception:
    pass
return True", "good": "except MailError:
    return False", "rules": [], "languages": ["不限語言"], "status": "adopted", "statusLabel": "已採用", "severity": "high", "severityLabel": "高", "cwe": "CWE-392", "proposedBy": "錯誤處理專家", "review": "三輪通過。", "added": "2026-11-25", "editable": false }
        ],
        "summary": { "total": 2, "rules": 1, "ai": 1, "aiRules": 0, "candidates": 0, "rejected": 0 },
        "groups": [{ "name": "正確性", "count": 1 }, { "name": "錯誤處理", "count": 1 }], "version": "mock"
    })
    function showKnowledge() { page = "knowledge" }
    function showTutorial() { page = "tutorial" }
    function addKnowledgeMethod(title, what, how, skip) { return "" }
    function setKnowledgeStatus(id, status) {}
    function setSidebarCollapsed(collapsed) { sidebarCollapsed = collapsed }
    function showControl() { page = "control" }
    function exportControlTable() {}
    property var usage: {"inputTokens": 3262360, "outputTokens": 808531, "tokens": 4070891, "scanCost": 29.22, "reviewCost": 0.41, "cost": 29.63,
        "aiScans": 21, "scanCount": 21, "saved": 48.17, "reusedLines": 82321, "perResolved": 0.2, "resolved": 147, "last7": 29.22, "last30": 29.22,
        "monthPace": 125.23, "costCap": 5.0, "highest": 4.24,
        "byMode": [{"mode": "standard", "label": "標準檢測", "scans": 12, "tokens": 896140, "cost": 7.49, "average": 0.62},
                   {"mode": "full", "label": "完整檢測", "scans": 9, "tokens": 3174751, "cost": 21.73, "average": 2.41}],
        "forecast": [{"mode": "standard", "label": "標準檢測", "freshLines": 7198, "cost": 2.8, "perKloc": 0.389, "samples": 4, "reason": "上一次用的是別的檢測方式,AI 要全部重新審查", "overCap": false},
                     {"mode": "deep", "label": "深度檢測", "freshLines": 7198, "cost": -1, "perKloc": 0, "samples": 0, "reason": "", "overCap": false},
                     {"mode": "full", "label": "完整檢測", "freshLines": 420, "cost": 0.33, "perKloc": 0.774, "samples": 7, "reason": "6,778 行沒改過,沿用上次的 AI 結果", "overCap": false}],
        "scans": [{"id": 22, "version": 21, "at": "2026-11-24 20:41", "mode": "full", "modeLabel": "完整檢測", "inputTokens": 652, "outputTokens": 533, "tokens": 1185, "cost": 0.013, "freshLines": 0, "loc": 7198, "seconds": 59, "reusedFiles": 48, "reviewedFiles": 48},
                  {"id": 21, "version": 20, "at": "2026-11-24 20:10", "mode": "full", "modeLabel": "完整檢測", "inputTokens": 13276, "outputTokens": 2283, "tokens": 15559, "cost": 0.099, "freshLines": 149, "loc": 7198, "seconds": 75, "reusedFiles": 47, "reviewedFiles": 48},
                  {"id": 16, "version": 15, "at": "2026-11-24 15:05", "mode": "standard", "modeLabel": "標準檢測", "inputTokens": 221000, "outputTokens": 51918, "tokens": 272918, "cost": 2.39, "freshLines": 6822, "loc": 6822, "seconds": 948, "reusedFiles": 0, "reviewedFiles": 45}]}
    property var controlTable: {"generatedAt": "2026-11-24 22:10", "totals": {"projects": 2, "scanned": 2, "scans": 22, "open": 1230, "critical": 10, "high": 30,
            "resolved": 147, "total": 1377, "percent": 11, "followup": 0, "check": 0, "tokens": 5507731, "inputTokens": 4699200, "outputTokens": 808531, "cost": 45.03,
            "loc": 49209, "grades": [{"letter": "A", "count": 1}, {"letter": "B", "count": 0}, {"letter": "C", "count": 0}, {"letter": "D", "count": 0}, {"letter": "E", "count": 1}], "lastActionAt": "2026-11-24 20:41"},
        "rows": [{"rootPath": "C:/Projects/Billing", "name": "Billing", "createdAt": "2026-11-22 10:02", "scanCount": 21, "scanned": true, "grade": "A", "score": 100,
                  "critical": 0, "high": 0, "medium": 0, "low": 0, "open": 0, "fresh": 0, "doing": 0, "followup": 0, "check": 0, "parked": 0, "resolved": 147, "fixed": 61, "marked": 86,
                  "reference": 172, "total": 147, "percent": 100, "round": 11, "roundSent": 1, "roundSolved": 1, "lastMode": "完整檢測", "lastScanAt": "2026-11-24 20:41",
                  "lastAction": "完成檢測", "lastActionAt": "2026-11-24 20:41", "inputTokens": 3262360, "outputTokens": 808531, "tokens": 4070891, "cost": 29.22, "reviewCost": 0, "totalCost": 29.22, "loc": 7198, "files": 48, "seconds": 9000},
                 {"rootPath": "C:/Projects/LegacyImport", "name": "LegacyImport", "createdAt": "2026-11-23 15:00", "scanCount": 1, "scanned": true, "grade": "E", "score": 18.6,
                  "critical": 10, "high": 30, "medium": 703, "low": 487, "open": 1230, "fresh": 1230, "doing": 0, "followup": 0, "check": 0, "parked": 0, "resolved": 0, "fixed": 0, "marked": 0,
                  "reference": 487, "total": 1230, "percent": 0, "round": 0, "roundSent": 0, "roundSolved": 0, "lastMode": "標準檢測", "lastScanAt": "2026-11-23 16:35",
                  "lastAction": "完成檢測", "lastActionAt": "2026-11-23 16:35", "inputTokens": 1436840, "outputTokens": 0, "tokens": 1436840, "cost": 15.81, "reviewCost": 0, "totalCost": 15.81, "loc": 42011, "files": 161, "seconds": 5674}]}
    property var grade: {"letter": "B", "min": 75, "title": "大致良好", "meaning": "沒有還沒解決的嚴重問題;有一些要排時間處理的問題。",
        "action": "排進最近的工作處理,先處理高風險的。", "byScore": "A", "capped": "還有 2 個高風險問題沒解決,評級最高 B", "score": 91.2,
        "live": true, "stored": 88.4, "changedSinceScan": 2.8}
    property var gradeTable: [
        {"letter": "A", "min": 90, "title": "狀況良好", "meaning": "沒有還沒解決的嚴重或高風險問題;剩下的是零星的小問題,或完全沒有。", "action": "可以交付。"},
        {"letter": "B", "min": 75, "title": "大致良好", "meaning": "沒有還沒解決的嚴重問題;有一些要排時間處理的問題。", "action": "排進最近的工作處理。"},
        {"letter": "C", "min": 60, "title": "需要留意", "meaning": "有不少確定要處理的問題,或還有嚴重問題沒解決。", "action": "上線前先處理嚴重與高風險的問題。"},
        {"letter": "D", "min": 40, "title": "風險偏高", "meaning": "問題多,或有三個以上的嚴重問題沒解決。", "action": "先停下新功能,集中處理問題。"},
        {"letter": "E", "min": 0, "title": "需要立刻處理", "meaning": "問題的密度很高,程式的狀況不穩定。", "action": "不建議上線。"}]
    property var gradeRules: ["先依健康分數分級:90 分以上 A、75 分以上 B、60 分以上 C、40 分以上 D、其餘 E。",
                              "再看有沒有上限:還有嚴重問題沒解決,最高 C;還有高風險問題沒解決,最高 B。"]
    function showStatus(status) { page = "findings" }
    property string lastScanTitle: "標準檢測 · 全專案"
    property var loopExplain: ["修改流程只算「確認的問題」,共 30 個 = 待處理 5 + 修改中 6 + 需要延伸 4 + 等重新檢測 4 + 已解決 11。",
                               "已解決 11 = 重新檢測後確認修好 8 + 標記為誤報或接受風險 3。",
                               "另外有 12 個「僅供參考」:工具只是推測、沒有確認的問題。它們不會匯出給代理,也不算進上面的數字。"]
    property var scanPurpose: {"title": "標準檢測 · 確認修改", "kind": "verify", "mode": "standard", "modeLabel": "標準", "modeName": "標準檢測",
        "scope": "確認修改", "scopeHint": "只重新審查改過的檔案,用來確認代理的修改", "waitingList": ["以字串組合 SQL(app/db.py:6)"],
        "lines": ["目的:確認代理改過的地方。有 4 個問題說已修正,檢測完會自動對帳。", "AI 審查:只重新審查改過的檔案,共 420 行;其餘 5,400 行沒改,沿用上次的結果。", "預估:約 1 分 40 秒。"]}
    property int loopDotsHidden: 0
    property var progressFilter: ({"round": 0, "result": "", "category": "", "active": false,
        "rounds": [{"value": 0, "text": "所有輪次"}, {"value": 1, "text": "第 1 輪"}, {"value": 2, "text": "第 2 輪"}],
        "categories": [{"value": "", "text": "所有分類"}, {"value": "security", "text": "資安(3)"}],
        "results": [{"key": "", "label": "全部"}, {"key": "solved", "label": "解決"}, {"key": "back", "label": "未解決"},
                    {"key": "waiting", "label": "等檢測"}, {"key": "sent", "label": "修改中"}]})
    function setProgressFilter(roundNo, result, category) {
        var next = JSON.parse(JSON.stringify(progressFilter))
        next.round = roundNo; next.result = result; next.category = category
        next.active = roundNo > 0 || result !== "" || category !== ""
        progressFilter = next
    }
    property var progressChart: {"issues": 9, "solved": 5, "rounds": [
            {"round": 1, "batch": "ARGUS-R1-202611231402-3fa8e0", "dateText": "11-23 14:02", "sent": 9, "solved": 3, "back": 4, "waiting": 2, "pending": 0, "solvedTotal": 3},
            {"round": 2, "batch": "ARGUS-R2-202611241010-9c41d2", "dateText": "11-24 10:10", "sent": 6, "solved": 2, "back": 2, "waiting": 1, "pending": 1, "solvedTotal": 5}],
        "groups": [
            {"category": "security", "label": "資安", "solved": 3, "issues": [
                {"fingerprint": "a1", "title": "以字串組合 SQL,可能遭 SQL 注入", "severity": "critical", "location": "app/db.py:6", "cells": ["back", "waiting"], "now": "等重新檢測", "phase": "check", "followup": false, "rounds": 2},
                {"fingerprint": "s2", "title": "外部輸入直接當成檔案路徑", "severity": "high", "location": "app/files.py:23", "cells": ["back", "solved"], "now": "已修好", "phase": "act", "followup": false, "rounds": 2},
                {"fingerprint": "s3", "title": "程式裡寫死了密碼", "severity": "high", "location": "app/config.py:4", "cells": ["solved", "done"], "now": "已修好", "phase": "act", "followup": false, "rounds": 1},
                {"fingerprint": "s4", "title": "記錄了可能含個資的資料", "severity": "medium", "location": "app/mail.py:22", "cells": ["solved", "done"], "now": "誤報", "phase": "act", "followup": false, "rounds": 1}]},
            {"category": "reliability", "label": "可靠性", "solved": 2, "issues": [
                {"fingerprint": "a2", "title": "例外被吞掉,呼叫端拿到 None", "severity": "high", "location": "app/service.py:7", "cells": ["back", "back"], "now": "需要延伸", "phase": "plan", "followup": true, "rounds": 2},
                {"fingerprint": "r2", "title": "迴圈裡執行資料庫查詢", "severity": "medium", "location": "app/repo.py:14", "cells": ["waiting", "solved"], "now": "已修好", "phase": "act", "followup": false, "rounds": 2},
                {"fingerprint": "r3", "title": "沒有關閉檔案", "severity": "medium", "location": "app/io.py:31", "cells": ["solved", "done"], "now": "已修好", "phase": "act", "followup": false, "rounds": 1},
                {"fingerprint": "r4", "title": "訂單金額沒有檢查負數", "severity": "high", "location": "app/api/orders.py:52", "cells": ["back", "sent"], "now": "等代理回報", "phase": "do", "followup": false, "rounds": 2},
                {"fingerprint": "r5", "title": "函式太複雜", "severity": "low", "location": "app/service.py:40", "cells": ["waiting", "back"], "now": "需要延伸", "phase": "plan", "followup": true, "rounds": 2}]}]}
    function issueCard(fp) { return {"fingerprint": fp, "title": "以字串組合 SQL,可能遭 SQL 注入", "severity": "critical", "severityLabel": "嚴重", "categoryLabel": "資安", "location": "app/db.py:6", "symbol": "app.db.get_user", "ruleId": "B608", "sourceLabel": "Bandit", "message": "使用者輸入的 user_id 直接用 % 組進 SQL 字串。", "risk": "攻擊者可以讀出或刪除整張資料表。", "suggestion": "改用參數化查詢。", "snippet": "cur.execute(\"SELECT * FROM users WHERE id = '%s'\" % user_id)", "phase": "check", "followup": false, "now": "等重新檢測", "round": 2, "gone": false, "thread": selectedThread} }
    function openFinding(fp) { findingsMode = "list" }
    function exportLoopReport(kind) {}
    function startVerifyScan() {}
    function confirmFinding(fp) {}
    function setAcceptRisk(accept) {}
    function resolveStuck(fp, action, text) {}
    function closeStuck() {}
    property var fixBatches: [
        {"batch": "ARGUS-R2-202611241010-9c41d2", "round": 2, "tasks": 7, "worksheet": "OrderService_第2輪.md", "exportedAt": "11-24 10:10",
         "importedAt": "11-24 11:42", "reportFile": "OrderService_第2輪_回報範本.md", "results": {"marked": 1, "back": 1, "waiting": 5, "weak": 1},
         "rescan": {"scan": 12, "gone": 4, "still": 1}, "solved": 5, "followup": 2},
        {"batch": "ARGUS-R1-202611231402-3fa8e0", "round": 1, "tasks": 19, "worksheet": "OrderService_修改工作單.md", "exportedAt": "11-23 14:02",
         "importedAt": "11-23 15:40", "reportFile": "OrderService_修改工作單_回報範本.md", "results": {"marked": 3, "back": 6, "waiting": 10, "weak": 2},
         "rescan": {"scan": 11, "gone": 8, "still": 2}, "solved": 11, "followup": 0}]
    function exportFollowupPlan() {}
    function setFollowup(fp, text) {}
    function showBatch(batch) { batchFilter = batch; page = "findings" }
    function clearBatchFilter() { batchFilter = "" }
    function exportBatchReport(batch) {}
    property int loopRound: 2
    property string filterView: ""
    property string filterPhase: ""
    property string findingsMode: "list"
    property var selectedThread: [
        {"role": "task", "roleLabel": "派工", "kind": "", "round": 1, "text": "第 1 輪派工", "at": "11-23 14:02"},
        {"role": "agent", "roleLabel": "代理回答", "kind": "fixed", "round": 1, "text": "結論「已修正」:加上輸入檢查\n修改的檔案:app/db.py:6", "at": "11-23 15:40"},
        {"role": "decision", "roleLabel": "決定", "kind": "rescan", "round": 1, "text": "已收到修改,等重新檢測確認。", "at": "11-23 15:41"},
        {"role": "rescan", "roleLabel": "重新檢測", "kind": "still", "round": 1, "text": "重新檢測後問題還在。上一輪的修改沒有解決它,請找出真正的成因再改一次。", "at": "11-23 16:05"},
        {"role": "task", "roleLabel": "派工", "kind": "", "round": 2, "text": "第 2 輪派工", "at": "11-24 09:10"},
        {"role": "agent", "roleLabel": "代理回答", "kind": "fixed", "round": 2, "text": "結論「已修正」\n根本原因:user_id 直接用 % 組進 SQL 字串\n怎麼改:改用參數化查詢,user_id 以參數傳入\n修改的檔案:app/db.py:6、tests/test_db.py:40\n測試:python -m pytest tests/test_db.py → 12 passed", "diff": "- cur.execute(\"SELECT * FROM users WHERE id = '%s'\" % user_id)\n+ cur.execute(\"SELECT * FROM users WHERE id = ?\", (user_id,))", "at": "11-24 10:22"},
        {"role": "ai", "roleLabel": "AI 答覆", "kind": "agree", "round": 2, "text": "AI 同意:第 6 行已改成參數化查詢,輸入不會再進到 SQL 字串。", "at": "11-24 10:24"},
        {"role": "decision", "roleLabel": "決定", "kind": "rescan", "round": 2, "text": "已收到修改,等重新檢測確認。", "at": "11-24 10:25"}]
    property var loopDots: {
        var out = [], sev = ["critical", "high", "medium", "low"], ph = ["plan", "do", "check", "act"], start = [270, 0, 90, 180]
        var n = [9, 6, 4, 11]
        for (var p = 0; p < 4; p++)
            for (var i = 0; i < n[p]; i++) {
                var rank = (i * 7 + p) % 4
                out.push({"fingerprint": "d" + p + "_" + i, "phase": ph[p], "severity": sev[rank], "title": "問題 " + (i + 1),
                          "location": "app/m" + i + ".py:" + (i * 3 + 1), "angle": start[p] + 7 + 76 * (i + 0.5) / n[p],
                          "radius": 0.36 + rank * 0.16 + 0.08, "resolution": p === 3 ? "fixed" : "", "round": 1})
            }
        return out
    }
    function setView(view) { filterView = view }
    function setPhase(phase) { filterPhase = filterPhase === phase ? "" : phase }
    function setFindingsMode(mode) { findingsMode = mode }
    function selectFindingByFingerprint(fp) {}
    property int selectedIndex: 0
    property string filterSeverity: ""
    property string filterText: ""
    property string filterStatus: ""
    property string filterSource: ""
    property var sourceOptions: [
        { "value": "", "text": "所有來源" }, { "value": "ai", "text": "AI" },
        { "value": "bandit", "text": "Bandit" }, { "value": "ruff", "text": "Ruff" }
    ]

    property string provider: "claude"
    property string claudeModel: "claude-opus-5-5"
    property var claudeModels: [
        { "value": "claude-opus-5-5", "text": "Claude Opus 5.5(最仔細)" },
        { "value": "claude-sonnet-5-5", "text": "Claude Sonnet 5.5(較快、較省)" },
        { "value": "claude-haiku-5-5", "text": "Claude Haiku 5.5(最快、最省)" }
    ]
    property bool claudeReady: true
    property bool claudeKeySaved: true
    property string ollamaModel: "qwen2.5-coder:14b"
    property string ollamaHost: "http://127.0.0.1:11434"
    property string ollamaStatus: ""
    property var ollamaModels: []
    property string dataFolder: "C:\\Users\\you\\AppData\\Local\\CodeReviewApp"


    // ---- 第 2–4 階段:門檻、摘要、資料流、資料庫、問答 ----
    property real previewCost: 1.85
    property var gate: {
        "result": "warn", "label": "警告",
        "reasons": [
            { "level": "warn", "text": "這次新增了 2 個高風險問題。" },
            { "level": "warn", "text": "還有 1 個嚴重問題沒有處理。" }
        ]
    }
    property var summary: {
        "summary": "整體比上次好,分數從 69 升到 72.5,但 app/db.py 的 SQL 注入還在,是目前最大的風險。訂單 API 這次多了兩個高風險問題,都和輸入檢查有關。",
        "priorities": [
            "先修 app/db.py 的 SQL 注入:外部輸入直接組進查詢,資料可能被讀出或刪除。",
            "補上 app/api/orders.py 的金額檢查,避免負數訂單。",
            "處理 app/service.py 被吞掉的例外,否則出錯時看不到原因。"
        ],
        "diff_note": "和上次比,修好 4 個、新增 3 個、復發 1 個。", "by_ai": true
    }
    property var staleList: [
        { "fingerprint": "a1", "title": "以字串組合 SQL,可能遭 SQL 注入", "severity": "critical", "location": "app/db.py:6", "streak": 5 },
        { "fingerprint": "a2", "title": "例外被吞掉,呼叫端拿到 None", "severity": "high", "location": "app/service.py:7", "streak": 3 }
    ]
    property var hotspots: [
        { "path": "app/service.py", "score": 0.82, "complexity": 24, "churn": 18, "weighted": 14.0, "author": "May", "ratio": 1.0 },
        { "path": "app/db.py", "score": 0.61, "complexity": 12, "churn": 9, "weighted": 21.5, "author": "Ken", "ratio": 0.74 },
        { "path": "app/api/orders.py", "score": 0.33, "complexity": 15, "churn": 6, "weighted": 9.0, "author": "May", "ratio": 0.4 }
    ]
    property var directories: [ { "path": "app", "count": 19 }, { "path": "app/api", "count": 9 } ]
    property var archDiff: { "addedModules": ["app.cli"], "removedModules": [], "addedDependencies": ["app.cli → app.service"], "removedDependencies": [] }
    property real mttrDays: 12.5
    property bool gitAvailable: true
    property var languages: [ { "label": "Python", "count": 41 }, { "label": "JavaScript", "count": 5 }, { "label": "SQL", "count": 2 } ]
    property var analysisProblems: ({ "count": 0, "files": [], "checks": [] })
    property var tools: [
        { "name": "ruff", "label": "Ruff", "state": "ran", "stateLabel": "已執行" },
        { "name": "bandit", "label": "Bandit", "state": "ran", "stateLabel": "已執行" },
        { "name": "radon", "label": "複雜度分析", "state": "ran", "stateLabel": "已執行" },
        { "name": "secrets", "label": "密碼外洩掃描", "state": "ran", "stateLabel": "已執行" },
        { "name": "taint", "label": "資料流污點分析", "state": "ran", "stateLabel": "已執行" },
        { "name": "dbschema", "label": "資料庫結構檢查", "state": "ran", "stateLabel": "已執行" },
        { "name": "semgrep", "label": "Semgrep", "state": "skipped", "stateLabel": "沒有執行" },
        { "name": "gitleaks", "label": "gitleaks", "state": "skipped", "stateLabel": "沒有執行" },
        { "name": "pip-audit", "label": "pip-audit(套件漏洞)", "state": "ran", "stateLabel": "已執行" },
        { "name": "git", "label": "git 變更紀錄", "state": "ran", "stateLabel": "已執行" },
        { "name": "ai", "label": "AI 審查", "state": "ran", "stateLabel": "已執行" }
    ]
    property var schema: {
        "tables": [
            { "name": "users", "source": "sql", "path": "schema.sql", "line": 1, "hasPk": true,
              "columns": [
                  { "name": "id", "type": "INTEGER", "pk": true, "fk": "", "indexed": true, "nullable": false },
                  { "name": "email", "type": "TEXT", "pk": false, "fk": "", "indexed": true, "nullable": false },
                  { "name": "name", "type": "TEXT", "pk": false, "fk": "", "indexed": false, "nullable": true }
              ], "readers": ["app.db.get_user", "app.api.orders.list_orders"], "writers": ["app.service.register"] },
            { "name": "orders", "source": "sql", "path": "schema.sql", "line": 7, "hasPk": true,
              "columns": [
                  { "name": "id", "type": "INTEGER", "pk": true, "fk": "", "indexed": true, "nullable": false },
                  { "name": "user_id", "type": "INTEGER", "pk": false, "fk": "users.id", "indexed": false, "nullable": false },
                  { "name": "total", "type": "NUMERIC", "pk": false, "fk": "", "indexed": false, "nullable": false }
              ], "readers": ["app.api.orders.list_orders"], "writers": ["app.service.checkout"] },
            { "name": "audit_log", "source": "sql", "path": "schema.sql", "line": 14, "hasPk": false,
              "columns": [
                  { "name": "message", "type": "TEXT", "pk": false, "fk": "", "indexed": false, "nullable": true },
                  { "name": "created_at", "type": "TEXT", "pk": false, "fk": "", "indexed": false, "nullable": true }
              ], "readers": [], "writers": ["app.db.log"] },
            { "name": "products", "source": "sqlalchemy", "path": "app/models.py", "line": 9, "hasPk": true,
              "columns": [
                  { "name": "id", "type": "Integer", "pk": true, "fk": "", "indexed": true, "nullable": true },
                  { "name": "name", "type": "String", "pk": false, "fk": "", "indexed": false, "nullable": false },
                  { "name": "supplier_id", "type": "Integer", "pk": false, "fk": "suppliers.id", "indexed": false, "nullable": true }
              ], "readers": [], "writers": [] },
            { "name": "suppliers", "source": "sqlalchemy", "path": "app/models.py", "line": 17, "hasPk": true,
              "columns": [
                  { "name": "id", "type": "Integer", "pk": true, "fk": "", "indexed": true, "nullable": true },
                  { "name": "name", "type": "String", "pk": false, "fk": "", "indexed": true, "nullable": true }
              ], "readers": [], "writers": [] }
        ],
        "relations": [
            { "from": "orders", "to": "users", "column": "user_id" },
            { "from": "products", "to": "suppliers", "column": "supplier_id" }
        ]
    }
    property var selectedTable: schema.tables[1]
    property var dataflows: [
        { "symbol": "app.api.orders.list_orders", "path": "app/api/orders.py", "feature": "orders", "featureLabel": "訂單(orders)", "title": "列出訂單", "line": 14, "validated": false, "tainted": true,
          "inputs": [ { "label": "request.args.get", "kind": "http", "tainted": true } ],
          "steps": ["request.args.get", "service.connect", "conn.cursor", "cur.execute", "cur.fetchall"],
          "outputs": [ { "label": "cur.execute", "kind": "db", "tainted": true, "line": 18 },
                       { "label": "回傳值", "kind": "return", "tainted": false, "line": 19 } ] },
        { "symbol": "app.api.orders.export", "path": "app/api/orders.py", "feature": "orders", "featureLabel": "訂單(orders)", "title": "匯出", "line": 22, "validated": false, "tainted": true,
          "inputs": [ { "label": "name", "kind": "http", "tainted": true } ],
          "steps": ["os.path.join", "open", "handle.read"],
          "outputs": [ { "label": "open", "kind": "file", "tainted": true, "line": 25 },
                       { "label": "回傳值", "kind": "return", "tainted": false, "line": 26 } ] },
        { "symbol": "app.api.orders.show_user", "path": "app/api/orders.py", "feature": "orders", "featureLabel": "訂單(orders)", "title": "顯示使用者", "line": 36, "validated": true, "tainted": false,
          "inputs": [ { "label": "user_id", "kind": "http", "tainted": true } ],
          "steps": ["int", "service.connect", "cur.execute"],
          "outputs": [ { "label": "cur.execute", "kind": "db", "tainted": false, "line": 41 },
                       { "label": "回傳值", "kind": "return", "tainted": false, "line": 43 } ] }
    ]
    property int dataflowTotal: 37
    property int taintedCount: 2
    property var flowGraph: {"columns": [{"title": "來源", "count": 2}, {"title": "處理(接收資料的檔案)", "count": 2}, {"title": "處理(被呼叫的檔案)", "count": 1}, {"title": "資料表", "count": 2}, {"title": "出口", "count": 2}], "rows": 2, "hidden": 0, "tables": 2, "tablesTotal": 2,
        "nodes": [
            {"id": "s:http", "kind": "source", "label": "HTTP 請求", "detail": "", "tainted": true, "count": 5, "column": 0, "row": 0, "px": -840, "py": 127, "pz": 0, "functions": []},
            {"id": "s:env", "kind": "source", "label": "環境變數", "detail": "", "tainted": false, "count": 1, "column": 0, "row": 1, "px": -840, "py": -127, "pz": 0, "functions": []},
            {"id": "m:app/api/orders.py", "kind": "module", "label": "orders.py", "detail": "app/api/orders.py", "tainted": true, "count": 4, "column": 1, "row": 0, "px": -420, "py": 127, "pz": 0, "functions": [{"symbol": "app.api.orders.create_order", "name": "create_order", "line": 18, "tainted": true}]},
            {"id": "m:app/cli.py", "kind": "module", "label": "cli.py", "detail": "app/cli.py", "tainted": false, "count": 1, "column": 1, "row": 1, "px": -420, "py": -127, "pz": 0, "functions": []},
            {"id": "m:app/db.py", "kind": "module", "label": "db.py", "detail": "app/db.py", "tainted": true, "count": 3, "column": 2, "row": 0, "px": 0, "py": 0, "pz": 0, "functions": []},
            {"id": "t:orders", "kind": "table", "label": "orders", "detail": "6 個欄位", "tainted": false, "count": 3, "column": 3, "row": 0, "px": 420, "py": 127, "pz": 0, "functions": []},
            {"id": "t:users", "kind": "table", "label": "users", "detail": "4 個欄位", "tainted": false, "count": 1, "column": 3, "row": 1, "px": 420, "py": -127, "pz": 0, "functions": []},
            {"id": "o:http", "kind": "sink", "label": "回應與對外連線", "detail": "", "tainted": false, "count": 4, "column": 4, "row": 0, "px": 840, "py": 127, "pz": 0, "functions": []},
            {"id": "o:log", "kind": "sink", "label": "日誌", "detail": "", "tainted": false, "count": 2, "column": 4, "row": 1, "px": 840, "py": -127, "pz": 0, "functions": []}],
        "edges": [
            {"from": "s:http", "to": "m:app/api/orders.py", "a": 0, "b": 2, "kind": "input", "tainted": true, "count": 4, "label": "create_order"},
            {"from": "s:env", "to": "m:app/cli.py", "a": 1, "b": 3, "kind": "input", "tainted": false, "count": 1, "label": "main"},
            {"from": "m:app/api/orders.py", "to": "m:app/db.py", "a": 2, "b": 4, "kind": "call", "tainted": false, "count": 3, "label": ""},
            {"from": "m:app/cli.py", "to": "m:app/db.py", "a": 3, "b": 4, "kind": "call", "tainted": false, "count": 1, "label": ""},
            {"from": "m:app/db.py", "to": "t:orders", "a": 4, "b": 5, "kind": "write", "tainted": true, "count": 2, "label": "insert_order"},
            {"from": "t:users", "to": "m:app/db.py", "a": 6, "b": 4, "kind": "read", "tainted": false, "count": 1, "label": "find_user"},
            {"from": "m:app/api/orders.py", "to": "o:http", "a": 2, "b": 7, "kind": "output", "tainted": false, "count": 4, "label": "create_order"},
            {"from": "m:app/db.py", "to": "o:log", "a": 4, "b": 8, "kind": "output", "tainted": false, "count": 2, "label": "insert_order"}]}
    property var flowGraphInfo: ({ "hidden": flowGraph.hidden, "tables": flowGraph.tables, "tablesTotal": flowGraph.tablesTotal,
                                   "testModules": flowGraph.testModules || 0, "testsHidden": flowGraph.testsHidden || false, "rows": flowGraph.rows })
    property var flowNode: ({})
    property bool flowHideTests: false
    function setFlowHideTests(hide) { flowHideTests = hide }
    function selectFlowNode(id) {
        if (id === "") { flowNode = {}; return }
        for (var i = 0; i < flowGraph.nodes.length; i++)
            if (flowGraph.nodes[i].id === id) {
                var n = flowGraph.nodes[i], inc = [], out = []
                for (var e = 0; e < flowGraph.edges.length; e++) {
                    var edge = flowGraph.edges[e]
                    if (edge.to === id) inc.push({"label": flowGraph.nodes[edge.a].label, "kind": edge.kind, "via": edge.label, "tainted": edge.tainted, "id": edge.from})
                    if (edge.from === id) out.push({"label": flowGraph.nodes[edge.b].label, "kind": edge.kind, "via": edge.label, "tainted": edge.tainted, "id": edge.to})
                }
                flowNode = {"id": n.id, "kind": n.kind, "label": n.label, "detail": n.detail, "tainted": n.tainted, "count": n.count, "functions": n.functions, "incoming": inc, "outgoing": out}
            }
    }
    property var selectedFlow: dataflows[0]
    property bool canUndoScope: false
    property var schedule: ({ "enabled": false, "time": "09:00", "last": "" })
    function setSchedule(enabled, time) { return "" }
    property var fixDiff: ({ "diff": "", "note": "", "asked": false })
    function suggestFix() {}
    function copyFixDiff() {}
    function undoScopeSelection() {}
    property var debtEstimate: ({ "minutes": 1335, "hours": 22.3, "days": 2.8, "count": 52, "rules": [{ "rule": "B608", "hours": 3.0 }] })
    property var answerFeedback: ({ "useful": 3, "wrong": 1, "rated": 4 })
    function rateAnswer(index, verdict) {}
    property var answers: [
        { "question": "哪些地方有 SQL 注入的風險?", "pending": false, "error": "",
          "answer": "有兩處。app/db.py 的 get_user 用 % 把 user_id 組進查詢;app/api/orders.py 的 list_orders 把網址上的 status 直接組進 SQL,而且這個值來自外部請求,風險最高。",
          "references": [ { "file": "app/api/orders.py", "line": 18, "note": "status 來自 request.args" },
                          { "file": "app/db.py", "line": 6, "note": "以 % 組合 SQL" } ] }
    ]
    property bool asking: false
    property real costCap: 5.0
    property bool adversarial: true
    property bool aiParallel: false       // AI 審查同時送出好幾個檔案
    property int aiParallelFiles: 4
    function setAiParallel(on) { aiParallel = on }
    property string filterAuthor: ""
    property string languageSetting: "auto"
    property var authorInfo: ({ "name": "Chung Chi Cheng", "email": "mattchung1110@gmail.com" })
    property var aiProviders: [{ "id": "openai", "name": "OpenAI", "baseUrl": "https://api.openai.com/v1", "model": "gpt-5", "popular": true, "fromEnv": false,
                                 "custom": false, "local": false, "keyReady": false, "envName": "OPENAI_API_KEY", "needsUrl": false, "kind": "openai" }]
    function saveProviderConfig(id, url, model) { provider = id }
    function saveProviderKey(id, key) { return true }
    function clearProviderKey(id) {}
    function addCustomProvider(name, url, model) { return true }
    function removeCustomProvider(id) {}
    function sendFeedback() {}
    function copyFeedbackInfo() {}
    property string detectedLanguage: "en"
    property var authorOptions: [ { "value": "", "text": "所有負責人" }, { "value": "May", "text": "May" }, { "value": "Ken", "text": "Ken" } ]

    function selectFlow(symbol) {
        for (var i = 0; i < dataflows.length; i++) {
            if (dataflows[i].symbol === symbol)
                selectedFlow = dataflows[i]
        }
    }
    function selectTable(name) {
        for (var i = 0; i < schema.tables.length; i++) {
            if (schema.tables[i].name === name)
                selectedTable = schema.tables[i]
        }
    }
    function askQuestion(question) {}
    function exportXlsx() { notice = "已匯出 Excel" }
    function exportPdf() { notice = "已匯出 PDF" }
    function exportJson() { notice = "已匯出 JSON" }


    // ---- 檢測過程 ----
    property var stageStates: [
        { "name": "探索檔案", "state": "done", "detail": "", "result": "找到 48 個程式檔,共 6,210 行(Python 41、JavaScript 5、SQL 2)。", "fraction": 1.0, "done": 0, "total": 0, "seconds": 0.4, "found": 0 },
        { "name": "解析程式", "state": "done", "detail": "", "result": "解析了 46 個檔案,找到 312 個函式與類別。", "fraction": 1.0, "done": 46, "total": 46, "seconds": 1.1, "found": 0 },
        { "name": "建立架構圖", "state": "done", "detail": "", "result": "46 個模組,88 條依賴,1 組循環依賴。", "fraction": 1.0, "done": 0, "total": 0, "seconds": 0.1, "found": 1 },
        { "name": "規則引擎檢測", "state": "done", "detail": "", "result": "規則引擎共找到 21 個問題。", "fraction": 1.0, "done": 7, "total": 7, "seconds": 6.8, "found": 4 },
        { "name": "資料流與資料庫分析", "state": "done", "detail": "", "result": "分析了 37 個函式,2 個有未驗證的輸入流到危險操作;找到 5 張資料表;這一項共 6 個問題。", "fraction": 1.0, "done": 41, "total": 41, "seconds": 0.9, "found": 3 },
        { "name": "AI 審查", "state": "running", "detail": "AI 正在審查 app/db.py", "result": "", "fraction": 0.17, "done": 3, "total": 12, "seconds": 0.0, "found": 2 },
        { "name": "比較差異", "state": "waiting", "detail": "", "result": "", "fraction": 0.0, "done": 0, "total": 0, "seconds": 0.0, "found": 0 },
        { "name": "儲存結果", "state": "waiting", "detail": "", "result": "", "fraction": 0.0, "done": 0, "total": 0, "seconds": 0.0, "found": 0 }
    ]
    property ListModel scanLog: ListModel {
        ListElement { time: "21:38:02"; stage: ""; level: "info"; text: "開始標準檢測:C:\\Projects\\OrderService" }
        ListElement { time: "21:38:02"; stage: "探索檔案"; level: "stage"; text: "開始:探索檔案" }
        ListElement { time: "21:38:02"; stage: "探索檔案"; level: "result"; text: "找到 48 個程式檔,共 6,210 行(Python 41、JavaScript 5、SQL 2)。" }
        ListElement { time: "21:38:03"; stage: "解析程式"; level: "stage"; text: "開始:解析程式" }
        ListElement { time: "21:38:03"; stage: "解析程式"; level: "item"; text: "(1/46) 解析 app/__init__.py" }
        ListElement { time: "21:38:03"; stage: "解析程式"; level: "item"; text: "(2/46) 解析 app/api/orders.py" }
        ListElement { time: "21:38:04"; stage: "解析程式"; level: "result"; text: "解析了 46 個檔案,找到 312 個函式與類別。" }
        ListElement { time: "21:38:04"; stage: "建立架構圖"; level: "stage"; text: "開始:建立架構圖" }
        ListElement { time: "21:38:04"; stage: "建立架構圖"; level: "found"; text: "循環依賴:app.db ↔ app.service" }
        ListElement { time: "21:38:04"; stage: "規則引擎檢測"; level: "stage"; text: "開始:規則引擎檢測" }
        ListElement { time: "21:38:04"; stage: "規則引擎檢測"; level: "item"; text: "(1/7) 執行 Ruff,檢查:常見錯誤與陷阱" }
        ListElement { time: "21:38:06"; stage: "規則引擎檢測"; level: "found"; text: "Ruff:找到 9 個問題。" }
        ListElement { time: "21:38:06"; stage: "規則引擎檢測"; level: "item"; text: "(2/7) 執行 Bandit,檢查:Python 資安問題" }
        ListElement { time: "21:38:09"; stage: "規則引擎檢測"; level: "found"; text: "Bandit:找到 7 個問題。" }
        ListElement { time: "21:38:10"; stage: "規則引擎檢測"; level: "info"; text: "Semgrep:沒有安裝或不適用,跳過。" }
        ListElement { time: "21:38:11"; stage: "資料流與資料庫分析"; level: "found"; text: "app/api/orders.py:18 外部輸入未經處理就組進 SQL" }
        ListElement { time: "21:38:12"; stage: "AI 審查"; level: "stage"; text: "開始:AI 審查" }
        ListElement { time: "21:38:12"; stage: "AI 審查"; level: "info"; text: "使用 claude 的 claude-opus-5-5。" }
        ListElement { time: "21:38:12"; stage: "AI 審查"; level: "item"; text: "(1/12) AI 正在審查 app/api/orders.py" }
        ListElement { time: "21:38:31"; stage: "AI 審查"; level: "found"; text: "app/api/orders.py:AI 找到 2 個問題。" }
        ListElement { time: "21:38:31"; stage: "AI 審查"; level: "item"; text: "(2/12) AI 正在審查 app/cli.py" }
        ListElement { time: "21:38:44"; stage: "AI 審查"; level: "info"; text: "app/cli.py:AI 沒有發現問題。" }
        ListElement { time: "21:38:44"; stage: "AI 審查"; level: "item"; text: "(3/12) AI 正在審查 app/db.py" }
    }


    // ---- 專案管理、檢查項目、檢測方式 ----
    property bool hasProject: true
    property string projectDefaultMode: "standard"
    property string projectExcludes: "tests、migrations"
    property int projectScanCount: 5
    property var projects: [
        { "rootPath": "C:\\Projects\\OrderService", "name": "OrderService", "scanCount": 5, "lastScanId": 12, "exists": true,
          "current": true, "scanned": true, "scanning": state === "scanning", "percent": stagePercent, "score": 72.5, "gate": "warn", "gateLabel": "警告", "total": 28,
          "finishedAt": "2026-11-22 21:40", "trend": [58, 63.5, 61, 69, 72.5],
          "counts": { "critical": 1, "high": 4, "medium": 9, "low": 14 } },
        { "rootPath": "C:\\Projects\\Billing", "name": "Billing", "scanCount": 9, "lastScanId": 9, "exists": true,
          "current": false, "scanned": true, "score": 88.0, "gate": "pass", "gateLabel": "通過", "total": 7,
          "finishedAt": "2026-11-20 10:12", "trend": [71, 74, 80, 79, 84, 86, 88, 87, 88],
          "counts": { "critical": 0, "high": 0, "medium": 2, "low": 5 } },
        { "rootPath": "C:\\Projects\\LegacyImport", "name": "LegacyImport", "scanCount": 2, "lastScanId": 4, "exists": true,
          "current": false, "scanned": true, "score": 31.0, "gate": "fail", "gateLabel": "失敗", "total": 64,
          "finishedAt": "2026-11-12 16:03", "trend": [35, 31],
          "counts": { "critical": 6, "high": 17, "medium": 22, "low": 19 } },
        { "rootPath": "C:\\Projects\\Portal", "name": "Portal", "scanCount": 0, "lastScanId": 0, "exists": true,
          "current": false, "scanned": false, "score": 0, "gate": "", "gateLabel": "", "total": 0,
          "finishedAt": "", "trend": [], "counts": { "critical": 0, "high": 0, "medium": 0, "low": 0 } }
    ]
    property var checkSummary: { "total": 97, "ran": 61, "found": 9, "na": 11, "notrun": 8 }
    property var checks: [
        { "id": "syntax", "group": "正確性", "name": "語法錯誤", "what": "檔案無法解析或執行就會失敗的語法問題。", "languages": "Python", "tool": "ruff", "state": "clean", "reason": "", "count": 0 },
        { "id": "unused", "group": "正確性", "name": "沒用到的匯入與變數", "what": "匯入後沒使用、指派後沒使用、重複定義。", "languages": "Python", "tool": "ruff", "state": "found", "reason": "", "count": 6 },
        { "id": "bugbear", "group": "正確性", "name": "容易出錯的寫法", "what": "可變的預設參數、迴圈裡的閉包、無用的運算式等。", "languages": "Python", "tool": "ruff", "state": "clean", "reason": "", "count": 0 },
        { "id": "bare-except", "group": "錯誤處理", "name": "裸 except", "what": "except 沒有指定例外類型,連 Ctrl+C 都會被攔下。", "languages": "Python", "tool": "ruff", "state": "found", "reason": "", "count": 2 },
        { "id": "swallow", "group": "錯誤處理", "name": "例外被吞掉", "what": "接住例外後只寫 pass 或 continue,出錯時沒有任何痕跡。", "languages": "Python", "tool": "bandit", "state": "found", "reason": "", "count": 1 },
        { "id": "sqli", "group": "資安寫法", "name": "用字串組合 SQL", "what": "以 %、+ 或 f-string 組出 SQL 字串。", "languages": "Python", "tool": "bandit", "state": "found", "reason": "", "count": 2 },
        { "id": "crypto", "group": "資安寫法", "name": "弱雜湊與弱加密", "what": "MD5、SHA1、過短的金鑰、已淘汰的加密演算法。", "languages": "Python", "tool": "bandit", "state": "clean", "reason": "", "count": 0 },
        { "id": "secret-assign", "group": "密碼與金鑰", "name": "寫死的密碼或金鑰", "what": "password、token、api_key 等變數直接寫了值。", "languages": "全部", "tool": "secrets", "state": "found", "reason": "", "count": 1 },
        { "id": "gitleaks", "group": "密碼與金鑰", "name": "gitleaks 規則庫", "what": "一百多種服務的金鑰格式。", "languages": "全部", "tool": "gitleaks", "state": "notrun", "reason": "沒有安裝 gitleaks。到 github.com/gitleaks/gitleaks 下載後放進 PATH", "count": 0 },
        { "id": "taint-sql", "group": "資料流", "name": "外部輸入流到 SQL", "what": "網頁請求或使用者輸入沒有驗證就組進查詢。", "languages": "Python", "tool": "taint", "state": "found", "reason": "", "count": 1 },
        { "id": "taint-cmd", "group": "資料流", "name": "外部輸入流到系統指令", "what": "外部輸入沒有驗證就當成指令執行。", "languages": "Python", "tool": "taint", "state": "clean", "reason": "", "count": 0 },
        { "id": "db-pk", "group": "資料庫", "name": "資料表沒有主鍵", "what": "從 .sql 與 ORM 模型找出沒有主鍵的表。", "languages": "Python、SQL", "tool": "dbschema", "state": "found", "reason": "", "count": 1 },
        { "id": "cycle", "group": "架構", "name": "模組循環依賴", "what": "模組互相匯入形成循環。", "languages": "Python、JavaScript、TypeScript、Java、C#、Go", "tool": "graph", "state": "found", "reason": "", "count": 1 },
        { "id": "npm-audit", "group": "相依套件", "name": "npm 套件的已知漏洞", "what": "對 package-lock.json 執行 npm audit。", "languages": "JavaScript、TypeScript", "tool": "npm-audit", "state": "na", "reason": "專案裡沒有 package-lock.json", "count": 0 },
        { "id": "eslint", "group": "JavaScript 與 TypeScript", "name": "ESLint", "what": "用專案自己的 ESLint 設定檢查錯誤與壞味道。", "languages": "JavaScript、TypeScript", "tool": "eslint", "state": "notrun", "reason": "沒有安裝 ESLint。安裝方式:npm install -g eslint", "count": 0 },
        { "id": "ai-logic", "group": "AI 審查", "name": "邏輯錯誤", "what": "條件寫反、邊界錯誤、差一錯誤、沒處理空值。", "languages": "Python、JavaScript、TypeScript、Java、C#、Go", "tool": "ai", "state": "found", "reason": "", "count": 3 },
        { "id": "ai-adversary", "group": "AI 審查", "name": "反方審查", "what": "第二個 AI 嘗試推翻每個問題,站不住腳的改列為待確認。", "languages": "Python、JavaScript、TypeScript、Java、C#、Go", "tool": "ai", "state": "notrun", "reason": "標準檢測不包含,深度檢測才會執行", "count": 0 },
        { "id": "readonly", "group": "流程保證", "name": "原始碼沒有被修改", "what": "檢測前後比對每個檔案的雜湊值。", "languages": "全部", "tool": "readonly", "state": "clean", "reason": "", "count": 0 }
    ]
    property var modePlans: {
        "quick": { "total": 65, "ran": 38, "found": 0, "na": 11, "notrun": 16, "missing": [ { "name": "gitleaks 規則庫", "reason": "" }, { "name": "ESLint", "reason": "" }, { "name": "Semgrep 規則庫", "reason": "" } ] },
        "dynamic": { "total": 97, "ran": 40, "found": 0, "na": 11, "notrun": 46, "missing": [] },
        "full": { "total": 97, "ran": 65, "found": 0, "na": 11, "notrun": 4, "missing": [] },
        "standard": { "total": 97, "ran": 61, "found": 0, "na": 11, "notrun": 8, "missing": [ { "name": "gitleaks 規則庫", "reason": "" }, { "name": "ESLint", "reason": "" }, { "name": "Semgrep 規則庫", "reason": "" } ] },
        "deep": { "total": 65, "ran": 48, "found": 0, "na": 11, "notrun": 6, "missing": [ { "name": "gitleaks 規則庫", "reason": "" }, { "name": "ESLint", "reason": "" }, { "name": "Semgrep 規則庫", "reason": "" } ] }
    }
    property var plannedChecks: checks
    property string filterCheck: ""
    property string filterCheckName: ""

    function showProjects() { page = "projects" }
    function addProject() {}
    function addProjectPath(folder) {}
    function openSampleProject() {}
    function openFeedback(kind) {}
    property var tutorialAreas: ({})
    property string tutorialWorksheet: "# 修改計畫:demo_shop(共 12 個問題)\n\n| T001 | 嚴重 | 外部輸入未經處理就組進 SQL | shop/api.py:16 |"
    function removeProject(rootPath) { notice = "已移除專案" }
    function saveProjectSettings(name, mode, excludes) { projectDefaultMode = mode; notice = "專案設定已儲存。" }
    function showCheck(id) { filterCheck = id; filterCheckName = id; page = "findings" }
    function clearCheckFilter() { filterCheck = ""; filterCheckName = "" }
    function refreshTools() {}

    function setPage(name) { page = name }
    function browseFolder() {}
    function setProjectPath(path) { projectPath = path }
    function setScanMode(mode) { scanMode = mode }
    function startScan(mode) { state = "scanning" }
    function cancelScan() { state = "results" }
    function openProject(rootPath) { projectPath = rootPath; state = "results"; page = "overview" }
    property string opening: ""        // 正在開啟的專案(點下去到畫面換好之間)
    property bool busyMark: false        // 側欄晶體要不要轉(不含背景算專案大小)
    property bool cancelling: false     // 已經按了取消檢測,還在等它停下來
    property real openingProgress: 0.0  // 開啟專案的進度(0 到 1)
    property string openingStep: ""     // 開啟專案時正在做什麼
    function openProjectSmooth(rootPath) { openProject(rootPath) }
    function loadScan(id) {}
    function loadScanSmooth(id) {}
    function backToSetup() { state = "results" }

    // ---- 每一次檢測的紀錄與失敗的細節(對應 backend.py 的 errorDetail / scanRuns)----
    property var errorDetail: ({ "message": "ValueError: 解析失敗", "type": "ValueError", "stage": "規則引擎檢測",
                                 "item": "app/service.py", "traceback": "Traceback (most recent call last):\n  File \"scan.py\", line 1\nValueError: 解析失敗",
                                 "logPath": "C:\\Users\\me\\AppData\\Local\\CodeReviewApp\\logs\\scan_run_3_20261126_101500.log", "runId": 3 })
    function copyErrorDetail() {}
    function openErrorLog(path) {}
    function copyRunDetail(runId) {}
    property var scanRuns: [
        { "id": 3, "startedText": "11/26 10:15", "duration": "", "modeLabel": "標準", "scopeText": "按模組:2 個", "moduleText": "app、app/db",
          "outcome": "failed", "outcomeLabel": "失敗", "scope": "modules", "files": 14, "stage": "規則引擎檢測",
          "error": "ValueError: 解析失敗", "detail": "Traceback (most recent call last):\n  ...", "modules": ["app", "app/db"] },
        { "id": 2, "startedText": "11/26 09:40", "duration": "2 分 10 秒", "modeLabel": "快速", "scopeText": "全專案,略過沒問題的檔案",
          "moduleText": "", "outcome": "succeeded", "outcomeLabel": "成功", "scope": "full", "files": 120, "stage": "",
          "error": "", "detail": "", "modules": [] },
        { "id": 1, "startedText": "11/25 18:02", "duration": "", "modeLabel": "標準", "scopeText": "全專案", "moduleText": "",
          "outcome": "interrupted", "outcomeLabel": "中斷", "scope": "full", "files": 120, "stage": "",
          "error": "檢測沒有正常結束:程式在檢測途中被關掉,或檢測行程當掉了。", "detail": "", "modules": [] }
    ]

    // ---- 檢測範圍:全專案或按模組(對應 backend.py 的 scanScope / moduleOverview)----
    property var scanScope: ({ "kind": "modules", "modules": ["app"], "expanded": ["app", "app/db"], "related": true,
                               "skipClean": true, "keepRelated": true, "files": 14, "total": 120, "summary": "這次檢測 1 個模組,連同相關的 1 個,共 14 個檔案(全專案 120 個)。",
                               "available": true, "reason": "", "ready": true, "aiBusy": false, "aiError": "", "aiReady": true, "aiDone": false, "picked": [], "pickedFiles": 0, "pickedModules": 1 })
    // ---- 功能地圖(對應 backend.py 的 featureMap / featureGraph / featureItems / searchFeatures)----
    property var featureMap: ({ "ready": true, "busy": false, "hasUi": true, "total": 6, "progress": -1, "step": "", "reason": "",
        "screens": [{ "id": "screen:ui/Main.qml", "kind": "screen", "label": "Main", "sub": "檢測專案", "path": "ui/Main.qml", "line": 1, "count": 2 }],
        "modules": [{ "id": "module:app", "label": "app", "sub": "8 個檔案", "count": 3 }] })
    property string featureSelected: ""
    property int featureDepth: 2
    readonly property var featureGraph: featureSelected === "" ? ({ "centre": "", "depth": featureDepth, "nodes": [], "edges": [], "hidden": 0 }) : ({
        "centre": featureSelected, "depth": featureDepth, "label": "開始檢測", "kind": "action", "hidden": 0,
        "nodes": [
            { "id": "action:ui/Main.qml:12", "kind": "action", "kindLabel": "按鈕與選項", "label": "開始檢測", "sub": "Button", "path": "ui/Main.qml", "line": 12, "hop": 0, "x": 0, "y": 0, "z": 0, "degree": 2 },
            { "id": "fn:app/scan.py:start", "kind": "function", "kindLabel": "函式", "label": "start", "sub": "app/scan.py", "path": "app/scan.py", "line": 8, "hop": 1, "x": 110, "y": 0, "z": 0, "degree": 3 },
            { "id": "table:runs", "kind": "table", "kindLabel": "資料表", "label": "runs", "sub": "", "path": "", "line": 0, "hop": 2, "x": 200, "y": 60, "z": -40, "degree": 1 }],
        "edges": [{ "a": 0, "b": 1, "kind": "calls", "hop": 1 }, { "a": 1, "b": 2, "kind": "writes", "hop": 2 }] })
    function featureItems(owner) {
        return owner.indexOf("screen:") === 0
            ? [{ "id": "action:ui/Main.qml:12", "kind": "action", "kindLabel": "按鈕與選項", "label": "開始檢測", "sub": "Button", "path": "ui/Main.qml", "line": 12, "degree": 2 }]
            : [{ "id": "fn:app/scan.py:start", "kind": "function", "kindLabel": "函式", "label": "start", "sub": "app/scan.py", "path": "app/scan.py", "line": 8, "degree": 3 }]
    }
    function searchFeatures(text) { return text === "" ? [] : featureItems("screen:").map(function (n) { n.match = ""; return n }) }
    function selectFeature(nodeId) { featureSelected = nodeId }
    function setFeatureDepth(depth) { featureDepth = Math.max(1, Math.min(5, depth)) }
    property string featureScreen: ""
    readonly property var featureShot: ({ "screen": featureScreen, "ready": false, "busy": false, "image": "", "width": 1440, "height": 900,
        "reason": "預覽模式不會真的畫出專案的畫面。", "hidden": 0,
        "hotspots": [{ "id": "action:ui/Main.qml:12", "label": "開始檢測", "x": 0.8, "y": 0.03, "w": 0.1, "h": 0.04 }] })
    function showFeatureScreen(screenId) { featureScreen = screenId }
    function featureBrowse(kind, text, expanded) {
        if (kind === "tables")
            return [{ "id": "table:runs", "kind": "table", "label": "runs", "sub": "3 個欄位", "folder": "", "count": 2, "depth": 1, "open": false, "writers": 1, "readers": 1 }]
        if (kind === "data")
            return [{ "id": "data:out:db", "kind": "data", "label": "去向:資料庫", "sub": "db", "folder": "", "count": 4, "depth": 1, "open": false, "writers": 4, "readers": 0 }]
        var rows = [{ "id": "module:app/scan.py", "kind": "module", "label": "scan.py", "sub": "檢測", "folder": "app", "count": 3, "depth": 1, "open": expanded === "module:app/scan.py" }]
        if (expanded === "module:app/scan.py")
            rows.push({ "id": "fn:app/scan.py:start", "kind": "function", "label": "start", "sub": "第 8 行", "folder": "app", "count": 3, "depth": 2, "open": false })
        return rows
    }
    // 可以操作的專案介面:預覽模式不會真的開另一個行程
    property var liveUi: ({ "state": "failed", "reason": "預覽模式不會啟動專案的介面。", "width": 0, "height": 0 })
    property var liveWindow: null
    function startLiveUi(screenId) {}
    function stopLiveUi() {}
    // 檢測台
    property var launchAdvice: ({ "kind": "changed", "text": "只改了 3 個檔案(約 6%),建議只檢查異動,其他沿用上一次的結果,最快。" })
    function launchChecks(mode) { return [{ "level": "ok", "text": "需要的檢查工具都裝好了。" }, { "level": "warn", "text": "沒有設定 AI:這個方式裡 AI 的部分會跳過。" }] }
    function setProjectDefaultMode(mode) { projectDefaultMode = mode }
    // 檢測台先選的方式:點過的優先;沒點過用預設,AI 不能用時不預選要 AI 的方式(和 backend.py 的 launchMode 一致)
    property bool aiUsable: true
    property string launchPicked: ""
    readonly property string launchMode: launchPicked !== "" ? launchPicked
        : (!aiUsable && ["standard", "deep", "full"].indexOf(projectDefaultMode) >= 0 ? "quick" : projectDefaultMode)
    function chooseLaunchMode(mode) { launchPicked = mode }
    function featureCode(nodeId) { return { "ok": true, "title": "start", "path": "app/scan.py", "focus": 8, "more": 0, "reason": "", "lines": [{ "n": 8, "t": "def start(mode):" }, { "n": 9, "t": "    return run(mode)" }] } }
    function openInEditor(path) {}
    // 異常紀錄(設定頁)
    property var incidentList: [{ "time": "2026-11-27 12:57:41", "kind": "crash", "kindLabel": "當機", "title": "上次 Argus 異常結束", "detail": "Faulting module name: Qt6Core.dll", "source": "啟動時檢查", "version": "0.2.0" }]
    function refreshIncidents() {}
    function clearIncidents() { incidentList = [] }
    function openIncidentFolder() {}
    function copyText(text) {}
    function setLiveWidth(width) {}
    function openLiveScreen(screenId) {}
    property int thumbRev: 0
    function screenThumb(screenId) { return "" }
    property var versionInfo: ({ "version": "0.2.0", "build": 19, "date": "2026-11-27", "label": "0.2.0 · 版次 19" })
    property var releaseNotes: [{ "build": 19, "version": "0.2.0", "date": "2026-11-27", "title": "版本與架構",
                                  "items": ["左下角顯示版本與版次", "設定 → 系統架構"] }]
    property var systemMap: ({ "total": 2, "layers": 2, "edges": [[1, 0]], "loading": false,
        "groups": [{ "key": "core", "color": "#FFD23F", "text": "檢測流程與共用", "count": 2 }],
        "nodes": [{ "path": "models.py", "key": "models.py", "name": "models.py", "state": "core", "group": "core", "color": "#FFD23F",
                    "layer": 0, "row": 0, "tip": "models.py", "px": -1, "py": 0, "pz": 0, "label": true },
                  { "path": "scan.py", "key": "scan.py", "name": "scan.py", "state": "core", "group": "core", "color": "#FFD23F",
                    "layer": 1, "row": 0, "tip": "scan.py", "px": 1, "py": 0, "pz": 0, "label": true }] })
    property var languageSupport: [
        { "language": "python", "label": "Python", "rules": 2, "dataflow": true, "graph": true, "ai": true, "depth": "深",
          "tools": [{ "name": "Ruff", "installed": true }, { "name": "Bandit", "installed": true }] },
        { "language": "csharp", "label": "C#", "rules": 9, "dataflow": false, "graph": true, "ai": true, "depth": "淺", "tools": [],
          "score": 3, "checks": 20, "files": 0 }]
    property var otherSupport: [{ "id": "cfg-docker", "name": "Dockerfile", "what": "以 root 執行、基底映像檔沒有版本。" }]
    property var projectFile: ({ "found": true, "exclude": ["generated"], "disable": ["B101:測試裡的 assert 是預期的寫法"], "severity": ["PX-DEBUG- → low"], "problems": [] })
    property var unsupportedFiles: [{ "label": "Lua", "count": 12 }, { "label": "Dart", "count": 3 }]
    property var moduleMap: ({ "hidden": 0, "layers": 3, "edges": [[0, 1], [1, 2], [0, 2]], "nodes": [
        { "key": "app", "layer": 2, "row": 0, "x": 0.2, "y": 0.4, "px": -0.6, "py": 0.1, "pz": 0.2, "files": 8, "changed": 4, "open": 6, "severe": 2, "score": 41.5,
          "why": "3 個檔案改過", "selected": true, "viaRelated": false },
        { "key": "app/db", "layer": 1, "row": 0, "x": 0.6, "y": 0.2, "px": 0.4, "py": 0.5, "pz": -0.3, "files": 6, "changed": 0, "open": 2, "severe": 0, "score": 7,
          "why": "2 個問題還沒處理", "selected": false, "viaRelated": true },
        { "key": "cli", "layer": 0, "row": 0, "x": 0.8, "y": 0.8, "px": 0.6, "py": -0.5, "pz": 0.4, "files": 3, "changed": 0, "open": 0, "severe": 0, "score": 0,
          "why": "沒有改過,也沒有待處理的問題", "selected": false, "viaRelated": false }] })
    property var moduleOverview: [
        { "key": "app", "name": "app", "files": 8, "loc": 1200, "changed": 3, "added": 1, "open": 6, "severe": 2,
          "dependsOn": ["app/db"], "usedBy": ["cli"], "dependsText": "app/db", "usedByText": "cli", "score": 41.5, "rank": 1,
          "why": "新加了 1 個檔案、3 個檔案改過、2 個嚴重問題還沒處理", "selected": true, "viaRelated": false, "aiReason": "", "aiRank": 0 },
        { "key": "app/db", "name": "app/db", "files": 6, "loc": 640, "changed": 0, "added": 0, "open": 2, "severe": 0,
          "dependsOn": [], "usedBy": ["app", "cli"], "dependsText": "", "usedByText": "app、cli", "score": 7, "rank": 2,
          "why": "2 個問題還沒處理、2 個模組依賴它", "selected": false, "viaRelated": true, "aiReason": "", "aiRank": 0 },
        { "key": "cli", "name": "cli", "files": 3, "loc": 210, "changed": 0, "added": 0, "open": 0, "severe": 0,
          "dependsOn": ["app", "app/db"], "usedBy": [], "dependsText": "app、app/db", "usedByText": "", "score": 0, "rank": 3,
          "why": "沒有改過,也沒有待處理的問題", "selected": false, "viaRelated": false, "aiReason": "", "aiRank": 0 }
    ]
    function setScanScopeKind(kind) {}
    function toggleScanModule(key) {}
    function setScanModules(keys) {}
    function toggleScanFile(path) {}
    function setScanFiles(paths) {}
    function addScanFileNeighbours(path, direction) {}
    function clearScanSelection() {}
    property var trustRequest: ({})
    property bool projectTrusted: true
    function trustProject() {}
    function declineTrust() {}
    function revokeTrust() {}
    property var aboutInfo: ({ "license": "授權條款", "privacy": "隱私說明", "lgpl": "LGPL" })
    property var scanComparison: ({ "active": false })
    function compareScans(fromId, toId) { scanComparison = { "active": true, "fromId": fromId, "toId": toId, "fromVersion": 1, "toVersion": 2, "newCount": 1, "fixedCount": 0, "bothCount": 3, "new": [{ "fingerprint": "f1", "ruleId": "B602", "title": "示範問題", "severity": "high", "location": "app/main.py:12" }], "fixed": [], "newBySeverity": {}, "fixedBySeverity": {}, "loading": false } }
    function clearComparison() { scanComparison = { "active": false } }
    property var askSuggestions: [{ "question": "backend.py 有 3 個嚴重或高風險的問題,應該先修哪一個?為什麼?", "basis": "這個檔案的嚴重與高風險問題最多(3 個):app/backend.py", "kind": "scan" },
                                  { "question": "哪些函式會寫入資料庫?", "basis": "通用", "kind": "generic" }]
    property var noiseFilter: ({ "on": true, "total": 2, "measured": true, "preview": false, "rules": [
        { "key": "leak", "label": "資源沒有關閉", "why": "檔案或連線沒有關閉屬於資源管理,不是資安漏洞", "count": 2, "enabled": true,
          "examples": [{ "rule": "AI-logic", "title": "檔案沒有關閉", "location": "app/io.py:12" }] },
        { "key": "dos", "label": "阻斷服務、資源耗盡", "why": "多半要看部署與流量;常常是誤報", "count": 0, "enabled": true, "examples": [] }] })
    function setNoiseFilter(on) { noiseFilter = Object.assign({}, noiseFilter, { "on": on }) }
    function setNoiseRule(key, on) {}
    property var reviewScope: ({ "total": 40, "aiSeen": 32, "reused": 10, "unseenTotal": 8, "aiUsed": true, "skippedTotal": 1,
        "gates": [{ "key": "quote", "text": "引用的程式碼和那幾行對不上(列為僅供參考)", "count": 2 }],
        "byReason": [{ "key": "withheld", "text": "專案設定指定不送給 AI", "count": 8 }],
        "unseen": [{ "path": "app/secret_config.py", "reason": "withheld", "reasonText": "專案設定指定不送給 AI" }] })
    property string askReady: ""
    property var exportBatches: ({ "total": 40, "count": 2, "first": 25, "limit": 25, "firstFiles": 6, "firstWorst": "嚴重" })
    property var answerNotes: []
    function saveAnswerNote(i) {}
    function deleteAnswerNote(q) {}
    function notesForFile(p) { return [] }
    property bool autoScan: false
    function setAutoScan(on) { autoScan = on }
    property bool historySecrets: true
    function setHistorySecrets(on) { historySecrets = on }
    function similarCount(fp) { return 3 }
    function ruleNoiseHint(fp) { return { "noisy": false } }
    function markSimilar(fp, mark, reason) {}
    function changeReasons(id) { return "改到金額;沒有對應的測試" }
    property var variants: ({ "active": false, "items": [], "total": 0, "byLevel": [], "fingerprint": "" })
    property var lineBlame: ({ "author": "", "date": "", "summary": "", "commit": "" })
    property var fileHistory: []
    function findVariants(fp) {}
    function snoozeFinding(fingerprint, days) { }
    property int batchLimit: 25
    function setBatchLimit(value) { batchLimit = value }
    function exportAllBatches() { }
    property bool byOwnerBatches: false
    function setBatchByOwner(on) { byOwnerBatches = on }
    property int importedCount: 0
    property var ownerLoad: []
    function importSarif() { }
    function clearImported() { }
    property bool weeklyDue: false
    function copyWeeklyReport() { }
    property var dataUsage: ({ "home": "C:/Users/me/AppData/Local/CodeReviewApp", "total": 270000000, "totalText": "257.5 MB",
        "areas": [{ "key": "database", "label": "檢測紀錄", "bytes": 170000000, "text": "162.1 MB", "note": "每一次檢測的結果、問題、標記、稽核紀錄" },
                  { "key": "reports", "label": "HTML 報告", "bytes": 40000000, "text": "38.1 MB", "note": "每次檢測自動存一份;匯出的報表在你選的位置,不在這裡" }],
        "policy": { "keep_scans": 0, "keep_reports_days": 0, "keep_logs_days": 0 }, "plan": { "empty": true }, "loading": false })
    function setRetention(key, value) {}
    function runCleanup() { notice = "照現在的規則,沒有要清理的東西。" }
    property var thirdParty: ({ "rows": [{ "name": "PySide6", "version": "6.11", "license": "LGPL-3.0" }], "loading": false })
    property string maintenanceText: ""
    property var updateInfo: ({})
    property var aiTest: ({})
    property string updateUrl: ""
    property bool tourDone: true
    function exportDiagnostics() {}
    function backupData() {}
    function restoreData() {}
    function checkUpdate(url) {}
    property var updateOffer: ({})
    property bool updateAuto: true
    property string updateSkipped: ""
    function openUpdate() {}
    function skipUpdate() {}
    function dismissUpdate() {}
    function setUpdateAuto(on) {}
    function testAiConnection() {}
    function setTourDone(done) {}
    property var job: ({})
    function jobProgress() { return -1 }
    property string language: "zh_TW"
    property var uiLanguages: [{ "code": "zh_TW", "name": "繁體中文" }, { "code": "zh_CN", "name": "简体中文" }, { "code": "en", "name": "English" },
        { "code": "ja", "name": "日本語" }, { "code": "ko", "name": "한국어" }, { "code": "es", "name": "Español" },
        { "code": "fr", "name": "Français" }, { "code": "de", "name": "Deutsch" }, { "code": "pt_BR", "name": "Português (Brasil)" }]
    function setLanguage(code) { languageSetting = code; language = code === "auto" ? detectedLanguage : code }
    function setQuickPick(key, on) {}
    function addScanFiles(paths) {}
    property var quickPicks: [{ "key": "added", "label": "新加的", "count": 2, "on": false },
                              { "key": "changed", "label": "上一次之後改過的", "count": 5, "on": true }]
    function searchScopeFiles(text) {
        return text ? [{ "path": "app/db/models.py", "name": "models.py", "folder": "app/db", "picked": false, "uses": 2, "usedBy": 5 }] : []
    }
    function setScanRelated(on) {}
    function setSkipClean(on) {}
    function setKeepRelated(on) {}
    function selectTopModules(count) {}
    function suggestModulesWithAi() {}
    function setFilter(severity, text, status, source, author) {
        filterSeverity = severity; filterText = text; filterStatus = status; filterSource = source
        filterAuthor = author || ""
    }
    function selectFinding(index) { selectedIndex = index }
    function showFinding(fingerprint) { page = "findings" }
    function showFile(path) { filterText = path; page = "findings" }
    property bool canUndo: false
    function undoMark() { canUndo = false }
    function paletteSearch(text) {
        return text === "" ? [] : [{ "kind": "finding", "label": "SQL 指令直接拼接使用者輸入", "detail": "app/db.py:42", "key": "f1", "severity": "high" },
                                    { "kind": "file", "label": "db.py", "detail": "app/db.py", "key": "app/db.py", "severity": "" }]
    }
    function markFinding(fingerprint, mark, reason) {}
    function clearMark(fingerprint) {}
    function openSelectedFile() {}
    function copySelectedLocation() { notice = "已複製 " + selected.location }
    function selectNode(id) {
        var found = {}
        for (var i = 0; i < graph.nodes.length; i++) {
            if (graph.nodes[i].id === id)
                found = graph.nodes[i]
        }
        selectedNode = found
    }
    function openReport() { return "" }
    function copyCiTemplate(kind) { notice = "已複製 GitHub Actions 設定。裡面安裝 Argus 那一行,請改成你們放 Argus 的位置。" }
    function copyScanCommand(mode) { notice = "已複製命令列。放在 CI 時可以加上 --gate:品質門檻沒過就以結束碼 2 擋下。" }
    function copyMarkdownSummary() { notice = "已複製 Markdown 摘要,可以貼到 PR、聊天室或 CI 的工作摘要。" }
    function exportCsv() { notice = "已匯出 30 筆" }
    function openDataFolder() {}
    function saveSettings(providerName, claudeModelName, ollamaModelName, host, cap, adversarialOn) {
        provider = providerName; notice = "設定已儲存,下次檢測開始使用。"
    }
    function saveApiKey(key) { notice = "金鑰已加密存在這台電腦,下次檢測開始使用。"; return true }
    function clearApiKey() { claudeKeySaved = false }
    function testOllama() { ollamaStatus = "已連上,找到 2 個模型。"; ollamaModels = ["qwen2.5-coder:14b", "llama3.3"] }
    function dismissNotice() { notice = "" }
    // 快捷鍵的寫法跟著系統(真的後端在 macOS 把 Ctrl+K 寫成 ⌘K)
    function keyText(keys) { return Qt.platform.os === "osx" ? keys.replace(/Ctrl\+/g, "⌘").replace(/Shift\+/g, "⇧") : keys }

    // ---- 立體網狀圖 ----
    property ListModel neuro: ListModel {
        ListElement { path: "app/api/auth.py"; label: "auth.py"; district: "app/api"; language: "python"; loc: 160; size: 0.232; risk: 5.0; issues: 1; severity: "high"; category: "security"; core: false; usedBy: 2; dependsOn: 4; level: 3; hot: true; focus: false; sx: 0.11; sy: 1.196; sz: -1.259; kx: 0.12; ky: 0.233; kz: -7.067; vx: 5.162; vy: 0.303; vz: 0.794 }
        ListElement { path: "app/api/deps.py"; label: "deps.py"; district: "app/api"; language: "python"; loc: 40; size: 0.251; risk: 0.5; issues: 1; severity: "low"; category: "maintainability"; core: true; usedBy: 8; dependsOn: 3; level: 3; hot: true; focus: false; sx: 0.036; sy: 0.122; sz: -0.406; kx: 4.921; ky: -0.641; kz: 5.193; vx: -4.606; vy: 0.262; vz: -0.905 }
        ListElement { path: "app/api/health.py"; label: "health.py"; district: "app/api"; language: "python"; loc: 620; size: 0.33; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 4; level: 3; hot: false; focus: false; sx: 1.476; sy: 1.765; sz: 1.925; kx: 0.253; ky: 0.634; kz: 0.0; vx: 0.253; vy: 0.634; vz: 0.0 }
        ListElement { path: "app/api/orders.py"; label: "orders.py"; district: "app/api"; language: "python"; loc: 110; size: 0.214; risk: 7.0; issues: 2; severity: "high"; category: "security"; core: false; usedBy: 2; dependsOn: 4; level: 3; hot: true; focus: false; sx: 0.875; sy: 0.979; sz: 1.142; kx: -1.462; ky: -0.857; kz: -5.954; vx: 6.152; vy: -0.365; vz: -1.408 }
        ListElement { path: "app/api/payments.py"; label: "payments.py"; district: "app/api"; language: "python"; loc: 380; size: 0.287; risk: 5.0; issues: 1; severity: "high"; category: "security"; core: false; usedBy: 1; dependsOn: 4; level: 3; hot: true; focus: false; sx: -0.748; sy: 1.414; sz: 0.685; kx: 0.409; ky: 0.617; kz: -5.696; vx: 6.54; vy: 0.58; vz: 0.0 }
        ListElement { path: "app/api/reports.py"; label: "reports.py"; district: "app/api"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "performance"; core: false; usedBy: 1; dependsOn: 4; level: 3; hot: true; focus: false; sx: 1.395; sy: 0.544; sz: -0.887; kx: 0.73; ky: 0.422; kz: 5.696; vx: -6.497; vy: 0.0; vz: 1.744 }
        ListElement { path: "app/api/schemas.py"; label: "schemas.py"; district: "app/api"; language: "python"; loc: 240; size: 0.254; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 4; level: 3; hot: false; focus: false; sx: -2.607; sy: 1.412; sz: -0.461; kx: 0.764; ky: 0.725; kz: 0.996; vx: 0.764; vy: 0.725; vz: 0.996 }
        ListElement { path: "app/api/users.py"; label: "users.py"; district: "app/api"; language: "python"; loc: 70; size: 0.197; risk: 0.5; issues: 1; severity: "low"; category: "error-handling"; core: false; usedBy: 2; dependsOn: 4; level: 3; hot: true; focus: false; sx: -1.541; sy: 0.761; sz: -0.273; kx: -5.184; ky: 0.58; kz: 0.0; vx: -5.241; vy: 0.673; vz: 1.027 }
        ListElement { path: "app/api/webhooks.py"; label: "webhooks.py"; district: "app/api"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "error-handling"; core: false; usedBy: 1; dependsOn: 4; level: 3; hot: true; focus: false; sx: -0.444; sy: 0.326; sz: 1.651; kx: -6.562; ky: 0.303; kz: 0.794; vx: -6.892; vy: -0.292; vz: -1.663 }
        ListElement { path: "app/cli.py"; label: "cli.py"; district: "app"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "maintainability"; core: false; usedBy: 0; dependsOn: 1; level: 3; hot: true; focus: false; sx: -1.255; sy: 2.471; sz: 1.15; kx: 2.995; ky: -1.398; kz: 3.845; vx: -4.26; vy: -0.609; vz: 0.646 }
        ListElement { path: "app/config.py"; label: "config.py"; district: "app"; language: "python"; loc: 160; size: 0.302; risk: 2.0; issues: 1; severity: "medium"; category: "security"; core: true; usedBy: 9; dependsOn: 0; level: 3; hot: true; focus: false; sx: -0.217; sy: 0.205; sz: 0.199; kx: 0.943; ky: -0.262; kz: -4.466; vx: -1.627; vy: -0.208; vz: 5.741 }
        ListElement { path: "app/db/migrate.py"; label: "migrate.py"; district: "app/db"; language: "python"; loc: 70; size: 0.197; risk: 2.0; issues: 1; severity: "medium"; category: "data-consistency"; core: false; usedBy: 0; dependsOn: 0; level: 3; hot: true; focus: false; sx: 2.368; sy: 1.059; sz: -1.507; kx: 4.77; ky: 0.0; kz: 0.848; vx: -0.383; vy: -1.181; vz: 7.452 }
        ListElement { path: "app/db/models.py"; label: "models.py"; district: "app/db"; language: "python"; loc: 160; size: 0.302; risk: 2.0; issues: 1; severity: "medium"; category: "data-consistency"; core: true; usedBy: 7; dependsOn: 1; level: 2; hot: true; focus: true; sx: 0.29; sy: 0.0; sz: 0.378; kx: 6.292; ky: 0.534; kz: 0.0; vx: 1.395; vy: -0.669; vz: 5.141 }
        ListElement { path: "app/db/queries.py"; label: "queries.py"; district: "app/db"; language: "python"; loc: 40; size: 0.251; risk: 10.0; issues: 1; severity: "critical"; category: "security"; core: true; usedBy: 8; dependsOn: 1; level: 2; hot: true; focus: false; sx: 0.383; sy: -0.316; sz: -0.244; kx: 0.857; ky: -1.531; kz: -6.241; vx: 0.0; vy: 0.0; vz: -6.028 }
        ListElement { path: "app/db/seed.py"; label: "seed.py"; district: "app/db"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "data-consistency"; core: false; usedBy: 0; dependsOn: 0; level: 2; hot: true; focus: false; sx: -0.757; sy: 0.706; sz: 2.816; kx: 5.794; ky: -1.007; kz: -1.121; vx: -7.713; vy: -0.948; vz: 0.695 }
        ListElement { path: "app/db/session.py"; label: "session.py"; district: "app/db"; language: "python"; loc: 160; size: 0.302; risk: 0.5; issues: 1; severity: "low"; category: "resource"; core: true; usedBy: 12; dependsOn: 1; level: 2; hot: true; focus: false; sx: -0.489; sy: -0.148; sz: -0.086; kx: -3.297; ky: 0.422; kz: -4.027; vx: -5.939; vy: 0.798; vz: -1.018 }
        ListElement { path: "app/errors.py"; label: "errors.py"; district: "app"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "error-handling"; core: false; usedBy: 0; dependsOn: 1; level: 2; hot: true; focus: false; sx: 0.186; sy: 2.118; sz: -2.117; kx: -5.572; ky: -0.365; kz: -1.408; vx: -5.318; vy: -1.308; vz: -1.517 }
        ListElement { path: "app/logging_setup.py"; label: "logging_setup.py"; district: "app"; language: "python"; loc: 240; size: 0.254; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 2; dependsOn: 0; level: 2; hot: false; focus: false; sx: 0.605; sy: 1.631; sz: 0.0; kx: -1.455; ky: 0.565; kz: -0.257; vx: -1.455; vy: 0.565; vz: -0.257 }
        ListElement { path: "app/main.py"; label: "main.py"; district: "app"; language: "python"; loc: 240; size: 0.254; risk: 0.5; issues: 1; severity: "low"; category: "maintainability"; core: false; usedBy: 0; dependsOn: 8; level: 2; hot: true; focus: false; sx: 1.014; sy: 2.824; sz: 0.0; kx: 3.228; ky: 0.473; kz: 4.76; vx: -6.536; vy: 0.829; vz: 0.465 }
        ListElement { path: "app/services/audit.py"; label: "audit.py"; district: "app/services"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "resource"; core: false; usedBy: 0; dependsOn: 3; level: 2; hot: true; focus: false; sx: -1.373; sy: 0.353; sz: -2.644; kx: -4.872; ky: -0.661; kz: -3.254; vx: -5.609; vy: -1.686; vz: 1.336 }
        ListElement { path: "app/services/billing.py"; label: "billing.py"; district: "app/services"; language: "python"; loc: 110; size: 0.214; risk: 7.0; issues: 2; severity: "high"; category: "logic"; core: false; usedBy: 3; dependsOn: 4; level: 2; hot: true; focus: false; sx: -1.58; sy: -0.326; sz: 0.652; kx: 4.126; ky: -1.007; kz: -5.149; vx: 6.689; vy: -1.232; vz: 0.862 }
        ListElement { path: "app/services/inventory.py"; label: "inventory.py"; district: "app/services"; language: "python"; loc: 240; size: 0.254; risk: 2.0; issues: 1; severity: "medium"; category: "logic"; core: false; usedBy: 3; dependsOn: 3; level: 2; hot: true; focus: false; sx: -0.8; sy: 0.109; sz: -1.541; kx: 3.102; ky: 0.0; kz: -3.179; vx: -0.649; vy: 0.705; vz: 6.623 }
        ListElement { path: "app/services/mailer.py"; label: "mailer.py"; district: "app/services"; language: "python"; loc: 40; size: 0.181; risk: 0.5; issues: 1; severity: "low"; category: "error-handling"; core: false; usedBy: 2; dependsOn: 3; level: 2; hot: true; focus: false; sx: 0.468; sy: -0.761; sz: 1.493; kx: -5.035; ky: -1.232; kz: 0.862; vx: -6.778; vy: -2.081; vz: -0.435 }
        ListElement { path: "app/services/pricing.py"; label: "pricing.py"; district: "app/services"; language: "python"; loc: 240; size: 0.254; risk: 2.0; issues: 1; severity: "medium"; category: "architecture"; core: false; usedBy: 3; dependsOn: 4; level: 2; hot: true; focus: false; sx: 1.631; sy: -0.109; sz: 0.596; kx: -4.027; ky: 0.0; kz: 4.027; vx: 0.11; vy: 0.509; vz: 4.776 }
        ListElement { path: "app/services/search.py"; label: "search.py"; district: "app/services"; language: "python"; loc: 40; size: 0.181; risk: 2.0; issues: 1; severity: "medium"; category: "performance"; core: false; usedBy: 0; dependsOn: 3; level: 2; hot: true; focus: false; sx: 2.818; sy: 0.0; sz: 1.029; kx: -0.844; ky: -0.661; kz: 6.469; vx: -0.443; vy: -1.735; vz: 5.176 }
        ListElement { path: "app/services/shipping.py"; label: "shipping.py"; district: "app/services"; language: "python"; loc: 70; size: 0.197; risk: 0.5; issues: 1; severity: "low"; category: "maintainability"; core: false; usedBy: 3; dependsOn: 3; level: 1; hot: false; focus: false; sx: 0.701; sy: -0.544; sz: -1.497; kx: 4.152; ky: 0.0; kz: 2.609; vx: -7.52; vy: 0.49; vz: -0.264 }
        ListElement { path: "app/util.py"; label: "util.py"; district: "app"; language: "python"; loc: 620; size: 0.4; risk: 0.5; issues: 1; severity: "low"; category: "maintainability"; core: true; usedBy: 9; dependsOn: 0; level: 1; hot: false; focus: false; sx: 0.128; sy: 0.213; sz: 0.0; kx: 4.48; ky: 0.604; kz: 4.027; vx: -5.764; vy: 0.634; vz: 0.0 }
        ListElement { path: "scripts/backup.py"; label: "backup.py"; district: "scripts"; language: "python"; loc: 240; size: 0.254; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 1; level: 1; hot: false; focus: false; sx: 1.236; sy: -0.706; sz: -2.641; kx: 1.397; ky: 0.363; kz: -0.888; vx: 1.397; vy: 0.363; vz: -0.888 }
        ListElement { path: "scripts/import_csv.py"; label: "import_csv.py"; district: "scripts"; language: "python"; loc: 620; size: 0.33; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 1; level: 1; hot: false; focus: false; sx: -2.754; sy: -0.353; sz: 1.137; kx: -0.488; ky: 0.841; kz: 0.447; vx: -0.488; vy: 0.841; vz: 0.447 }
        ListElement { path: "tests/conftest.py"; label: "conftest.py"; district: "tests"; language: "python"; loc: 70; size: 0.197; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 3; dependsOn: 0; level: 1; hot: false; focus: false; sx: -1.245; sy: -0.979; sz: -0.721; kx: -1.762; ky: -0.729; kz: 0.728; vx: -1.762; vy: -0.729; vz: 0.728 }
        ListElement { path: "tests/test_auth.py"; label: "test_auth.py"; district: "tests"; language: "python"; loc: 40; size: 0.181; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 2; level: 1; hot: false; focus: false; sx: -1.222; sy: -2.118; sz: 1.738; kx: 0.499; ky: -1.4; kz: 1.592; vx: 0.499; vy: -1.4; vz: 1.592 }
        ListElement { path: "tests/test_billing.py"; label: "test_billing.py"; district: "tests"; language: "python"; loc: 160; size: 0.232; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 1; level: 1; hot: false; focus: false; sx: 2.369; sy: -1.765; sz: -0.521; kx: 1.804; ky: -0.421; kz: 0.659; vx: 1.804; vy: -0.421; vz: 0.659 }
        ListElement { path: "tests/test_orders.py"; label: "test_orders.py"; district: "tests"; language: "python"; loc: 240; size: 0.254; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 2; level: 1; hot: false; focus: false; sx: 0.84; sy: -1.059; sz: 2.678; kx: -0.465; ky: 0.128; kz: 1.728; vx: -0.465; vy: 0.128; vz: 1.728 }
        ListElement { path: "tests/test_pricing.py"; label: "test_pricing.py"; district: "tests"; language: "python"; loc: 40; size: 0.181; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 1; level: 1; hot: false; focus: false; sx: -0.219; sy: -2.471; sz: -1.688; kx: -1.199; ky: -1.76; kz: -0.695; vx: -1.199; vy: -1.76; vz: -0.695 }
        ListElement { path: "tests/test_users.py"; label: "test_users.py"; district: "tests"; language: "python"; loc: 240; size: 0.254; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 2; level: 0; hot: false; focus: false; sx: -2.29; sy: -1.412; sz: -1.327; kx: -0.866; ky: -0.135; kz: -1.668; vx: -0.866; vy: -0.135; vz: -1.668 }
        ListElement { path: "web/src/api.js"; label: "api.js"; district: "web/src"; language: "javascript"; loc: 240; size: 0.324; risk: 2.0; issues: 1; severity: "medium"; category: "security"; core: true; usedBy: 4; dependsOn: 0; level: 0; hot: false; focus: false; sx: -0.078; sy: -0.502; sz: 0.291; kx: -0.741; ky: 0.58; kz: -5.017; vx: 0.921; vy: 0.191; vz: 7.23 }
        ListElement { path: "web/src/app.js"; label: "app.js"; district: "web/src"; language: "javascript"; loc: 70; size: 0.197; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 0; dependsOn: 4; level: 0; hot: false; focus: false; sx: 0.775; sy: -2.824; sz: 0.653; kx: 0.775; ky: -1.056; kz: -1.656; vx: 0.775; vy: -1.056; vz: -1.656 }
        ListElement { path: "web/src/cart.js"; label: "cart.js"; district: "web/src"; language: "javascript"; loc: 380; size: 0.287; risk: 2.0; issues: 1; severity: "medium"; category: "logic"; core: false; usedBy: 1; dependsOn: 1; level: 0; hot: false; focus: false; sx: 1.234; sy: -1.196; sz: -0.271; kx: 4.624; ky: 0.534; kz: -4.027; vx: 0.348; vy: 0.629; vz: 6.028 }
        ListElement { path: "web/src/checkout.js"; label: "checkout.js"; district: "web/src"; language: "javascript"; loc: 380; size: 0.287; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 1; dependsOn: 1; level: 0; hot: false; focus: false; sx: -0.583; sy: -1.414; sz: 0.83; kx: 0.086; ky: 0.828; kz: -0.983; vx: 0.086; vy: 0.828; vz: -0.983 }
        ListElement { path: "web/src/store.js"; label: "store.js"; district: "web/src"; language: "javascript"; loc: 40; size: 0.181; risk: 0.0; issues: 0; severity: ""; category: ""; core: false; usedBy: 1; dependsOn: 1; level: 0; hot: false; focus: false; sx: -0.078; sy: -1.631; sz: -0.6; kx: 0.833; ky: -2.134; kz: -0.183; vx: 0.833; vy: -2.134; vz: -0.183 }
    }
    property var neuroPoints: [[0.11, 1.196, -1.259, 0.12, 0.233, -7.067, 5.162, 0.303, 0.794], [0.036, 0.122, -0.406, 4.921, -0.641, 5.193, -4.606, 0.262, -0.905], [1.476, 1.765, 1.925, 0.253, 0.634, 0.0, 0.253, 0.634, 0.0], [0.875, 0.979, 1.142, -1.462, -0.857, -5.954, 6.152, -0.365, -1.408], [-0.748, 1.414, 0.685, 0.409, 0.617, -5.696, 6.54, 0.58, 0.0], [1.395, 0.544, -0.887, 0.73, 0.422, 5.696, -6.497, 0.0, 1.744], [-2.607, 1.412, -0.461, 0.764, 0.725, 0.996, 0.764, 0.725, 0.996], [-1.541, 0.761, -0.273, -5.184, 0.58, 0.0, -5.241, 0.673, 1.027], [-0.444, 0.326, 1.651, -6.562, 0.303, 0.794, -6.892, -0.292, -1.663], [-1.255, 2.471, 1.15, 2.995, -1.398, 3.845, -4.26, -0.609, 0.646], [-0.217, 0.205, 0.199, 0.943, -0.262, -4.466, -1.627, -0.208, 5.741], [2.368, 1.059, -1.507, 4.77, 0.0, 0.848, -0.383, -1.181, 7.452], [0.29, 0.0, 0.378, 6.292, 0.534, 0.0, 1.395, -0.669, 5.141], [0.383, -0.316, -0.244, 0.857, -1.531, -6.241, 0.0, 0.0, -6.028], [-0.757, 0.706, 2.816, 5.794, -1.007, -1.121, -7.713, -0.948, 0.695], [-0.489, -0.148, -0.086, -3.297, 0.422, -4.027, -5.939, 0.798, -1.018], [0.186, 2.118, -2.117, -5.572, -0.365, -1.408, -5.318, -1.308, -1.517], [0.605, 1.631, 0.0, -1.455, 0.565, -0.257, -1.455, 0.565, -0.257], [1.014, 2.824, 0.0, 3.228, 0.473, 4.76, -6.536, 0.829, 0.465], [-1.373, 0.353, -2.644, -4.872, -0.661, -3.254, -5.609, -1.686, 1.336], [-1.58, -0.326, 0.652, 4.126, -1.007, -5.149, 6.689, -1.232, 0.862], [-0.8, 0.109, -1.541, 3.102, 0.0, -3.179, -0.649, 0.705, 6.623], [0.468, -0.761, 1.493, -5.035, -1.232, 0.862, -6.778, -2.081, -0.435], [1.631, -0.109, 0.596, -4.027, 0.0, 4.027, 0.11, 0.509, 4.776], [2.818, 0.0, 1.029, -0.844, -0.661, 6.469, -0.443, -1.735, 5.176], [0.701, -0.544, -1.497, 4.152, 0.0, 2.609, -7.52, 0.49, -0.264], [0.128, 0.213, 0.0, 4.48, 0.604, 4.027, -5.764, 0.634, 0.0], [1.236, -0.706, -2.641, 1.397, 0.363, -0.888, 1.397, 0.363, -0.888], [-2.754, -0.353, 1.137, -0.488, 0.841, 0.447, -0.488, 0.841, 0.447], [-1.245, -0.979, -0.721, -1.762, -0.729, 0.728, -1.762, -0.729, 0.728], [-1.222, -2.118, 1.738, 0.499, -1.4, 1.592, 0.499, -1.4, 1.592], [2.369, -1.765, -0.521, 1.804, -0.421, 0.659, 1.804, -0.421, 0.659], [0.84, -1.059, 2.678, -0.465, 0.128, 1.728, -0.465, 0.128, 1.728], [-0.219, -2.471, -1.688, -1.199, -1.76, -0.695, -1.199, -1.76, -0.695], [-2.29, -1.412, -1.327, -0.866, -0.135, -1.668, -0.866, -0.135, -1.668], [-0.078, -0.502, 0.291, -0.741, 0.58, -5.017, 0.921, 0.191, 7.23], [0.775, -2.824, 0.653, 0.775, -1.056, -1.656, 0.775, -1.056, -1.656], [1.234, -1.196, -0.271, 4.624, 0.534, -4.027, 0.348, 0.629, 6.028], [-0.583, -1.414, 0.83, 0.086, 0.828, -0.983, 0.086, 0.828, -0.983], [-0.078, -1.631, -0.6, 0.833, -2.134, -0.183, 0.833, -2.134, -0.183]]
    property var neuroIndex: [{"path": "app/api/auth.py", "label": "auth.py", "district": "app/api", "loc": 160, "size": 0.232, "issues": 1, "severity": "high", "category": "security", "core": false, "usedBy": 2, "dependsOn": 4}, {"path": "app/api/deps.py", "label": "deps.py", "district": "app/api", "loc": 40, "size": 0.251, "issues": 1, "severity": "low", "category": "maintainability", "core": true, "usedBy": 8, "dependsOn": 3}, {"path": "app/api/health.py", "label": "health.py", "district": "app/api", "loc": 620, "size": 0.33, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 4}, {"path": "app/api/orders.py", "label": "orders.py", "district": "app/api", "loc": 110, "size": 0.214, "issues": 2, "severity": "high", "category": "security", "core": false, "usedBy": 2, "dependsOn": 4}, {"path": "app/api/payments.py", "label": "payments.py", "district": "app/api", "loc": 380, "size": 0.287, "issues": 1, "severity": "high", "category": "security", "core": false, "usedBy": 1, "dependsOn": 4}, {"path": "app/api/reports.py", "label": "reports.py", "district": "app/api", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "performance", "core": false, "usedBy": 1, "dependsOn": 4}, {"path": "app/api/schemas.py", "label": "schemas.py", "district": "app/api", "loc": 240, "size": 0.254, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 4}, {"path": "app/api/users.py", "label": "users.py", "district": "app/api", "loc": 70, "size": 0.197, "issues": 1, "severity": "low", "category": "error-handling", "core": false, "usedBy": 2, "dependsOn": 4}, {"path": "app/api/webhooks.py", "label": "webhooks.py", "district": "app/api", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "error-handling", "core": false, "usedBy": 1, "dependsOn": 4}, {"path": "app/cli.py", "label": "cli.py", "district": "app", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "maintainability", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "app/config.py", "label": "config.py", "district": "app", "loc": 160, "size": 0.302, "issues": 1, "severity": "medium", "category": "security", "core": true, "usedBy": 9, "dependsOn": 0}, {"path": "app/db/migrate.py", "label": "migrate.py", "district": "app/db", "loc": 70, "size": 0.197, "issues": 1, "severity": "medium", "category": "data-consistency", "core": false, "usedBy": 0, "dependsOn": 0}, {"path": "app/db/models.py", "label": "models.py", "district": "app/db", "loc": 160, "size": 0.302, "issues": 1, "severity": "medium", "category": "data-consistency", "core": true, "usedBy": 7, "dependsOn": 1}, {"path": "app/db/queries.py", "label": "queries.py", "district": "app/db", "loc": 40, "size": 0.251, "issues": 1, "severity": "critical", "category": "security", "core": true, "usedBy": 8, "dependsOn": 1}, {"path": "app/db/seed.py", "label": "seed.py", "district": "app/db", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "data-consistency", "core": false, "usedBy": 0, "dependsOn": 0}, {"path": "app/db/session.py", "label": "session.py", "district": "app/db", "loc": 160, "size": 0.302, "issues": 1, "severity": "low", "category": "resource", "core": true, "usedBy": 12, "dependsOn": 1}, {"path": "app/errors.py", "label": "errors.py", "district": "app", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "error-handling", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "app/logging_setup.py", "label": "logging_setup.py", "district": "app", "loc": 240, "size": 0.254, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 2, "dependsOn": 0}, {"path": "app/main.py", "label": "main.py", "district": "app", "loc": 240, "size": 0.254, "issues": 1, "severity": "low", "category": "maintainability", "core": false, "usedBy": 0, "dependsOn": 8}, {"path": "app/services/audit.py", "label": "audit.py", "district": "app/services", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "resource", "core": false, "usedBy": 0, "dependsOn": 3}, {"path": "app/services/billing.py", "label": "billing.py", "district": "app/services", "loc": 110, "size": 0.214, "issues": 2, "severity": "high", "category": "logic", "core": false, "usedBy": 3, "dependsOn": 4}, {"path": "app/services/inventory.py", "label": "inventory.py", "district": "app/services", "loc": 240, "size": 0.254, "issues": 1, "severity": "medium", "category": "logic", "core": false, "usedBy": 3, "dependsOn": 3}, {"path": "app/services/mailer.py", "label": "mailer.py", "district": "app/services", "loc": 40, "size": 0.181, "issues": 1, "severity": "low", "category": "error-handling", "core": false, "usedBy": 2, "dependsOn": 3}, {"path": "app/services/pricing.py", "label": "pricing.py", "district": "app/services", "loc": 240, "size": 0.254, "issues": 1, "severity": "medium", "category": "architecture", "core": false, "usedBy": 3, "dependsOn": 4}, {"path": "app/services/search.py", "label": "search.py", "district": "app/services", "loc": 40, "size": 0.181, "issues": 1, "severity": "medium", "category": "performance", "core": false, "usedBy": 0, "dependsOn": 3}, {"path": "app/services/shipping.py", "label": "shipping.py", "district": "app/services", "loc": 70, "size": 0.197, "issues": 1, "severity": "low", "category": "maintainability", "core": false, "usedBy": 3, "dependsOn": 3}, {"path": "app/util.py", "label": "util.py", "district": "app", "loc": 620, "size": 0.4, "issues": 1, "severity": "low", "category": "maintainability", "core": true, "usedBy": 9, "dependsOn": 0}, {"path": "scripts/backup.py", "label": "backup.py", "district": "scripts", "loc": 240, "size": 0.254, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "scripts/import_csv.py", "label": "import_csv.py", "district": "scripts", "loc": 620, "size": 0.33, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "tests/conftest.py", "label": "conftest.py", "district": "tests", "loc": 70, "size": 0.197, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 3, "dependsOn": 0}, {"path": "tests/test_auth.py", "label": "test_auth.py", "district": "tests", "loc": 40, "size": 0.181, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 2}, {"path": "tests/test_billing.py", "label": "test_billing.py", "district": "tests", "loc": 160, "size": 0.232, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "tests/test_orders.py", "label": "test_orders.py", "district": "tests", "loc": 240, "size": 0.254, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 2}, {"path": "tests/test_pricing.py", "label": "test_pricing.py", "district": "tests", "loc": 40, "size": 0.181, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 1}, {"path": "tests/test_users.py", "label": "test_users.py", "district": "tests", "loc": 240, "size": 0.254, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 2}, {"path": "web/src/api.js", "label": "api.js", "district": "web/src", "loc": 240, "size": 0.324, "issues": 1, "severity": "medium", "category": "security", "core": true, "usedBy": 4, "dependsOn": 0}, {"path": "web/src/app.js", "label": "app.js", "district": "web/src", "loc": 70, "size": 0.197, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 0, "dependsOn": 4}, {"path": "web/src/cart.js", "label": "cart.js", "district": "web/src", "loc": 380, "size": 0.287, "issues": 1, "severity": "medium", "category": "logic", "core": false, "usedBy": 1, "dependsOn": 1}, {"path": "web/src/checkout.js", "label": "checkout.js", "district": "web/src", "loc": 380, "size": 0.287, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 1, "dependsOn": 1}, {"path": "web/src/store.js", "label": "store.js", "district": "web/src", "loc": 40, "size": 0.181, "issues": 0, "severity": "", "category": "", "core": false, "usedBy": 1, "dependsOn": 1}]
    property var neuroEdges: [{"a": 0, "b": 1, "kind": "normal"}, {"a": 0, "b": 15, "kind": "normal"}, {"a": 0, "b": 23, "kind": "normal"}, {"a": 0, "b": 26, "kind": "normal"}, {"a": 1, "b": 15, "kind": "normal"}, {"a": 1, "b": 25, "kind": "normal"}, {"a": 1, "b": 26, "kind": "normal"}, {"a": 2, "b": 1, "kind": "normal"}, {"a": 2, "b": 15, "kind": "normal"}, {"a": 2, "b": 25, "kind": "normal"}, {"a": 2, "b": 26, "kind": "normal"}, {"a": 3, "b": 1, "kind": "normal"}, {"a": 3, "b": 15, "kind": "normal"}, {"a": 3, "b": 21, "kind": "normal"}, {"a": 3, "b": 26, "kind": "normal"}, {"a": 4, "b": 1, "kind": "normal"}, {"a": 4, "b": 15, "kind": "normal"}, {"a": 4, "b": 21, "kind": "normal"}, {"a": 4, "b": 26, "kind": "normal"}, {"a": 5, "b": 1, "kind": "normal"}, {"a": 5, "b": 15, "kind": "normal"}, {"a": 5, "b": 25, "kind": "normal"}, {"a": 5, "b": 26, "kind": "normal"}, {"a": 6, "b": 1, "kind": "normal"}, {"a": 6, "b": 15, "kind": "normal"}, {"a": 6, "b": 22, "kind": "normal"}, {"a": 6, "b": 26, "kind": "normal"}, {"a": 7, "b": 1, "kind": "normal"}, {"a": 7, "b": 15, "kind": "normal"}, {"a": 7, "b": 22, "kind": "normal"}, {"a": 7, "b": 26, "kind": "normal"}, {"a": 8, "b": 1, "kind": "normal"}, {"a": 8, "b": 15, "kind": "normal"}, {"a": 8, "b": 20, "kind": "risk"}, {"a": 8, "b": 26, "kind": "normal"}, {"a": 9, "b": 21, "kind": "normal"}, {"a": 12, "b": 15, "kind": "normal"}, {"a": 13, "b": 15, "kind": "normal"}, {"a": 15, "b": 10, "kind": "normal"}, {"a": 16, "b": 17, "kind": "normal"}, {"a": 18, "b": 0, "kind": "risk"}, {"a": 18, "b": 3, "kind": "risk"}, {"a": 18, "b": 4, "kind": "risk"}, {"a": 18, "b": 5, "kind": "normal"}, {"a": 18, "b": 7, "kind": "normal"}, {"a": 18, "b": 8, "kind": "normal"}, {"a": 18, "b": 10, "kind": "normal"}, {"a": 18, "b": 17, "kind": "normal"}, {"a": 19, "b": 10, "kind": "normal"}, {"a": 19, "b": 12, "kind": "normal"}, {"a": 19, "b": 13, "kind": "risk"}, {"a": 20, "b": 10, "kind": "normal"}, {"a": 20, "b": 12, "kind": "normal"}, {"a": 20, "b": 13, "kind": "risk"}, {"a": 20, "b": 23, "kind": "cycle"}, {"a": 21, "b": 10, "kind": "normal"}, {"a": 21, "b": 12, "kind": "normal"}, {"a": 21, "b": 13, "kind": "risk"}, {"a": 22, "b": 10, "kind": "normal"}, {"a": 22, "b": 12, "kind": "normal"}, {"a": 22, "b": 13, "kind": "risk"}, {"a": 23, "b": 10, "kind": "normal"}, {"a": 23, "b": 12, "kind": "normal"}, {"a": 23, "b": 13, "kind": "risk"}, {"a": 23, "b": 20, "kind": "cycle"}, {"a": 24, "b": 10, "kind": "normal"}, {"a": 24, "b": 12, "kind": "normal"}, {"a": 24, "b": 13, "kind": "risk"}, {"a": 25, "b": 10, "kind": "normal"}, {"a": 25, "b": 12, "kind": "normal"}, {"a": 25, "b": 13, "kind": "risk"}, {"a": 27, "b": 15, "kind": "normal"}, {"a": 28, "b": 13, "kind": "risk"}, {"a": 30, "b": 0, "kind": "risk"}, {"a": 30, "b": 29, "kind": "normal"}, {"a": 31, "b": 20, "kind": "risk"}, {"a": 32, "b": 3, "kind": "risk"}, {"a": 32, "b": 29, "kind": "normal"}, {"a": 33, "b": 23, "kind": "normal"}, {"a": 34, "b": 7, "kind": "normal"}, {"a": 34, "b": 29, "kind": "normal"}, {"a": 36, "b": 35, "kind": "normal"}, {"a": 36, "b": 37, "kind": "normal"}, {"a": 36, "b": 38, "kind": "normal"}, {"a": 36, "b": 39, "kind": "normal"}, {"a": 37, "b": 35, "kind": "normal"}, {"a": 38, "b": 35, "kind": "normal"}, {"a": 39, "b": 35, "kind": "normal"}]
    property var neuroMesh: {"outer": [[1.014, 2.824, 0.0, 1.476, 1.765, 1.925], [1.014, 2.824, 0.0, 0.186, 2.118, -2.117], [1.014, 2.824, 0.0, -1.255, 2.471, 1.15], [-1.255, 2.471, 1.15, -2.607, 1.412, -0.461], [-1.255, 2.471, 1.15, -0.757, 0.706, 2.816], [0.186, 2.118, -2.117, -1.373, 0.353, -2.644], [0.186, 2.118, -2.117, 2.368, 1.059, -1.507], [1.476, 1.765, 1.925, 2.818, 0.0, 1.029], [1.476, 1.765, 1.925, -0.757, 0.706, 2.816], [-2.607, 1.412, -0.461, -2.754, -0.353, 1.137], [-2.607, 1.412, -0.461, -1.373, 0.353, -2.644], [2.368, 1.059, -1.507, 1.236, -0.706, -2.641], [1.014, 2.824, 0.0, 2.368, 1.059, -1.507], [-0.757, 0.706, 2.816, 0.84, -1.059, 2.678], [-1.373, 0.353, -2.644, -2.29, -1.412, -1.327], [2.818, 0.0, 1.029, 2.369, -1.765, -0.521], [2.818, 0.0, 1.029, 0.84, -1.059, 2.678], [-2.754, -0.353, 1.137, -1.222, -2.118, 1.738], [-2.754, -0.353, 1.137, -2.29, -1.412, -1.327], [1.236, -0.706, -2.641, -0.219, -2.471, -1.688], [1.236, -0.706, -2.641, 2.369, -1.765, -0.521], [0.84, -1.059, 2.678, -1.222, -2.118, 1.738], [0.84, -1.059, 2.678, 0.775, -2.824, 0.653], [-2.29, -1.412, -1.327, -0.219, -2.471, -1.688], [2.369, -1.765, -0.521, 0.775, -2.824, 0.653], [-1.222, -2.118, 1.738, 0.775, -2.824, 0.653], [-0.219, -2.471, -1.688, 0.775, -2.824, 0.653]], "inner": [[0.605, 1.631, 0.0, 0.875, 0.979, 1.142], [0.605, 1.631, 0.0, 0.11, 1.196, -1.259], [0.605, 1.631, 0.0, -0.748, 1.414, 0.685], [-0.748, 1.414, 0.685, -1.541, 0.761, -0.273], [-0.748, 1.414, 0.685, -0.444, 0.326, 1.651], [0.11, 1.196, -1.259, -0.8, 0.109, -1.541], [0.11, 1.196, -1.259, 1.395, 0.544, -0.887], [0.875, 0.979, 1.142, 1.631, -0.109, 0.596], [0.875, 0.979, 1.142, -0.444, 0.326, 1.651], [-1.541, 0.761, -0.273, -1.58, -0.326, 0.652], [-1.541, 0.761, -0.273, -0.8, 0.109, -1.541], [1.395, 0.544, -0.887, 0.701, -0.544, -1.497], [0.605, 1.631, 0.0, 1.395, 0.544, -0.887], [-0.444, 0.326, 1.651, 0.468, -0.761, 1.493], [-0.8, 0.109, -1.541, -1.245, -0.979, -0.721], [1.631, -0.109, 0.596, 1.234, -1.196, -0.271], [1.631, -0.109, 0.596, 0.468, -0.761, 1.493], [-1.58, -0.326, 0.652, -0.583, -1.414, 0.83], [-1.58, -0.326, 0.652, -1.245, -0.979, -0.721], [0.701, -0.544, -1.497, 1.234, -1.196, -0.271], [0.701, -0.544, -1.497, -0.078, -1.631, -0.6], [0.468, -0.761, 1.493, -0.583, -1.414, 0.83], [-1.245, -0.979, -0.721, -0.078, -1.631, -0.6], [1.234, -1.196, -0.271, -0.078, -1.631, -0.6], [-0.583, -1.414, 0.83, -0.078, -1.631, -0.6]]}
    property real neuroCore: 0.6
    property real neuroShell: 3.0
    function fileIssues(path) { return path.indexOf('billing') >= 0 || path.indexOf('queries') >= 0 ? [{ 'fingerprint': 'a1', 'title': '以字串組合 SQL,可能遭 SQL 注入', 'severity': 'critical', 'severityLabel': '嚴重', 'line': 6 }, { 'fingerprint': 'a2', 'title': '例外被吞掉,呼叫端拿到 None', 'severity': 'high', 'severityLabel': '高', 'line': 22 }] : [] }
    property int neuroEdgesShown: state === "scanning" ? Math.round(neuroEdges.length * 0.6) : neuroEdges.length
    property var neuroGroups: ({"structure": [{"key": "app/api", "label": "app/api", "count": 9, "x": -0.557, "y": 3.275, "z": 0.814}, {"key": "app/services", "label": "app/services", "count": 7, "x": 2.154, "y": -1.476, "z": -2.208}, {"key": "app", "label": "app", "count": 6, "x": 0.166, "y": 3.405, "z": -0.276}, {"key": "tests", "label": "tests", "count": 6, "x": -0.607, "y": -3.365, "z": 0.055}, {"key": "app/db", "label": "app/db", "count": 5, "x": 2.362, "y": 1.712, "z": 1.785}, {"key": "web/src", "label": "web/src", "count": 5, "x": 0.562, "y": -3.35, "z": 0.4}, {"key": "scripts", "label": "scripts", "count": 2, "x": -2.177, "y": -1.519, "z": -2.157}], "category": [{"key": "security", "label": "資安", "count": 6, "x": 0.0, "y": 1.681, "z": -5.696}, {"key": "logic", "label": "邏輯錯誤", "count": 3, "x": 4.027, "y": 1.479, "z": -4.027}, {"key": "data-consistency", "label": "資料一致性", "count": 3, "x": 5.696, "y": 1.479, "z": 0.0}, {"key": "maintainability", "label": "可維護性", "count": 5, "x": 4.027, "y": 1.623, "z": 4.027}, {"key": "performance", "label": "效能", "count": 2, "x": 0.0, "y": 1.38, "z": 5.696}, {"key": "architecture", "label": "架構", "count": 1, "x": -4.027, "y": 1.24, "z": 4.027}, {"key": "error-handling", "label": "錯誤處理", "count": 4, "x": -5.696, "y": 1.557, "z": 0.0}, {"key": "resource", "label": "資源管理", "count": 2, "x": -4.027, "y": 1.38, "z": -4.027}, {"key": "", "label": "沒有問題", "count": 14, "x": 0.0, "y": 2.001, "z": 0.0}], "severity": [{"key": "critical", "label": "嚴重", "count": 1, "x": 0.0, "y": 1.24, "z": -6.028}, {"key": "high", "label": "高", "count": 4, "x": 6.028, "y": 1.557, "z": 0.0}, {"key": "medium", "label": "中", "count": 8, "x": 0.0, "y": 1.78, "z": 6.028}, {"key": "low", "label": "低", "count": 13, "x": -6.028, "y": 1.97, "z": 0.0}, {"key": "", "label": "沒有問題", "count": 14, "x": 0.0, "y": 2.001, "z": 0.0}]})
    property real neuroRadius: 8.713
    property int neuroHidden: 0
    property int neuroTotal: neuroIndex.length + neuroHidden
    property int neuroFocus: state === "scanning" ? 12 : -1
    property string scanningPath: state === "scanning" ? projectPath : ""
    property string fixPrompt: "# 修改任務:以字串組合 SQL,可能遭 SQL 注入\n\n你是負責修改「OrderService」的工程代理。這份指令來自程式碼檢測工具,它只描述問題,沒有改過任何程式。請只處理下面這一個問題,照「步驟」做,做完「修改後的查核」,最後依「回報格式」回報。\n\n## 問題\n- 位置:`app/db.py` 第 6 行 到 7 行(`app.db.get_user`)\n- 嚴重度:嚴重;規則:B608;CWE-89\n- 發生什麼事:使用者輸入的 user_id 直接用 % 組進 SQL 字串。\n- 為什麼危險:攻擊者可以在 user_id 放入 ' OR '1'='1,讀出或刪除整張資料表。\n- 檢測工具建議的修法(可以用更好的做法,但要說明理由):改用參數化查詢:cur.execute(\"SELECT * FROM users WHERE id = ?\", (user_id,))\n\n目前的程式(從第 6 行開始):\n\n```\ncur = conn.cursor()\ncur.execute(\"SELECT * FROM users WHERE id = '%s'\" % user_id)\n```\n\n## 這段程式在專案裡的位置\n- 直接匯入這個檔案的模組(改了會直接影響它們):`app.service`、`app.api.orders`\n- 間接也會受影響的模組:`app.main`\n- 這個檔案匯入的模組:`app.config`\n- 這個檔案讀寫的資料表:`users`\n\n## 修改時必須遵守的規則\n1. 只改解決這個問題需要的地方。不要順手重構、改名、調整格式或升級套件。\n2. 不要改變對外的行為:函式名稱、參數、回傳值的型別與意義、丟出的例外。如果一定要改,先列出所有呼叫端,並在同一次修改裡一起改好。\n3. 不要用關掉檢查的方式讓問題消失:不能加 `# noqa`、`# nosec`、`// eslint-disable`、`@SuppressWarnings`,不能刪除或跳過測試。\n4. 不要接住例外之後什麼都不做,也不要把錯誤改成回傳 None 或空值來掩蓋。\n5. 不要新增相依套件。真的需要的話先停下來問使用者。\n6. 如果讀完程式後判斷這不是問題(誤報),不要修改,直接在回報裡說明理由和證據。\n7. 有不確定的地方(需求不明、找不到呼叫端、測試跑不起來)就停下來問,不要猜。\n\n## 步驟\n1. 先讀懂:讀完這個檔案裡相關的整個函式或類別,再讀上面列出的呼叫端怎麼使用它。還不要動手。\n2. 說出成因:用一兩句話寫出問題真正的原因,以及你打算怎麼改、會動到哪些檔案。\n3. 先寫測試:寫一個現在會失敗的測試來重現問題(做得到的話)。\n4. 修改:做最小的修改讓測試通過。\n5. 查核:逐項完成下面的「修改後的查核」。任何一項失敗就回到第 4 步,不要帶著失敗交付。\n6. 回報:依「回報格式」寫出結果。\n\n## 修改後的查核(每一項都要做,並回報結果)\n- [ ] 建置與既有測試:執行 python -m pytest(有設定 Ruff 或 mypy 的話也要跑)。全部要通過;修改前就失敗的測試要另外列出,不能算在這次。\n- [ ] 新增一個測試來證明問題修好了:它在修改前會失敗、修改後會通過。做不到的話要說明原因,並寫出手動驗證的步驟。\n- [ ] 逐一檢查呼叫端:上面列出的每一個受影響模組,確認它們呼叫這段程式的方式(參數、回傳值、例外)仍然成立。\n- [ ] 看一次完整的 diff:只能包含解決這個問題需要的修改。出現無關的檔案、格式變動或改名就還原。\n- [ ] 搜尋整個專案有沒有同樣的寫法。找到的列在回報裡,不要順手改(除非它們和這個問題是同一個函式)。\n- [ ] 用惡意的輸入實際測一次(例如 SQL 注入用 `' OR '1'='1`、指令注入用 `; ls`、路徑用 `../../etc/passwd`、XSS 用 `<script>`),確認已經無效。\n- [ ] 用正常的輸入(含中文、空白、引號、很長的字串)測一次,確認原本的功能沒有壞。\n- [ ] 確認沒有把密碼、金鑰或個資寫進程式、紀錄檔或錯誤訊息。\n- [ ] 最後請使用者用程式碼檢測工具重新檢測一次:這個問題應該列在「已修好」,而且「新增」不能多出問題。\n\n## 回報格式\n- 結論:已修好、判斷是誤報、或做不到(擇一)。\n- 原因:問題真正的成因,一兩句話。\n- 修改內容:每個檔案改了什麼、為什麼這樣改。\n- 影響範圍:檢查了哪些呼叫端,各自的結論。\n- 查核結果:上面每一項查核各自的結果(通過、失敗、沒有做與原因),附上實際執行的指令與輸出的重點。\n- 還有的風險:沒有涵蓋到的情況、需要人工確認的地方、專案裡其他同樣的寫法。\n"
    function copyFixPrompt() { notice = "已複製修改指令,可以直接貼給 AI 代理。" }
    function exportFixPlan() { notice = "已匯出修改計畫" }

    // ---- 測試:用模擬資料實際執行 ----
    property var trialRows: [{"symbol": "app.api.orders.list_orders", "name": "list_orders", "title": "列出訂單", "path": "app/api/orders.py", "line": 14, "signature": "list_orders()", "issueCount": 1, "worst": "reproduced", "worstLabel": "問題重現", "done": 2, "total": 4, "running": false}, {"symbol": "app.services.billing.checkout", "name": "checkout", "title": "結帳", "path": "app/services/billing.py", "line": 22, "signature": "checkout(conn, user_id, items)", "issueCount": 0, "worst": "error", "worstLabel": "丟出例外", "done": 3, "total": 3, "running": false}, {"symbol": "app.services.mailer.send_receipt", "name": "send_receipt", "title": "寄送 receipt", "path": "app/services/mailer.py", "line": 9, "signature": "send_receipt(email, order)", "issueCount": 0, "worst": "", "worstLabel": "", "done": 0, "total": 3, "running": false}]
    property var trialSelected: ({"symbol": "app.api.orders.list_orders", "module": "app.api.orders", "name": "list_orders", "path": "app/api/orders.py", "line": 14, "endLine": 22, "params": [], "signature": "list_orders()", "title": "列出訂單", "issues": [{"title": "外部輸入未經處理就組進 SQL", "severity": "critical", "severityLabel": "嚴重", "line": 18}], "cases": [{"id": "normal", "label": "一般資料", "kind": "normal", "expect": [], "why": "合理的輸入。應該正常結束,回傳合理的結果。", "input": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"測試資料\"\n  }\n}", "original": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"測試資料\"\n  }\n}", "state": "done", "verdict": "pass", "verdictLabel": "正常結束", "summary": "沒有丟出例外。請看回傳值是不是你預期的結果。", "returned": "{'orders': [(1, '模擬資料', 100)]}", "error": "", "trace": "", "ops": [{"kind": "db-connect", "kindLabel": "連線資料庫", "text": "shop.db", "flagged": false}, {"kind": "sql", "kindLabel": "資料庫查詢", "flagged": false, "text": "SELECT id, total FROM orders WHERE status = '測試資料'"}], "asked": "status", "stdout": "", "stubs": "", "opsHidden": 0, "seconds": 0.01}, {"id": "empty", "label": "空值與零", "kind": "edge", "expect": [], "why": "空字串、0、空清單。常見的錯誤是沒檢查就直接用。", "input": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"\"\n  }\n}", "original": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"\"\n  }\n}", "state": "idle", "verdict": "", "verdictLabel": "", "summary": "", "returned": "", "error": "", "trace": "", "ops": [], "asked": "", "stdout": "", "stubs": "", "opsHidden": 0, "seconds": 0.0}, {"id": "extreme", "label": "極端值", "kind": "edge", "expect": [], "why": "很長的字串、很大的負數、裡面有空值的清單。", "input": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"@long\"\n  }\n}", "original": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"@long\"\n  }\n}", "state": "idle", "verdict": "", "verdictLabel": "", "summary": "", "returned": "", "error": "", "trace": "", "ops": [], "asked": "", "stdout": "", "stubs": "", "opsHidden": 0, "seconds": 0.0}, {"id": "attack-sql", "label": "問題資料:SQL 注入", "kind": "attack", "expect": ["sql"], "why": "針對「外部輸入未經處理就組進 SQL」。如果這段字串原封不動出現在送給資料庫的 SQL 裡,代表可以被改寫查詢。", "input": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"x' OR '1'='1' -- 7391\"\n  }\n}", "original": "{\n  \"args\": {},\n  \"request\": {\n    \"*\": \"x' OR '1'='1' -- 7391\"\n  }\n}", "state": "done", "verdict": "reproduced", "verdictLabel": "問題重現", "summary": "注入的字串原封不動進到了SQL。這個問題是真的,用這組資料可以重現。", "returned": "{'orders': [(1, '模擬資料', 100)]}", "error": "", "trace": "", "ops": [{"kind": "db-connect", "kindLabel": "連線資料庫", "text": "shop.db", "flagged": false}, {"kind": "sql", "kindLabel": "資料庫查詢", "flagged": true, "text": "SELECT id, total FROM orders WHERE status = 'x' OR '1'='1' -- 7391'"}], "asked": "status", "stdout": "", "stubs": "", "opsHidden": 0, "seconds": 0.01}]})
    property bool trialBusy: false
    property var trialPool: ({ "total": 37, "withIssues": 6, "loading": false })
    function sampleTrials(count, onlyIssues) { notice = "已抽出 " + count + " 個函式" }
    function selectTrial(symbol) {}
    function trialSelectedFinding() { page = "trial" }
    function setTrialInput(symbol, caseId, text) {}
    function resetTrialInput(symbol, caseId) {}
    function runTrialCase(symbol, caseId, text) {}
    function runTrial(symbol) {}
    function runAllTrials() {}
    function exportTrials() { notice = "已匯出測試紀錄" }
    property var trialDatabase: [{ "name": "users", "columns": "id、email、name", "rows": ["1,user1@example.com,王小明", "2,user2@example.com,陳美華", "3,user3@example.com,停用的帳號"] }, { "name": "orders", "columns": "id、user_id、total、status", "rows": ["1,1,100,active", "2,2,250,pending", "3,1,0,deleted"] }]
    function exportTrialTests() { notice = "已存成測試檔" }

    property var languageDepth: [{"language": "python", "label": "Python", "files": 41, "builtin": true, "graph": true, "dataflow": true, "ai": true, "tools": [{"name": "Ruff", "installed": true}, {"name": "Bandit", "installed": true}, {"name": "mypy", "installed": true}, {"name": "pip-audit", "installed": false}, {"name": "Semgrep", "installed": false}, {"name": "OSV-Scanner", "installed": false}], "suggest": ["安裝 pip-audit:pip install pip-audit"]}, {"language": "javascript", "label": "JavaScript", "files": 5, "builtin": true, "graph": true, "dataflow": false, "ai": true, "tools": [{"name": "ESLint", "installed": false}, {"name": "npm audit", "installed": true}, {"name": "Semgrep", "installed": false}, {"name": "OSV-Scanner", "installed": false}], "suggest": ["安裝 ESLint:npm install --save-dev eslint"]}]
    property var skippedFiles: [{"path": "web/dist/app.min.js", "reason": "壓縮過的檔案(minified),不是手寫的程式"}, {"path": "data/fixtures/big_dump.sql", "reason": "超過 2 MB"}]
    property int skippedTotal: 2

    // ---- 可信度 ----
    property bool trustReady: true
    property var selfCheck: {"ok": true, "passed": 6, "total": 6, "items": [{"name": "Python:外部輸入組進 SQL", "engine": "taint", "ok": true, "detail": ""}, {"name": "寫死的雲端金鑰", "engine": "secrets", "ok": true, "detail": ""}, {"name": "Java:字串相加組出 SQL", "engine": "patterns", "ok": true, "detail": ""}, {"name": "JavaScript:eval", "engine": "jsbasic", "ok": true, "detail": ""}, {"name": "Dockerfile:用 root 執行", "engine": "config", "ok": true, "detail": ""}, {"name": "SQL 檔:沒有 WHERE 的 DELETE", "engine": "hygiene", "ok": true, "detail": ""}]}
    property var trustCounts: {"confirmed": 9, "likely": 21, "review": 14}
    property var aiEgress: {"files": 12, "calls": 14, "bytes": 86400, "masked": {"secret": 2, "email": 5}, "paths": [], "provider": "claude", "model": "claude-opus-5-5", "destination": "Anthropic 的 Claude API(claude-opus-5-5),程式碼會離開這台電腦", "leavesMachine": true, "withheld": ["config/secrets.py"], "withheldTotal": 1, "reused": 29, "maskedText": "密碼與金鑰 2 處、電子郵件 5 處"}
    property var provenance: {"app": "0.9.0", "python": "3.12.4", "platform": "Windows 11", "catalogSize": 99, "catalogHash": "4be1c09a7d21", "settingsHash": "91f0aa3c5e77", "aiModel": "claude:claude-opus-5-5", "toolList": [{"name": "Ruff", "version": "0.17.5"}, {"name": "Bandit", "version": "1.9.4"}, {"name": "資料流分析", "version": "內建"}]}
    property var provenanceDiff: ["Ruff 的版本從 0.17.4 換成 0.17.5。"]
    property var owaspCoverage: [{"id": "A01", "name": "權限控管失效", "level": "none", "levelLabel": "沒有", "how": "只有路徑穿越。", "gap": "誰可以呼叫哪個功能,這類權限邏輯沒有規則可以判斷。", "note": ""}, {"id": "A03", "name": "注入", "level": "covered", "levelLabel": "有檢查", "how": "SQL、指令、程式碼注入與 XSS。", "gap": "跨函式、經過物件屬性的資料流追不到。", "note": ""}, {"id": "A06", "name": "有漏洞或過時的元件", "level": "partial", "levelLabel": "部分", "how": "比對公開的漏洞資料庫。", "gap": "沒有鎖定版本的套件無法比對。", "note": "這次有執行:pip-audit。"}]
    property var ruleStats: [{"rule": "PX-LOG-PY", "source": "patterns", "example": "可能把敏感資料寫進日誌", "total": 5, "falsePositive": 4, "accepted": 0, "share": 0.8, "sharePercent": 80, "noisy": true, "disabled": false}]
    property var disabledRules: [{"rule": "HYG004", "reason": "測試放在另一個儲存庫", "skipped": 1, "applied": true}]
    property var scoreBreakdown: {"counted": 31, "weighted": 96.5, "kloc": 4.2, "density": 22.98, "densityScore": 35.2, "densityPenalty": 64.8, "cyclePenalty": 2, "complexityPenalty": 1.5, "score": 78.1, "formula": "(100 × 12.5 ÷ (12.5 + 加權問題數 ÷ 千行數)) × (1 − 架構折扣 ÷ 100)。"}
    property var units: {"style": "frontend_backend", "styleLabel": "前後端分離:前端與後端是分開的單位", "units": [{"path": "api", "kind": "Python 應用程式", "files": 41}, {"path": "web", "kind": "Node.js 專案", "files": 5}], "signals": ["找到 2 個有建置或部署設定的資料夾:api、web", "前端框架:web/package.json"], "limits": ["架構圖與網狀圖只畫每個單位內部的匯入關係。單位之間用 HTTP 呼叫的地方不會畫成連線。"]}
    property var auditRows: [{"id": 3, "at": "2026-11-23 09:12:40", "actor": "ken@DEV-PC", "action": "mark", "actionLabel": "標記問題", "target": "C:/Projects/OrderService", "targetName": "OrderService", "detail": {}, "hash": "ab12", "detailText": "標記:誤報;理由:只記錄遮罩後的值;規則:PX-LOG-PY"}, {"id": 2, "at": "2026-11-23 09:05:11", "actor": "ken@DEV-PC", "action": "ai_egress", "actionLabel": "送出程式碼給 AI", "target": "C:/Projects/OrderService", "targetName": "OrderService", "detail": {}, "hash": "9f31", "detailText": "送到:Anthropic 的 Claude API;檔案數:12;沒有送出的檔案:1"}, {"id": 1, "at": "2026-11-23 09:05:10", "actor": "ken@DEV-PC", "action": "scan", "actionLabel": "完成檢測", "target": "C:/Projects/OrderService", "targetName": "OrderService", "detail": {}, "hash": "77c0", "detailText": "第幾次檢測:12;模式:standard;問題數:44;品質門檻:warn"}]
    property var auditCheck: {"ok": true, "count": 3, "brokenAt": 0, "head": "ab12"}
    property var benchmark: {"ready": true, "at": "2026-11-23 08:40", "note": "這是在內建題庫上的表現。真實專案的召回率通常比較低。", "overall": {"cases": 61, "vulnerable": 41, "safe": 20, "caught": 39, "missed": 2, "falseAlarms": 1, "recallText": "95%", "precisionText": "98%"}, "families": [{"label": "SQL 注入", "cases": 13, "recallText": "100%", "precisionText": "90%", "missed": 0, "falseAlarms": 1}, {"label": "路徑穿越", "cases": 3, "recallText": "50%", "precisionText": "100%", "missed": 1, "falseAlarms": 0}], "byTier": [{"tier": "confirmed", "label": "已確認", "reported": 24, "correct": 24, "precisionText": "100%"}, {"tier": "likely", "label": "很可能", "reported": 9, "correct": 8, "precisionText": "89%"}, {"tier": "review", "label": "需要人看", "reported": 12, "correct": 12, "precisionText": "100%"}], "missed": [{"name": "Python:外部輸入經過另一個函式才當成檔案路徑", "note": "跨函式的資料流"}], "falseAlarms": [{"name": "Python:先轉成整數才組進 SQL(安全)", "rule": "B608"}]}
    property bool benchmarkBusy: false
    property var gatePolicy: {"fail_on": "new_critical", "min_score": 0, "tiers": "all", "text": "失敗條件:這次新增了嚴重問題;所有問題都計入。"}
    property string aiExcludes: "config/secrets.py"
    property string aiPolicy: "any"
    property var egressNotice: {"leavesMachine": true, "localOnly": false, "destination": "Anthropic 的 Claude API(claude-opus-5-5),程式碼會離開這台電腦", "excludes": ["config/secrets.py"], "masking": "送出前會遮掉密碼、金鑰、電子郵件、電話、身分證字號與卡號。", "quick": "快速檢測不使用 AI,不會送出任何程式碼。"}
    function saveTrustSettings(failOn, minScore, tiers, excludes) { notice = "已儲存,下次檢測開始使用。" }
    function disableRule(rule, reason) { return reason !== "" }
    function enableRule(rule) {}
    function setAiPolicy(policy) { aiPolicy = policy }
    function runBenchmark() {}
    function exportAudit() { notice = "已匯出稽核紀錄" }

    // ---- 這次的變化、植入測試、專案的測試 ----
    property var changes: {"riskyTotal": 1, "risky": [{"path": "app/services/refund.py", "line": 33, "kind": "boundary", "label": "比較的邊界變了", "before": "if amount > limit:", "after": "if amount >= limit:", "location": "app/services/refund.py:33"}], "known": true, "first": false, "fileCount": 2, "newCount": 3, "recentCount": 4, "overdueCount": 2, "reviewCount": 0, "scoreBefore": 71.5, "scoreDelta": -3.4, "note": "", "recheck": ["app/api/orders.py"], "unseenNote": "", "linesNote": "這次改了 14 行 Python 程式。行為比對用模擬資料實際執行到其中 9 行;另外 5 行沒有被執行到,只經過規則與 AI 的檢查:app/services/refund.py 第 31-35 行。", "lines": {"known": true, "dynamic": true, "changed": 14, "exercised": 9, "blind": []}, "files": [{"path": "app/services/refund.py", "kind": "added", "kindLabel": "新增", "tier": "high", "tierLabel": "高風險"}, {"path": "app/db.py", "kind": "changed", "kindLabel": "改過", "tier": "medium", "tierLabel": "中風險"}], "risk": {"known": true, "counts": {"high": 1, "medium": 1, "low": 0}, "depthNote": "改了 2 個程式檔:每一個都值得看過。", "files": [{"path": "app/services/refund.py", "tier": "high", "tierLabel": "高風險", "untested": true, "reasons": "改到金額;新增的檔案;沒有對應的測試"}, {"path": "app/db.py", "tier": "medium", "tierLabel": "中風險", "untested": false, "reasons": "改到 3 行判斷或計算"}]}, "new": [{"fingerprint": "a1", "title": "以字串組合 SQL,可能遭 SQL 注入", "severity": "critical", "severityLabel": "嚴重", "location": "app/db.py:6", "ruleId": "B608", "version": 5}, {"fingerprint": "n2", "title": "使用未定義的名稱 setup_logging", "severity": "high", "severityLabel": "高", "location": "app/services/refund.py:14", "ruleId": "F821", "version": 5}, {"fingerprint": "n3", "title": "沒用到的匯入", "severity": "low", "severityLabel": "低", "location": "app/services/refund.py:3", "ruleId": "F401", "version": 5}], "recent": []}
    property var seededTest: {"ready": true, "withAi": false, "at": "2026-11-23 09:30", "mode": "quick", "scoreBefore": 71.5, "scoreAfter": 58.2, "newFindings": 21, "filesChanged": 12, "total": {"planted": 17, "caught": 10, "program": 10, "ai": 0, "both": 0, "aiOnly": 0, "programOnly": 10, "hintOnly": 0, "weak": 1, "missed": 6, "interval": "36% 到 78%"}, "kinds": [{"kind": "crash", "label": "會讓程式當掉的錯誤", "planted": 4, "caught": 4, "program": 4, "ai": 0, "both": 0, "aiOnly": 0, "programOnly": 4, "hintOnly": 0, "weak": 0, "missed": 0, "interval": "51% 到 100%"}, {"kind": "security", "label": "資安問題(直接的寫法)", "planted": 5, "caught": 5, "program": 5, "ai": 0, "both": 0, "aiOnly": 0, "programOnly": 5, "hintOnly": 0, "weak": 0, "missed": 0, "interval": "57% 到 100%"}, {"kind": "logic", "label": "邏輯錯誤", "planted": 8, "caught": 3, "program": 3, "ai": 0, "both": 0, "aiOnly": 0, "programOnly": 3, "hintOnly": 0, "weak": 1, "missed": 4, "interval": "14% 到 69%"}], "seeds": [{"label": "把被呼叫的函式改名,呼叫的地方找不到它", "path": "app/db.py", "line": 20, "outcome": "caught", "program": true, "ai": false, "outcomeLabel": "抓到", "by": ["F821"]}, {"label": "把 == 改成 !=,條件反過來", "path": "app/api/orders.py", "line": 41, "outcome": "missed", "program": false, "ai": false, "outcomeLabel": "沒抓到", "by": [], "why": "模擬資料沒有執行到這一行,所以行為比對看不到它。"}, {"label": "新增一個把外部輸入組進 SQL 的函式", "path": "app/services/billing.py", "line": 120, "outcome": "caught", "program": true, "ai": false, "outcomeLabel": "抓到", "by": ["B608", "TAINT-SQL"]}], "notes": ["植入與檢測都在暫存的副本上進行,原本的專案沒有被更動。", "這次用快速檢測(不用 AI)。邏輯錯誤植入了 8 個、抓到 1 個:這類錯誤要靠 AI 審查與專案自己的測試。"]}
    property var scanClock: {"running": true, "elapsed": "1 分 12 秒", "remaining": "大約還要 2 分 30 秒", "basis": "依這個專案上一次標準檢測實際花的時間", "seconds": 72, "estimate": 222}
    property var scanEstimates: [{"mode": "quick", "label": "快速", "seconds": 14, "text": "約 14 秒", "measured": true, "basis": ""}, {"mode": "dynamic", "label": "實測", "seconds": 95, "text": "約 1 分 35 秒", "measured": false, "basis": ""}, {"mode": "standard", "label": "標準", "seconds": 222, "text": "約 3 分 42 秒", "measured": true, "basis": ""}, {"mode": "deep", "label": "深度", "seconds": 610, "text": "約 10 分 10 秒", "measured": false, "basis": ""}, {"mode": "full", "label": "完整", "seconds": 840, "text": "約 14 分 00 秒", "measured": false, "basis": ""}]
    property string lastDuration: "3 分 42 秒"
    property var seededProgress: {"busy": false, "index": 0, "total": 5, "title": "", "detail": "", "fraction": 0, "seconds": 0, "elapsed": "0 分 00 秒", "withAi": false}
    property bool seededBusy: false
    property string seededStep: ""
    property bool runTests: false
    property var projectTests: {"state": "off", "passed": 0, "failed": 0, "errors": 0, "seconds": 0, "failures": []}
    function setRunTests(enabled) { runTests = enabled }
    function runSeededTest(withAi) {}

    property var newList: [{"fingerprint": "a1", "ruleId": "B608", "title": "以字串組合 SQL,可能遭 SQL 注入", "severity": "critical", "location": "app/db.py:6", "reappeared": false}, {"fingerprint": "n2", "ruleId": "F821", "title": "使用未定義的名稱 setup_logging", "severity": "critical", "location": "app/services/refund.py:14", "reappeared": false}, {"fingerprint": "n3", "ruleId": "AI-logic", "title": "退款金額沒有檢查上限", "severity": "high", "location": "app/services/refund.py:31", "reappeared": true}]

    property bool behaviourOn: true
    property var reach: {"known": true, "measured": true, "functions": 96, "ran": 71, "neverTotal": 25, "percent": 74, "never": [{"path": "app/services/refund.py", "name": "RefundService.settle", "line": 40, "size": 38, "location": "app/services/refund.py:40"}, {"path": "app/api/orders.py", "name": "export_orders", "line": 88, "size": 21, "location": "app/api/orders.py:88"}]}
    property string limitsNote: ""
    property var riskMap: [{"path": "app/services/refund.py", "score": 71, "reasons": [], "reasonText": "分支多(複雜度 14);3 個檔案依賴它;這次改過;6 個函式裡有 2 個沒有被執行到"}, {"path": "app/api/orders.py", "score": 48, "reasons": [], "reasonText": "分支多(複雜度 9);4 個函式裡有 1 個沒有被執行到;已經有 3 個問題"}]
    property var behaviourState: {"ready": true, "active": true, "functions": 96, "cases": 288, "ran": 21, "pending": 0, "unstable": 2, "changed": 1, "seconds": 6.4}
    property string testCommand: ""
    property string testPython: ""
    function setBehaviourCheck(enabled) { behaviourOn = enabled }
    function saveTestSettings(command, python) { testCommand = command; testPython = python }

    property string customRulesText: "NO-PRINT | 低 | \\bprint\\( | 正式的程式不要用 print,改用 logging"
    function saveCustomRules(text) { return "" }
    property var suppressedList: [{"path": "app/report.py", "line": 41, "rule": "B608", "title": "以字串組合 SQL", "severity": "critical", "reason": "資料表名稱來自固定的白名單", "location": "app/report.py:41"}]
    property int suppressedTotal: 1
    property var depMatrix: {"size": 5, "hidden": 0, "back": 1, "cycles": 2, "labels": [{"path": "app/api/orders.py", "label": "orders.py", "issues": 4, "severity": "high"}, {"path": "app/cli.py", "label": "cli.py", "issues": 0, "severity": ""}, {"path": "app/service.py", "label": "service.py", "issues": 5, "severity": "high"}, {"path": "app/db.py", "label": "db.py", "issues": 6, "severity": "critical"}, {"path": "app/util.py", "label": "util.py", "issues": 1, "severity": "low"}],
        "cells": [{"row": 0, "column": 2, "kind": "normal"}, {"row": 1, "column": 2, "kind": "normal"}, {"row": 2, "column": 3, "kind": "cycle"}, {"row": 3, "column": 2, "kind": "cycle"}, {"row": 3, "column": 4, "kind": "normal"}, {"row": 4, "column": 0, "kind": "back"}]}
    property var importReport: {"open": false, "fileName": "OrderService_修改工作單_回報範本.md", "applied": false, "aiBusy": false, "aiReady": true, "aiDone": false, "aiCost": 0.0, "problems": [],
        "counts": {"total": 5, "confirmed": 2, "rejected": 1, "recheck": 1, "skip": 1, "invalid": 0, "marks": 2, "claimedFixed": 2, "reviewable": 3, "weak": 0}, "applying": false, "progress": 0, "done": 0, "stuckOpen": false, "stuck": [
            {"fingerprint": "a2", "title": "例外被吞掉,呼叫端拿到 None", "location": "app/service.py:7", "severity": "high", "attempts": 2, "advice": "decide", "adviceLabel": "需要你決定", "adviceNote": "呼叫端有三個,其中兩個依賴回傳 None;要改成丟例外的話這兩個要一起改。", "note": "回報說已修正,但檔案和上一次檢測時一模一樣。", "claimedLabel": "已修正", "outcome": ""},
            {"fingerprint": "r5", "title": "函式太複雜", "location": "app/service.py:40", "severity": "low", "attempts": 3, "advice": "accept_risk", "adviceLabel": "建議接受風險", "adviceNote": "拆開要動到 6 個呼叫端,下一季會整個改寫。", "note": "重新檢測後問題還在。", "claimedLabel": "已修正", "outcome": ""}],
        "items": [
            {"task": "T001", "fingerprint": "a1", "title": "以字串組合 SQL,可能遭 SQL 注入", "location": "app/db.py:6", "claimed": "fixed", "claimedLabel": "已修正", "verdict": "recheck", "action": "none", "reason": "改用參數化查詢", "changes": "app/db.py:6", "tests": "pytest 通過", "note": "那段程式已經改了。重新檢測一次,問題消失才算真的修好。", "ai": ""},
            {"task": "T002", "fingerprint": "n2", "title": "使用未定義的名稱 setup_logging", "location": "app/services/refund.py:14", "claimed": "fixed", "claimedLabel": "已修正", "verdict": "rejected", "action": "none", "reason": "已修正", "changes": "", "tests": "", "note": "回報說已修正,但檔案裡那段程式沒有改變。請代理再確認一次。", "ai": ""},
            {"task": "T003", "fingerprint": "n3", "title": "記錄了可能含個資的資料", "location": "app/mail.py:22", "claimed": "false_positive", "claimedLabel": "誤報", "verdict": "confirmed", "action": "mark_false_positive", "reason": "寫進日誌的是已經遮罩過的電子郵件,遮罩在第 18 行的 mask_email()。", "changes": "", "tests": "", "note": "理由夠具體,標記為誤報。理由會寫進標記與稽核紀錄。", "ai": "AI 同意:第 18 行確實先呼叫 mask_email()。"},
            {"task": "T004", "fingerprint": "n4", "title": "函式太複雜", "location": "app/service.py:40", "claimed": "accepted_risk", "claimedLabel": "接受風險", "verdict": "confirmed", "action": "mark_accepted_risk", "reason": "這個函式下一季會整個改寫,這次不動,已開工單 #182。", "changes": "", "tests": "", "note": "理由夠具體,標記為接受風險。理由會寫進標記與稽核紀錄。", "ai": ""},
            {"task": "T005", "fingerprint": "n5", "title": "沒用到的匯入", "location": "app/cli.py:3", "claimed": "open", "claimedLabel": "未處理", "verdict": "skip", "action": "none", "reason": "", "changes": "", "tests": "", "note": "代理沒有處理這個問題。", "ai": ""}]}
    function importFixReport() { importReport = Object.assign({}, importReport, {"open": true}) }
    function applyFixReport() { importReport = Object.assign({}, importReport, {"applied": true}) }
    function reviewFixReportWithAi() {}
    function closeFixReport() { importReport = Object.assign({}, importReport, {"open": false}) }
    property var callChainData: ({})
    function selectCallChain(path, index) { callChainData = path === "" ? {} : {"name": "create_order", "path": "app/api/orders.py", "line": 18, "index": 0, "callers": [{"name": "main", "path": "app/cli.py", "line": 9, "level": 1}], "callees": [{"name": "insert_order", "path": "app/db.py", "line": 30, "level": 1}, {"name": "connect", "path": "app/db.py", "line": 8, "level": 2}]} }
    function searchFunctions(text) {
        var all = [{"path": "app/api/orders.py", "index": 0, "name": "create_order", "line": 18}, {"path": "app/api/orders.py", "index": 1, "name": "list_orders", "line": 40},
                   {"path": "app/db.py", "index": 0, "name": "connect", "line": 8}, {"path": "app/db.py", "index": 1, "name": "insert_order", "line": 30}]
        return all.filter(function (r) { return r.name.indexOf(text.toLowerCase()) >= 0 })
    }
    property var cweCoverage: [{"rank": 1, "id": "CWE-79", "name": "跨站腳本(XSS)", "level": "partial", "levelLabel": "部分", "how": "Python 追蹤外部輸入進到 HTML 樣板。", "gap": "前端框架裡的樣板追不到。", "found": 0, "note": ""},
        {"rank": 2, "id": "CWE-89", "name": "SQL 注入", "level": "covered", "levelLabel": "有檢查", "how": "Python 追蹤資料流;其他語言比對寫法。", "gap": "執行時才組出來的資料表名稱可能漏。", "found": 2, "note": "這次找到 2 個。"},
        {"rank": 7, "id": "CWE-416", "name": "釋放後使用", "level": "none", "levelLabel": "沒有", "how": "沒有對應的檢查。", "gap": "需要專門的工具。", "found": 0, "note": ""}]
    property var projectMetrics: {"known": true, "functions": 354, "public": 208, "documented": 59, "docPercent": 28, "annotated": 280, "typePercent": 79, "tests": 97, "codeLines": 4379, "testLines": 1171, "testRatio": 0.27, "routes": 12, "routesProtected": 9}
    function exportSbom() {}
    property var riskMatrix: {"maxX": 12, "maxY": 30, "maxLoc": 540, "splitX": 2, "splitY": 6, "hidden": 0, "counts": {"fix": 2, "contain": 1, "careful": 2, "low": 1},
        "points": [{"path": "app/db.py", "label": "db.py", "district": "app", "loc": 310, "issues": 6, "severity": "critical", "risk": 30, "usedBy": 12, "dependsOn": 1, "quadrant": "fix"},
                   {"path": "app/service.py", "label": "service.py", "district": "app", "loc": 540, "issues": 5, "severity": "high", "risk": 14, "usedBy": 5, "dependsOn": 3, "quadrant": "fix"},
                   {"path": "app/api/orders.py", "label": "orders.py", "district": "app/api", "loc": 420, "issues": 4, "severity": "high", "risk": 11, "usedBy": 0, "dependsOn": 4, "quadrant": "contain"},
                   {"path": "app/util.py", "label": "util.py", "district": "app", "loc": 120, "issues": 1, "severity": "low", "risk": 1, "usedBy": 9, "dependsOn": 0, "quadrant": "careful"},
                   {"path": "app/config.py", "label": "config.py", "district": "app", "loc": 60, "issues": 0, "severity": "", "risk": 0, "usedBy": 7, "dependsOn": 0, "quadrant": "careful"},
                   {"path": "app/cli.py", "label": "cli.py", "district": "app", "loc": 96, "issues": 0, "severity": "", "risk": 0, "usedBy": 0, "dependsOn": 2, "quadrant": "low"}]}
    property var treemap: {"aspect": 1.7, "hidden": 0,
        "groups": [{"name": "app", "x": 0, "y": 0, "w": 1.1, "h": 1, "files": 4, "loc": 1066, "issues": 12}, {"name": "app/api", "x": 1.1, "y": 0, "w": 0.6, "h": 1, "files": 2, "loc": 520, "issues": 4}],
        "tiles": [{"path": "app/service.py", "label": "service.py", "loc": 540, "issues": 5, "severity": "high", "usedBy": 5, "x": 0, "y": 0, "w": 0.6, "h": 0.9},
                  {"path": "app/db.py", "label": "db.py", "loc": 310, "issues": 6, "severity": "critical", "usedBy": 12, "x": 0.6, "y": 0, "w": 0.5, "h": 0.62},
                  {"path": "app/util.py", "label": "util.py", "loc": 120, "issues": 1, "severity": "low", "usedBy": 9, "x": 0.6, "y": 0.62, "w": 0.5, "h": 0.24},
                  {"path": "app/cli.py", "label": "cli.py", "loc": 96, "issues": 0, "severity": "", "usedBy": 0, "x": 0, "y": 0.9, "w": 1.1, "h": 0.1},
                  {"path": "app/api/orders.py", "label": "orders.py", "loc": 420, "issues": 4, "severity": "high", "usedBy": 0, "x": 1.1, "y": 0, "w": 0.6, "h": 0.8},
                  {"path": "app/api/auth.py", "label": "auth.py", "loc": 100, "issues": 0, "severity": "", "usedBy": 1, "x": 1.1, "y": 0.8, "w": 0.6, "h": 0.2}]}
    property var neuroLevels: [["high"], [], ["low", "medium"], ["low", "high", "critical"], [], ["medium"], ["low", "medium", "high", "critical"]]
    property var neuroDataPairs: [[0, 3], [1, 10], [2, 17], [5, 6], [4, 9]]
    property var neuroSymbols: [{"i": 0, "n": 3, "hot": [1]}, {"i": 1, "n": 10, "hot": []}, {"i": 2, "n": 6, "hot": []}, {"i": 3, "n": 13, "hot": []}, {"i": 4, "n": 9, "hot": [1]}, {"i": 5, "n": 5, "hot": []}, {"i": 6, "n": 12, "hot": []}, {"i": 7, "n": 8, "hot": []}, {"i": 8, "n": 4, "hot": [1]}, {"i": 9, "n": 11, "hot": []}, {"i": 10, "n": 7, "hot": []}, {"i": 11, "n": 3, "hot": []}, {"i": 12, "n": 10, "hot": [1]}, {"i": 13, "n": 6, "hot": []}, {"i": 14, "n": 13, "hot": []}, {"i": 15, "n": 9, "hot": []}, {"i": 16, "n": 5, "hot": [1]}, {"i": 17, "n": 12, "hot": []}, {"i": 18, "n": 8, "hot": []}, {"i": 19, "n": 4, "hot": []}, {"i": 20, "n": 11, "hot": [1]}, {"i": 21, "n": 7, "hot": []}, {"i": 22, "n": 3, "hot": []}, {"i": 23, "n": 10, "hot": []}, {"i": 24, "n": 6, "hot": [1]}, {"i": 25, "n": 13, "hot": []}, {"i": 26, "n": 9, "hot": []}, {"i": 27, "n": 5, "hot": []}, {"i": 28, "n": 12, "hot": [1]}, {"i": 29, "n": 8, "hot": []}, {"i": 30, "n": 4, "hot": []}, {"i": 31, "n": 11, "hot": []}, {"i": 32, "n": 7, "hot": [1]}, {"i": 33, "n": 3, "hot": []}, {"i": 34, "n": 10, "hot": []}, {"i": 35, "n": 6, "hot": []}, {"i": 36, "n": 13, "hot": [1]}, {"i": 37, "n": 9, "hot": []}, {"i": 38, "n": 5, "hot": []}, {"i": 39, "n": 12, "hot": []}]
    function fileSymbols(path) {
        return [{ "name": "create_order", "kind": "function", "line": 12, "issues": 1 }, { "name": "cancel_order", "kind": "function", "line": 40, "issues": 0 },
                { "name": "OrderService", "kind": "class", "line": 60, "issues": 0 }, { "name": "OrderService.total", "kind": "method", "line": 64, "issues": 0 }]
    }
    function searchSymbols(text) {
        return [{ "node": 3, "k": 1, "name": "cancel_order", "kind": "function", "path": "app/api/orders.py", "issues": 0 }]
    }
    // 網狀圖的搜尋也找沒畫出來的檔案(R5-1):這份假資料的沒畫出來的檔案
    property var neuroHiddenFiles: []
    function neuroFindHidden(text, kind) {
        var rows = []
        for (var i = 0; i < neuroHiddenFiles.length; i++) {
            var f = neuroHiddenFiles[i]
            if (kind === "issues" && f.issues === 0) continue
            if (kind === "core" && !f.core) continue
            if (["critical", "high", "medium", "low"].indexOf(kind) >= 0 && f.severity !== kind) continue
            if (text !== "" && f.path.toLowerCase().indexOf(text.toLowerCase()) < 0) continue
            rows.push(f)
        }
        return { "total": (text === "" && kind === "") ? 0 : rows.length, "rows": (text === "" && kind === "") ? [] : rows.slice(0, 80) }
    }
    property var neuroIncluded: []
    function neuroInclude(paths) { neuroIncluded = paths }
    function tidyMemory(graphics) {}
    signal makeRoom()
    function makeRoomFor3d() { makeRoom() }

    property var neuroCalls: [[0, 0, 3, 1], [1, 1, 10, 1], [2, 2, 17, 1], [3, 0, 24, 1], [4, 1, 31, 1], [5, 2, 38, 1], [6, 0, 5, 1], [7, 1, 12, 1], [8, 2, 19, 1], [9, 0, 26, 1], [10, 1, 33, 1], [11, 2, 0, 1], [12, 0, 7, 1], [13, 1, 14, 1], [14, 2, 21, 1], [15, 0, 28, 1], [16, 1, 35, 1], [17, 2, 2, 1], [18, 0, 9, 1], [19, 1, 16, 1], [20, 2, 23, 1], [21, 0, 30, 1], [22, 1, 37, 1], [23, 2, 4, 1], [24, 0, 11, 1], [25, 1, 18, 1], [26, 2, 25, 1], [27, 0, 32, 1], [28, 1, 39, 1], [29, 2, 6, 1], [30, 0, 13, 1], [31, 1, 20, 1], [32, 2, 27, 1], [33, 0, 34, 1], [34, 1, 1, 1], [35, 2, 8, 1], [36, 0, 15, 1], [37, 1, 22, 1], [38, 2, 29, 1], [39, 0, 36, 1], [0, 0, 5, 2], [2, 0, 27, 2], [4, 0, 9, 2], [6, 0, 31, 2], [8, 0, 13, 2], [10, 0, 35, 2], [12, 0, 17, 2], [14, 0, 39, 2], [16, 0, 21, 2], [18, 0, 3, 2], [20, 0, 25, 2], [22, 0, 7, 2], [24, 0, 29, 2], [26, 0, 11, 2], [28, 0, 33, 2], [30, 0, 15, 2], [32, 0, 37, 2], [34, 0, 19, 2], [36, 0, 1, 2], [38, 0, 23, 2]]

    property var modeCoverage: {"mode": "standard", "level": 2, "modeLabel": "標準", "rows": [{"name": "危險的寫法、弱加密、部署設定、有漏洞的套件", "since": 0, "did": true, "caught": 9, "text": "抓到 9 個", "miss": "只認得出已知的寫法。"}, {"name": "外部輸入流到危險操作(含經過別的函式、物件屬性)", "since": 0, "did": true, "caught": 2, "text": "抓到 2 個", "miss": "執行時才決定呼叫誰的追不到。"}, {"name": "邏輯改壞了:同樣的輸入,結果和以前不同", "since": 1, "did": true, "caught": 1, "text": "抓到 1 個", "miss": "模擬資料沒有走到的那幾行抓不到。"}, {"name": "AI 讀程式找到的問題:邏輯、錯誤處理、並行、資源", "since": 2, "did": true, "caught": 6, "text": "抓到 6 個", "miss": "AI 會漏、也會誤報。"}, {"name": "跨檔案的問題;第二個 AI 反方審查", "since": 3, "did": false, "caught": 0, "text": "這次的檢測方式不包含這一項", "miss": ""}, {"name": "處理外部請求的函式有沒有確認身分與權限", "since": 4, "did": false, "caught": 0, "text": "這次的檢測方式不包含這一項", "miss": "這是 AI 的判斷,不是規則。"}], "modes": [{"key": "quick", "label": "快速"}, {"key": "dynamic", "label": "實測"}, {"key": "standard", "label": "標準"}, {"key": "deep", "label": "深度"}, {"key": "full", "label": "完整"}]}
    // 可信度頁一次讀四份(真的後端在背景算;loading 為真時頁面蓋上「正在計算…」)
    property var trustPanels: ({ "loading": false, "noiseFilter": noiseFilter, "modeCoverage": modeCoverage,
                                 "ruleStats": ruleStats, "cwe25": cweCoverage, "audit": auditRows, "auditCheck": auditCheck })
}
