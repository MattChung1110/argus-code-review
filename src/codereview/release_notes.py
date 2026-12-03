"""每一個版次更新了什麼(設定 → 版本紀錄)。版本號(__version__)改的是分數、規則這類會影響結果的東西;
版次是每一次發給使用者的更新,一次可以有好幾個版次。新的放在最後;發新版次時在這裡加一筆。"""
from __future__ import annotations

BUILDS = [
    {"build": 1, "version": "0.1.0", "date": "2026-11-22", "title": "初版:只檢測、不修改的檢測核心",
     "items": ["規則引擎(Ruff、Bandit、Radon)、架構圖、資料流、資料庫結構", "AI 審查(Claude 或本機 Ollama)與 HTML 報告", "命令列 codereview scan"]},
    {"build": 2, "version": "0.1.0", "date": "2026-11-22", "title": "桌面介面",
     "items": ["Qt Design Studio 的介面,假後端可以在設計工具裡預覽", "以專案管理:專案清單、每個專案的頁籤、專案設定"]},
    {"build": 3, "version": "0.1.0", "date": "2026-11-22", "title": "第 2 到 4 期功能",
     "items": ["污點追蹤、金鑰掃描、外部工具(Semgrep、gitleaks、pip-audit)", "JavaScript、TypeScript、Java、C#、Go 的匯入關係", "深度檢測、Excel、PDF、JSON 匯出、品質門檻、CI 範本"]},
    {"build": 4, "version": "0.1.0", "date": "2026-11-23", "title": "黑色主題與 3D 網狀圖",
     "items": ["檔案是節點、匯入是線的立體網狀圖,檢測中看得到進度", "版本抽屜、依功能分組的資料流、給 AI 代理的修改指令"]},
    {"build": 5, "version": "0.1.0", "date": "2026-11-23", "title": "測試頁",
     "items": ["在專案的副本裡實際執行函式,資料庫、網路、指令都換成只記錄的替身", "依資料表結構建立測試資料庫;把執行過的案例存成 pytest 檔"]},
    {"build": 6, "version": "0.1.0", "date": "2026-11-23", "title": "可信度",
     "items": ["檢測前自我檢查、問題分級(已確認、很可能、僅供參考)", "雜湊串鏈的稽核紀錄、內建題庫與準確度量測"]},
    {"build": 7, "version": "0.2.0", "date": "2026-11-23", "title": "0.2.0:新的分數公式與挑戰測試",
     "items": ["分數改成依問題密度換算(以前容易卡在 0 分)", "植入已知錯誤的測試、行為基準(改了程式之後行為有沒有變)", "嚴格的「已修好」判定:沒改到的程式不會被當成修好"]},
    {"build": 8, "version": "0.2.0", "date": "2026-11-23", "title": "五種檢測方式與 Argus",
     "items": ["快速、實測、標準、深度、完整", "網狀圖顯示函式節點與函式呼叫", "產品名稱改為 Argus,新的圖示與啟動畫面"]},
    {"build": 9, "version": "0.2.0", "date": "2026-11-24", "title": "修改閉環",
     "items": ["匯出修改包(工作單 + 回報範本)、匯入回報、逐一確認", "五個狀態:待處理、修改中、需要延伸、等重新檢測、已解決", "修改進度圖與五種報表"]},
    {"build": 10, "version": "0.2.0", "date": "2026-11-24", "title": "評級與效能",
     "items": ["評級 A 到 E", "畫面更新改成窄的訊號,大型專案不再整個重算", "費用頁、專案管制表、可以收起的側欄"]},
    {"build": 11, "version": "0.2.0", "date": "2026-11-25", "title": "用 Argus 檢查 Argus 自己(修改包第 1 到 10 輪)",
     "items": ["自己找到、自己修好兩百多個問題", "知識庫:AI 檢測方法、每一條規則怎麼判斷", "「不值得修改」的結論"]},
    {"build": 12, "version": "0.2.0", "date": "2026-11-26", "title": "切換專案與取消",
     "items": ["切換專案時有載入進度,畫面不會停住", "取消檢測在一秒內停下(以前要等十幾秒)", "AI 審查可以同時送出好幾個檔案"]},
    {"build": 13, "version": "0.2.0", "date": "2026-11-26", "title": "大型專案",
     "items": ["按模組檢測、記憶體保護、每一次執行的紀錄", "逐檔檢查分給子行程(6,000 個檔案的專案從 11 分鐘降到 6.5 分鐘)", "壓力測試與上線風險檢查(PRD001 到 PRD012)"]},
    {"build": 14, "version": "0.2.0", "date": "2026-11-27", "title": "功能地圖與異常紀錄",
     "items": ["從畫面或從程式查功能之間的關係,3D 關聯圖", "直接操作專案自己的 QML 介面", "設定 → 異常紀錄:當機、嚴重錯誤都會記下來"]},
    {"build": 15, "version": "0.2.0", "date": "2026-11-27", "title": "檢測台",
     "items": ["全專案、指定範圍、只檢查異動三種範圍", "檔案分層圖、模組分層圖、3D,點選、框選、快選、搜尋", "知識庫的語言總覽;網狀圖的線可以選種類與顏色"]},
    {"build": 16, "version": "0.2.0", "date": "2026-11-27", "title": "修改包第 11 輪",
     "items": ["45 個問題已修正(SQL 檔切句、資料流、Dockerfile、AI 拒絕回答等)", "檢測中斷時一定會關掉子行程"]},
    {"build": 17, "version": "0.2.0", "date": "2026-11-27", "title": "發布前檢驗",
     "items": ["修好關程式時偶爾當機", "命令列的錯誤訊息與輸出編碼", "大型專案第一次打開某些頁面的停頓"]},
    {"build": 18, "version": "0.2.0", "date": "2026-11-27", "title": "AI 資安",
     "items": ["防提示注入:程式碼是資料不是指令、不能偽造的原始碼標記", "AI 的結論不能再推翻規則引擎的結果", "新規則 AI-INJ001:標出想操縱 AI 的文字", "本機 AI 找到的問題不會再被整筆丟掉"]},
    {"build": 19, "version": "0.2.0", "date": "2026-11-27", "title": "版本與架構",
     "items": ["左下角顯示版本與版次", "設定 → 系統架構:元件圖、程式架構的 2D 與 3D", "設定 → 版本紀錄;檢測流程依目前的系統更新"]},
    {"build": 20, "version": "0.2.0", "date": "2026-11-28", "title": "發布準備",
     "items": ["介面三語:繁體中文、简体中文、English,設定裡即時切換", "第一次執行專案的程式前先問是否信任這個專案",
               "設定 → 關於與維護:授權條款、隱私說明、第三方授權、診斷包、備份與還原、檢查新版本",
               "AI 測試連線(不產生費用)、第一次使用的導覽", "Windows 安裝包與小螢幕(1366×768)排版"]},
    {"build": 21, "version": "0.2.1", "date": "2026-12-02", "title": "安裝版修正",
     "items": ["安裝版的載入畫面:水晶動畫回來了,中文不再變亂碼", "檢測與按按鈕時不再一直閃出 cmd 視窗",
               "有新版本時畫面右下角提示(一天最多檢查一次,可以關掉)", "套件更新:anthropic 2.16、ruff 0.17.6"]},
    {"build": 22, "version": "0.3.0", "date": "2026-12-03", "title": "更準確、更順、每種語言都一致",
     "items": ["修正:安裝版的「實測」頁不能用(0.2.1 打包時少了檔案)",
               "預設不檢測草稿、AI 代理的工作資料夾、巢狀 worktree 與第三方套件(.argus.toml 的 include 可以加回來)",
               "同一行 Bandit 與 Argus 自己規則報的同一個問題合併成一個,兩個代號都顯示",
               "誤報減少:SSRF 只認網頁框架的 request、命令列參數降為低、常數 Popen 不算指令注入、當指紋用的 SHA-1/MD5 不再是嚴重",
               "HTML、CSV、修改包、全部匯出在背景做,畫面不會停住;大份 HTML 小約 40%",
               "歷史比較的新增、修好數字和總覽一致;命令列輸出跟著 --lang",
               "3D 離開就釋放、閒著不重畫;英、日、德、法、西、葡介面的殘留中文、標題、單複數與裁切"]},
]

CURRENT = BUILDS[-1]


def label() -> str:
    return f"{CURRENT['version']} · 版次 {CURRENT['build']}"


# 英文介面(以及日文、韓文…這些後端文字用英文的介面)看的版本紀錄:照上面的中文逐項翻,不多寫沒做的事。
# 加新版次時這裡也要加一筆(測試會檢查兩邊的版次與項目數一樣)。
EN = {
    1: ("First release: a read-only review core",
        ["Rule engine (Ruff, Bandit, Radon), architecture map, data flow, database schema",
         "AI review (Claude or local Ollama) and HTML reports", "Command line: codereview scan"]),
    2: ("Desktop app",
        ["Qt Design Studio interface; a mock backend lets the screens preview in the design tool",
         "Organised by project: project list, tabs for each project, project settings"]),
    3: ("Phases 2 to 4",
        ["Taint tracking, secret scanning, external tools (Semgrep, gitleaks, pip-audit)",
         "Import relationships for JavaScript, TypeScript, Java, C# and Go",
         "Deep scan; Excel, PDF and JSON export; quality gate; CI templates"]),
    4: ("Black theme and 3D network",
        ["3D network with files as nodes and imports as lines; shows progress while scanning",
         "Version drawer, data flow grouped by feature, change orders to hand to AI agents"]),
    5: ("Tests page",
        ["Runs functions in a copy of the project; database, network and commands are replaced by stand-ins that only record",
         "Builds a test database from the table schema; saves the cases you ran as pytest files"]),
    6: ("Trust",
        ["Self-check before scanning; issue levels (confirmed, likely, for reference)",
         "Hash-chained audit log, built-in test set and accuracy measurement"]),
    7: ("0.2.0: new score formula and challenge tests",
        ["The score is now based on issue density (it used to get stuck at 0)",
         "Tests with planted bugs; behaviour baselines (did behaviour change after the code changed)",
         "Strict \"fixed\" check: code that was not changed is never counted as fixed"]),
    8: ("Five scan modes, and the name Argus",
        ["Quick, Run, Standard, Deep, Full", "The network shows function nodes and function calls",
         "Product renamed to Argus, with a new icon and splash screen"]),
    9: ("The fix loop",
        ["Export a fix pack (worksheet + report template), import the report, confirm item by item",
         "Five states: to do, in progress, needs follow-up, awaiting rescan, resolved",
         "Fix progress chart and five reports"]),
    10: ("Grades and performance",
         ["Grades A to E", "Screen updates use narrow signals, so large projects are no longer recomputed in full",
          "Costs page, project control table, collapsible sidebar"]),
    11: ("Argus reviews Argus (fix packs, rounds 1 to 10)",
         ["Found and fixed more than two hundred of its own issues",
          "Knowledge base: AI review methods and how each rule decides",
          "\"Not worth changing\" conclusions"]),
    12: ("Switching projects and cancelling",
         ["Switching projects shows loading progress; the screen no longer freezes",
          "Cancelling a scan stops within a second (it used to take more than ten)",
          "AI review can send several files at once"]),
    13: ("Large projects",
         ["Scan by module, memory protection, a log of every run",
          "Per-file checks run in worker processes (a 6,000-file project went from 11 to 6.5 minutes)",
          "Stress tests and go-live risk checks (PRD001 to PRD012)"]),
    14: ("Feature map and incident log",
         ["Look up how features relate, from the screens or from the code, with a 3D relationship map",
          "Operate the project's own QML interface directly",
          "Settings → Incidents: crashes and serious errors are recorded"]),
    15: ("Scan desk",
         ["Three scopes: whole project, chosen scope, changes only",
          "File layer map, module layer map and 3D; click, box select, quick picks, search",
          "Language overview in the knowledge base; network lines can be filtered by kind and colour"]),
    16: ("Fix pack round 11",
         ["45 issues fixed (SQL statement splitting, data flow, Dockerfile, AI refusals and more)",
          "Worker processes are always closed when a scan is interrupted"]),
    17: ("Pre-release checks",
         ["Fixed an occasional crash when closing the app", "Command-line error messages and output encoding",
          "Pauses the first time some pages open on large projects"]),
    18: ("AI security",
         ["Prompt-injection defence: code is data, not instructions; source markers that cannot be forged",
          "AI conclusions can no longer overturn the rule engine's results",
          "New rule AI-INJ001: flags text that tries to manipulate AI",
          "Issues found by a local AI are no longer dropped wholesale"]),
    19: ("Version and architecture",
         ["Version and build shown at the bottom left",
          "Settings → System architecture: component diagram, code architecture in 2D and 3D",
          "Settings → Release notes; the scan flow follows the current system"]),
    20: ("Release preparation",
         ["Interface in three languages: Traditional Chinese, Simplified Chinese, English, switchable live in Settings",
          "Asks whether you trust a project before running its code for the first time",
          "Settings → About and maintenance: licence, privacy notice, third-party licences, diagnostics bundle, "
          "backup and restore, check for updates",
          "AI connection test (no charge), first-run tour", "Windows installer and small-screen (1366×768) layout"]),
    21: ("Installer fixes",
         ["Installed version's loading screen: the crystal animation is back and Chinese text is no longer garbled",
          "No more cmd windows flashing during scans and button presses",
          "A notice at the bottom right when a new version is available (checked at most once a day; can be turned off)",
          "Package updates: anthropic 2.16, ruff 0.17.6"]),
    22: ("More accurate, smoother, consistent in every language",
         ["Fixed: the Trial page did not work in the installed version (0.2.1 was missing files)",
          "Draft folders, AI-agent work folders, nested worktrees and vendored packages are skipped by default "
          "(include in .argus.toml brings them back)",
          "The same issue reported on the same line by Bandit and by Argus's own rules is shown once, with both rule IDs",
          "Fewer false alarms: SSRF only for web-framework requests, command-line arguments are low risk, "
          "constant Popen is not command injection, SHA-1/MD5 used as fingerprints are no longer critical",
          "HTML, CSV, fix-pack and batch exports run in the background; large HTML reports are about 40% smaller",
          "History comparison counts match the overview; command-line output follows --lang",
          "3D views are released when you leave and stop redrawing when idle; leftover Chinese, titles, plurals "
          "and clipping fixed in English, Japanese, German, French, Spanish and Portuguese"]),
}


def notes(english: bool = False) -> list[dict]:
    """設定 → 版本紀錄用的清單,新的在前面。english=True 時標題與項目用 EN 表(表裡沒有的版次留原文);
    简体中文由介面那一層整句轉換。"""
    out = []
    for build in reversed(BUILDS):
        row = {**build, "items": list(build["items"])}
        if english and build["build"] in EN:
            row["title"], row["items"] = EN[build["build"]][0], list(EN[build["build"]][1])
        out.append(row)
    return out
