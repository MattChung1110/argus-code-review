"""模組與它們之間的關聯,給「按模組檢測」用。

模組就是資料夾:同一個資料夾裡的檔案是一個模組(專案最上層的檔案是「(專案根目錄)」)。
關聯來自上一次完整檢測存下來的架構圖(誰匯入誰),所以不用重新解析整個專案就能列出來。

優先順序(數字越大越需要檢測),看這幾件事:
- 自從上一次檢測後改過的檔案佔多少(改過的程式最可能有新問題),新加的檔案也算;
- 還沒處理的嚴重問題(重大、高)與一般問題有多少;
- 有多少其他模組依賴它(它出問題時影響的範圍)。
每一項都附上一句說明,讓使用者知道為什麼它排在前面。
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache

ROOT_MODULE = "(專案根目錄)"
SEVERE = ("critical", "high")


@lru_cache(maxsize=65536)
def module_of(path: str) -> str:
    parent = path.replace("\\", "/").rpartition("/")[0]
    return parent or ROOT_MODULE


def file_links(graph: dict) -> list[tuple[str, str]]:
    """架構圖(cytoscape 格式)裡模組之間的匯入,換成檔案路徑:(匯入的檔案, 被匯入的檔案)。"""
    path = {n["data"]["id"]: n["data"].get("path") for n in graph.get("nodes", []) if n["data"].get("path")}
    return [(path[e["data"]["source"]], path[e["data"]["target"]]) for e in graph.get("edges", [])
            if e["data"]["source"] in path and e["data"]["target"] in path]


def _groups(files: list[dict], added: set[str]) -> dict[str, list[dict]]:
    """每個模組有哪些檔案;上一次之後新加的檔案(還沒有行數)也放進它的模組。"""
    groups: dict[str, list[dict]] = defaultdict(list)
    for f in files:
        groups[module_of(f["path"])].append(f)
    for path in added:
        if module_of(path) not in groups or path not in {f["path"] for f in groups[module_of(path)]}:
            groups[module_of(path)].append({"path": path, "loc": 0})
    return groups


def _why(added: int, changed: int, severe: int, open_count: int, used_by: int) -> list[str]:
    """這個模組為什麼排在前面(給人看的理由)。"""
    why = []
    if added:
        why.append(f"新加了 {added} 個檔案")
    if changed:
        why.append(f"{changed} 個檔案改過")
    if severe:
        why.append(f"{severe} 個嚴重問題還沒處理")
    elif open_count:
        why.append(f"{open_count} 個問題還沒處理")
    if used_by >= 2:
        why.append(f"{used_by} 個模組依賴它")
    return why


def build(files: list[dict], links: list[tuple[str, str]], findings: list[dict],
          changed: set[str] | None = None, added: set[str] | None = None) -> list[dict]:
    """每個模組的統計、依賴與優先順序,優先順序高的在前。

    files:[{path, loc}];links:(匯入的檔案, 被匯入的檔案);findings:還沒處理的問題 [{file_path, severity}];
    changed / added:自從上一次檢測後改過的、新加的檔案(不知道時是 None)。
    """
    changed, added = changed or set(), added or set()
    groups = _groups(files, added)
    depends: dict[str, set[str]] = defaultdict(set)
    used_by: dict[str, set[str]] = defaultdict(set)
    for importer, imported in links:
        a, b = module_of(importer), module_of(imported)
        if a != b:
            depends[a].add(b)
            used_by[b].add(a)
    open_count: dict[str, int] = defaultdict(int)
    severe: dict[str, int] = defaultdict(int)
    for row in findings:
        key = module_of(row["file_path"])
        open_count[key] += 1
        if row.get("severity") in SEVERE:
            severe[key] += 1
    result = []
    for key, members in groups.items():
        paths = sorted(f["path"] for f in members)
        n_changed = sum(1 for p in paths if p in changed)
        n_added = sum(1 for p in paths if p in added)
        ratio = (n_changed + n_added) / max(1, len(paths))
        score = round(40 * ratio + 6 * min(severe[key], 5) + 1.5 * min(open_count[key], 10) + 2 * min(len(used_by[key]), 5)
                      + (8 if n_added else 0), 1)
        why = _why(n_added, n_changed, severe[key], open_count[key], len(used_by[key]))
        result.append({"key": key, "name": key, "files": len(paths), "paths": paths,
                       "loc": sum(f.get("loc", 0) for f in members), "changed": n_changed, "added": n_added,
                       "open": open_count[key], "severe": severe[key], "dependsOn": sorted(depends[key]),
                       "usedBy": sorted(used_by[key]), "score": score,
                       "why": "、".join(why) if why else "沒有改過,也沒有待處理的問題"})
    result.sort(key=lambda m: (-m["score"], m["key"]))
    for rank, module in enumerate(result, 1):
        module["rank"] = rank
    return result


def related(keys: set[str] | list[str], modules: list[dict]) -> set[str]:
    """選的模組加上和它們直接相關的模組(它們依賴的,以及依賴它們的),只往外一層。"""
    chosen = set(keys)
    by_key = {m["key"]: m for m in modules}
    out = set(chosen)
    for key in chosen:
        module = by_key.get(key)
        if module:
            out |= set(module["dependsOn"]) | set(module["usedBy"])
    return out


def files_in(keys: set[str] | list[str], modules: list[dict]) -> list[str]:
    chosen = set(keys)
    return sorted(p for m in modules if m["key"] in chosen for p in m["paths"])


def top(modules: list[dict], count: int = 3) -> list[str]:
    """最需要檢測的幾個模組(分數大於 0 的)。"""
    return [m["key"] for m in modules if m["score"] > 0][:count]


MAX_MAP_NODES = 300


def layered(items: list[str], imports: dict[str, set[str]], group=None) -> tuple[dict[str, int], dict[str, int]]:
    """依匯入關係分層:第 0 層是(在 items 裡)不匯入別人的,其他是它匯入的裡面最深的那層 + 1(循環的放同一層)。
    每一層裡先照 group(例如模組)排,再用相連項目的平均位置排兩次,減少交叉。回傳 ({項目: 層}, {項目: 列})。"""
    chosen = set(items)
    users: dict[str, set[str]] = {}
    for a, targets in imports.items():
        for b in targets:
            users.setdefault(b, set()).add(a)
    # 互相匯入(循環)的一群當成一個點,不然層數會一直往上加
    import networkx as nx

    g = nx.DiGraph()
    g.add_nodes_from(chosen)
    g.add_edges_from((a, b) for a in chosen for b in imports.get(a, ()) if b in chosen and b != a)
    dag = nx.condensation(g)
    depth: dict[int, int] = {}
    for c in reversed(list(nx.topological_sort(dag))):              # 被用到的先算
        below = [depth[d] for d in dag.successors(c)]
        depth[c] = (max(below) + 1) if below else 0
    member = dag.graph["mapping"]
    layer = {p: depth[member[p]] for p in chosen}
    columns: dict[int, list[str]] = {}
    for p in sorted(chosen, key=lambda x: ((group(x) if group else ""), x)):
        columns.setdefault(layer[p], []).append(p)
    row = {p: i for col in columns.values() for i, p in enumerate(col)}
    for _pass in range(2):
        for level in sorted(columns):
            def centre(p: str) -> float:
                near = [row[q] for q in (imports.get(p, set()) | users.get(p, set())) if q in row]
                return sum(near) / len(near) if near else row[p]
            columns[level].sort(key=lambda p: (centre(p), p))
            for i, p in enumerate(columns[level]):
                row[p] = i
    return layer, row


def layout(modules: list[dict], limit: int = MAX_MAP_NODES, keep: set[str] | None = None) -> dict:
    """結構圖(檢測範圍用):模組依匯入關係分層排(和檔案分層圖同一種畫法),每個模組一樣大。

    最左邊(第 0 層)是不用到別的模組的基礎模組,越往右越接近入口;3D 是同樣的層沿著 x 軸排開,
    每一層的模組平均鋪在一個圓盤上,不會擠成一團。模組太多時只畫優先順序最高的 limit 個(勾選的一定畫)。
    回傳 {nodes:[{key, layer, row, x, y, px, py, pz}], edges:[[i, j]](i 用到 j), layers, hidden}。
    x、y 在 0 到 1 之間;px、py、pz 在 -1 到 1 之間。
    """
    import math

    keep = keep or set()
    chosen = [m for m in modules if m["key"] in keep]
    rest = [m for m in modules if m["key"] not in keep]
    shown = (chosen + rest)[:max(limit, len(chosen))]
    if not shown:                                    # 一個都不畫:全部都算隱藏
        return {"nodes": [], "edges": [], "layers": 0, "hidden": len(modules)}
    keys = [m["key"] for m in shown]
    index = {k: i for i, k in enumerate(keys)}
    imports: dict[str, set[str]] = {}
    for m in shown:
        for other in m["dependsOn"]:
            if other in index and other != m["key"]:
                imports.setdefault(m["key"], set()).add(other)        # 有方向:用到的 → 被用到的
    layer, row = layered(keys, imports)
    layers = max(layer.values()) + 1
    per_layer: dict[int, int] = {}
    for k in keys:
        per_layer[layer[k]] = per_layer.get(layer[k], 0) + 1
    tallest = max(per_layer.values())
    golden = math.pi * (3 - math.sqrt(5))
    widest = math.sqrt(tallest)
    nodes = []
    for key in keys:
        lv, rw, count = layer[key], row[key], per_layer[layer[key]]
        # 3D:層沿著 x 軸;同一層的模組照順序鋪在圓盤上(向日葵排法,間距一樣)
        disc = math.sqrt(count) / widest
        r = disc * math.sqrt((rw + 0.5) / count)
        angle = rw * golden
        nodes.append({"key": key, "layer": lv, "row": rw,
                      "x": float(lv / (layers - 1)) if layers > 1 else 0.5,
                      "y": float((rw + 0.5) / count),
                      "px": float(lv / (layers - 1) * 2 - 1) if layers > 1 else 0.0,
                      "py": float(r * math.cos(angle)), "pz": float(r * math.sin(angle))})
    edges = sorted({(index[a], index[b]) for a, targets in imports.items() for b in targets})
    return {"nodes": nodes, "edges": [list(e) for e in edges], "layers": layers, "hidden": len(modules) - len(shown)}
