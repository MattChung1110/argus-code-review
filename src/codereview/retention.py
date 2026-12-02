"""資料去向與保存規則(數據管控 DG7、DG11)。

- usage():Argus 在這台電腦存了哪些東西、各多大、在哪裡(設定 → 資料與隱私)。共用積木:任何要顯示儲存用量的地方都用它。
- plan():照保存規則,算出「會清掉什麼」:舊的檢測只留摘要、舊的 HTML 報告、舊的檢測紀錄檔。只算,不動任何東西。
- apply():照 plan 清理。刪除不能復原,畫面上要先讓使用者看過 plan 並確認(自動化最高 L3)。

規則預設都是關閉(0):使用者沒設定之前,什麼都不會被清掉。
只動 Argus 自己的資料夾(CODEREVIEW_HOME 或 %LOCALAPPDATA%\\CodeReviewApp),不碰被檢測的專案。
"""
from __future__ import annotations

import time
from pathlib import Path

DAY = 86400

# (代號, 顯示名稱, 位置, 說明)
AREA_LABELS = (
    ("database", "檢測紀錄", "codereview.db", "每一次檢測的結果、問題、標記、稽核紀錄"),
    ("reports", "HTML 報告", "reports", "每次檢測自動存一份;匯出的報表在你選的位置,不在這裡"),
    ("snapshots", "檢測前後的快照", "snapshots", "確認原始碼沒有被修改用的雜湊"),
    ("featuremaps", "功能地圖", "featuremaps", "功能地圖的畫面截圖與結構"),
    ("uishots", "介面截圖", "uishots", "實際執行專案介面時的截圖"),
    ("cache", "快取", "cache", "外部工具與 AI 回覆的暫存,可以重算"),
    ("logs", "紀錄檔", "logs", "異常紀錄、每次檢測的執行紀錄"),
)
POLICY_KEYS = {"keep_scans": "每個專案保留完整紀錄的次數", "keep_reports_days": "HTML 報告保留天數",
               "keep_logs_days": "檢測執行紀錄檔保留天數"}


def _size(path: Path) -> tuple[int, int]:
    if path.is_file():
        return path.stat().st_size, 1
    total = count = 0
    if path.is_dir():
        for item in path.rglob("*"):
            if item.is_file():
                try:
                    total += item.stat().st_size
                    count += 1
                except OSError:
                    pass
    return total, count


def usage(home: Path) -> dict:
    """每一區的大小與檔案數(大的在前),加上總共多少與放在哪裡。"""
    areas = []
    for key, label, name, note in AREA_LABELS:
        size, files = _size(home / name)
        if key == "database":
            for suffix in ("-wal", "-shm"):
                extra, _ = _size(home / (name + suffix))
                size += extra
        areas.append({"key": key, "label": label, "path": str(home / name), "bytes": size, "files": files, "note": note})
    known = {name for _, _, name, _ in AREA_LABELS} | {"codereview.db-wal", "codereview.db-shm"}
    other = sum(_size(item)[0] for item in home.iterdir() if item.name not in known) if home.is_dir() else 0
    areas.append({"key": "other", "label": "其他", "path": str(home), "bytes": other, "files": 0,
                  "note": "設定、加密的 AI 金鑰、量測結果等小檔案"})
    areas.sort(key=lambda a: -a["bytes"])
    return {"home": str(home), "total": sum(a["bytes"] for a in areas), "areas": areas}


def policy_of(values: dict) -> dict[str, int]:
    """設定值(字串)換成整數;不是數字或小於 0 的當作 0(不清理)。"""
    out = {}
    for key in POLICY_KEYS:
        text = str(values.get(key, "0")).strip()
        out[key] = int(text) if text.isascii() and text.isdigit() else 0    # ²、① 這類 isdigit 也是 True,int() 卻轉不了
    return out


def _old_files(folder: Path, pattern: str, days: int, now: float) -> list[Path]:
    if days < 1 or not folder.is_dir():
        return []
    cutoff = now - days * DAY
    return sorted(p for p in folder.glob(pattern) if p.is_file() and p.stat().st_mtime < cutoff)


def plan(store, home: Path, policy: dict[str, int], protect: set[int] | None = None, now: float | None = None) -> dict:
    """照規則算出會清掉什麼。protect:畫面上正在看的那幾次檢測,不清。"""
    now = time.time() if now is None else now
    protect = protect or set()
    scans = [s for s in store.compactable_scans(policy.get("keep_scans", 0)) if s["id"] not in protect]
    reports = _old_files(home / "reports", "*.html", policy.get("keep_reports_days", 0), now)
    logs = _old_files(home / "logs", "scan_*.log", policy.get("keep_logs_days", 0), now)
    files = [{"path": str(p), "bytes": p.stat().st_size, "kind": "report" if p.parent.name == "reports" else "log"}
             for p in reports + logs]
    scan_bytes = sum(s["bytes"] for s in scans)
    return {"scans": scans, "files": files, "scanBytes": scan_bytes,
            "fileBytes": sum(f["bytes"] for f in files), "total": scan_bytes + sum(f["bytes"] for f in files),
            "empty": not scans and not files}


def _inside(home: Path, path: Path) -> bool:
    try:
        path.resolve().relative_to(home.resolve())
        return True
    except ValueError:
        return False


def apply(store, home: Path, planned: dict, vacuum: bool = True) -> dict:
    """照 plan 清理:檢測改成只留摘要、刪掉舊檔案(只刪 Argus 資料夾裡的)。回傳清了多少。"""
    findings = scans = files = 0
    freed = 0
    for scan in planned.get("scans", []):
        findings += store.compact_scan(scan["id"])
        scans += 1
        freed += scan["bytes"]
    for item in planned.get("files", []):
        path = Path(item["path"])
        if not _inside(home, path) or not path.is_file():
            continue                                   # 不是 Argus 自己的檔案,不刪
        try:
            path.unlink()
            files += 1
            freed += item["bytes"]
        except OSError:
            pass
    if vacuum and scans:
        store.vacuum()
    return {"scans": scans, "findings": findings, "files": files, "bytes": freed}


def size_text(size: int) -> str:
    for unit, step in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= step:
            return f"{size / step:.1f} {unit}"
    return f"{size} B"
