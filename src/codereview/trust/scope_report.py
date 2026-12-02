"""這次審查的範圍:哪些程式檔 AI 看過、哪些沒有、為什麼(第 2 代)。

做法來自 Google 的程式碼審查準則(eng-practices,「沒有看完全部時,要說明看了哪些」):
審查結果要讓人知道它沒有看到哪裡,才不會把「沒有問題」誤會成「看過、沒有問題」。

規則、資料流與結構檢查每一個程式檔都會跑(略過的只有過大或產生出來的檔案);AI 只看一部分:
檢測方式不用 AI、專案設定不送、到了費用上限、AI 審查失敗,都會讓某些檔案沒有被 AI 看過。
"""
from __future__ import annotations

AI_MODES = {"standard", "deep", "full"}
# AI 回報了、但沒有計入的原因(參考 feiskyer/github-review-pr:每一關篩掉幾個都要讓人看到)
GATES = {"quote": "引用的程式碼和那幾行對不上(列為僅供參考)", "confidence": "信心不足(列為僅供參考)",
         "scenario": "資安問題沒有寫出攻擊情境(列為僅供參考)", "range": "行號不在檔案裡(丟掉)",
         "format": "格式不對(丟掉)"}
REASONS = {
    "mode": "這次的檢測方式不用 AI",
    "withheld": "專案設定指定不送給 AI",
    "capped": "到了這次的 AI 費用上限,後面的沒有送",
    "failed": "AI 審查這個檔案時失敗",
    "other": "這次沒有輪到(例如只檢查一部分範圍)",
}


def _int(value) -> int:
    try:
        return max(0, int(value or 0))
    except (TypeError, ValueError):
        return 0


def _paths(value) -> list[str]:
    """紀錄裡的路徑清單;舊紀錄或壞掉的欄位(不是清單)當成空的。"""
    return [v for v in value if isinstance(v, str)] if isinstance(value, (list, tuple, set)) else []


def review_scope(extra: dict, code_files: list[str], mode: str, failed: set[str] | None = None) -> dict:
    """code_files:這次的程式檔(路徑);回傳 {total, aiSeen, reused, unseen: [{path, reason}], byReason, skipped, ...}。"""
    extra = extra if isinstance(extra, dict) else {}
    seen = set(_paths(extra.get("aiReviewed")))
    egress = extra.get("aiEgress") if isinstance(extra.get("aiEgress"), dict) else {}
    withheld = set(_paths(egress.get("withheld")))
    failed = failed or set()
    unseen, by_reason = [], {}
    for path in code_files:
        if path in seen:
            continue
        if mode not in AI_MODES:
            reason = "mode"
        elif path in withheld:
            reason = "withheld"
        elif path in failed:
            reason = "failed"
        elif extra.get("costCapped"):
            reason = "capped"
        else:
            reason = "other"
        by_reason[reason] = by_reason.get(reason, 0) + 1
        unseen.append({"path": path, "reason": reason})
    skipped = extra.get("skipped") if isinstance(extra.get("skipped"), list) else []
    gates = egress.get("gates") if isinstance(egress.get("gates"), dict) else {}
    return {"total": len(code_files), "aiSeen": len(seen & set(code_files)), "reused": _int(egress.get("reused", 0)),
            "unseen": unseen[:300], "unseenTotal": len(unseen),
            "byReason": [{"key": key, "text": REASONS[key], "count": count} for key, count in
                         sorted(by_reason.items(), key=lambda kv: -kv[1])],
            "skipped": skipped[:100], "skippedTotal": _int(extra.get("skippedTotal", len(skipped))),
            "aiUsed": mode in AI_MODES,
            "gates": [{"key": key, "text": GATES[key], "count": _int(gates.get(key))} for key in GATES if _int(gates.get(key))]}
