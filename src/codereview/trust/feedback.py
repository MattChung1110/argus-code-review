"""誤報回饋:工程師的標記要回到規則上。

同一條規則在這個專案一再被標成誤報,代表它在這裡不準。這裡把它統計出來提示,但不自動關掉任何規則:
要不要停用由人決定,停用要寫理由、會進稽核紀錄,而且每次檢測都會顯示被停用的規則略過了幾個問題。
"""
from __future__ import annotations

from collections import defaultdict

NOISY_MIN_MARKS = 3        # 至少被標過這麼多次
NOISY_MIN_SHARE = 0.5      # 而且超過這個比例是誤報


def rule_stats(rows: list[dict], marks: dict[str, dict]) -> list[dict]:
    """rows:這次檢測的問題;marks:{指紋: {mark, reason}}。回傳每條規則的統計,常被標誤報的排前面。"""
    total: dict[str, int] = defaultdict(int)
    false_positive: dict[str, int] = defaultdict(int)
    accepted: dict[str, int] = defaultdict(int)
    titles: dict[str, str] = {}
    sources: dict[str, str] = {}
    for d in rows:
        rule = d["rule_id"]
        total[rule] += 1
        titles.setdefault(rule, d["title"])
        sources.setdefault(rule, d["source"])
        mark = marks.get(d["fingerprint"], {}).get("mark") or d.get("mark", "")
        if mark == "false_positive":
            false_positive[rule] += 1
        elif mark in ("accepted_risk", "no_change"):
            accepted[rule] += 1
    stats = []
    for rule, count in total.items():
        share = false_positive[rule] / count
        stats.append({"rule": rule, "source": sources[rule], "example": titles[rule], "total": count,
                      "falsePositive": false_positive[rule], "accepted": accepted[rule],
                      "share": round(share, 2),
                      "noisy": false_positive[rule] >= NOISY_MIN_MARKS and share >= NOISY_MIN_SHARE})
    stats.sort(key=lambda s: (not s["noisy"], -s["falsePositive"], -s["total"], s["rule"]))
    return stats


def parse_disabled(text: str) -> list[dict]:
    """專案設定裡「停用的規則」:每行一條,規則代號後面接理由。沒有寫理由的不接受。"""
    rules = []
    for line in text.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2 and parts[1].strip():
            rules.append({"rule": parts[0].strip(), "reason": parts[1].strip()})
    return rules


def apply_disabled(findings: list, disabled: list[dict]) -> tuple[list, dict[str, int]]:
    """把被停用的規則的問題拿掉。回傳 (留下的, {規則: 略過幾個})。規則代號是完整比對,不做前綴比對,避免關太多。"""
    names = {d["rule"] for d in disabled}
    skipped: dict[str, int] = defaultdict(int)
    kept = []
    for f in findings:
        if f.rule_id in names:
            skipped[f.rule_id] += 1
        else:
            kept.append(f)
    return kept, dict(skipped)
