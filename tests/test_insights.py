from factories import make

from codereview.desktop import insights
from codereview.models import Severity


def _rows():
    return [
        make(rule_id="A", severity=Severity.CRITICAL, file_path="a.py").to_dict(),
        make(rule_id="B", severity=Severity.LOW, file_path="a.py", category="bug").to_dict(),
        make(rule_id="C", severity=Severity.HIGH, file_path="b.py", status="persisting").to_dict(),
        make(rule_id="D", severity=Severity.HIGH, file_path="c.py", mark="false_positive").to_dict(),
    ]


def test_category_stats_and_top_files_skip_marked():
    rows = _rows()
    stats = insights.category_stats(rows)
    assert [(s["key"], s["count"]) for s in stats] == [("security", 2), ("bug", 1)]
    assert stats[0]["label"] == "資安" and stats[0]["ratio"] == 1.0
    files = insights.top_files(rows)
    assert [(f["path"], f["score"], f["count"], f["severity"]) for f in files] == [
        ("a.py", 10.5, 2, "critical"), ("b.py", 5.0, 1, "high")]


def test_priority_puts_severe_and_new_first():
    assert [d["rule_id"] for d in insights.priority_findings(_rows())] == ["A", "C", "B"]


def test_layout_graph_layers_and_impact():
    graph = {
        "nodes": [{"data": {"id": "pkg:app", "label": "app"}}] + [
            {"data": {"id": i, "label": i.split(".")[-1], "parent": "pkg:app", "path": p, "risk": 0.0}}
            for i, p in [("app.api", "app/api.py"), ("app.svc", "app/svc.py"), ("app.db", "app/db.py")]],
        "edges": [{"data": {"source": "app.api", "target": "app.svc", "weight": 1, "cycle": False}},
                  {"data": {"source": "app.svc", "target": "app.db", "weight": 2, "cycle": False}}],
    }
    out = insights.layout_graph(graph, [{"path": "app/db.py", "loc": 30}],
                                [make(file_path="app/db.py").to_dict()])
    by_id = {n["id"]: n for n in out["nodes"]}
    assert [by_id[i]["col"] for i in ("app.api", "app.svc", "app.db")] == [0, 1, 2]
    assert by_id["app.db"]["impact"] == ["app.api", "app.svc"]
    assert by_id["app.db"]["loc"] == 30 and by_id["app.db"]["issues"] == 1
    assert out["columns"] == 3 and out["rows"] == 1
    assert insights.layout_graph({"nodes": [], "edges": []}, [], [])["nodes"] == []


def test_findings_csv_has_header_and_rows():
    text = insights.findings_csv(_rows())
    assert text.splitlines()[0].startswith("嚴重度,規則,問題,檔案,行號")
    assert len(text.splitlines()) == 5
