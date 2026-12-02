"""第 45 輪:AI 審查的段落拆出來(反例、同時送幾個、每個檔案結果的整理、沿用上次的結果)。"""
from __future__ import annotations


def _finding(rule: str, source: str, path: str = "a.py", verified: bool = True):
    from codereview.models import Finding, Severity

    return Finding(rule_id=rule, source=source, category="security", severity=Severity.HIGH, title=rule,
                   message="m", file_path=path, line_start=3, line_end=3, verified=verified)


def test_counterexamples_only_false_positives():
    from codereview.scan import _counterexamples

    rows = [{"title": "循環依賴", "file_path": "a.py", "fingerprint": "f1"},
            {"title": "注入", "file_path": "b.py", "fingerprint": "f2"}]
    marks = {"f1": {"mark": "false_positive", "reason": "啟動時才匯入"}, "f2": {"mark": "accepted", "reason": "x"}}
    assert _counterexamples(rows, marks) == ["循環依賴(a.py):啟動時才匯入"]
    assert _counterexamples(rows, {}) == []


def test_ai_parallel_defaults_and_notes(monkeypatch):
    from codereview import scan
    from codereview.scan import ScanOptions, _ai_parallel, _Reporter

    events = []
    assert _ai_parallel(ScanOptions(), _Reporter(events.append, {})) == 1 and events == []
    monkeypatch.setattr(scan.memory, "safe_workers", lambda wanted, each: 2)
    assert _ai_parallel(ScanOptions(ai_parallel=4), _Reporter(events.append, {})) == 2
    assert len(events) == 2 and "記憶體不夠" in events[0]["text"]


def test_previous_ai_findings_keeps_only_that_files_ai_rows():
    from codereview.scan import _previous_ai_findings

    rows = [_finding("AI-ERR1", "ai").to_dict(), _finding("AI-ERR2", "ai", "b.py").to_dict(), _finding("B608", "bandit").to_dict()]
    kept = _previous_ai_findings(rows, "a.py")
    assert [f.rule_id for f in kept] == ["AI-ERR1"]


def test_ai_outcome_failure_refuted_and_injected():
    from codereview.scan import _ai_outcome, _Reporter

    events = []
    found, real = _ai_outcome({"error": TimeoutError("慢")}, "a.py", False, _Reporter(events.append, {}))
    assert real == 0 and found[0].rule_id == "AI-FAIL" and events[-1]["level"] == "warn"

    ai, rule = _finding("AI-SEC1", "ai"), _finding("B608", "bandit")
    kept = _finding("AI-ERR1", "ai")
    events.clear()
    found, real = _ai_outcome({"findings": [ai, kept], "suspects": [ai, rule], "refuted": {0: "呼叫端已處理", 1: "看起來安全"}},
                              "a.py", True, _Reporter(events.append, {}))
    assert found == [ai, kept] and real == 1
    assert ai.verified is False and "反方審查認為" in ai.message
    assert rule.verified is True and "規則引擎的結論照樣計入" in rule.message
    assert [e["level"] for e in events] == ["info", "found", "warn"]
