"""改動的風險分級(第 3 代)。

做法來自 Trail of Bits 公開的 differential-review(trailofbits/skills,CC-BY-SA 4.0;只採用方法,用自己的話重新實作):
- 改到驗證與權限、加密、對外連線或執行指令、金額的檔案是高風險;拿掉了檢查(raise、assert、if not、validate…)
  一律高風險,即使看起來「只是整理」。
- 改到判斷或計算、或是新增的檔案是中風險;只改了註解、空白、測試、文件或畫面是低風險。
- 沒有對應的測試會讓風險更需要注意:高、中風險而且沒有測試的排最前面。
- 改的檔案越多,越只能深看關鍵的:少於 20 個每一個都看;20 到 200 個先看高風險;超過 200 個只看高風險。
"""
from __future__ import annotations

import re
from pathlib import PurePosixPath

TOPICS = (
    ("驗證與權限", re.compile(r"\b(auth\w*|login|logout|password|passwd|permission\w*|session|jwt|token|role|acl|"
                              r"csrf|oauth\w*)\b", re.IGNORECASE)),
    ("加密與金鑰", re.compile(r"\b(crypt\w*|hashlib|hmac|ssl|tls|secret\w*|signature|sign|private_key|cipher)\b",
                             re.IGNORECASE)),
    ("對外連線或執行指令", re.compile(r"(requests\.\w+\(|urllib|httpx|fetch\(|axios|socket\.|subprocess|os\.system|"
                                  r"child_process|exec\(|eval\()")),
    ("金額", re.compile(r"\b(price|amount|payment|balance|refund|invoice|charge|transfer)\b", re.IGNORECASE)),
)
CHECK_LINE = re.compile(r"^\s*(raise\b|assert\b|if\s+not\b|throw\b)|\b(validate|verify|check|sanitiz|escape|authorize)\w*\(",
                        re.IGNORECASE)
COMMENT = re.compile(r"^\s*(#|//|\*|/\*|\"\"\"|''')")
LOW_SUFFIXES = (".md", ".rst", ".txt", ".qml", ".css", ".scss", ".html", ".svg", ".json", ".yml", ".yaml")
TEST_NAME = re.compile(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_[^/]+$|_test\.\w+$|\.(test|spec)\.\w+$")
TOPIC_LABELS = {name: name for name, _ in TOPICS}           # 介面的英文從這裡收集(tools/backend_labels.py)
TIER_ORDER = {"high": 0, "medium": 1, "low": 2}
TIER_LABELS = {"high": "高風險", "medium": "中風險", "low": "低風險"}
REASON_TEXT = {"removed": "拿掉了 {} 個檢查", "topic": "改到{}", "logic": "改到 {} 行判斷或計算", "added": "新增的檔案",
               "untested": "沒有對應的測試", "cosmetic": "只改了註解或空白", "test": "測試檔", "ui": "文件、畫面或設定",
               "plain": "沒有改到判斷或計算", "unknown": "上一版沒有留下內容,比不出改了什麼"}


def _meaningful(text: str, indent: bool = False) -> list[str]:
    """去掉空白行與整行註解之後的內容(判斷是不是只改了註解或排版)。
    indent:保留每一行開頭的縮排(Tab 當四個空白)。Python 用縮排決定區塊,把 delete_all() 移出 if 只改了縮排,
    卻是邏輯改變,不能算「只改了排版」。"""
    out = []
    for line in text.splitlines():
        if not line.strip() or COMMENT.match(line):
            continue
        lead = line[:len(line) - len(line.lstrip())].replace("\t", "    ") if indent else ""
        out.append(lead + re.sub(r"\s+", " ", line).strip())
    return out


def removed_checks(before: str, after: str) -> int:
    """改之後少了幾行檢查(raise、assert、if not、throw、validate()…)。"""
    return max(0, _checks(before) - _checks(after))


def _checks(text: str) -> int:
    return sum(1 for line in text.splitlines() if CHECK_LINE.search(line))


def _changed_text(before: str, after: str, indent: bool = False) -> str:
    """改之後新出現的行(用來判斷改到的是哪一類主題;沒有改之前的內容時就是整個檔案)。indent 見 _meaningful。"""
    old = set(_meaningful(before, indent))
    return "\n".join(line.strip() for line in _meaningful(after, indent) if line not in old)


def has_test(path: str, all_paths: list[str]) -> bool:
    stem = PurePosixPath(path).stem.lower()
    if not stem or stem == "__init__":
        return True
    return any(TEST_NAME.search(p.lower()) and stem in PurePosixPath(p).stem.lower() for p in all_paths if p != path)


def classify(path: str, before: str | None, after: str, logic_lines: int, tested: bool) -> dict:
    """一個改過(或新增)的檔案:{path, tier, reasons: [(key, 值)]}。before 是 None 表示新增或沒有上一版的內容。"""
    lower = path.lower()
    if TEST_NAME.search(lower):
        return {"path": path, "tier": "low", "reasons": [("test", "")]}
    if lower.endswith(LOW_SUFFIXES):
        return {"path": path, "tier": "low", "reasons": [("ui", "")]}
    indent = lower.endswith(".py")             # Python 的縮排有意義
    if before is not None and _meaningful(before, indent) == _meaningful(after, indent):
        return {"path": path, "tier": "low", "reasons": [("cosmetic", "")]}
    reasons: list[tuple[str, str]] = []
    removed = removed_checks(before, after) if before is not None else 0
    if removed:
        reasons.append(("removed", str(removed)))
    changed = _changed_text(before or "", after, indent)
    topics = [name for name, pattern in TOPICS if pattern.search(changed)]
    reasons += [("topic", name) for name in topics]
    if logic_lines:
        reasons.append(("logic", str(logic_lines)))
    if before is None:
        reasons.append(("added", ""))
    tier = "high" if removed or topics else "medium" if logic_lines or before is None else "low"
    if tier != "low" and not tested:
        reasons.append(("untested", ""))
    return {"path": path, "tier": tier, "reasons": reasons or [("plain", "")]}


def depth(count: int) -> str:
    return "small" if count < 20 else "medium" if count <= 200 else "large"


def _unknown_before(entry: dict) -> dict:
    """改過但比不出改了什麼:一般降成中風險;碰到驗證、加密、金額這類主題的仍是高風險。「沒有測試」的原因保留。"""
    kept = [r for r in entry["reasons"] if r[0] == "untested" or (entry["tier"] == "high" and r[0] == "topic")]
    return {"path": entry["path"], "tier": "high" if any(r[0] == "topic" for r in kept) else "medium",
            "reasons": [("unknown", ""), *kept]}


def triage(changed: list[str], added: list[str], before_text: dict[str, str], sources: dict[str, str],
           logic: dict[str, list], all_paths: list[str], limit: int = 300) -> dict:
    """這次改過與新增的程式檔依風險分級。回傳 {files: [...], counts: {high, medium, low}, depth}。"""
    files = []
    for path in [*changed, *added][:limit]:
        if path not in sources:
            continue
        before = before_text.get(path) if path in changed else None
        entry = classify(path, before, sources[path], len(logic.get(path, [])), has_test(path, all_paths))
        if path in changed and path not in before_text and entry["tier"] != "low":
            entry = _unknown_before(entry)
        files.append(entry)
    files.sort(key=lambda f: (TIER_ORDER[f["tier"]], not any(k == "untested" for k, _ in f["reasons"]), f["path"]))
    counts = {tier: sum(1 for f in files if f["tier"] == tier) for tier in TIER_ORDER}
    # 改了幾行(新出現的行;參考 code-review-skill:超過 400 行一次審不完,要分批)
    lines = sum(len(_changed_text(before_text.get(p, "") if p in changed else "", sources[p],
                                  indent=p.endswith(".py")).splitlines())       # 和 classify 一樣:Python 的縮排也算改動
                for p in [*changed, *added][:limit] if p in sources)
    return {"files": [{**f, "reasons": [list(r) for r in f["reasons"]]} for f in files], "counts": counts,
            "depth": depth(len(changed) + len(added)), "lines": lines}


def reason_text(key: str, value: str) -> str:
    return REASON_TEXT.get(key, key).format(value) if "{}" in REASON_TEXT.get(key, "") else REASON_TEXT.get(key, key)
