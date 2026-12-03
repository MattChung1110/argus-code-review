"""比較任意兩次檢測(能力地圖 L1):從「起點」那一次到「終點」那一次,新出現了哪些問題、修好了哪些、哪些兩次都在。

數法和總覽、歷史清單的那一列一樣(第 38 代 R8-1):
- 新出現、兩次都在:只算確認的、沒有標記的問題(counted 可以再排除修改流程轉成僅供參考的);
  僅供參考的推測與已標記的不算,但仍然參與比對(一個問題這次變成僅供參考,不會變成「修好」又「新增」)。
- 同一個問題的認法和檢測時一樣(findings.diff.compare):先用指紋認(含檔案、規則、所在的函式與程式片段,
  行號移動不算新問題);指紋不同的再看是不是同一個問題換了寫法(程式片段相近、AI 換了說法),是的話算兩次都在。
  以前這裡只比指紋:片段改了一點的問題同時列在「新出現」與「修好」,數字也比總覽多。
- 修好:起點有、終點認不出來的確認問題(僅供參考的推測不見了不算修好)。
- 相鄰的兩次(終點就是起點的下一次):直接用檢測時存下來的結果(每個問題的狀態與修好的清單),
  和總覽、歷史清單的數字完全一樣;檢測時還看過程式碼,知道哪些沒有被重新回報、但程式沒改的問題要沿用。
畫面與命令列共用這一份。
"""
from __future__ import annotations

from collections import Counter

SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
LEVELS = ("critical", "high", "medium", "low")
APPEARED = ("new", "reappeared")
_DEFAULTS = {"source": "", "category": "", "title": "", "message": "", "symbol": "", "snippet": "", "line_start": 0,
             "severity": "medium", "verified": True, "mark": ""}


def counted(d: dict) -> bool:
    """算進數字的問題:確認的、沒有標記的(和總覽、問題頁同一批)。"""
    return bool(d.get("verified", True)) and not d.get("mark")


def _row(d: dict) -> dict:
    return {"fingerprint": d["fingerprint"], "ruleId": d["rule_id"], "title": d["title"], "severity": d["severity"],
            "location": f"{d['file_path']}:{d['line_start']}"}


def _ordered(found: list[dict]) -> list[dict]:
    return sorted(found, key=lambda d: (SEVERITY_RANK.get(d["severity"], 9), d["file_path"], d["line_start"]))


def _complete(d: dict) -> dict:
    """比對要用的欄位補齊(很舊的紀錄或只有部分欄位的資料)。"""
    full = {**_DEFAULTS, **d}
    full.setdefault("line_end", full["line_start"])
    return full


def _statuses(rows_from: list[dict], rows_to: list[dict]) -> tuple[list[str], list[dict]]:
    """不相鄰的兩次:用檢測時同一套規則重新比對。回傳終點每個問題的狀態(new / persisting),以及修好的。"""
    from codereview.findings.diff import compare as diff_compare
    from codereview.findings.merge import fingerprints_of
    from codereview.models import Finding

    # 先用存下來的指紋認(和檢測時一樣,一次檢測裡指紋相同的幾個都算兩次都在),認不出來的再看是不是換了寫法
    before = {d["fingerprint"] for d in rows_from}
    # 終點那次併進別的問題的規則(同一行兩個工具的重複,R4-1):起點單獨的那一筆不是修好,是合進去了
    after = {d["fingerprint"] for d in rows_to} | {fp for d in rows_to for fp in fingerprints_of(d.get("also_reported"))}
    statuses = ["persisting" if d["fingerprint"] in before else "new" for d in rows_to]
    rest = [i for i, d in enumerate(rows_to) if d["fingerprint"] not in before]
    findings = [Finding.from_dict(_complete(rows_to[i])) for i in rest]
    result = diff_compare(findings, [_complete(d) for d in rows_from if d["fingerprint"] not in after], set())
    for i, f in zip(rest, findings, strict=True):
        statuses[i] = "new" if f.status in APPEARED else f.status
    return statuses, [d for d in result.fixed if d.get("verified", True)]


def compare(rows_from: list[dict], rows_to: list[dict], limit: int = 200, *, stored_fixed: list[dict] | None = None,
            include=counted) -> dict:
    """rows_from、rows_to:兩次檢測的問題(findings_of 的格式)。清單最多各列 limit 個(嚴重的在前),數量是全部的。

    stored_fixed:終點那一次檢測時存下的「修好」清單,只在兩次相鄰時給(終點的狀態就是和起點比的結果)。
    include:哪些問題算進「新出現」與「兩次都在」(預設 counted;呼叫端可以再排除修改流程轉成僅供參考的)。"""
    if stored_fixed is not None:
        statuses = [d.get("status", "new") for d in rows_to]
        fixed = list(stored_fixed)
    else:
        statuses, fixed = _statuses(rows_from, rows_to)
    new = _ordered([d for d, s in zip(rows_to, statuses, strict=True) if s in APPEARED and include(d)])
    both = sum(1 for d, s in zip(rows_to, statuses, strict=True) if s not in APPEARED and include(d))
    fixed = _ordered(fixed)
    new_levels, fixed_levels = Counter(d["severity"] for d in new), Counter(d["severity"] for d in fixed)
    return {"newCount": len(new), "fixedCount": len(fixed), "bothCount": both,
            "new": [_row(d) for d in new[:limit]], "fixed": [_row(d) for d in fixed[:limit]],
            "newBySeverity": {level: new_levels.get(level, 0) for level in LEVELS},
            "fixedBySeverity": {level: fixed_levels.get(level, 0) for level in LEVELS}}
