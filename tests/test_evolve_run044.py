"""第 44 輪:比較差異的段落拆出來(門檻的提醒、第幾次出現、修好要多久、久未處理)。"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


class _File:
    def __init__(self, path: str):
        self.path = path


def _gate() -> dict:
    return {"result": "pass", "label": "通過", "policyText": "", "reasons": [{"level": "pass", "text": "沒有問題"}]}


def test_gate_warnings_downgrade_pass_and_explain():
    from codereview.scan import _gate_warnings, _Reporter

    events = []
    gate = _gate()
    _gate_warnings(gate, [{"path": "a.py"}], True, {"c.py"}, {"a.py", "b.py"}, True, [_File(p) for p in ("a.py", "b.py", "c.py")],
                   {"unscanned": ["big.min.js"]}, {"excludedReview": 2}, _Reporter(events.append, {}))
    levels = [r["level"] for r in gate["reasons"]]
    assert gate["result"] == "warn" and "pass" not in levels and levels.count("warn") == 3 and "info" in levels
    assert "2 個「需要人看」" in gate["policyText"] and len(events) == 3


def test_gate_stays_pass_without_reasons():
    from codereview.scan import _gate_warnings, _Reporter

    gate = _gate()
    _gate_warnings(gate, [], False, set(), set(), False, [], None, {"excludedReview": 0}, _Reporter(None, {}))
    assert gate == _gate()


def test_mttr_and_stale():
    from codereview.models import Finding, Severity
    from codereview.scan import STALE_AFTER, _mttr_days, _stale

    started = datetime(2026, 12, 10, tzinfo=timezone.utc)

    class Diff:
        fixed = [{"fingerprint": "fp1"}]

    history = [(2, started - timedelta(days=1), {"fp1"}), (1, started - timedelta(days=4), {"fp1"})]
    assert _mttr_days(Diff(), history, started) == 4.0 and _mttr_days(None, history, started) is None
    finding = Finding(rule_id="B608", source="bandit", category="security", severity=Severity.HIGH, title="t", message="m",
                      file_path="a.py", line_start=1, line_end=1)
    low = Finding(rule_id="X", source="ruff", category="bug", severity=Severity.LOW, title="t", message="m",
                  file_path="a.py", line_start=2, line_end=2)
    stale = _stale([finding, low], {finding.fingerprint: STALE_AFTER, low.fingerprint: 99})
    assert [s["fingerprint"] for s in stale] == [finding.fingerprint]
