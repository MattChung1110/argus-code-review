import json

from codereview.analyzers.bandit_adapter import parse_bandit
from codereview.analyzers.complexity import complexity_findings
from codereview.analyzers.ruff_adapter import parse_ruff, ruff_severity
from codereview.models import Severity


def test_parse_ruff(tmp_path):
    payload = json.dumps([{
        "code": "E722", "message": "Do not use bare `except`",
        "filename": str(tmp_path / "app" / "service.py"),
        "location": {"row": 7, "column": 5}, "end_location": {"row": 7, "column": 11},
    }])
    (f,) = parse_ruff(payload, tmp_path)
    assert f.rule_id == "E722" and f.file_path == "app/service.py"
    assert f.line_start == 7 and f.severity == Severity.MEDIUM and f.source == "ruff"


def test_ruff_severity_mapping():
    assert ruff_severity("F821") == Severity.CRITICAL
    assert ruff_severity("B006") == Severity.MEDIUM
    assert ruff_severity("F401") == Severity.LOW


def test_parse_bandit(tmp_path):
    payload = json.dumps({"results": [{
        "test_id": "B608", "test_name": "hardcoded_sql_expressions",
        "issue_severity": "MEDIUM", "issue_confidence": "LOW",
        "issue_text": "Possible SQL injection", "filename": "./app/db.py",
        "line_number": 6, "line_range": [6], "issue_cwe": {"id": 89},
    }]})
    (f,) = parse_bandit(payload, tmp_path)
    assert f.rule_id == "B608" and f.file_path == "app/db.py"
    assert f.cwe == "CWE-89" and f.severity == Severity.MEDIUM


def test_parse_tools_tolerate_missing_output(tmp_path):
    assert parse_ruff(None, tmp_path) == []
    assert parse_bandit("", tmp_path) == []


def test_complexity_flags_branchy_function():
    body = "\n".join(f"    if x == {i}:\n        return {i}" for i in range(25))
    src = f"def big(x):\n{body}\n    return -1\n\n\ndef small():\n    return 1\n"
    (f,) = complexity_findings("m.py", src)
    assert f.rule_id == "CPLX002" and f.line_start == 1 and f.severity == Severity.MEDIUM
