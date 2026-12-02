"""程式碼衛生:與語言無關的檢查。

合併衝突標記、累積的 TODO、重複的程式碼、專案沒有測試、SQL 檔裡危險的敘述、樞紐模組。
"""
from __future__ import annotations

import hashlib
import re

from codereview.models import Finding, Severity

TODO_LIMIT = 5
DUPLICATE_LINES = 12
DUPLICATE_MIN_CHARS = 260
MAX_DUPLICATE_FINDINGS = 30
HUB_MIN_MODULES = 20
HUB_FAN_IN = 10
HUB_FAN_OUT = 15

_TODO = re.compile(r"(?:#|//|/\*|\*|--|<!--)\s*.*\b(TODO|FIXME|HACK|XXX)\b")
_TEST_PATH = re.compile(r"(?i)(?:^|/)(?:tests?|__tests__|spec|specs)/|(?:^|/)test_[^/]+\.py$|_test\.(?:py|go|rb)$|"
                        r"\.(?:test|spec)\.(?:js|jsx|ts|tsx)$|Tests?\.(?:java|cs|php)$|_spec\.rb$|(?:^|/)conftest\.py$")
_TRIVIAL = re.compile(r"^(?:[{}()\[\];,]*|import\b.*|from\b.*\bimport\b.*|#include\b.*|using\b.*;|package\b.*|"
                      r"require\b.*|use\b.*;|else:?|end|pass|break;?|continue;?|return;?|try:?|\w+:)$")
_COMMENT_LINE = re.compile(r"^(?://|#|\*|/\*|--|<!--)")


def is_test_path(path: str) -> bool:
    return bool(_TEST_PATH.search(path))


def conflict_markers(path: str, text: str) -> list[Finding]:
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines, 1) if line.startswith("<<<<<<< ")]
    if not starts or not any(line.startswith(">>>>>>> ") for line in lines):
        return []
    return [Finding(
        rule_id="HYG001", source="hygiene", category="bug", severity=Severity.CRITICAL,
        title="檔案裡留著合併衝突的標記", message=f"第 {starts[0]} 行有 <<<<<<< 標記,共 {len(starts)} 處衝突沒有解完。",
        risk="這個檔案現在無法正常編譯或執行;衝突的兩邊程式碼也可能都被保留,造成重複的邏輯。",
        suggestion="解完衝突並移除 <<<<<<<、=======、>>>>>>> 三種標記。",
        file_path=path, line_start=starts[0], line_end=starts[0], snippet=lines[starts[0] - 1])]


def todo_findings(path: str, text: str) -> list[Finding]:
    hits = [(i, line.strip()) for i, line in enumerate(text.splitlines(), 1) if _TODO.search(line)]
    if len(hits) < TODO_LIMIT:
        return []
    number, first = hits[0]
    return [Finding(
        rule_id="HYG002", source="hygiene", category="maintainability", severity=Severity.LOW,
        title=f"累積了 {len(hits)} 個 TODO 或 FIXME", message=f"這個檔案有 {len(hits)} 個待辦註記,第一個在第 {number} 行。",
        risk="待辦註記累積代表有已知但沒處理的問題;時間久了沒有人記得當初的脈絡。",
        suggestion="把還需要做的移到工作追蹤系統,已經不需要的刪掉。",
        file_path=path, line_start=number, line_end=number, snippet=first[:200])]


def _significant(text: str) -> list[tuple[int, str]]:
    result = []
    for number, raw in enumerate(text.splitlines(), 1):
        line = re.sub(r"\s+", " ", raw).strip()
        if line and not _COMMENT_LINE.match(line) and not _TRIVIAL.match(line):
            result.append((number, line))
    return result


def duplicate_findings(sources: dict[str, str]) -> list[Finding]:
    """找出在兩個地方出現、連續 12 行以上內容相同的程式碼。每一對檔案只報一筆。"""
    seen: dict[str, tuple[str, int]] = {}
    reported: set[tuple[str, str]] = set()
    findings = []
    for path in sorted(sources):
        lines = _significant(sources[path])
        skip_until = -1
        for start in range(len(lines) - DUPLICATE_LINES + 1):
            if start < skip_until:
                continue
            window = lines[start:start + DUPLICATE_LINES]
            body = "\n".join(text for _, text in window)
            if len(body) < DUPLICATE_MIN_CHARS:
                continue
            digest = hashlib.sha1(body.encode("utf-8"), usedforsecurity=False).hexdigest()
            first = seen.setdefault(digest, (path, window[0][0]))
            if first == (path, window[0][0]):
                continue
            other_path, other_line = first
            if other_path == path and abs(other_line - window[0][0]) < DUPLICATE_LINES:
                continue
            key = (other_path, path)
            if key in reported:
                continue
            reported.add(key)
            skip_until = start + DUPLICATE_LINES
            where = f"{other_path} 第 {other_line} 行" if other_path != path else f"同一個檔案的第 {other_line} 行"
            findings.append(Finding(
                rule_id="HYG003", source="hygiene", category="maintainability", severity=Severity.LOW,
                title="重複的程式碼", message=f"從第 {window[0][0]} 行開始的 {DUPLICATE_LINES} 行以上,和 {where} 的內容相同。",
                risk="同一段邏輯存在兩份,之後修 BUG 或改規則時很容易只改到其中一份。",
                suggestion="把共用的部分抽成一個函式或模組,兩邊都呼叫它。",
                file_path=path, line_start=window[0][0], line_end=window[-1][0],
                snippet="\n".join(text for _, text in window[:4]) + "\n…"))
            if len(findings) >= MAX_DUPLICATE_FINDINGS:
                return findings
    return findings


def missing_tests(code_paths: list[str]) -> list[Finding]:
    if len(code_paths) < 5 or any(is_test_path(p) for p in code_paths):
        return []
    anchor = sorted(code_paths)[0]
    return [Finding(
        rule_id="HYG004", source="hygiene", category="maintainability", severity=Severity.LOW,
        title="專案裡找不到測試程式", message=f"{len(code_paths)} 個程式檔裡沒有任何一個像是測試檔(tests 資料夾、test_*.py、*.spec.ts、*_test.go 等)。",
        risk="沒有自動測試時,每次修改都只能靠人工確認,既有功能被改壞也不會馬上發現。",
        suggestion="先替最核心、最常修改的模組補上測試。如果測試放在別的地方,可以忽略這一項並標記為接受風險。",
        file_path=anchor, line_start=1, line_end=1, snippet="(整個專案)")]


def sql_file_findings(path: str, text: str) -> list[Finding]:
    """.sql 檔裡沒有 WHERE 的 UPDATE 與 DELETE,以及 DROP 與 TRUNCATE。"""
    findings = []
    for line, body in _sql_statements(text):
        flat = re.sub(r"\s+", " ", body).strip()
        common = dict(source="hygiene", file_path=path, line_start=line, line_end=line, snippet=flat[:200])
        if re.match(r"(?i)(?:UPDATE\s+\S+\s+SET\b|DELETE\s+FROM\s+\S+)", flat) and not re.search(r"(?i)\bWHERE\b", flat):
            findings.append(Finding(
                rule_id="DB006", category="data-consistency", severity=Severity.HIGH,
                title="UPDATE 或 DELETE 沒有 WHERE", message="這個敘述會影響整張資料表的每一筆資料。",
                risk="執行後整張表的資料都會被改掉或刪掉,通常無法復原。",
                suggestion="加上 WHERE 條件;如果真的要處理整張表,在註解寫明原因。", **common))
        elif re.match(r"(?i)(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)|TRUNCATE\b)", flat):
            findings.append(Finding(
                rule_id="DB007", category="data-consistency", severity=Severity.MEDIUM,
                title="會刪除資料表或清空資料的敘述", message="這個檔案包含 DROP 或 TRUNCATE。",
                risk="在錯的環境執行會直接遺失資料。", suggestion="確認這個檔案只會在預期的環境執行,並先備份。", **common))
        elif re.match(r"(?i)ALTER\s+TABLE\b", flat):
            findings += _migration_findings(flat, common)
    return findings


def _sql_statements(text: str) -> list[tuple[int, str]]:
    """把 SQL 檔切成一句一句:[(這一句開始的行號, 去掉註解的內容)]。
    只在字串與註解外面的分號切;-- 與 /* */ 註解只在字串外面才算。字串裡的 '' 是跳脫的單引號(開關兩次,結果一樣)。
    MySQL 匯出檔與 PostgreSQL 的 E'' 字串用 \\' 跳脫:檔案裡有 \\' 時先照這種寫法切;
    切到檔尾字串還沒關(其實是標準 SQL 裡結尾是反斜線的字串)就改回標準寫法。一個字元只看一次,是線性時間。"""
    if "\\'" in text:
        statements, closed = _split_sql(text, backslash=True)
        if closed:
            return statements
    return _split_sql(text, backslash=False)[0]


def _split_sql(text: str, backslash: bool) -> tuple[list[tuple[int, str]], bool]:
    """_sql_statements 的本體。backslash:字串裡的反斜線跳脫下一個字元。回傳 (句子, 檔尾時字串是不是都關了)。"""
    out: list[tuple[int, str]] = []
    current: list[str] = []
    line, start = 1, 0                   # start:這一句第一個不是空白的字元在第幾行(0 表示還沒遇到)
    quote, i, size = "", 0, len(text)
    while i < size:
        ch = text[i]
        if quote and backslash and ch == "\\" and i + 1 < size:      # 反斜線加引號不是字串的結尾
            current.append(text[i:i + 2])
            line += text[i + 1] == "\n"
            i += 2
            continue
        if quote:
            current.append(ch)
            if ch == quote:
                quote = ""
        elif ch in "'\"`":
            quote = ch
            current.append(ch)
        elif text.startswith("--", i):
            end = text.find("\n", i)
            i = size if end < 0 else end            # 換行留給下一圈處理(要算行號)
            continue
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = size if end < 0 else end + 2
            line += text.count("\n", i, end)
            current.append(" ")
            i = end
            continue
        elif ch == ";":
            out.append((start or line, "".join(current)))
            current, start = [], 0
            i += 1
            continue
        else:
            current.append(ch)
        if ch == "\n":
            line += 1
        elif not start and not ch.isspace():
            start = line
        i += 1
    if "".join(current).strip():
        out.append((start or line, "".join(current)))
    return out, not quote


# 前綴:ALTER TABLE [IF EXISTS] [ONLY] 表名(表名可以用引號包住、含空白)
_ADD_COLUMN = re.compile(r"(?i)\s*(?:ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+|ONLY\s+)*(?:\"[^\"]+\"|`[^`]+`|\[[^\]]+\]|\S+)\s+)?ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?"  # argus: ignore[REDOS001] 重複的部分每次都要對到關鍵字,不會回溯到卡死
                         r"(?!CONSTRAINT\b|PRIMARY\b|FOREIGN\b|UNIQUE\b|INDEX\b|KEY\b|CHECK\b)[`\"\[]?\w+[`\"\]]?\s+\S")


def _alter_actions(flat: str) -> list[str]:
    """一句 ALTER TABLE 裡用逗號分開的每一個動作。括號與字串裡的逗號不算:DECIMAL(10,2)、ENUM('a','b') 是同一個動作。"""
    parts, depth, quote, current = [], 0, "", []
    for ch in flat:
        if quote:
            quote = "" if ch == quote else quote
        elif ch in "'\"":
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not quote:
            parts.append("".join(current))
            current = []
        else:
            current.append(ch)
    return parts + ["".join(current)]


def _migration_findings(flat: str, common: dict) -> list[Finding]:
    """ALTER TABLE 裡兩種上線時容易出事的改法。flat 是去掉註解、壓成一行的一句 SQL。"""
    findings = []
    for clause in _alter_actions(flat):
        if not _ADD_COLUMN.match(clause):
            continue
        if re.search(r"(?i)\bNOT\s+NULL\b", clause) and not re.search(r"(?i)\b(?:DEFAULT|GENERATED|IDENTITY|AUTO_INCREMENT|SERIAL)\b", clause):
            findings.append(Finding(
                rule_id="DB009", category="data-consistency", severity=Severity.MEDIUM,
                title="新增不能是空值的欄位,卻沒有預設值", message="ALTER TABLE 新增了 NOT NULL 的欄位,沒有 DEFAULT。",
                risk="資料表已經有資料時,這一句會直接失敗(或在某些資料庫把整張表鎖住重寫);舊版的程式在新舊並存的期間寫入也會失敗。",
                suggestion="先加成可以是空值的欄位(或給 DEFAULT),補完資料之後再加上 NOT NULL。", **common))
    if re.search(r"(?i)\bDROP\s+COLUMN\b", flat):
        findings.append(Finding(
            rule_id="DB010", category="data-consistency", severity=Severity.MEDIUM,
            title="刪除欄位", message="ALTER TABLE 刪除了欄位。",
            risk="欄位裡的資料無法復原;還在執行的舊版程式如果讀寫這個欄位,會在上線的那一刻開始出錯。",
            suggestion="分兩次上線:先讓程式不再使用這個欄位,確認沒有人用之後再刪;刪之前先備份。", **common))
    return findings


def hub_findings(graph) -> list[Finding]:
    """被太多模組依賴、或依賴太多模組的樞紐模組。小專案不報。"""
    if graph.number_of_nodes() < HUB_MIN_MODULES:
        return []
    findings = []
    for module in sorted(graph.nodes):
        fan_in, fan_out = graph.in_degree(module), graph.out_degree(module)
        if fan_in < HUB_FAN_IN and fan_out < HUB_FAN_OUT:
            continue
        much_in = fan_in >= HUB_FAN_IN
        findings.append(Finding(
            rule_id="ARCH002", source="architecture", category="architecture", severity=Severity.LOW,
            title="樞紐模組:" + (f"被 {fan_in} 個模組依賴" if much_in else f"依賴 {fan_out} 個模組"),
            message=f"{module} 被 {fan_in} 個模組匯入,自己匯入 {fan_out} 個模組。",
            risk=("改動它會影響很多地方,任何錯誤的影響範圍都很大。" if much_in
                  else "它知道太多其他模組的細節,其他模組一改它就可能要跟著改。"),
            suggestion=("讓它的介面保持穩定並補足測試;考慮把不相關的功能拆出去。" if much_in
                        else "把職責拆開,或在中間加一層介面,減少直接依賴。"),
            file_path=graph.nodes[module]["path"], line_start=1, line_end=1, symbol=module,
            snippet=f"{module}: 被依賴 {fan_in}, 依賴 {fan_out}"))
    return findings
