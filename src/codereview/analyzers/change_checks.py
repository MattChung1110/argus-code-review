"""比對一個檔案改之前和改之後,找出「邏輯被改到」的那幾行。

這裡不判斷改得對不對(那要知道意圖)。它只指出:這一行的改動改變了程式的判斷或計算,而不是改名字、改訊息、排版。
結果有兩個用途:列給人看(這次的改動裡,哪幾行最該確認);交給 AI,要它逐一判斷改之前和改之後哪個才對。

  boundary   比較的邊界變了(< 與 <=、> 與 >=)
  inverted   條件反了(== 與 !=、and 與 or、加上或拿掉 not、True 與 False、in 與 not in)
  arithmetic 計算變了(+ 與 -、* 與 /、range() 的次數)
  swallowed  原本往外丟的例外不丟了(raise 變成 pass、return,或整行被刪掉)
  returned   回傳值變了(return 後面的常數換了)
"""
from __future__ import annotations

import difflib
import re

KIND_LABELS = {"boundary": "比較的邊界變了", "inverted": "條件反了", "arithmetic": "計算變了",
               "swallowed": "例外不再往外丟", "returned": "回傳的常數變了"}
_TOKEN = re.compile(r"[A-Za-z_]\w*|\d+(?:\.\d+)?|\.\.\.|==|!=|<=|>=|\*\*|//|[-+*/%<>()\[\]{},:.=]|\S")
_PAIRS = {
    "boundary": [{"<", "<="}, {">", ">="}],
    "inverted": [{"==", "!="}, {"and", "or"}, {"True", "False"}, {"<", ">="}, {">", "<="}, {"<", ">"}, {"<=", ">="}],
    "arithmetic": [{"+", "-"}, {"*", "/"}, {"*", "//"}, {"/", "//"}],
}
MAX_DIFF_LINES = 140


def _without_comment(line: str) -> str:
    """去掉行尾的註解。引號裡的 # 不是註解;註解裡的引號(don't)也不影響。"""
    quote = ""
    position = 0
    while position < len(line):
        ch = line[position]
        if quote:
            if ch == "\\":
                position += 1
            elif ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "#":
            return line[:position]
        position += 1
    return line


def _tokens(line: str) -> list[str]:
    return _TOKEN.findall(_without_comment(line).strip())


def _classify(old: str, new: str) -> str | None:
    a, b = _tokens(old), _tokens(new)
    if not a or not b or a == b:
        return None
    if a[0] == "raise" and b[0] in ("pass", "return", "continue", "break", "..."):
        return "swallowed"
    kind = _one_token_change(a, _only_change(a, b))
    if kind:
        return kind
    plain_a = [t for t in a if t not in ("(", ")")]
    plain_b = [t for t in b if t not in ("(", ")")]
    longer, shorter = (plain_a, plain_b) if len(plain_a) > len(plain_b) else (plain_b, plain_a)
    if len(longer) - len(shorter) == 1 and _drops_not(longer, shorter):
        return "inverted"
    if "range" in a and "range" in b and len(longer) - len(shorter) == 2 and _drops_offset(longer, shorter):
        return "arithmetic"
    return None


def _only_change(a: list[str], b: list[str]) -> tuple[str, str] | None:
    """兩行的詞一樣多、而且只有一個詞不一樣時,回傳 (原本的, 改成的)。"""
    if len(a) != len(b):
        return None
    differing = [(x, y) for x, y in zip(a, b, strict=True) if x != y]
    return differing[0] if len(differing) == 1 else None


def _one_token_change(a: list[str], change: tuple[str, str] | None) -> str | None:
    """只有一個詞不一樣:比較符號對調、回傳值改了、邊界或 range 的數字改了。"""
    if change is None:
        return None
    pair = set(change)
    for kind, pairs in _PAIRS.items():
        if pair in pairs:
            return kind
    if a[0] == "return" and all(re.fullmatch(r"\d+(?:\.\d+)?|None", t) for t in change):
        return "returned"
    numbers = all(re.fullmatch(r"\d+(?:\.\d+)?", t) for t in change)
    if numbers and "range" in a:
        return "arithmetic"
    if numbers and any(t in a for t in ("<", ">", "<=", ">=", "==")):
        return "boundary"
    return None


def _drops_not(longer: list[str], shorter: list[str]) -> bool:
    """加上或拿掉 not(括號可能跟著多一對)。"""
    return any(token == "not" and longer[:position] + longer[position + 1:] == shorter
               for position, token in enumerate(longer))


def _drops_offset(longer: list[str], shorter: list[str]) -> bool:
    """range(n) 變成 range(n + 1) 這類:多了一個「加減一個數字」。"""
    return any(longer[position] in ("+", "-") and re.fullmatch(r"\d+", longer[position + 1])
               and longer[:position] + longer[position + 2:] == shorter for position in range(len(longer) - 1))


def risky_changes(old_text: str, new_text: str) -> list[dict]:
    """回傳 [{line, kind, label, before, after}],line 是改之後的行號。"""
    old, new = old_text.splitlines(), new_text.splitlines()
    found: list[dict] = []
    matcher = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "replace" and i2 - i1 == j2 - j1:
            for offset in range(i2 - i1):
                kind = _classify(old[i1 + offset], new[j1 + offset])
                if kind:
                    found.append({"line": j1 + offset + 1, "kind": kind, "label": KIND_LABELS[kind],
                                  "before": old[i1 + offset].strip()[:160], "after": new[j1 + offset].strip()[:160]})
            found += _replaced_raises(old[i1:i2], new[j1:j2], j1, found)
        elif tag == "replace":
            # 行數不相等:在這一段裡找最像的行兩兩配對,逐對分類;另外檢查舊的有 raise、新的整段都沒有 raise
            paired_raise: set[int] = set()            # 這一段裡已經配對回報過的舊行(用位置記,不用文字)
            for i, j in _pair_similar(old[i1:i2], new[j1:j2]):
                kind = _classify(old[i1 + i], new[j1 + j])
                if kind == "swallowed":
                    paired_raise.add(i)
                if kind:
                    found.append({"line": j1 + j + 1, "kind": kind, "label": KIND_LABELS[kind],
                                  "before": old[i1 + i].strip()[:160], "after": new[j1 + j].strip()[:160]})
            if not any(_is_raise(line) for line in new[j1:j2]):
                # 上面配對時已經回報過的 raise(例如 raise → return)不要再報一次
                rest = [text if k not in paired_raise else "" for k, text in enumerate(old[i1:i2])]
                found += _dropped_raises(rest, j1 + 1, "(這一段改寫之後沒有 raise 了)")
        elif tag == "delete":
            found += _dropped_raises(old[i1:i2], max(j1, 1), "(這一行被刪掉了)")
    return found


def _pair_similar(old_lines: list[str], new_lines: list[str], limit: int = 60) -> list[tuple[int, int]]:
    """行數不相等的一段改寫裡,舊行與新行依相似度兩兩配對(照順序,不交叉)。太長的段落不配(太貴,也不可靠)。"""
    if len(old_lines) > limit or len(new_lines) > limit:
        return []
    pairs, start = [], 0
    for i, before in enumerate(old_lines):
        best, best_ratio = -1, 0.6                       # 至少六成相似才算是同一行改過
        for j in range(start, len(new_lines)):
            ratio = difflib.SequenceMatcher(None, before.strip(), new_lines[j].strip(), autojunk=False).ratio()
            if ratio > best_ratio:
                best, best_ratio = j, ratio
        if best >= 0:
            pairs.append((i, best))
            start = best + 1
    return pairs


def _replaced_raises(old_lines: list[str], new_lines: list[str], first: int, found: list[dict]) -> list[dict]:
    """行數相同的改寫:舊的有 raise、新的整段都沒有 raise 了(例如換成 logger.warning),和行數不同時一樣要報。

    一行對一行比的時候已經報過的(raise 換成 pass、return)不重複。
    """
    if any(_is_raise(line) for line in new_lines):
        return []
    reported = {item["line"] for item in found if item["kind"] == "swallowed"}
    return [{"line": first + offset + 1, "kind": "swallowed", "label": KIND_LABELS["swallowed"],
             "before": text.strip()[:160], "after": new_lines[offset].strip()[:160]}
            for offset, text in enumerate(old_lines) if _is_raise(text) and first + offset + 1 not in reported]


def _is_raise(line: str) -> bool:
    return _tokens(line)[:1] == ["raise"]          # raised = True、raise_error(x) 不是 raise 敘述


def _dropped_raises(old_lines: list[str], line: int, after: str) -> list[dict]:
    """這幾行舊的程式裡的 raise 敘述,每一個算一個「例外不再往外丟」。"""
    return [{"line": line, "kind": "swallowed", "label": KIND_LABELS["swallowed"], "before": text.strip()[:160], "after": after}
            for text in old_lines if _is_raise(text)]


def unified(old_text: str, new_text: str, path: str) -> str:
    """給 AI 看的前後對照。太長就只留前面,並說明被截掉。"""
    lines = list(difflib.unified_diff(old_text.splitlines(), new_text.splitlines(), f"{path}(上次檢測時)",
                                      f"{path}(現在)", lineterm="", n=2))
    if len(lines) > MAX_DIFF_LINES:
        lines = lines[:MAX_DIFF_LINES] + [f"…(改動太多,後面 {len(lines) - MAX_DIFF_LINES} 行沒有列出)"]
    return "\n".join(lines)
