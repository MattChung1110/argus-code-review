"""模組依賴圖:建立、找循環依賴、轉成 Cytoscape.js 資料。"""
from __future__ import annotations

from codereview.lazy import lazy_module
from codereview.models import Finding, Severity
from codereview.parsing.python_parser import ParsedFile

nx = lazy_module("networkx")     # 開程式時不先匯入(要零點四秒以上),第一次用到才匯入


SOURCE_ROOTS = ("src.", "lib.", "python.")


def _aliases(known: set[str]) -> dict[str, str]:
    """放在 src/(或 lib/、python/)底下的套件,程式裡匯入時不寫那一層:src/app/db.py 的模組名稱是 src.app.db,
    別的檔案寫的是 import app.db。把去掉那一層的名稱也對應回去;去掉之後和別的模組撞名的不對應(寧可少連,不要連錯)。"""
    found: dict[str, list[str]] = {}
    for name in known:
        for prefix in SOURCE_ROOTS:
            if name.startswith(prefix):
                found.setdefault(name[len(prefix):], []).append(name)
    return {alias: names[0] for alias, names in found.items() if len(names) == 1 and alias not in known}


def build_module_graph(parsed: list[ParsedFile]) -> nx.DiGraph:
    graph = nx.DiGraph()
    known = {p.module for p in parsed}
    alias = _aliases(known)
    for p in parsed:
        graph.add_node(p.module, path=p.path, package=p.module.rpartition(".")[0] or "(root)")
    for p in parsed:
        for target in p.imports:
            target = alias.get(target, target)
            if target not in known or target == p.module:
                continue
            if graph.has_edge(p.module, target):
                graph.edges[p.module, target]["weight"] += 1
            else:
                graph.add_edge(p.module, target, weight=1)
    return graph


def find_cycles(graph: nx.DiGraph) -> list[list[str]]:
    components = [sorted(c) for c in nx.strongly_connected_components(graph) if len(c) > 1]
    return sorted(components)


def cycle_findings(graph: nx.DiGraph, cycles: list[list[str]]) -> list[Finding]:
    findings = []
    for cycle in cycles:
        first = cycle[0]
        findings.append(Finding(
            rule_id="ARCH001", source="architecture", category="architecture",
            severity=Severity.MEDIUM, title="模組循環依賴",
            message=f"以下模組互相匯入,形成循環:{' ↔ '.join(cycle)}",
            risk="循環依賴會造成匯入順序錯誤、難以測試與拆分,修改其中一個模組容易連帶影響其他模組。",
            suggestion="把共用的部分抽到新的模組,或改用依賴注入,讓依賴方向保持單向。",
            file_path=graph.nodes[first]["path"], line_start=1, line_end=1,
            snippet=" -> ".join(cycle), symbol=first,
        ))
    return findings


def to_cytoscape(graph: nx.DiGraph, cycles: list[list[str]], risk: dict[str, float]) -> dict:
    component = {node: i for i, cycle in enumerate(cycles) for node in cycle}
    packages = sorted({attrs["package"] for _, attrs in graph.nodes(data=True)})
    nodes = [{"data": {"id": f"pkg:{p}", "label": p}} for p in packages]
    for name, attrs in graph.nodes(data=True):
        nodes.append({"data": {
            "id": name, "label": name.rpartition(".")[2] or name,
            "parent": f"pkg:{attrs['package']}", "path": attrs["path"],
            "risk": float(risk.get(name, 0.0)),
        }})
    edges = []
    for source, target, attrs in graph.edges(data=True):
        in_same_cycle = source in component and component.get(source) == component.get(target)
        edges.append({"data": {
            "id": f"{source}->{target}", "source": source, "target": target,
            "weight": attrs["weight"], "cycle": in_same_cycle,
        }})
    return {"nodes": nodes, "edges": edges}
