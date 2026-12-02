"""在程式裡用註解略過某一個問題:寫在那一行的後面,或上一行。

    value = eval(expr)  # argus: ignore[B307] 這裡的 expr 只會是設定檔裡的常數,不是外部輸入
    // argus: ignore[JS002] 內容已經先跳脫過

整個檔案略過(第 24 代):寫 argus: ignore-file[規則] 理由(例如產生出來的檔案、測試資料),一樣要寫規則與理由。

規定(參考各家工具的做法與 2025 年對「被略過的警告」的研究):
  一定要寫是哪一條規則。沒有寫規則代號的不算數:整行全部略過太危險。
  一定要寫理由。沒寫理由的不會生效,而且會被報出來(SUP001)。
  略過了卻沒有對應的問題(規則改了、程式改了)會被報出來(SUP002),才不會留下一堆沒用的註解。
  被略過的問題不會消失:每次檢測都列出略過了哪些、理由是什麼,寫進檢測紀錄。
"""
from __future__ import annotations

import re

from codereview.models import Finding, Severity

DIRECTIVE = re.compile(r"(?:#|//|--|/\*|<!--)\s*argus:\s*ignore(?P<whole>-file)?(?:\[([A-Za-z0-9_\-,\s]*)\])?\s*[-—:,]?\s*(.*?)\s*(?:\*/|-->)?\s*$", re.I)


def _python_comments(text: str) -> dict[int, int] | None:
    """Python 檔每一行真正的註解從第幾個字開始。解析不了回傳 None(呼叫端退回逐行比對)。"""
    import io
    import tokenize

    starts: dict[int, int] = {}
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                starts[token.start[0]] = token.start[1]
    except (tokenize.TokenError, SyntaxError, IndentationError):
        return None
    return starts


def _inside_string(line: str, position: int) -> bool:
    """這一行的 position 是不是落在引號字串裡(只看這一行;反斜線跳脫的引號不算)。"""
    quote, escaped = "", False
    # 前面已經結束的 /* */ 與 <!-- --> 註解先換成空白:註解裡的撇號(don't)不是字串的開頭
    before = re.sub(r"/\*.*?\*/|<!--.*?-->", lambda m: " " * len(m.group()), line[:position])
    for ch in before:
        if escaped:
            escaped = False
        elif ch == "\\":
            escaped = True
        elif quote:
            quote = "" if ch == quote else quote
        elif ch in "\"'`":
            quote = ch
    return bool(quote)


def directives(text: str, path: str = "") -> list[dict]:
    """回傳 [{line, target, rules, reason}]。target 是這個註解管的那一行:同一行有程式就是這一行,否則是下一行。

    Python 檔只認真正的註解:寫在字串或說明文字裡的範例(例如這個檔案最上面的說明、測試資料)不是略過的註解。
    """
    found = []
    lines = text.splitlines()
    comments = _python_comments(text) if path.endswith(".py") else None
    for number, line in enumerate(lines, 1):
        match = DIRECTIVE.search(line)
        if not match:
            continue
        if comments is not None:
            # 這一行真正的註解從哪裡開始;略過的寫法要落在它裡面(同一行可以有好幾個 #,例如 # noqa # argus: ignore[...])
            begins = comments.get(number)
            if begins is None or match.start() < begins:
                continue
        if comments is None and _inside_string(line, match.start()):
            continue                                            # 其他語言:寫在字串裡的(例如畫面上教人怎麼寫的說明)不是註解
        if comments is not None:
            code = line[:comments[number]].strip()              # Python:真正的註解之前有沒有程式
        else:                                                   # 其他語言:前面的內容如果整段是別的註解,也不算程式
            # 只有整段真的是註解才清掉:// 之後全是註解;# 與 -- 後面要接空白(#include、#define、#id、--i 是程式);
            # /* */ 與 <!-- --> 要完整包住前面的內容(/* a */ x = f(); 後面還有程式)
            # 區塊註解只吃「一段完整、裡面沒有結束記號」的(可以連續幾段):/* a */ x = f(); /* b */ 中間的是程式
            code = re.sub(r"^\s*(?://.*|#(?:\s.*)?|--(?:\s.*)?|(?:/\*(?:(?!\*/).)*\*/\s*)+|(?:<!--(?:(?!-->).)*-->\s*)+)$",  # argus: ignore[REDOS001] 開頭固定,每一段註解只能停在結束記號,切法只有一種(第 17 代實測 5 萬字 0.003 秒)
                          "", line[:match.start()]).strip()
        rules = [r.strip() for r in (match.group(2) or "").split(",") if r.strip()]
        found.append({"line": number, "target": number if code else number + 1, "rules": rules, "reason": match.group(3).strip(),
                      "whole": bool(match.group("whole"))})
    return found


def _rule_matches(rule_id: str, written: str) -> bool:
    """略過的註解寫的規則代號:完整比對。要略過同一類(PX-SQL-*)要明確寫 *,而且 * 前面至少 3 個字;
    只寫 B、S 這種很短的前綴不算(否則等於整行全部略過)。"""
    if written.endswith("*"):
        prefix = written[:-1]
        return len(prefix) >= 3 and rule_id.startswith(prefix)
    return rule_id == written


def apply(findings: list[Finding], sources: dict[str, str]) -> tuple[list[Finding], list[dict]]:
    """回傳 (留下來的問題加上 SUP001 / SUP002, 被略過的清單)。"""
    by_path: dict[str, list[dict]] = {}
    for path, text in sources.items():
        if "argus:" in text:
            items = directives(text, path)
            if items:
                by_path[path] = items
    if not by_path:
        return findings, []
    kept: list[Finding] = []
    suppressed: list[dict] = []
    for finding in findings:
        hit = None
        for item in by_path.get(finding.file_path, []):
            here = item["whole"] or finding.line_start <= item["target"] <= max(finding.line_start, finding.line_end)
            if item["rules"] and item["reason"] and here and any(_rule_matches(finding.rule_id, rule) for rule in item["rules"]):
                hit = item
                break
        if hit is None:
            kept.append(finding)
        else:
            hit["used"] = True
            suppressed.append({"path": finding.file_path, "line": finding.line_start, "rule": finding.rule_id, "title": finding.title,
                               "severity": finding.severity.value, "reason": hit["reason"]})
    for path, items in sorted(by_path.items()):
        lines = sources[path].splitlines()
        for item in items:
            snippet = lines[item["line"] - 1].strip()[:200]
            if not item["rules"] or not item["reason"]:
                missing = "規則代號" if not item["rules"] else "理由"
                kept.append(Finding(
                    rule_id="SUP001", source="deep", category="maintainability", severity=Severity.LOW,
                    title=f"略過的註解沒有寫{missing},不會生效",
                    message="用註解略過問題時,一定要寫是哪一條規則、為什麼可以略過,例如:# argus: ignore[B307] 這裡的值只會是常數。",
                    risk="沒有理由的略過,之後的人不知道當初為什麼放行;沒有規則代號的略過會把這一行所有的問題都蓋掉。",
                    suggestion="補上規則代號與理由;或把註解拿掉。", file_path=path, line_start=item["line"], line_end=item["line"],
                    snippet=snippet))
            elif not item.get("used"):
                kept.append(Finding(
                    rule_id="SUP002", source="deep", category="maintainability", severity=Severity.LOW,
                    title=f"這個略過的註解已經沒有用了:{'、'.join(item['rules'])}",
                    message="這一行現在沒有這條規則的問題(程式改過了,或規則改了)。",
                    risk="留著沒用的略過,之後這一行真的出現同一種問題時會被它蓋掉。", suggestion="把這個註解拿掉。",
                    file_path=path, line_start=item["line"], line_end=item["line"], snippet=snippet))
    return kept, suppressed
