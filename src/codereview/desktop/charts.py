"""另外兩張分析圖用的資料:風險矩陣(先修哪裡)與樹狀地圖(問題集中在哪個資料夾)。

都從檢測結果裡每個檔案的數字算出來:行數、問題數、問題的加權分數、最嚴重的等級、被幾個檔案依賴。
"""
from __future__ import annotations

MAX_POINTS = 400
MAX_TILES = 600


def _row(block: dict) -> dict:
    return {"path": block["path"], "label": block["label"], "district": block.get("district", ""), "loc": block.get("loc", 0),
            "issues": block.get("issues", 0), "severity": block.get("severity", ""), "risk": block.get("risk", 0.0),
            "usedBy": block.get("usedBy", 0), "dependsOn": block.get("dependsOn", 0)}


def risk_matrix(blocks: list[dict]) -> dict:
    """橫軸:被幾個檔案依賴(出錯時影響多大);縱軸:問題的加權分數(現在有多少問題)。

    分成四塊的那兩條線放在「有問題的檔案的中位數」與「有人依賴的檔案的中位數」,所以每個專案的切法不同。
    """
    rows = [_row(b) for b in blocks]
    rows.sort(key=lambda r: (-(r["risk"] + r["usedBy"]), r["path"]))
    hidden = max(0, len(rows) - MAX_POINTS)
    rows = rows[:MAX_POINTS]
    split_y = _median_above_zero([r["risk"] for r in rows], 1.0)
    split_x = _median_above_zero([r["usedBy"] for r in rows], 1)
    for row in rows:
        row["quadrant"] = _quadrant(row, split_x, split_y)
    counts = {key: sum(1 for r in rows if r["quadrant"] == key) for key in ("fix", "contain", "careful", "low")}
    return {"points": rows, "maxX": max([r["usedBy"] for r in rows] + [1]), "maxY": max([r["risk"] for r in rows] + [1.0]),
            "maxLoc": max([r["loc"] for r in rows] + [1]), "splitX": split_x, "splitY": split_y, "counts": counts, "hidden": hidden}


def _median_above_zero(values: list, default):
    """大於 0 的那些值的中位數(四塊的分界線);沒有就用 default。"""
    positive = sorted(v for v in values if v > 0)
    return positive[len(positive) // 2] if positive else default


def _quadrant(row: dict, split_x, split_y) -> str:
    high_risk = row["risk"] >= split_y and row["risk"] > 0
    wide = row["usedBy"] >= split_x and row["usedBy"] > 0
    if high_risk:
        return "fix" if wide else "contain"
    return "careful" if wide else "low"


def _squarify(items: list[tuple[float, dict]], x: float, y: float, w: float, h: float) -> list[tuple[dict, float, float, float, float]]:
    """把一串(面積, 資料)排進矩形,盡量讓每一塊接近正方形。面積的總和要等於 w × h。"""
    placed: list[tuple[dict, float, float, float, float]] = []
    items = [item for item in items if item[0] > 0]
    while items:
        short = min(w, h)
        if short <= 0:
            break
        row: list[tuple[float, dict]] = []
        best = float("inf")
        while items:
            candidate = row + [items[0]]
            total = sum(area for area, _ in candidate)
            thick_now = total / short                       # 這一排的厚度
            worst = max(max(thick_now / (area / thick_now), (area / thick_now) / thick_now) for area, _ in candidate)
            if worst > best:
                break
            best, row = worst, candidate
            items = items[1:]
        total = sum(area for area, _ in row)
        thick = total / short
        offset = 0.0
        for area, data in row:
            length = area / thick
            if w >= h:                       # 這一排沿著左邊往下排,寬度是 thick
                placed.append((data, x, y + offset, thick, length))
            else:                            # 沿著上邊往右排,高度是 thick
                placed.append((data, x + offset, y, length, thick))
            offset += length
        if w >= h:
            x, w = x + thick, w - thick
        else:
            y, h = y + thick, h - thick
    return placed


def treemap(blocks: list[dict], aspect: float = 1.7) -> dict:
    """兩層:先依資料夾分塊,塊裡面再排檔案。面積是行數。座標是 0 到 aspect(寬)與 0 到 1(高)。"""
    rows = sorted((_row(b) for b in blocks), key=lambda r: -r["loc"])
    hidden = max(0, len(rows) - MAX_TILES)
    rows = [r for r in rows[:MAX_TILES] if r["loc"] > 0]
    total = sum(r["loc"] for r in rows)
    if not total:
        return {"groups": [], "tiles": [], "aspect": aspect, "hidden": hidden}
    groups: dict[str, list[dict]] = {}
    for row in rows:
        groups.setdefault(row["district"] or "(根目錄)", []).append(row)
    scale = aspect / total
    ordered = sorted(groups.items(), key=lambda kv: -sum(r["loc"] for r in kv[1]))
    outer = _squarify([(sum(r["loc"] for r in members) * scale, {"name": name, "members": members}) for name, members in ordered],
                      0.0, 0.0, aspect, 1.0)
    out_groups, tiles = [], []
    for data, x, y, w, h in outer:
        members = data["members"]
        out_groups.append({"name": data["name"], "x": x, "y": y, "w": w, "h": h, "files": len(members),
                           "loc": sum(r["loc"] for r in members), "issues": sum(r["issues"] for r in members)})
        area = sum(r["loc"] for r in members)
        inner = _squarify([(r["loc"] / area * w * h, r) for r in members], x, y, w, h)
        tiles += [{**row, "x": tx, "y": ty, "w": tw, "h": th} for row, tx, ty, tw, th in inner]
    return {"groups": out_groups, "tiles": tiles, "aspect": aspect, "hidden": hidden}


MAX_MATRIX = 70


def _matrix_cells(edges: list[dict], position: dict[int, int]) -> list[dict]:
    """矩陣上的每一格:落在對角線左下方的是反向依賴(back),循環另外標出來。"""
    cells = []
    for edge in edges:
        if edge["a"] not in position or edge["b"] not in position or edge["a"] == edge["b"]:
            continue
        row, column = position[edge["a"]], position[edge["b"]]
        kind = "cycle" if edge.get("kind") == "cycle" else "back" if row > column else "normal"
        cells.append({"row": row, "column": column, "kind": kind})
    return cells


def _valid_edges(edges: list[dict], count: int) -> list[dict]:
    """兩端的編號都在 0 到 count - 1 之間的連線。"""
    return [e for e in edges if 0 <= e["a"] < count and 0 <= e["b"] < count]


def dependency_matrix(blocks: list[dict], edges: list[dict]) -> dict:
    """依賴矩陣:列和欄是同一串檔案。第 i 列第 j 欄有記號,表示第 i 個檔案依賴第 j 個檔案。

    檔案排成「被依賴的排後面」,所以正常的依賴都落在對角線的右上方;落在左下方的,就是底層反過來依賴上層,
    或是循環的一部分。edges:[{a, b, kind}],a 依賴 b,用的是 blocks 的編號。
    """
    degree = {i: 0 for i in range(len(blocks))}
    # 編號不在 blocks 裡的連線(資料不一致、負數)不算:不然會拿到不存在或錯的檔案
    edges = _valid_edges(edges, len(blocks))
    for edge in edges:
        degree[edge["a"]] = degree.get(edge["a"], 0) + 1
        degree[edge["b"]] = degree.get(edge["b"], 0) + 1
    chosen = sorted((i for i in degree if degree[i] > 0), key=lambda i: -degree[i])[:MAX_MATRIX]
    hidden = sum(1 for i in degree if degree[i] > 0) - len(chosen)
    inside = set(chosen)
    outgoing: dict[int, set[int]] = {i: set() for i in chosen}
    for edge in edges:
        if edge["a"] in inside and edge["b"] in inside and edge["a"] != edge["b"]:
            outgoing[edge["a"]].add(edge["b"])
    # 深度:從沒有人依賴的檔案出發,沿著依賴走最長要幾步(遇到循環就不再往下)
    depth: dict[int, int] = {}

    def walk(node: int, trail: tuple[int, ...]) -> int:
        if node in depth:
            return depth[node]
        if node in trail:
            return 0
        value = 1 + max((walk(nxt, trail + (node,)) for nxt in outgoing[node]), default=-1)
        depth[node] = value
        return value

    for node in chosen:
        walk(node, ())
    order = sorted(chosen, key=lambda i: (-depth.get(i, 0), blocks[i]["path"]))        # 依賴最多層的排最前面,最底層的排最後面
    position = {node: index for index, node in enumerate(order)}
    cells = _matrix_cells(edges, position)
    back = sum(1 for c in cells if c["kind"] == "back")
    cycles = sum(1 for c in cells if c["kind"] == "cycle")
    return {"labels": [{"path": blocks[i]["path"], "label": blocks[i]["label"], "issues": blocks[i].get("issues", 0),
                        "severity": blocks[i].get("severity", "")} for i in order],
            "cells": cells, "size": len(order), "hidden": max(0, hidden), "back": back, "cycles": cycles}


def call_chain(symbols: dict, calls: list, path: str, index: int, depth: int = 3) -> dict:
    """一個函式往上是誰呼叫它、往下它呼叫誰,各走幾層。回傳 {name, path, line, callers, callees},
    callers / callees 是 [{name, path, line, level}],level 是離選到的函式幾層。"""
    def info(p: str, k: int) -> dict | None:
        try:
            name, _kind, start, _end = symbols[p][k]
        except (KeyError, IndexError):
            return None
        return {"name": name, "path": p, "line": start, "index": k}

    down: dict[tuple[str, int], list[tuple[str, int]]] = {}
    up: dict[tuple[str, int], list[tuple[str, int]]] = {}
    for a_path, a_index, b_path, b_index in calls or []:
        down.setdefault((a_path, a_index), []).append((b_path, b_index))
        up.setdefault((b_path, b_index), []).append((a_path, a_index))

    def spread(start: tuple[str, int], links: dict) -> list[dict]:
        out, seen, frontier = [], {start}, [start]
        for level in range(1, depth + 1):
            following = []
            for node in frontier:
                for other in links.get(node, []):
                    if other in seen:
                        continue
                    seen.add(other)
                    row = info(*other)
                    if row:
                        out.append({**row, "level": level})
                        following.append(other)
            frontier = following
            if len(out) >= 120:
                break
        return out

    centre = info(path, index)
    if centre is None:
        return {}
    return {**centre, "callers": spread((path, index), up), "callees": spread((path, index), down)}
