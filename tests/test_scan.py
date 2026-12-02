from codereview.ai.providers import FakeProvider
from codereview.scan import run_scan


def fake_runner(cmd, cwd):
    return "[]" if "ruff" in cmd else '{"results": []}'


def ai_handler(user):
    if "app/service.py" in user:
        return {"findings": [{
            "title": "例外被吞掉", "category": "error-handling", "severity": "high",
            "line_start": 7, "line_end": 8, "evidence": "except:", "message": "m",
            "risk": "r", "suggestion": "s", "cwe": "CWE-703", "confidence": 0.9,
        }]}
    return {"findings": []}


def _reviews(provider):
    return [c for c in provider.calls if c.startswith("檔案:")]


def test_run_scan_with_fakes(sample_project, store):
    provider = FakeProvider(ai_handler)
    stages = []
    first = run_scan(sample_project, store, provider=provider, runner=fake_runner,
                     progress=stages.append)

    assert first.diff is None and first.changed_files == []
    assert first.cycles == [["app.db", "app.service"]]
    rules = {f.rule_id for f in first.findings}
    assert {"ARCH001", "AI-error-handling"} <= rules
    ai = next(f for f in first.findings if f.source == "ai" and f.verified)
    assert ai.symbol == "app.service.count_users"
    assert stages[0] == "探索檔案"
    calls = len(_reviews(provider))

    second = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    assert len(_reviews(provider)) == calls                   # AI 快取命中,檔案不重送
    assert second.diff.summary() == {"new": 0, "persisting": len(second.findings),
                                     "reappeared": 0, "fixed": 0, "carried": 0}


def test_quick_mode_skips_ai(sample_project, store):
    provider = FakeProvider(ai_handler)
    run_scan(sample_project, store, mode="quick", provider=provider, runner=fake_runner)
    assert provider.calls == []


def test_marks_are_applied(sample_project, store):
    first = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    cycle = next(f for f in first.findings if f.rule_id == "ARCH001")
    store.set_mark(sample_project, cycle.fingerprint, "accepted_risk", "既有架構,下季重構")
    second = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    assert next(f for f in second.findings if f.rule_id == "ARCH001").mark == "accepted_risk"
