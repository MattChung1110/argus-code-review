"""把一次檢測的資料整理成介面要畫的東西:統計、熱點檔案、架構圖座標、CSV。不依賴 Qt。"""
from __future__ import annotations

import csv
import io
from collections import defaultdict

from codereview.lazy import lazy_module

nx = lazy_module("networkx")     # 開程式時不先匯入(要零點四秒以上),第一次用到才匯入

WEIGHTS = {"critical": 10, "high": 5, "medium": 2, "low": 0.5}
CATEGORY_LABELS = {
    "security": "資安", "bug": "程式錯誤", "logic": "邏輯錯誤", "error-handling": "錯誤處理",
    "resource": "資源管理", "concurrency": "並行", "data-consistency": "資料一致性",
    "performance": "效能", "maintainability": "可維護性", "architecture": "架構",
}


def _counted(d: dict) -> bool:
    return bool(d["verified"]) and not d["mark"]


def category_stats(findings: list[dict]) -> list[dict]:
    """各類型的問題數,多的在前。ratio 是相對於最多那一類的比例(畫長條用)。"""
    counts: dict[str, int] = defaultdict(int)
    for d in findings:
        if _counted(d):
            counts[d["category"]] += 1
    top = max(counts.values(), default=0)
    rows = [{"key": k, "label": CATEGORY_LABELS.get(k, k), "count": n, "ratio": n / top}
            for k, n in counts.items()]
    return sorted(rows, key=lambda r: (-r["count"], r["label"]))


# 修一個問題大約要幾分鐘(含看懂、改、測):依嚴重度;少數規則另外估。只是粗估,用來排工作量,不是承諾
DEBT_MINUTES = {"critical": 60, "high": 30, "medium": 15, "low": 5}
DEBT_RULE_MINUTES = {"HYG003": 30, "ARCH001": 120, "CPLX002": 45, "CPX001": 45, "CPX003": 20, "CPX002": 15}


def debt_estimate(findings: list[dict]) -> dict:
    """還沒處理的確認問題,全部修完大約要多久。回傳 {minutes, hours, days(一天 8 小時), count, rules: 前幾名的規則}。"""
    open_rows = [d for d in findings if d.get("verified", True) and not d.get("mark")]
    per_rule: dict[str, int] = {}
    total = 0
    for d in open_rows:
        minutes = DEBT_RULE_MINUTES.get(d.get("rule_id", ""), DEBT_MINUTES.get(d.get("severity", "low"), 5))
        total += minutes
        per_rule[d.get("rule_id", "")] = per_rule.get(d.get("rule_id", ""), 0) + minutes
    top = sorted(per_rule.items(), key=lambda kv: (-kv[1], kv[0]))[:3]
    return {"minutes": total, "hours": round(total / 60, 1), "days": round(total / 480, 1), "count": len(open_rows),
            "rules": [{"rule": rule, "hours": round(minutes / 60, 1)} for rule, minutes in top]}


def top_files(findings: list[dict], limit: int = 6) -> list[dict]:
    """加權風險最高的檔案。"""
    score: dict[str, float] = defaultdict(float)
    count: dict[str, int] = defaultdict(int)
    worst: dict[str, str] = {}
    rank = {level: i for i, level in enumerate(WEIGHTS)}
    for d in findings:
        if not _counted(d):
            continue
        path = d["file_path"]
        score[path] += WEIGHTS[d["severity"]]
        count[path] += 1
        if path not in worst or rank[d["severity"]] < rank[worst[path]]:
            worst[path] = d["severity"]
    top = max(score.values(), default=0)
    rows = [{"path": p, "score": round(s, 1), "count": count[p], "severity": worst[p], "ratio": s / top}
            for p, s in score.items()]
    return sorted(rows, key=lambda r: (-r["score"], r["path"]))[:limit]


def priority_findings(findings: list[dict], limit: int = 5) -> list[dict]:
    """最該先處理的問題:嚴重度高、且是新增或復發的排前面;一樣嚴重時,測試與樣本(tests/、fixtures/)排在正式程式後面。"""
    from codereview.trust.reach import is_test_code

    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    fresh = {"reappeared": 0, "new": 1, "persisting": 2}
    rows = [d for d in findings if _counted(d)]
    rows.sort(key=lambda d: (order[d["severity"]], is_test_code(d["file_path"]), fresh.get(d.get("status", "new"), 3),
                             d["file_path"], d["line_start"]))
    return rows[:limit]


MAX_DIAGRAM_NODES = 400      # 架構圖最多畫幾個模組;再多畫面會卡住,也看不清楚


def _most_important(modules: list[dict], edges: list[dict], issues_by_path: dict[str, int],
                    limit: int) -> tuple[list[dict], list[dict]]:
    """模組太多時只留最重要的 limit 個:問題多的、被很多模組依賴的、風險高的;邊也只留兩端都在的。"""
    used_by: dict[str, int] = defaultdict(int)
    for e in edges:
        used_by[e["target"]] += 1
    modules = sorted(modules, key=lambda m: (-issues_by_path.get(m.get("path", ""), 0), -used_by[m["id"]],
                                             -float(m.get("risk", 0.0)), m["id"]))[:limit]
    known = {m["id"] for m in modules}
    return modules, [e for e in edges if e["source"] in known and e["target"] in known]


def _modules_and_edges(graph: dict) -> tuple[list[dict], list[dict]]:
    """架構圖裡的模組與模組之間的邊。連到套件節點(pkg:)或已經不存在的模組的邊不畫,也不參與分層。"""
    modules = [n["data"] for n in graph.get("nodes", []) if not n["data"]["id"].startswith("pkg:")]
    known = {m["id"] for m in modules}
    edges = [e["data"] for e in graph.get("edges", [])
             if e["data"].get("source") in known and e["data"].get("target") in known]
    return modules, edges


def _diagram_node(m: dict, col: int, row: int, g, loc: int, issues: int) -> dict:
    """分層圖上的一個模組:位置(第幾欄、第幾列)、依賴誰、被誰依賴、改了會影響誰。"""
    return {"id": m["id"], "label": m["label"], "path": m.get("path", ""),
            "package": m.get("parent", "pkg:").removeprefix("pkg:"), "risk": float(m.get("risk", 0.0)), "loc": loc,
            "issues": issues, "col": col, "row": row, "dependsOn": sorted(g.successors(m["id"])),
            "usedBy": sorted(g.predecessors(m["id"])), "impact": sorted(nx.ancestors(g, m["id"]))}


def add_folder_hints(nodes: list[dict]) -> None:
    """同名的方塊(兩個 util、兩個 smoke)分不出來:替撞名的每一個加上 folder,是它的上層資料夾,
    上一層也一樣時再往上加,直到同名的幾個都不同為止。沒撞名的 folder 是空字串。"""
    by_label: dict[str, list[dict]] = defaultdict(list)
    for n in nodes:
        n["folder"] = ""
        by_label[n["label"]].append(n)
    for group in by_label.values():
        if len(group) < 2:
            continue
        dirs = [(n.get("path") or n["id"]).replace("\\", "/").split("/")[:-1] for n in group]
        deepest = max((len(d) for d in dirs), default=0)
        hints = [""] * len(group)
        for depth in range(1, deepest + 1):
            hints = ["/".join(d[-depth:]) for d in dirs]
            if len(set(hints)) == len(hints):
                break
        for n, hint in zip(group, hints, strict=True):
            n["folder"] = hint or "/"


def _layers(g) -> dict[str, int]:
    """每個模組在第幾層:沒有人依賴的在第 0 層,越往右越底層;互相循環的放在同一層。"""
    condensed = nx.condensation(g)
    layer_of: dict[str, int] = {}
    for depth, generation in enumerate(nx.topological_generations(condensed)):
        for component in generation:
            for member in condensed.nodes[component]["members"]:
                layer_of[member] = depth
    return layer_of


def layout_graph(graph: dict, files: list[dict], findings: list[dict], limit: int = MAX_DIAGRAM_NODES) -> dict:
    """把儲存的架構圖(Cytoscape 格式)排成由左到右的分層圖。

    左邊是「沒有人依賴」的入口模組,越往右越底層。互相循環的模組放在同一層。
    回傳 nodes(含 col、row、依賴關係、問題數)、edges、columns、rows、total(全部的模組數)、hidden(沒畫的數量)。
    模組超過 limit 個時,只畫最重要的:問題多的、被很多模組依賴的、風險高的。
    """
    modules, edges = _modules_and_edges(graph)
    if not modules:
        return {"nodes": [], "edges": [], "columns": 0, "rows": 0, "total": 0, "hidden": 0}

    loc_by_path = {f["path"]: f["loc"] for f in files}
    issues_by_path: dict[str, int] = defaultdict(int)
    for d in findings:
        if _counted(d):
            issues_by_path[d["file_path"]] += 1

    total = len(modules)
    if limit and total > limit:
        modules, edges = _most_important(modules, edges, issues_by_path, limit)

    g = nx.DiGraph()
    g.add_nodes_from(m["id"] for m in modules)
    g.add_edges_from((e["source"], e["target"]) for e in edges)
    layer_of = _layers(g)

    columns: dict[int, list[dict]] = defaultdict(list)
    for m in modules:
        columns[layer_of[m["id"]]].append(m)
    nodes = []
    for col in sorted(columns):
        members = sorted(columns[col], key=lambda m: (m.get("parent", ""), m["id"]))
        nodes += [_diagram_node(m, col, row, g, loc_by_path.get(m.get("path", ""), 0), issues_by_path.get(m.get("path", ""), 0))
                  for row, m in enumerate(members)]
    add_folder_hints(nodes)
    index = {n["id"]: i for i, n in enumerate(nodes)}
    out_edges =[{"source": index[e["source"]], "target": index[e["target"]],
                  "cycle": bool(e.get("cycle")), "weight": e.get("weight", 1)} for e in edges]
    return {"nodes": nodes, "edges": out_edges, "columns": len(columns),
            "rows": max(len(v) for v in columns.values()), "total": total, "hidden": total - len(nodes)}


CSV_COLUMNS = [("severity", "嚴重度"), ("rule_id", "規則"), ("title", "問題"), ("file_path", "檔案"),
               ("line_start", "行號"), ("symbol", "所屬函式"), ("category", "類型"), ("source", "來源"),
               ("status", "狀態"), ("mark", "標記"), ("message", "說明"), ("risk", "風險"),
               ("suggestion", "修正建議"), ("cwe", "CWE"), ("review", "審查意見"), ("owner", "負責人"),
               ("ageDays", "放了幾天"), ("batch", "修改包第幾批")]


def findings_csv(findings: list[dict], language: str = "zh_TW") -> str:
    """問題清單的 CSV。language 是欄位名稱與問題文字的語言(繁體中文時和原本一模一樣)。"""
    from codereview.reports.export_labels import Localizer

    local = Localizer(language)
    from codereview.findings.merge import rule_text
    from codereview.reports.exports import _plain
    from codereview.reports.review_guide import label_of, label_text

    convert ={"title": local.title, "message": local.text, "risk": local.text, "suggestion": local.text}
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([local.label(label) for _, label in CSV_COLUMNS])
    for d in findings:
        # 審查意見的標籤(第 3 代);規則欄列出同一行合進來的另一個工具的規則(TAINT-CMD + B602,第 38 代 R4-1)
        row = {**d, "review": local.label(label_text(label_of(d))), "rule_id": rule_text(d)}
        # 第 9 代:和 Excel 一樣,= + - @ 開頭的字前面加單引號(負責人 @team、檢測到的標題),試算表打開時才不會當成公式
        writer.writerow([_plain(convert[key](row.get(key, "")) if key in convert else row.get(key, "")) for key, _ in CSV_COLUMNS])
    return buffer.getvalue()
