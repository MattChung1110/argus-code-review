"""問題頁的搜尋框看得懂簡單的說法(第 5 代的突變,第 10 代轉正)。

例如「嚴重 新的 資安 login」:嚴重度是嚴重、狀態是新出現、類型是資安,剩下的「login」照原本的方式搜尋。
用固定的詞表判斷,不用 AI;認不得的字一律當成搜尋的字,不會把東西篩掉。
"""
from __future__ import annotations

import re

from codereview.models import SEVERITY_LABELS  # 嚴重度的中文以模型的表為準,不另寫一份

SEVERITY = {**{label: key for key, label in SEVERITY_LABELS.items()}, **{key: key for key in SEVERITY_LABELS},
            **{label + "風險": key for key, label in SEVERITY_LABELS.items()}}
STATUS = {"新的": "new", "新增": "new", "新出現": "new", "new": "new", "復發": "reappeared", "reappeared": "reappeared",
          "還沒處理": "persisting", "persisting": "persisting", "已標記": "marked", "marked": "marked",
          "放太久": "overdue", "逾期": "overdue", "overdue": "overdue", "該複查": "review"}
CATEGORY = {"資安": "security", "安全": "security", "security": "security", "錯誤": "bug", "bug": "bug",
            "效能": "performance", "performance": "performance", "維護": "maintainability", "可維護性": "maintainability",
            "maintainability": "maintainability", "架構": "architecture", "architecture": "architecture",
            "邏輯": "logic", "logic": "logic", "資料一致": "data-consistency"}


FILE_SUFFIXES = (".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cs", ".go", ".php", ".rb", ".c", ".cpp", ".h", ".qml",
                 ".yml", ".yaml", ".sql")
SYMBOL_WORDS = {"函式", "函數", "function", "def", "方法", "method"}
ENGLISH_WORDS = {"function", "method"}      # 一般英文也會用到:後面要像程式的名稱(有 _、大寫或括號)才算
NAME = re.compile(r"^[A-Za-z_$][\w$.]*(\(\))?$")
TRAILING = ",,。;;、"


def _symbol_after(key: str, word: str) -> str:
    """「函式 名稱」後面那個字像不像函式名稱;像的話回傳名稱(去掉括號),不像回傳空字串。"""
    if not NAME.match(word):
        return ""
    if key in ENGLISH_WORDS and not (any(c in word for c in "_()") or any(c.isupper() for c in word)):
        return ""                            # 「method not allowed」這種是一般的英文,不是函式
    return word.removesuffix("()")


def parse(text: str) -> dict:
    """回傳 {severity, status, category, file, symbol, text};認得的詞拿掉,其他的留在 text。
    檔案:看起來像路徑或檔名(有 / 或程式檔的副檔名);函式:「函式 名稱」「def 名稱」(第 6 代)。"""
    found = {"severity": "", "status": "", "category": "", "file": "", "symbol": ""}
    # 第 10 代(轉正後):用引號括起來的照字面搜尋,例如「"bug" 高」找標題有 bug 的高風險問題,不會變成類型篩選
    literal = re.findall(r'"([^"]+)"|「([^」]+)」', text or "")
    rest = [a or b for a, b in literal]
    words = re.sub(r'"[^"]+"|「[^」]+」', " ", text or "").split()
    skip = False
    for i, word in enumerate(words):
        if skip:
            skip = False
            continue
        key = word.rstrip(TRAILING).lower()          # 「嚴重,」也要認得是嚴重度(和下面檔案的判斷一樣去掉結尾標點)
        if key in SYMBOL_WORDS and i + 1 < len(words) and not found["symbol"]:
            name = _symbol_after(key, words[i + 1].rstrip(TRAILING))
            if name:
                found["symbol"], skip = name, True
                continue
        clean = word.rstrip(TRAILING)
        if not found["file"] and len(clean) > 1 and ("/" in clean or "\\" in clean or clean.lower().endswith(FILE_SUFFIXES)):
            found["file"] = clean.replace("\\", "/")
            continue
        for field, table in (("severity", SEVERITY), ("status", STATUS), ("category", CATEGORY)):
            if key in table and not found[field]:
                found[field] = table[key]
                break
        else:
            rest.append(word)
    return {**found, "text": " ".join(rest)}
