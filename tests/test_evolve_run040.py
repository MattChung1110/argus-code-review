"""第 40 輪:檢測本身再拆出「和上次比改了什麼」、壓力測試、AI 設計模擬資料、改過的行有沒有被執行到。"""
from __future__ import annotations

from pathlib import Path


def test_reusable_ai_needs_same_mode_model_and_complete_review():
    from codereview.scan import _reusable_ai

    extra = {"context": {"tools": {"ai": "ran"}, "mode": "standard"}, "aiModel": "claude:x", "aiReviewed": ["a.py", "b.py"]}
    rows = [{"file_path": "b.py", "rule_id": "AI-CAP"}]
    assert _reusable_ai(rows, extra, {"a.py", "b.py", "c.py"}, "standard", "claude:x") == {"a.py"}
    assert _reusable_ai(rows, extra, {"a.py"}, "deep", "claude:x") == set()
    assert _reusable_ai(rows, extra, {"a.py"}, "standard", "ollama:y") == set()


def test_risky_changes_without_previous_text_stay_empty(tmp_path: Path):
    from codereview.scan import _risky_changes

    changes = {"changed": ["a.py"], "added": [], "removed": []}
    before, risky = _risky_changes(tmp_path, changes, {"a.py": "x = 1\n"})
    assert before == {} and risky == {} and changes["compared"] == 0 and changes["riskyTotal"] == 0
    assert _risky_changes(tmp_path, None, {}) == ({}, {})


def test_changed_line_coverage_marks_unexercised_lines():
    from codereview.scan import _changed_line_coverage, _line_hashes

    class F:
        path = "a.py"

    old_text, new_text = "a = 1\nb = 2\n", "a = 1\nb = 3\nc = 4\n"
    changes = {"changed": ["a.py"], "added": [], "removed": []}
    previous = {"lineHashes": {"a.py": _line_hashes(old_text)}}
    hashes, touched, blind = _changed_line_coverage(changes, {"a.py"}, [F()], {"a.py": new_text}, previous, True,
                                                    {"covered": {"a.py": [2]}})
    assert touched == {"a.py": [2, 3]} and blind == {"a.py": [3]}
    assert changes["lines"]["changed"] == 2 and changes["lines"]["exercised"] == 1 and changes["lines"]["dynamic"] is True
