"""第 47 輪:和上次比、少做的檢查、給 AI 總結的資料、比較的結論、存檔資料的幾項,從檢測本身拆出來。"""
from __future__ import annotations

from types import SimpleNamespace


def _finding(rule: str, path: str = "a.py", severity: str = "high"):
    from codereview.models import Finding, Severity

    return Finding(rule_id=rule, source="rules", category="security", severity=Severity(severity), title=rule,
                   message="m", file_path=path, line_start=3, line_end=3)


def test_lost_checks_names_ai_and_skips_tests():
    from codereview.scan import _lost_checks

    before = {"ai": "ran", "ruff": "ran", "tests": "ran", "bandit": "skipped"}
    lost = _lost_checks(before, {"ruff": "ran", "tests": "skipped"})
    assert lost == ["AI 審查"] and _lost_checks({}, {}) == []


def test_compare_text_first_and_later():
    from codereview.scan import _compare_text

    gate = {"label": "通過"}
    assert _compare_text(None, None, 90.0, gate) == "這是第一次檢測,沒有可以比較的對象。健康分數 90,品質門檻:通過。"
    diff = SimpleNamespace(new=[1], persisting=[1, 2], reappeared=[], fixed=[1, 2, 3])
    assert _compare_text(diff, 7, 88.5, gate).startswith("和第 7 次檢測比:新增 1 個,還沒處理 2 個,復發 0 個,已修好 3 個。健康分數 88.5")


def test_summary_facts_orders_top_and_files():
    from codereview.scan import _summary_facts

    current = [_finding("A", "a.py", "low"), _finding("B", "b.py", "critical"), _finding("C", "b.py", "medium")]
    flows = [SimpleNamespace(tainted=True), SimpleNamespace(tainted=False)]
    facts = _summary_facts("shop", 70.0, None, current, {"result": "warn"}, 2, flows, None, {"a.py": 1.0, "b.py": 9.0})
    assert facts["previous_health"] == "無" and facts["total"] == 3 and facts["tainted"] == 1 and facts["diff"] is None
    assert facts["top"][0]["title"] == "B" and facts["files"][0] == {"path": "b.py", "score": 9.0, "count": 2}
    assert facts["counts"]["critical"] == 1 and facts["cycles"] == 2


def test_dataflow_project_has_and_ai_reviewed():
    from codereview.scan import (
        MAX_FLOWS,
        _ai_reviewed_list,
        _dataflow_rows,
        _project_has,
    )

    flow = SimpleNamespace(to_dict=lambda: {"path": "a.py"})
    previous = {"dataflow": [{"path": "a.py"}, {"path": "z.py"}], "aiReviewed": ["a.py", "z.py"]}
    assert _dataflow_rows([flow], previous, {"a.py"}, True) == [{"path": "a.py"}, {"path": "z.py"}]
    assert _dataflow_rows([flow], previous, {"a.py"}, False) == [{"path": "a.py"}]
    assert len(_dataflow_rows([flow] * (MAX_FLOWS + 5), {}, set(), False)) == MAX_FLOWS
    assert _project_has({"git", "web"}, True, False) == ["tables", "web"]
    assert _project_has({"web"}, False, True) == ["git", "web"]
    files = [SimpleNamespace(path="a.py"), SimpleNamespace(path="b.py")]
    assert _ai_reviewed_list({"a.py"}, {"b.py", "gone.py"}, files, previous, {"a.py", "b.py"}, True) == ["a.py", "b.py", "z.py"]
    assert _ai_reviewed_list(set(), set(), files, previous, set(), False) == []


def test_risk_map_counts_dependents_safely(monkeypatch):
    import networkx as nx

    from codereview import scan
    from codereview.scan import _risk_map

    monkeypatch.setattr(scan.reach_check, "risk", lambda rows, reach: rows)
    graph = nx.DiGraph([("app", "lib")])
    files = [SimpleNamespace(path="lib.py", language="python", loc=10), SimpleNamespace(path="web.js", language="javascript", loc=5),
             SimpleNamespace(path="orphan.py", language="python", loc=1)]
    by_path = {"lib.py": SimpleNamespace(module="lib"), "orphan.py": SimpleNamespace(module="orphan")}
    rows = _risk_map(files, {"lib.py": 4}, graph, by_path, {"changed": []}, {"lib.py"}, {"lib.py": 2.0},
                     [_finding("X", "lib.py")], {})
    assert [r["dependents"] for r in rows] == [1, 0, 0]
    assert rows[0]["changed"] is True and rows[0]["findings"] == 1 and rows[0]["complexity"] == 4
    assert rows[1]["python"] is False and rows[1]["changed"] is False
    assert _risk_map(files, {}, graph, by_path, None, {"lib.py"}, {}, [], {})[0]["changed"] is False


def test_compare_previous_carries_and_marks(monkeypatch):
    from codereview import scan
    from codereview.scan import _compare_previous, _Reporter

    carried = _finding("OLD")
    seen = {}

    def fake_compare(findings, rows, historic, **kw):
        seen.update(kw)
        return SimpleNamespace(carried=[carried])

    monkeypatch.setattr(scan, "compare", fake_compare)
    events = []
    diff = _compare_previous([], [], set(), {}, set(), {"ruff": "ran", "ai": "skipped"}, set(), [{"path": "x.py"}],
                             False, set(), False, {carried.fingerprint: {"mark": "accepted"}}, _Reporter(events.append, {}))
    assert diff.carried[0].mark == "accepted" and seen["not_run"] == {"ai"} and len(events) == 1
    assert seen["keep"]({"file_path": "x.py", "rule_id": "R"}) and not seen["keep"]({"file_path": "y.py", "rule_id": "R"})
    _compare_previous([], [], set(), {}, set(), {}, set(), [], False, set(), False, {}, _Reporter(None, {}))
    assert seen["keep"] is None


def test_audit_egress_only_when_files_sent():
    from codereview.scan import _audit_egress

    calls = []
    store = SimpleNamespace(audit=lambda *a, **k: calls.append((a, k)))
    _audit_egress(store, "root", 1, {"files": 0})
    egress = {"files": 2, "destination": "d", "model": "m", "bytes": 10, "masked": {}, "withheldTotal": 1}
    _audit_egress(store, "root", 1, egress)
    assert len(calls) == 1 and calls[0][0][0] == "ai_egress" and calls[0][1]["withheld"] == 1
