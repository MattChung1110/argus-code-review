"""「已修好」的認定:程式沒有改,就不能說問題修好了。

起因:同一份程式檢測兩次,第二次顯示「修好 57 個、新增 60 個」。原因是 AI 每次的用字與行範圍不一定相同,
舊的比對只看指紋,AI 這次沒有用同樣的說法,就被當成修好。
"""
from factories import make

from codereview.ai.providers import FakeProvider
from codereview.findings.diff import compare
from codereview.scan import run_scan


def fake_runner(cmd, cwd):
    return "[]" if "ruff" in cmd else '{"results": []}'


def _item(title, start, end, evidence="except:"):
    return {"title": title, "category": "error-handling", "severity": "high", "line_start": start, "line_end": end,
            "evidence": evidence, "message": "m", "risk": "r", "suggestion": "s", "cwe": "CWE-703", "confidence": 0.9}


class Moody:
    """每次問都給不一樣答案的 AI:第一次說 A,之後說 B(不同的行、不同的說法)。"""

    def __init__(self):
        self.round = 0

    def __call__(self, user):
        if "app/service.py" not in user or not user.startswith("檔案:"):
            return {"findings": []}
        self.round += 1
        return {"findings": [_item("例外被吞掉", 7, 8) if self.round == 1 else _item("回傳值沒有檢查", 5, 6, "try:")]}


def _reviews(provider):
    return [c for c in provider.calls if c.startswith("檔案:")]


def test_unchanged_project_scanned_twice_reports_nothing_fixed_and_nothing_new(sample_project, store):
    provider = FakeProvider(Moody())
    first = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    calls = len(_reviews(provider))
    store.ai_cache.get = lambda key: None                     # 就算 AI 快取完全失效,結果也要一樣
    second = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    assert len(_reviews(provider)) == calls                   # 檔案沒改:沿用上次的 AI 結果,沒有重問
    summary = second.diff.summary()
    assert (summary["new"], summary["fixed"], summary["reappeared"]) == (0, 0, 0)
    assert sorted(f.fingerprint for f in second.findings) == sorted(f.fingerprint for f in first.findings)
    assert second.health == first.health and second.extra["reusedAi"] == second.extra["unchangedFiles"] > 0


def test_only_the_changed_file_is_sent_to_ai_again(sample_project, store):
    provider = FakeProvider(Moody())
    run_scan(sample_project, store, provider=provider, runner=fake_runner)
    before = len(_reviews(provider))
    db = sample_project / "app" / "db.py"
    db.write_text(db.read_text(encoding="utf-8") + "\n\nEXTRA = 1\n", encoding="utf-8")
    second = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    again = sorted(call.split(chr(10), 1)[0] for call in _reviews(provider)[before:])
    # db.py changed; service.py imports it, so it is looked at again too (and nothing else)
    assert [line.split(':', 1)[1] if ':' in line else line.split(chr(0xFF1A), 1)[1] for line in again] == ['app/db.py', 'app/service.py']
    assert second.diff.summary()["fixed"] == 0


def test_quick_scan_after_standard_keeps_the_ai_findings(sample_project, store):
    """上次標準檢測 AI 找到的問題,這次用快速檢測(不做 AI):沒有檢查不等於修好。"""
    provider = FakeProvider(Moody())
    first = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    ai = [f for f in first.findings if f.source == "ai"]
    assert ai
    second = run_scan(sample_project, store, mode="quick", provider=provider, runner=fake_runner)
    summary = second.diff.summary()
    assert summary["fixed"] == 0 and summary["carried"] == len(ai)
    carried = [f for f in second.findings if f.source == "ai"]
    assert [f.fingerprint for f in carried] == [f.fingerprint for f in ai] and carried[0].status == "persisting"


def test_really_fixing_the_code_is_reported_as_fixed(sample_project, store):
    provider = FakeProvider(lambda user: {"findings": [_item("例外被吞掉", 7, 8)]}
                            if user.startswith("檔案:app/service.py") else {"findings": []})
    first = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    target = next(f for f in first.findings if f.source == "ai")
    service = sample_project / "app" / "service.py"
    lines = service.read_text(encoding="utf-8").splitlines()
    lines[6:8] = ["    except OSError as exc:", "        raise RuntimeError('count failed') from exc"]
    service.write_text("\n".join(lines) + "\n", encoding="utf-8")
    provider.handler = lambda user: {"findings": []}
    second = run_scan(sample_project, store, provider=provider, runner=fake_runner)
    assert target.fingerprint in {d["fingerprint"] for d in second.diff.fixed}
    assert target.fingerprint not in {f.fingerprint for f in second.findings}


# ---- 比對規則本身 ----
SOURCE = "def f(x):\n    try:\n        return g(x)\n    except Exception:\n        pass\n"


def _old(**kw):
    base = {"rule_id": "AI-error-handling", "source": "ai", "category": "error-handling", "file_path": "m.py",
            "line_start": 4, "line_end": 5, "snippet": "    except Exception:\n        pass"}
    base.update(kw)
    return make(**base).to_dict()


def test_ai_finding_not_repeated_but_code_still_there_is_carried():
    result = compare([], [_old()], set(), sources={"m.py": SOURCE}, unchanged=set(), ai_reviewed=set())
    assert result.fixed == [] and [f.rule_id for f in result.carried] == ["AI-error-handling"]
    assert result.summary() == {"new": 0, "persisting": 1, "reappeared": 0, "fixed": 0, "carried": 1}


def test_code_removed_or_file_deleted_is_fixed():
    gone = compare([], [_old()], set(), sources={"m.py": "def f(x):\n    return g(x)\n"})
    assert len(gone.fixed) == 1 and gone.carried == []
    deleted = compare([], [_old()], set(), sources={})
    assert len(deleted.fixed) == 1


def test_ai_rewording_the_same_spot_is_one_issue_not_fixed_plus_new():
    reworded = make(rule_id="AI-reliability", source="ai", category="error-handling", file_path="m.py",
                    title="換了說法", line_start=3, line_end=5, snippet="        return g(x)\n    except Exception:\n        pass")
    result = compare([reworded], [_old()], set(), sources={"m.py": SOURCE})
    assert result.summary() == {"new": 0, "persisting": 1, "reappeared": 0, "fixed": 0, "carried": 0}


def test_changed_file_re_reviewed_by_ai_without_the_issue_is_fixed():
    edited = SOURCE + "\nX = 1\n"
    result = compare([], [_old()], set(), sources={"m.py": edited}, unchanged=set(), ai_reviewed={"m.py"})
    assert len(result.fixed) == 1 and result.carried == []


def test_rule_tool_that_did_not_run_cannot_mark_things_fixed():
    old = _old(rule_id="B110", source="bandit", category="security")
    skipped = compare([], [old], set(), sources={"m.py": SOURCE}, not_run={"bandit"})
    assert skipped.fixed == [] and len(skipped.carried) == 1
    ran = compare([], [old], set(), sources={"m.py": SOURCE}, not_run=set())
    assert len(ran.fixed) == 1                                # 工具有跑、結果固定、不再回報:算修好
