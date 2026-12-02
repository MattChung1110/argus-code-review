from codereview.ai.providers import FakeProvider
from codereview.ai.reviewer import AIReviewer, verify_location

SRC = "def f(conn, uid):\n    try:\n        return conn.get(uid)\n    except Exception:\n        pass\n"


def _item(**kw):
    base = {"title": "吞掉例外", "category": "error-handling", "severity": "high",
            "line_start": 4, "line_end": 5, "evidence": "except Exception:",
            "message": "m", "risk": "r", "suggestion": "s", "cwe": "CWE-703", "confidence": 0.9}
    base.update(kw)
    return base


def test_verify_location():
    lines = SRC.splitlines()
    assert verify_location(_item(), lines)
    assert not verify_location(_item(line_start=40, line_end=41), lines)
    assert not verify_location(_item(evidence="os.system(cmd)"), lines)


def test_review_keeps_only_verified_and_flags_low_confidence():
    items = [_item(), _item(line_start=99, line_end=99), _item(evidence="不存在的程式"),
             _item(title="低信心", confidence=0.3, line_start=3, line_end=3, evidence="return conn.get(uid)")]
    reviewer = AIReviewer(FakeProvider(lambda user: {"findings": items}), cache=None)
    findings, usage = reviewer.review_file("m.py", SRC, [])
    assert [f.title for f in findings] == ["吞掉例外", "低信心"]
    assert findings[0].verified and not findings[1].verified
    assert findings[0].rule_id == "AI-error-handling" and findings[0].source == "ai"
    assert usage.input_tokens == 10


def test_review_uses_cache():
    provider = FakeProvider(lambda user: {"findings": [_item()]})

    class Cache(dict):
        def set(self, key, value):
            self[key] = value

    reviewer = AIReviewer(provider, cache=Cache())
    reviewer.review_file("m.py", SRC, [])
    findings, _ = reviewer.review_file("m.py", SRC, [])
    assert len(provider.calls) == 1 and len(findings) == 1


def test_secrets_are_masked_before_sending():
    provider = FakeProvider(lambda user: {"findings": []})
    AIReviewer(provider, cache=None).review_file("m.py", 'password = "hunter22"\n', [])
    assert "hunter22" not in provider.calls[0]


def test_empty_file_is_skipped():
    provider = FakeProvider(lambda user: {"findings": []})
    assert AIReviewer(provider).review_file("m.py", "", [])[0] == []
    assert provider.calls == []
