"""第 48 輪:規則引擎前半段剩下的幾段(ruff 與 bandit、長度、深入檢查、專案自己的測試、選用工具、SQL 資料表、
問題必須在專案裡),從檢測本身拆出來。"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace


def _finding(rule: str, path: str = "a.py"):
    from codereview.models import Finding, Severity

    return Finding(rule_id=rule, source="bandit", category="security", severity=Severity.LOW, title=rule,
                   message="m", file_path=path, line_start=1, line_end=1)


class _Ahead:
    def __init__(self):
        self.asked = []

    def result(self, name, fallback):
        self.asked.append(name)
        return fallback()


def test_python_linter_skips_without_python_and_drops_test_asserts():
    from codereview.scan import _python_linter

    ahead = _Ahead()
    run = lambda root, runner: [_finding("B101", "tests/test_a.py"), _finding("B101", "app.py"), _finding("B105")]
    assert _python_linter("bandit", run, Path("."), None, [], ahead) == ([], "skipped") and ahead.asked == []
    found, state = _python_linter("bandit", run, Path("."), None, ["a.py"], ahead)
    assert state == "ran" and [(f.rule_id, f.file_path) for f in found] == [("B101", "app.py"), ("B105", "a.py")]
    assert _python_linter("no_such_tool_xyz", run, Path("."), None, ["a.py"], ahead) == ([], "skipped")


def test_optional_tool_skips_when_asked_or_scoped():
    from codereview.scan import _optional_tool

    ahead = _Ahead()
    run = lambda root, runner: ([_finding("S1")], "ran")
    assert _optional_tool("semgrep", run, Path("."), None, ahead, {"semgrep"}, False) == ([], "skipped")
    assert _optional_tool("semgrep", run, Path("."), None, ahead, set(), True) == ([], "skipped")
    found, state = _optional_tool("semgrep", run, Path("."), None, ahead, set(), False)
    assert state == "ran" and len(found) == 1 and ahead.asked == ["semgrep"]


def test_project_tests_states(monkeypatch):
    from codereview import scan
    from codereview.scan import ScanOptions, _project_tests, _Reporter

    events = []
    report = _Reporter(events.append, {})
    files = [SimpleNamespace(path="tests/test_a.py")]
    assert _project_tests(Path("."), ScanOptions(), False, files, {}, 20, report)[1:] == (
        {"state": "off", "passed": 0, "failed": 0, "errors": 0, "seconds": 0.0, "failures": []}, "skipped")
    found, result, state = _project_tests(Path("."), ScanOptions(run_tests=True), True, files, {}, 20, report)
    assert result["state"] == "none" and state == "skipped" and events == []

    monkeypatch.setattr(scan.ci_checks, "run_project_tests", lambda root, sources, command, python: (
        [_finding("TEST001")], {"state": "failed", "passed": 3, "failed": 1, "errors": 0, "missing": ["requests"]}))
    found, result, state = _project_tests(Path("."), ScanOptions(run_tests=True), False, files, {}, 20, report)
    assert state == "ran" and len(found) == 1
    assert events[-1]["text"] == "專案的測試:1 個失敗,3 個通過。缺少套件:requests。" and events[-1]["level"] == "found"

    monkeypatch.setattr(scan.ci_checks, "run_project_tests", lambda root, sources, command, python: (
        [], {"state": "timeout", "passed": 0, "failed": 0, "errors": 0}))
    assert _project_tests(Path("."), ScanOptions(run_tests=True), False, files, {}, 20, report)[2] == "failed"
    assert events[-1]["text"] == "專案的測試:沒有在時限內跑完。"


def test_size_sql_tables_notes_and_in_project(tmp_path):
    from codereview.scan import (
        _in_project,
        _Reporter,
        _size_checks,
        _sql_tables,
        _table_notes,
    )

    parsed = [SimpleNamespace(path="a.py", error=None), SimpleNamespace(path="b.py", error="bad"),
              SimpleNamespace(path="c.js", error=None)]
    assert _size_checks(parsed, {"b.py", "c.js"}, {"b.py": "", "c.js": ""}) == []
    sql = SimpleNamespace(path="schema.sql", language="sql")
    tables = _sql_tables([sql, SimpleNamespace(path="a.py", language="python")],
                         {"schema.sql": "CREATE TABLE users (id INTEGER PRIMARY KEY, email TEXT);"})
    assert [t.name for t in tables] == ["users"]
    events = []
    _table_notes([{"name": "users", "columns": [1, 2], "path": "schema.sql", "hasPk": True},
                  {"name": "logs", "columns": [1], "path": "m.py", "hasPk": False}], _Reporter(events.append, {}))
    assert [e["level"] for e in events] == ["info", "found"] and events[1]["text"].endswith(",沒有主鍵")
    (tmp_path / "requirements.txt").write_text("flask\n", encoding="utf-8")
    kept = _in_project([_finding("A", "a.py"), _finding("B", "requirements.txt"), _finding("C", "../x.py"),
                        _finding("D", "gone.py"), _finding("E", "")], {"a.py": ""}, tmp_path)
    assert [f.rule_id for f in kept] == ["A", "B"]


def test_deep_pass_collects_routes():
    from codereview.scan import _deep_pass

    source = ('from flask import Flask\napp = Flask(__name__)\n\n\n'
              '@app.route("/admin/delete", methods=["POST"])\ndef delete_all():\n    return "x"\n')
    guarded = lambda label, path, empty, check, *args: check(*args)
    found, routes = _deep_pass(guarded, [SimpleNamespace(path="app.py")], {"app.py": source}, {})
    assert [(r["name"], r["mutating"], r["auth"]) for r in routes] == [("delete_all", True, False)]
    assert "AUTH002" in [f.rule_id for f in found]           # 會改資料的路由沒有身分檢查:由收集到的路由判斷
