"""和上一次檢測比,哪些檔案異動了:改過、新增、刪除,以及匯入了它們的檔案(用到的東西變了,也要一起檢查)。

畫面(檢測台的「只檢查異動」)與命令列(codereview scan --changed)用同一套比對,兩邊算出來的範圍一樣。
"""
from __future__ import annotations

from pathlib import Path


def compare(current: dict[str, str], previous: dict[str, str], graph: dict | None) -> dict:
    """current、previous:{路徑: 雜湊值}。graph 是上一次檢測存下的架構圖(找匯入關係)。
    回傳 {changed, added, deleted, related}(都排好序)。"""
    from codereview import modules as module_map

    changed = sorted(p for p, digest in current.items() if p in previous and previous[p] != digest)
    added = sorted(p for p in current if p not in previous)
    deleted = sorted(p for p in previous if p not in current)
    touched = set(changed) | set(added) | set(deleted)
    related = sorted({a for a, b in module_map.file_links(graph or {}) if b in touched and a not in touched and a in current})
    return {"changed": changed, "added": added, "deleted": deleted, "related": related}


def changed_scope(root: Path | str, store, excludes: tuple[str, ...] = (), with_related: bool = True) -> dict | None:
    """這個專案現在和上一次檢測比異動了什麼,以及「只檢查異動」要檢查哪些檔案。
    還沒檢測過時回傳 None。回傳 {latest, changed, added, deleted, related, paths}。"""
    from codereview.discovery import discover

    root = Path(root).resolve()
    latest = store.latest_scan_id(root)
    if latest is None:
        return None
    current = {f.path: f.sha256 for f in discover(root, excludes)}
    previous = {f["path"]: f["sha256"] for f in store.files_of(latest)}
    info = compare(current, previous, store.scan_info(latest).get("graph"))
    paths = set(info["changed"]) | set(info["added"]) | (set(info["related"]) if with_related else set())
    return {"latest": latest, **info, "paths": sorted(paths)}
