"""第 52 輪:資料流與資料庫整段、存檔資料裡帶條件的幾項、讀上一次的檢測等,從檢測本身拆出來;檢測本身降到 20 以下。"""
from __future__ import annotations

from types import SimpleNamespace

import pytest


def _finding(rule: str, path: str, severity: str = "high"):
    from codereview.models import Finding, Severity

    return Finding(rule_id=rule, source="rules", category="security", severity=Severity(severity), title=rule,
                   message="m", file_path=path, line_start=1, line_end=1)


def test_checked_root_and_mode(tmp_path):
    from codereview.scan import _checked_root

    assert _checked_root(str(tmp_path), "quick") == tmp_path.resolve()
    with pytest.raises(NotADirectoryError):
        _checked_root(tmp_path / "missing", "quick")
    with pytest.raises(ValueError):
        _checked_root(tmp_path, "nonsense")


def test_weighted_directories_and_streaks():
    from codereview.scan import _by_directory, _repeat_streaks, _weighted_by_file

    current = [_finding("A", "app/a.py", "critical"), _finding("B", "app/a.py", "low"), _finding("C", "main.py")]
    weighted = _weighted_by_file(current)
    assert weighted["app/a.py"] > weighted["main.py"] > 0 and weighted["none.py"] == 0
    assert _by_directory(current) == [{"path": "app", "count": 2}, {"path": "(根目錄)", "count": 1}]
    assert len(_by_directory([_finding("X", f"d{i}/x.py") for i in range(20)])) == 12
    assert _repeat_streaks({"a": 1, "b": 2, "c": 5}) == {"b": 2, "c": 5}


def test_verify_read_only_reports_both_ways(tmp_path):
    import hashlib

    from codereview.scan import _Reporter, _verify_read_only

    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    before = {"a.py": hashlib.sha256((tmp_path / "a.py").read_bytes()).hexdigest()}
    events = []
    assert _verify_read_only(tmp_path, before, _Reporter(events.append, {})) == []
    assert events[-1]["level"] == "info" and "完全相同" in events[-1]["text"]
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    assert _verify_read_only(tmp_path, before, _Reporter(events.append, {})) == ["a.py"]
    assert events[-1]["level"] == "warn" and "a.py" in events[-1]["text"]


def test_previous_scan_model_id_and_skip_text():
    from codereview.scan import _ai_skipped_text, _model_id, _previous_scan

    empty = SimpleNamespace(latest_scan_id=lambda root: None)
    assert _previous_scan(empty, "r") == (None, [], None)
    store = SimpleNamespace(latest_scan_id=lambda root: 3, findings_of=lambda i: [{"id": i}], scan_info=lambda i, **_: {"extra": {}})
    assert _previous_scan(store, "r") == (3, [{"id": 3}], {"extra": {}})
    assert _model_id(None) == "" and _model_id(SimpleNamespace(name="ollama", model="qwen")) == "ollama:qwen"
    assert _ai_skipped_text("quick").endswith("檢測不做 AI 審查。") and _ai_skipped_text("deep") == "沒有可用的 AI,跳過。"


def test_context_scope_limits_and_provenance():
    from codereview.scan import (
        MAX_FLOWS,
        ScanOptions,
        _limits,
        _provenance_settings,
        _scan_context,
        _scope_record,
    )

    context = _scan_context({"python": 3}, "quick", {"ruff": "ran"}, [], None, None, {"web", "git"}, {"tables": []},
                            {"available": True})
    assert context["first_scan"] and not context["ai_ready"] and context["has"] == ["git", "web"]
    scope = {"kind": "modules", "skipped": {"b.py", "a.py"}, "notes": ["n"]}
    record = _scope_record(scope, {"x.py"}, True)
    assert record == {"kind": "modules", "targets": 1, "limited": True, "skippedClean": 2,
                      "skippedList": ["a.py", "b.py"], "notes": ["n"]}
    flows = [object()] * (MAX_FLOWS + 3)
    limits = _limits({"a.py": []}, [], {}, flows)
    assert limits == {"symbolFiles": 1, "symbolFilesTotal": 0, "flows": MAX_FLOWS, "flowsTotal": MAX_FLOWS + 3}
    settings = _provenance_settings(ScanOptions(excludes=("dist",), cost_cap_usd=2.0), [{"rule": "R1"}])
    assert settings == {"excludes": ["dist"], "aiExcludes": [], "costCap": 2.0, "adversarial": settings["adversarial"],
                        "disabledRules": ["R1"]}


def test_tool_reuse_note_and_summary_provider():
    from codereview.scan import _Reporter, _summary_provider, _tool_reuse_note

    events = []
    _tool_reuse_note([], _Reporter(events.append, {}))
    _tool_reuse_note(["ruff", "bandit", "ruff"], _Reporter(events.append, {}))
    assert len(events) == 1 and "2 個檢查工具(bandit、ruff)" in events[0]["text"]
    ai = object()
    assert _summary_provider(ai, "deep", False) is ai
    assert _summary_provider(ai, "deep", True) is None and _summary_provider(ai, "quick", False) is None


def test_dataflow_and_database_is_keyword_only():
    import inspect

    from codereview import scan

    params = inspect.signature(scan._dataflow_and_database).parameters.values()
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params)
