"""每個問題放了幾天(第 7 代起;第 10 代抽出來,畫面與 HTML 報告用同一套算法)。

從這個問題第一次出現的那次檢測算起;那一次檢測已經清掉時,用現在這一次的時間(只會算少,不會算多)。
檢測的時間帶時區時換成本地時間再比;讀不懂的時間當成沒有。
"""
from __future__ import annotations

from datetime import datetime

OVERDUE_DAYS = {"critical": 7, "high": 30}   # 嚴重放超過 7 天、高風險放超過 30 天沒處理,算「放太久」


def _when(text) -> datetime | None:
    try:
        value = datetime.fromisoformat(text or "")
    except (TypeError, ValueError):
        return None
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value


def days_open(fingerprints, first_seen: dict, finished: dict, scan_id, now: datetime | None = None) -> dict[str, int]:
    """{問題: 天數}。first_seen:{問題: 第一次出現的檢測};finished:{檢測: 完成時間(ISO)}。"""
    now = now or datetime.now()
    fallback = _when(finished.get(scan_id))
    out = {}
    for fingerprint in fingerprints:
        start = _when(finished.get(first_seen.get(fingerprint))) or fallback
        out[fingerprint] = max(0, (now - start).days) if start else 0
    return out


def is_overdue(row: dict, days: int) -> bool:
    """確認的、沒標記、沒暫緩的嚴重或高風險問題,超過期限就是放太久。"""
    limit = OVERDUE_DAYS.get(row.get("severity", ""))
    return bool(limit and days > limit and row.get("verified", True) and not row.get("mark") and not row.get("snoozedUntil"))
