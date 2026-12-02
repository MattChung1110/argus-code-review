"""第 49 輪:程式碼衛生之後的那一長串檢查,以及分數與門檻,從檢測本身拆出來。"""
from __future__ import annotations

from types import SimpleNamespace


def _finding(rule: str, severity: str = "high", path: str = "a.py"):
    from codereview.models import Finding, Severity

    return Finding(rule_id=rule, source="rules", category="security", severity=Severity(severity), title=rule,
                   message="m", file_path=path, line_start=3, line_end=3)


def test_layer_edges_only_between_parsed_files():
    import networkx as nx

    from codereview.scan import _layer_edges

    parsed = [SimpleNamespace(module="app.api", path="app/api.py"), SimpleNamespace(module="app.db", path="app/db.py")]
    graph = nx.DiGraph([("app.api", "app.db"), ("app.api", "flask")])
    assert _layer_edges(parsed, graph) == [("app/api.py", "app/db.py")]


def test_score_and_gate_all_versus_solid(monkeypatch):
    from codereview import scan
    from codereview.scan import ScanOptions, _score_and_gate

    findings = [_finding("A", "critical"), _finding("B", "high")]
    grades = {findings[0].fingerprint: {"tier": "confirmed"}, findings[1].fingerprint: {"tier": "review"}}
    monkeypatch.setattr(scan.tiers, "grade", lambda rows: grades)
    files = [SimpleNamespace(loc=100)]
    common = (None, files, [], None, {"tools": {"ai": "ran"}}, {"ai": "skipped"}, {"ok": True})
    _g, policy, health_all, breakdown, lost, gate = _score_and_gate(findings, common[0], *common[1:3], ScanOptions(),
                                                                   *common[3:])
    assert policy["tiers"] == "all" and breakdown["excludedReview"] == 0 and lost == ["AI 審查"]
    assert gate["result"] in ("pass", "warn", "fail")
    solid = ScanOptions(gate_policy={"tiers": "solid"})
    _g, policy, health_solid, breakdown, _lost, _gate = _score_and_gate(findings, None, files, [], solid, None,
                                                                         {}, {}, {"ok": True})
    assert policy["tiers"] == "solid" and breakdown["excludedReview"] == 1 and health_solid > health_all


def test_later_checks_scoped_skips_project_wide(tmp_path):
    import networkx as nx

    from codereview.scan import ScanOptions, _later_checks

    source = "def f(x):\n    return x\n"
    file = SimpleNamespace(path="a.py", language="python", loc=2)
    parsed = [SimpleNamespace(module="a", path="a.py")]
    guarded = lambda label, path, empty, check, *args, **kw: check(*args, **kw)
    by_path = {"a.py": SimpleNamespace(module="a")}
    for scoped, supply in ((True, "skipped"), (False, None)):
        tools: dict[str, str] = {}
        found, metrics = _later_checks(tmp_path, guarded, [file], [file], [file], [file], [file], parsed, nx.DiGraph(),
                                       {"a.py": source}, by_path, scoped, ScanOptions(), tools)
        assert isinstance(found, list) and metrics["routes"] == 0 and metrics["routesProtected"] == 0
        assert [k for k in tools] == ["logic", "scale", "production", "supply", "custom", "deep"]
        assert tools["custom"] == "skipped" and tools["deep"] == "ran"
        if supply:
            assert tools["supply"] == supply


def test_later_checks_custom_rules(tmp_path):
    import networkx as nx

    from codereview.scan import ScanOptions, _later_checks

    file = SimpleNamespace(path="a.py", language="python", loc=1)
    guarded = lambda label, path, empty, check, *args, **kw: check(*args, **kw)
    rule = {"id": "MY001", "title": "不要用 print", "pattern": r"print\(", "severity": "low", "message": "改用 logging"}
    tools: dict[str, str] = {}
    found, _metrics = _later_checks(tmp_path, guarded, [file], [file], [file], [file], [file], [], nx.DiGraph(),
                                    {"a.py": "print(1)\n"}, {}, True, ScanOptions(custom_rules=(rule,)), tools)
    assert tools["custom"] == "ran" and [(f.rule_id, f.line_start) for f in found if f.source == "custom"] == [("CUSTOM-MY001", 1)]
