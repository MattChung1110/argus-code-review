"""找相似的地方(第 3 代的突變,第 25 代轉正)。

做法來自 Trail of Bits 公開的 variant-analysis(trailofbits/skills,CC-BY-SA 4.0;只採用方法,用自己的話重新實作):
從一個確定的問題出發,先找「一模一樣的寫法」,再一次只放寬一個條件:
1. 一樣的那一行(去掉空白之後相同);
2. 呼叫同一個東西(例如 cur.execute),參數不一樣;
3. 呼叫同名的方法(例如任何 .execute),物件不一樣。
每一層都標出是第幾層,越後面越可能不是問題,要人判斷。已經列為同一條規則問題的那一行會標出來,不重複提醒。
只讀檔案,不改任何東西。
"""
from __future__ import annotations

import re
from pathlib import Path

CALL = re.compile(r"([A-Za-z_$][\w$.]*)\s*\(")           # 單一個量詞:不會因為很長的一行卡住
SKIP_CALLS = {"print", "len", "str", "int", "float", "list", "dict", "set", "tuple", "range", "isinstance", "super",
              "format", "join", "get", "append", "if", "for", "while", "return", "console.log", "require", "function",
              # 語法關鍵字後面接括號不是呼叫
              "elif", "not", "and", "or", "in", "is", "assert", "catch", "switch", "with", "yield", "await", "lambda",
              "except", "del", "typeof", "new", "else"}
# 太常見的方法名稱:放寬到「同名的方法」會找到一大堆無關的(dict.get、list.append…),只找到第 2 層
GENERIC_METHODS = {"get", "append", "join", "format", "items", "keys", "values", "update", "read", "write", "split",
                   "strip", "replace", "add", "pop", "call", "run", "open"}
# 做同一件事的不同寫法(第 4 代):從其中一個出發,其他的也算「呼叫同一個東西」
SYNONYMS = (
    ("os.environ.get", "os.getenv", "environ.get", "getenv"),
    ("os.system", "os.popen", "subprocess.call", "subprocess.run", "subprocess.Popen", "subprocess.check_output",
     "subprocess.check_call"),
    ("pickle.loads", "pickle.load", "marshal.loads", "yaml.load", "yaml.unsafe_load"),
    ("eval", "exec"),
    ("requests.get", "requests.post", "requests.request", "urllib.request.urlopen", "httpx.get", "httpx.post"),
    ("open", "io.open", "codecs.open"),
    ("hashlib.md5", "hashlib.sha1"),
    ("random.random", "random.randint", "random.choice"),
)
LEVEL_TEXT = {1: "一模一樣的寫法", 2: "呼叫同一個 {}", 3: "呼叫同名的 .{}"}
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 3000


def _normal(line: str) -> str:
    return re.sub(r"\s+", "", line)


def key_call(snippet: str) -> str:
    """問題那一段程式裡最關鍵的呼叫:第一個不是常見內建函式的呼叫(例如 cur.execute、os.system、el.insertAdjacentHTML)。"""
    for line in snippet.splitlines():
        for match in CALL.finditer(line):
            name = match.group(1).strip(".")
            if line[:match.start()].rstrip().endswith(("def", "function", "class")):    # 定義,不是呼叫
                continue
            if name not in SKIP_CALLS:                                                  # os.environ.get 可以,單獨的 get 不行
                return name
    return ""


def find(root: str | Path, paths: list[str], finding: dict, flagged: set[tuple[str, int]], limit: int = 60) -> dict:
    """finding:問題(file_path、line_start、snippet、rule_id);paths:要找的檔案(相對於 root);
    flagged:已經有同一條規則問題的 (檔案, 行)。回傳 {call, method, items: [{path, line, text, level, levelText, flagged}],
    total, byLevel}。"""
    root = Path(root)
    snippet = (finding.get("snippet") or "").strip()
    first = next((line for line in snippet.splitlines() if line.strip()), "")
    exact, call = _normal(first), key_call(snippet)
    method = call.split(".")[-1] if call else ""
    same = synonyms_of(call)
    patterns = {2: re.compile(r"(?<![\w$.])(?:" + "|".join(re.escape(c) for c in same) + r")\s*\(") if call else None,
                3: re.compile(rf"\.{re.escape(method)}\s*\(") if "." in call and method not in GENERIC_METHODS else None}
    items, by_level = [], {1: 0, 2: 0, 3: 0}
    for rel in paths[:MAX_FILES]:
        text = _read(root / rel)
        for number, line in enumerate(text.splitlines(), 1):
            if rel == finding.get("file_path") and number == finding.get("line_start"):
                continue
            level = _level(line, exact, patterns)
            if not level:
                continue
            by_level[level] += 1
            if by_level[level] <= limit:           # 每一層各留 limit 筆,排序之後才截斷:後面檔案的第 1 層不會被前面的第 3 層擠掉
                items.append({"path": rel, "line": number, "text": line.strip()[:200], "level": level,
                              "levelText": level_text(level, call, method), "flagged": (rel, number) in flagged})
    items.sort(key=lambda i: (i["level"], i["flagged"], i["path"], i["line"]))
    items = items[:limit]
    return {"call": call, "method": method, "items": items, "total": sum(by_level.values()),
            "partial": len(paths) > MAX_FILES,
            "byLevel": [{"level": k, "text": level_text(k, call, method), "count": v} for k, v in by_level.items() if v]}


def synonyms_of(call: str) -> list[str]:
    """這個呼叫和它的同義寫法(沒有同義的就只有自己)。比對時也認得只寫最後幾段的(environ.get 對 os.environ.get)。"""
    for group in SYNONYMS:
        # 單段的名稱(自己定義的 run、loads)只有完全一樣才算;帶模組的(sp.run)才比對結尾
        if call in group or ("." in call and any(name.endswith("." + call.split(".")[-1]) and
                                                 (name.endswith("." + call) or call.endswith("." + name))
                                                 for name in group if "." in name)):
            return sorted(set(group) | {call}, key=len, reverse=True)
    return [call]


def _read(target: Path) -> str:
    """讀一個程式檔;太大或讀不到就當成空的。"""
    try:
        if target.stat().st_size > MAX_FILE_BYTES:
            return ""
        return target.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def _level(line: str, exact: str, patterns: dict) -> int:
    """這一行和問題的寫法有多像:1 一模一樣、2 呼叫同一個東西、3 呼叫同名的方法、0 不像。"""
    if exact and _normal(line) == exact:
        return 1
    for level in (2, 3):
        if patterns[level] is not None and patterns[level].search(line):
            return level
    return 0


def level_text(level: int, call: str, method: str) -> str:
    template = LEVEL_TEXT[level]
    return template.format(call if level == 2 else method) if "{}" in template else template
