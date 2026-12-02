"""給人看的審查輔助(第 2 代):審查意見的標籤,以及自動檢查看不到、要人判斷的清單。

做法來源(都只採用方法,用自己的話重新寫):
- Google 的程式碼審查準則(eng-practices,CC-BY 3.0):審查時要看的面向(設計、功能、複雜度、測試、命名、註解、
  風格、文件),以及「小地方」要標明,讓作者知道可以不改。
- awesome-skills/code-review-skill(MIT):每一則審查意見先標出它有多重要(必須修、應該修、小地方、做得好)。

標籤只是幫忙排順序,不改變嚴重度,也不影響分數與門檻。
"""
from __future__ import annotations

LABELS = {"must": "必須修", "should": "應該修", "consider": "可以考慮", "nit": "小地方", "fyi": "參考", "praise": "做得好"}
LABELS_EN = {"must": "Must fix", "should": "Should fix", "consider": "Optional", "nit": "Nit", "fyi": "FYI", "praise": "Good"}
LABEL_WHY = {"must": "合併之前要處理", "should": "這次或下次處理", "consider": "好主意,不一定要做",
             "nit": "可以不改,作者決定", "fyi": "這次不用處理,之後參考", "praise": "值得保留的寫法"}
LABEL_WHY_EN = {"must": "fix before merging", "should": "fix now or next time", "consider": "a good idea, not required",
                "nit": "optional, the author decides", "fyi": "nothing to do now, for later", "praise": "worth keeping"}
ORDER = ("must", "should", "consider", "nit", "fyi")
NIT_CATEGORIES = {"maintainability", "style"}

# 審查面向:(key, 名稱, 要人判斷的問題, 和它有關的問題類別)
DIMENSIONS = (
    ("design", "設計", "這次改的東西放在對的地方嗎?和系統其他部分合得來嗎?現在需要這個功能嗎?", {"architecture"}),
    ("function", "功能", "做到作者想做的事嗎?對使用的人好不好用?同時執行、邊界情況有沒有想到?", {"bug", "reliability", "logic", "error-handling", "concurrency", "resource", "data-consistency"}),
    ("complexity", "複雜度", "別人讀得懂嗎?有沒有為了「以後可能用到」多寫的東西?", {"maintainability"}),
    ("tests", "測試", "有沒有測試?測試會在程式壞掉時失敗嗎?測試本身簡單、正確嗎?", {"test"}),
    ("naming", "命名", "名字說得出它是什麼、做什麼,又不會太長?", set()),
    ("comments", "註解", "註解說明的是「為什麼」,而不是重複程式在做什麼?過時的註解有沒有刪掉?", set()),
    ("security", "安全", "外部輸入、權限、金鑰的處理,和專案其他地方的做法一致嗎?", {"security"}),
    ("docs", "文件", "改了用法、設定或建置方式,說明文件有跟著改嗎?刪掉的程式,文件也刪了嗎?", set()),
    ("style", "風格", "照專案的風格指南嗎?大規模改格式有沒有和功能改動分開送?", set()),
    ("consistency", "一致性", "和周圍的程式寫法一致嗎?(風格指南優先;舊的不一致另外記下來處理)", set()),
    ("every_line", "每一行", "每一行人寫的程式都看過了嗎?只看了一部分的話,說明看了哪些", set()),
    ("context", "脈絡", "看過整個檔案與它在系統裡的位置嗎?這次改動有沒有讓整體的程式變差?", {"architecture"}),
    ("good", "好的寫法", "有做得好的寫法嗎?說出來", set()),
)
DIMENSIONS_EN = {
    "design": ("Design", "Does the change belong here and fit the rest of the system? Is it needed now?"),
    "function": ("Functionality", "Does it do what the author intended, and is it good for its users? Concurrency and edge cases?"),
    "complexity": ("Complexity", "Can others read it? Is anything built for a future that may never come?"),
    "tests": ("Tests", "Are there tests? Would they fail when the code breaks? Are they simple and correct?"),
    "naming": ("Naming", "Do names say what things are or do, without being too long?"),
    "comments": ("Comments", "Do comments explain why, not repeat what the code does? Were stale ones removed?"),
    "security": ("Security", "Are input, permissions and secrets handled the way the rest of the project does?"),
    "docs": ("Documentation", "If usage, settings or the build changed, were the docs updated? Were docs for deleted code removed?"),
    "style": ("Style", "Does it follow the style guide? Are large reformatting changes kept apart from functional ones?"),
    "consistency": ("Consistency", "Is it consistent with the surrounding code? (The style guide wins; file old inconsistencies separately.)"),
    "every_line": ("Every line", "Was every human-written line read? If only part was reviewed, say which part."),
    "context": ("Context", "Was the whole file and its place in the system considered? Does the change degrade code health?"),
    "good": ("Good things", "Is there something done well? Say so."),
}


def label_of(row: dict) -> str:
    """一個問題的審查意見標籤:僅供參考(沒有確認)的是「參考」;嚴重、高或資安的中等是「必須修」;其他中等是「應該修」;
    維護性的中等是「可以考慮」;低是「小地方」。(Google 的 Nit、Optional、FYI;code-review-skill 的 blocking、important、
    suggestion、nit)"""
    severity, category = row.get("severity", ""), row.get("category", "")
    if row.get("verified") is False:
        return "fyi"
    if severity in ("critical", "high") or (severity == "medium" and category == "security"):
        return "must"
    if severity == "medium":
        return "consider" if category in NIT_CATEGORIES else "should"
    return "nit"


PRAISE = {
    "fixed": ("上次以來修好了 {0} 個問題,而且沒有復發", "Fixed {0} finding(s) since the last scan, none reappeared"),
    "no_severe": ("沒有嚴重或高風險的問題還沒處理", "No critical or high findings left open"),
    "gate": ("品質門檻通過", "Quality gate passed"),
}


def strengths(info: dict, rows: list[dict], language: str = "zh_TW") -> list[str]:
    """做得好的地方:只從檢測紀錄算得出來的事實,不是 AI 的評語。沒有就回傳空的清單。"""
    pick = 1 if language == "en" else 0
    out = []
    summary = (info.get("diff") or {}).get("summary") or {}
    if summary.get("fixed") and not summary.get("reappeared"):
        out.append(PRAISE["fixed"][pick].format(summary["fixed"]))
    # 和 label_of 一樣:只有 verified 明確是 False 才算未確認;沒有這個欄位的當成一般問題
    open_rows = [r for r in rows if r.get("verified") is not False and not r.get("mark")]
    if rows and not any(r.get("severity") in ("critical", "high") for r in open_rows):
        out.append(PRAISE["no_severe"][pick])
    if ((info.get("extra") or {}).get("gate") or {}).get("result") == "pass":
        out.append(PRAISE["gate"][pick])
    return out


def strengths_markdown(info: dict, rows: list[dict], language: str = "zh_TW", level: int = 3) -> list[str]:
    items = strengths(info, rows, language)
    if not items:
        return []
    title = "Done well" if language == "en" else "做得好的地方"
    return ["", f"{'#' * level} {title}", ""] + [f"- {item}" for item in items]


def label_text(key: str, language: str = "zh_TW") -> str:
    return (LABELS_EN if language == "en" else LABELS).get(key, key)


def _related(rows: list[dict], categories: set[str]) -> int:
    return sum(1 for r in rows if r.get("category") in categories) if categories else 0


def human_checklist(rows: list[dict], language: str = "zh_TW") -> list[dict]:
    """自動檢查做不到、要人判斷的面向。每一項:{key, name, question, related}(related:這次有關的問題數)。"""
    out = []
    for key, name, question, categories in DIMENSIONS:
        if language == "en":
            name, question = DIMENSIONS_EN[key]
        out.append({"key": key, "name": name, "question": question, "related": _related(rows, categories)})
    return out


def checklist_markdown(rows: list[dict], language: str = "zh_TW", level: int = 3) -> list[str]:
    """Markdown 的勾選清單。rows:還沒處理的問題(用來標出這個面向這次有幾個相關問題)。"""
    english = language == "en"
    title = "For the human reviewer (automatic checks cannot judge these)" if english else "請人看的地方(自動檢查判斷不了)"
    lines = ["", f"{'#' * level} {title}", ""]
    for item in human_checklist(rows, language):
        related = ""
        if item["related"]:
            related = (f" ({item['related']} related finding(s) above)" if english
                       else f"(這次有 {item['related']} 個相關問題)")
        lines.append(f"- [ ] **{item['name']}**{': ' if english else ':'}{item['question']}{related}")
    return lines
