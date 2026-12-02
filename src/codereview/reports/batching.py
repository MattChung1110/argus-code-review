"""修改包自動分批(第 5 代)。

一次交給 AI 代理太多問題,它會做不完、或為了做完而草草帶過。這裡把要修的問題分成幾批:
- 同一個檔案的問題放在同一批(改同一個檔案時,一次讀懂、一次改完,行號也不會被別批改亂);
- 最嚴重的檔案先排;
- 一批最多 limit 個問題;一個檔案的問題比 limit 還多時,才把它拆開。
只決定順序與分組,不改任何問題。
"""
from __future__ import annotations

from collections import defaultdict

DEFAULT_LIMIT = 25
RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def plan(rows: list[dict], limit: int = DEFAULT_LIMIT, owner_of=None) -> list[list[dict]]:
    """回傳一批一批的問題(每批是問題的清單)。
    owner_of:給了的話(第 14 代的突變,第 25 代轉正),同一批只放同一個負責人的問題,可以整批交給那個人;
    負責人之間依最嚴重的問題排,同一個負責人裡照原本的方式分。"""
    limit = max(1, int(limit or DEFAULT_LIMIT))
    if owner_of is not None:
        return _plan_by_owner(rows, limit, owner_of)
    by_file: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        by_file[row.get("file_path") or ""].append(row)          # null 和沒有檔案歸到同一組
    groups = []
    for items in by_file.values():
        items.sort(key=lambda r: (RANK.get(r.get("severity"), 9), r.get("line_start") or 0))   # null 的行號當成 0
        for start in range(0, len(items), limit):
            groups.append(items[start:start + limit])
    groups.sort(key=lambda g: (min(RANK.get(r.get("severity"), 9) for r in g), -len(g), g[0].get("file_path") or ""))
    return _first_fit(groups, limit)


def _first_fit(groups: list[list[dict]], limit: int) -> list[list[dict]]:
    """依序把每一組放進「最早一批、嚴重度相同、放得下」的那一批;都放不下就開新的一批。
    大型專案有上萬個問題、上千批:依剩下的空位分堆記住每一批,不用每一組都把所有批看一遍(第 6 代)。"""
    import heapq

    batches: list[list[dict]] = []
    free: dict[tuple[int, int], list[int]] = defaultdict(list)    # (嚴重度, 剩幾個空位) -> 批的編號(小的在前)
    for group in groups:
        rank = min(RANK.get(r.get("severity"), 9) for r in group)
        choices = [(free[(rank, room)][0], room) for room in range(len(group), limit + 1) if free.get((rank, room))]
        if choices:
            index, room = min(choices)
            heapq.heappop(free[(rank, room)])
            batches[index].extend(group)
        else:
            index, room = len(batches), limit
            batches.append(list(group))
        left = room - len(group)
        if left > 0:
            heapq.heappush(free[(rank, left)], index)
    return batches


def _rank(batch: list[dict]) -> int:
    return min(RANK.get(r.get("severity"), 9) for r in batch)


def summary(batches: list[list[dict]]) -> list[dict]:
    """每一批:幾個問題、幾個檔案、最嚴重的是什麼。"""
    names = {0: "critical", 1: "high", 2: "medium", 3: "low", 9: ""}
    return [{"count": len(b), "files": len({r.get("file_path") or "" for r in b}), "worst": names[_rank(b)]} for b in batches]


def _plan_by_owner(rows: list[dict], limit: int, owner_of) -> list[list[dict]]:
    groups: dict[str, list[dict]] = defaultdict(list)
    for row in rows:
        groups[owner_of(row) or ""].append(row)
    order = sorted(groups, key=lambda owner: (min(RANK.get(r.get("severity"), 9) for r in groups[owner]), owner == "", owner))
    out: list[list[dict]] = []
    for owner in order:
        out += plan(groups[owner], limit)
    return out
