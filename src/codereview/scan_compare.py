"""比較任意兩次檢測(能力地圖 L1):從「起點」那一次到「終點」那一次,新出現了哪些問題、修好了哪些、哪些兩次都在。

只算確認的問題(不含僅供參考);同一個問題用指紋認(指紋含檔案、規則與所在的函式,行號移動不算新問題)。
畫面與命令列共用這一份。
"""
from __future__ import annotations

from collections import Counter

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
LEVELS = ("critical", "high", "medium", "low")


def _confirmed(rows: list[dict]) -> dict[str, dict]:
    return {d["fingerprint"]: d for d in rows if d.get("verified", True)}


def _row(d: dict) -> dict:
    return {"fingerprint": d["fingerprint"], "ruleId": d["rule_id"], "title": d["title"], "severity": d["severity"],
            "location": f"{d['file_path']}:{d['line_start']}"}


def _ordered(found: list[dict]) -> list[dict]:
    return sorted(found, key=lambda d: (SEVERITY_RANK.get(d["severity"], 9), d["file_path"], d["line_start"]))


def compare(rows_from: list[dict], rows_to: list[dict], limit: int = 200) -> dict:
    """rows_from、rows_to:兩次檢測的問題(findings_of 的格式)。清單最多各列 limit 個(嚴重的在前),數量是全部的。"""
    before, after = _confirmed(rows_from), _confirmed(rows_to)
    new = _ordered([after[f] for f in after.keys() - before.keys()])
    fixed = _ordered([before[f] for f in before.keys() - after.keys()])
    new_levels, fixed_levels = Counter(d["severity"] for d in new), Counter(d["severity"] for d in fixed)
    return {"newCount": len(new), "fixedCount": len(fixed), "bothCount": len(after.keys() & before.keys()),
            "new": [_row(d) for d in new[:limit]], "fixed": [_row(d) for d in fixed[:limit]],
            "newBySeverity": {level: new_levels.get(level, 0) for level in LEVELS},
            "fixedBySeverity": {level: fixed_levels.get(level, 0) for level in LEVELS}}
