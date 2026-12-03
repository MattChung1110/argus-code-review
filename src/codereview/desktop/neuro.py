"""立體網狀圖(像神經網路的 3D 圖)用的資料。不依賴 Qt,方便測試。

節點是檔案,連線是「匯入」關係。同一個資料夾的檔案聚成一團,整體排成像大腦的橢球。
每個節點有三組位置,前端在三種排法之間移動節點,連線保持不斷:
  s*:依架構(球狀:越多檔案依賴的越靠中心;檢測到連線之後位置會重排,前端用動畫移過去)
  k*:依問題類型(「問題集中在哪」)
  v*:依嚴重度
"""
from __future__ import annotations

import math
from collections import defaultdict

MAX_NODES = 320
MAX_EDGES = 900
SEVERITIES = ("critical", "high", "medium", "low")
WEIGHTS = {"critical": 10, "high": 5, "medium": 2, "low": 0.5}
SEVERITY_NAMES = {"critical": "嚴重", "high": "高", "medium": "中", "low": "低"}
CORE_DEPENDENTS = 4          # 被這麼多個檔案匯入,就算核心檔案
GOLDEN = math.pi * (3 - math.sqrt(5))


def _fib(k: int, n: int) -> tuple[float, float, float]:
    """球面上均勻分布的第 k 個點(共 n 個)。"""
    y = 1 - 2 * (k + 0.5) / max(n, 1)
    r = math.sqrt(max(0.0, 1 - y * y))
    a = k * GOLDEN
    return math.cos(a) * r, y, math.sin(a) * r


def district_of(path: str) -> str:
    parts = path.split("/")
    return "/".join(parts[:-1][:2]) if len(parts) > 1 else "(根目錄)"


def _ball(count: int) -> float:
    """放 count 個節點的球需要的半徑。"""
    return 0.6 + 0.72 * count ** (1 / 3)


def _fill(members: list[dict], center: tuple[float, float, float], prefix: str) -> None:
    """把 members 由內到外填進以 center 為中心的球(排前面的在中心)。"""
    radius = _ball(len(members))
    for k, node in enumerate(members):
        dx, dy, dz = _fib(k, len(members))
        r = radius * ((k + 0.35) / len(members)) ** (1 / 3) if len(members) > 1 else 0.0
        node[prefix + "x"] = round(center[0] + dx * r, 3)
        node[prefix + "y"] = round(center[1] + dy * r, 3)
        node[prefix + "z"] = round(center[2] + dz * r, 3)


def _clusters(nodes: list[dict], key, order: list[str], names: dict[str, str], prefix: str,
              ring: bool) -> list[dict]:
    """依 key 分群並排位置。ring=False:群排在橢球面上(像大腦);ring=True:有問題的群排成一圈,沒問題的在中間。"""
    groups: dict[str, list[dict]] = defaultdict(list)
    for node in nodes:
        groups[key(node)].append(node)
    keys = [k for k in order if k in groups] + sorted(k for k in groups if k not in order)
    radii = {k: _ball(len(groups[k])) for k in keys}
    labels = []
    if ring:
        outer = [k for k in keys if k != ""]
        reach = max((radii[k] for k in outer), default=0.0)
        circumference = sum(2 * radii[k] + 1.2 for k in outer)
        distance = max(circumference / (2 * math.pi), radii.get("", 0.0) + reach + 1.4) if outer else 0.0
        for i, k in enumerate(outer):
            angle = -math.pi / 2 + 2 * math.pi * i / len(outer)
            center = (math.cos(angle) * distance, 0.0, math.sin(angle) * distance)
            _fill(groups[k], center, prefix)
            labels.append({"key": k, "label": names.get(k, k), "count": len(groups[k]),
                           "x": round(center[0], 3), "y": round(radii[k] * 0.75 + 0.25, 3), "z": round(center[2], 3)})
        if "" in groups:
            _fill(groups[""], (0.0, 0.0, 0.0), prefix)
            labels.append({"key": "", "label": names.get("", "沒有問題"), "count": len(groups[""]),
                           "x": 0.0, "y": round(radii[""] * 0.75 + 0.25, 3), "z": 0.0})
        return labels
    if len(keys) == 1:
        _fill(groups[keys[0]], (0.0, 0.0, 0.0), prefix)
        return [{"key": keys[0], "label": names.get(keys[0], keys[0]), "count": len(groups[keys[0]]),
                 "x": 0.0, "y": round(radii[keys[0]] * 0.75 + 0.25, 3), "z": 0.0}]
    shell = 0.82 * math.sqrt(sum(r * r for r in radii.values())) + 0.3 * max(radii.values())
    for i, k in enumerate(keys):
        dx, dy, dz = _fib(i, len(keys))
        center = (dx * shell * 1.25, dy * shell * 0.8, dz * shell)      # 橢球:左右寬、上下扁
        _fill(groups[k], center, prefix)
        labels.append({"key": k, "label": names.get(k, k), "count": len(groups[k]),
                       "x": round(center[0], 3), "y": round(center[1] + radii[k] * 0.75 + 0.25, 3), "z": round(center[2], 3)})
    return labels


def _shell(members: list[dict], radius: float) -> list[list[float]]:
    """把 members 平均放到半徑 radius 的球面上,回傳把相鄰節點連起來的網格線(每條 [x1,y1,z1,x2,y2,z2])。

    只有真的檔案才有節點。網格線只連真的節點(每個節點連到同一層最近的三個),沒有另外補的交點;
    所以形狀跟著資料走:檔案少就稀疏,檔案多才會接近一顆球。
    """
    for k, node in enumerate(members):
        dx, dy, dz = _fib(k, len(members))
        node["sx"], node["sy"], node["sz"] = round(dx * radius, 3), round(dy * radius, 3), round(dz * radius, 3)
    lines, seen = [], set()
    for a, node in enumerate(members):
        near = sorted((b for b in range(len(members)) if b != a),
                      key=lambda b: (members[b]["sx"] - node["sx"]) ** 2 + (members[b]["sy"] - node["sy"]) ** 2
                      + (members[b]["sz"] - node["sz"]) ** 2)
        for b in near[:3]:
            pair = (min(a, b), max(a, b))
            if pair not in seen:
                seen.add(pair)
                p, q = members[pair[0]], members[pair[1]]
                lines.append([p["sx"], p["sy"], p["sz"], q["sx"], q["sy"], q["sz"]])
    return lines


def _sphere(nodes: list[dict]) -> tuple[list[dict], dict, float]:
    """球狀排法:越多檔案依賴的越靠中心。只有真的檔案才有節點。

    三層:核心(很多檔案匯入它)在中心的小球裡;有人匯入的在裡面那層球面;沒有人匯入的(入口、測試、腳本)在最外層球面。
    每一層裡相鄰的節點用細線連起來(只是讓同一層看得出來,不代表匯入關係)。
    回傳 (資料夾標籤, {outer, inner} 網格線, 外層半徑)。
    """
    def tier(node: dict) -> int:
        return 0 if node["core"] else 1 if node["usedBy"] > 0 else 2

    layers: dict[int, list[dict]] = {0: [], 1: [], 2: []}
    for node in sorted(nodes, key=lambda n: (n["district"], -n["loc"], n["path"])):
        layers[tier(node)].append(node)
    busiest = max(len(layers[1]), len(layers[2]), 1)
    outer = max(3.0, math.sqrt(busiest * 1.5 / (4 * math.pi)) * (1.0 if len(layers[2]) >= len(layers[1]) else 1.6))
    for k, node in enumerate(layers[0]):
        dx, dy, dz = _fib(k, len(layers[0]))
        r = outer * 0.2 * ((k + 0.5) / len(layers[0])) ** (1 / 3)
        node["sx"], node["sy"], node["sz"] = round(dx * r, 3), round(dy * r, 3), round(dz * r, 3)
    mesh = {"outer": _shell(layers[2], outer), "inner": _shell(layers[1], outer * 0.58) if layers[1] else []}
    for level, members in layers.items():
        for node in members:
            node["tier"] = level

    # 資料夾的名稱:放在它的檔案的平均方向上,推到球面外面一點
    sums: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0, 0.0, 0])
    for node in nodes:
        entry = sums[node["district"]]
        entry[0] += node["sx"]
        entry[1] += node["sy"]
        entry[2] += node["sz"]
        entry[3] += 1
    labels = []
    for name, (x, y, z, count) in sorted(sums.items(), key=lambda kv: (-kv[1][3], kv[0])):
        length = math.sqrt(x * x + y * y + z * z) or 1.0
        reach = outer * 1.14
        labels.append({"key": name, "label": name, "count": count, "x": round(x / length * reach, 3),
                       "y": round(y / length * reach, 3), "z": round(z / length * reach, 3)})
    return labels, mesh, outer


def _file_risk(findings: list[dict]):
    """每個檔案的風險加權、問題數、最嚴重的等級、各類問題的加權。已標記或未確認的不算。"""
    risk: dict[str, float] = defaultdict(float)
    issues: dict[str, int] = defaultdict(int)
    worst: dict[str, str] = {}
    by_category: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for d in findings:
        if not d["verified"] or d["mark"]:
            continue
        path = d["file_path"]
        risk[path] += WEIGHTS[d["severity"]]
        issues[path] += 1
        by_category[path][d["category"]] += WEIGHTS[d["severity"]]
        if path not in worst or SEVERITIES.index(d["severity"]) < SEVERITIES.index(worst[path]):
            worst[path] = d["severity"]
    return risk, issues, worst, by_category


def _brain_edges(links: list[dict], index: dict[str, int], worst: dict[str, str]):
    """網狀圖的連線(只連畫出來的檔案,同一對只連一次),以及每個檔案被幾個依賴、依賴幾個。"""
    used_by: dict[str, int] = defaultdict(int)
    depends: dict[str, int] = defaultdict(int)
    edges = []
    seen = set()
    for link in links:
        a, b = link["source"], link["target"]
        if a not in index or b not in index or a == b or (a, b) in seen:
            continue
        seen.add((a, b))
        used_by[b] += 1
        depends[a] += 1
        # 連線的三種狀態:循環依賴;依賴到有高風險問題的檔案(問題會往上傳);正常
        kind = "cycle" if link.get("cycle") else "risk" if worst.get(b) in ("critical", "high") else "normal"
        edges.append({"a": index[a], "b": index[b], "kind": kind})
    # 依來源檔案的順序排(檢測中連線就照這個順序長出來)
    edges.sort(key=lambda e: (e["a"], e["b"]))
    return edges[:MAX_EDGES], used_by, depends


def file_facts(files: list[dict], links: list[dict] | None, findings: list[dict] | None) -> dict[str, dict]:
    """每個有內容的檔案(畫出來的、沒畫出來的都算):問題數、最嚴重的等級、被幾個檔案依賴、依賴幾個、是不是核心檔案。
    網狀圖的搜尋與篩選要找全部的檔案,不能只找畫出來的那幾百個(R5-1)。"""
    _, issues, worst, _ = _file_risk(findings or [])
    present = {f["path"]: f for f in files if f["loc"] > 0}
    used_by: dict[str, int] = defaultdict(int)
    depends: dict[str, int] = defaultdict(int)
    seen = set()
    for link in links or []:
        a, b = link["source"], link["target"]
        if a in present and b in present and a != b and (a, b) not in seen:
            seen.add((a, b))
            used_by[b] += 1
            depends[a] += 1
    return {path: {"path": path, "loc": f["loc"], "issues": issues.get(path, 0), "severity": worst.get(path, ""),
                   "usedBy": used_by[path], "dependsOn": depends[path], "core": used_by[path] >= CORE_DEPENDENTS}
            for path, f in present.items()}


def file_passes(fact: dict, text: str, kind: str) -> bool:
    """和網狀圖(NeuroGraph.qml 的 passes)同一條規則:篩選種類,再比對路徑裡有沒有搜尋字(不分大小寫)。"""
    if kind == "issues" and fact["issues"] == 0:
        return False
    if kind == "core" and not fact["core"]:
        return False
    if kind in SEVERITIES and fact["severity"] != kind:
        return False
    return not text or text.lower() in fact["path"].lower()


def find_hidden(facts: dict[str, dict], drawn: set[str], text: str, kind: str, limit: int = 80) -> dict:
    """沒有畫出來的檔案裡,符合搜尋與篩選的有幾個,先列出 limit 個(問題多的在前,和圖上的清單排法一樣)。"""
    if not text and not kind:
        return {"total": 0, "rows": []}
    hits = [fact for path, fact in facts.items() if path not in drawn and file_passes(fact, text, kind)]
    if kind == "core":
        hits.sort(key=lambda f: (-f["usedBy"], f["path"]))
    else:
        hits.sort(key=lambda f: (-f["issues"], -f["usedBy"], f["path"]))
    return {"total": len(hits), "rows": [dict(fact) for fact in hits[:limit]]}


def brain_layout(files: list[dict], links: list[dict] | None = None, findings: list[dict] | None = None,
                 category_labels: dict[str, str] | None = None, include: list[str] | None = None) -> dict:
    """files:[{path, loc, language}];links:[{source, target, cycle}](檔案路徑);findings:問題清單。

    回傳 {nodes, edges, groups:{structure, category, severity}, radius, hidden, total}。
    total 是有內容(行數大於 0)的檔案數:畫出來的 nodes 加上 hidden 一定等於 total;選的規則只有一條,行數最多的先畫。
    nodes 的順序固定(依路徑)。檢測中一開始還不知道連線,所有檔案都在外層;知道連線之後,被依賴的往中心移。
    include:一定要畫出來的檔案(搜尋到沒畫出來的檔案時,使用者要求畫出來);它們先佔位置,剩下的照行數排。
    """
    category_labels = category_labels or {}
    risk, issues, worst, by_category = _file_risk(findings or [])

    wanted = set(include or ())
    ranked = sorted((f for f in files if f["loc"] > 0), key=lambda f: (f["path"] not in wanted, -f["loc"], f["path"]))
    shown, hidden = ranked[:MAX_NODES], max(0, len(ranked) - MAX_NODES)
    if not shown:
        return {"nodes": [], "edges": [], "mesh": {"outer": [], "inner": []}, "coreRadius": 0.0, "shell": 3.0,
                "hasCore": False,
                "groups": {"structure": [], "category": [], "severity": []},
                "radius": 4.0, "hidden": hidden, "total": len(ranked)}
    top = max(f["loc"] for f in shown)
    index = {f["path"]: i for i, f in enumerate(sorted(shown, key=lambda f: f["path"]))}

    edges, used_by, depends = _brain_edges(links or [], index, worst)

    nodes = [None] * len(index)
    for f in shown:
        path = f["path"]
        categories = by_category.get(path)
        core = used_by[path] >= CORE_DEPENDENTS
        nodes[index[path]] = {
            "path": path, "label": path.rsplit("/", 1)[-1], "district": district_of(path),
            "language": f["language"], "loc": f["loc"],
            # 大小:行數越多越大;核心檔案再大一點
            "size": round(0.13 + 0.2 * math.sqrt(f["loc"] / top) + (0.07 if core else 0.0), 3),
            "risk": round(risk.get(path, 0.0), 1), "issues": issues.get(path, 0), "severity": worst.get(path, ""),
            "category": max(categories, key=lambda k: (categories[k], k)) if categories else "",
            "core": core, "usedBy": used_by[path], "dependsOn": depends[path],
            "level": 3, "hot": False, "focus": False,
        }

    by_weight = sorted(nodes, key=lambda n: (-n["loc"], n["path"]))     # 分群時大的檔案落在每一團的中心
    structure, mesh, core_radius = _sphere(nodes)
    category_total: dict[str, float] = defaultdict(float)
    for node in nodes:
        if node["category"]:
            category_total[node["category"]] += node["risk"]
    category = _clusters(by_weight, lambda n: n["category"],
                         sorted(category_total, key=lambda k: (-category_total[k], k)),
                         {**category_labels, "": "沒有問題"}, "k", ring=True)
    severity = _clusters(by_weight, lambda n: n["severity"], list(SEVERITIES),
                         {**SEVERITY_NAMES, "": "沒有問題"}, "v", ring=True)
    radius = max(max(abs(n[p + axis]) for n in nodes for axis in "xyz") for p in "skv")
    return {"nodes": nodes, "edges": edges, "mesh": mesh, "coreRadius": round(core_radius * 0.2, 3), "shell": round(core_radius, 3),
            "hasCore": any(node["core"] for node in nodes),
            "groups": {"structure": structure, "category": category, "severity": severity},
            "radius": round(max(radius + 1.0, 4.0), 3), "hidden": hidden, "total": len(ranked)}


def links_from_graph(graph: dict) -> list[dict]:
    """把儲存的架構圖(模組)轉成檔案之間的連線。"""
    path_of = {n["data"]["id"]: n["data"].get("path", "") for n in graph.get("nodes", [])}
    out = []
    for e in graph.get("edges", []):
        data = e["data"]
        a, b = path_of.get(data["source"], ""), path_of.get(data["target"], "")
        if a and b:
            out.append({"source": a, "target": b, "cycle": bool(data.get("cycle"))})
    return out
