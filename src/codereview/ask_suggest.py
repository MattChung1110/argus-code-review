"""問答頁的建議問題(第 1 代目標 2:理解程式的流程從 L2 到 L3)。

依這一次檢測的結果,挑出最值得問的幾件事,每一個都附上「依據」(看到了什麼才這樣建議),使用者按一下就問。
只用這次檢測裡已經有的資料(問題清單與紀錄的摘要),不另外呼叫 AI,也不送任何東西出去。
"""
from __future__ import annotations

from collections import Counter
from pathlib import PurePosixPath

LIMIT = 5
GENERIC = (
    ("最應該先修的三個問題是什麼?為什麼?", "通用"),
    ("哪些函式會寫入資料庫?", "通用"),
    ("哪個模組被最多人依賴,改它要注意什麼?", "通用"),
    ("有沒有外部輸入沒有驗證就使用的地方?", "通用"),
)


def _open(rows: list[dict]) -> list[dict]:
    return [d for d in rows if d.get("verified", True) and not d.get("mark")]


def _name(path: str) -> str:
    return PurePosixPath(path.replace("\\", "/")).name or path


def _worst_file(found: list[dict]) -> dict | None:
    serious = Counter(d.get("file_path") for d in found if d.get("severity") in ("critical", "high") and d.get("file_path"))
    if not serious:
        return None
    path, count = serious.most_common(1)[0]
    return {"question": f"{_name(path)} 有 {count} 個嚴重或高風險的問題,應該先修哪一個?為什麼?",
            "basis": f"這個檔案的嚴重與高風險問題最多({count} 個):{path}"}


def _repeated_rule(found: list[dict]) -> dict | None:
    # 依規則數:同一條規則的標題常帶變數名稱,用(規則, 標題)分組會把次數拆散;標題取這條規則最常見的那個
    counts = Counter(d.get("rule_id") for d in found if d.get("rule_id"))
    if not counts:
        return None
    rule, count = counts.most_common(1)[0]
    if count < 3:
        return None
    title = Counter(d.get("title", "") for d in found if d.get("rule_id") == rule).most_common(1)[0][0]
    return {"question": f"「{title}」這類問題出現了 {count} 次,有沒有一次解決的做法?",
            "basis": f"規則 {rule} 是這次最常出現的問題({count} 個)", "title": title}


def _new_this_time(found: list[dict], has_previous: bool = True) -> dict | None:
    if not has_previous:                           # 第一次檢測:每個問題都是「新的」,沒有上一版可以比(R7-1)
        return None
    new = [d for d in found if d.get("status") in ("new", "reappeared")]
    if not new:
        return None
    files = Counter(d.get("file_path") for d in new if d.get("file_path"))
    if not files:                                  # 新出現的都是專案層級、沒有檔案的問題
        return None
    path, _ = files.most_common(1)[0]
    return {"question": f"這一版新出現的 {len(new)} 個問題,集中在哪些改動?{_name(path)} 改了什麼?",
            "basis": f"和上一版比新出現 {len(new)} 個,最多在 {path}"}


def _external_input(found: list[dict]) -> dict | None:
    taint = [d for d in found if str(d.get("rule_id", "")).startswith("TAINT")]
    if not taint:
        return None
    return {"question": f"外部輸入沒有驗證就流到危險操作的 {len(taint)} 個地方,哪一個最容易被利用?",
            "basis": f"資料流分析找到 {len(taint)} 條外部輸入到危險操作的路徑"}


def _hotspot(extra: dict) -> dict | None:
    risk = extra.get("riskMap") or []
    if not risk:
        return None
    top = risk[0]
    return {"question": f"{_name(top['path'])} 是整個專案風險最高的檔案,改它之前要注意什麼?",
            "basis": f"風險地圖第一名:{top.get('reasonText', '')}".rstrip(":")}


def suggest(rows: list[dict], extra: dict | None = None, limit: int = LIMIT, has_previous: bool = True) -> list[dict]:
    """[{question, basis, kind}]:kind 是 scan(依這次檢測)或 generic(通用,補到至少 limit 個)。
    has_previous:有沒有上一次檢測;沒有時不問「這一版新出現的問題」。"""
    found = _open(rows)
    picks = [_worst_file(found), _repeated_rule(found), _new_this_time(found, has_previous), _external_input(found), _hotspot(extra or {})]
    out = [{**p, "kind": "scan"} for p in picks if p]
    for question, basis in GENERIC:
        if len(out) >= limit:
            break
        out.append({"question": question, "basis": basis, "kind": "generic"})
    return out[:limit]
