"""補充檢查(長度、套件版本、JS/TS、ESLint、npm audit)與檢查項目總表。"""
import json

from factories import make

from codereview.analyzers import extra_checks
from codereview.checks import catalog
from codereview.discovery import discover
from codereview.models import Severity
from codereview.parsing.python_parser import parse_python


def test_long_function_and_large_file():
    body = "\n".join(f"    x{i} = {i}" for i in range(90))
    source = f"def long_one():\n{body}\n\n\ndef short():\n    return 1\n" + "\n" * 800
    parsed = parse_python("big.py", source)
    found = extra_checks.size_findings(parsed, len(source.splitlines()))
    assert [(f.rule_id, f.symbol) for f in found] == [("LEN001", "big.long_one"), ("LEN002", "big")]
    assert extra_checks.size_findings(parse_python("ok.py", "def f():\n    return 1\n"), 2) == []


def test_unpinned_requirements(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "flask==3.0.0\nrequests>=2\n# comment\nnumpy\n-r other.txt\npkg @ https://x/y.whl\n", encoding="utf-8")
    found = extra_checks.unpinned_requirements(tmp_path)
    assert [(f.rule_id, f.line_start, f.snippet) for f in found] == [("REQ001", 2, "requests>=2"), ("REQ001", 4, "numpy")]
    assert extra_checks.unpinned_requirements(tmp_path / "nowhere") == []


def test_javascript_basic_checks():
    source = ('const a = eval(input);\n// el.innerHTML = x  (comment)\nel.innerHTML = html;\n'
              'document.write(s);\nel.textContent = "safe";\n')
    found = extra_checks.javascript_findings("web/app.js", source)
    assert [(f.rule_id, f.line_start, f.severity) for f in found] == [
        ("JS001", 1, Severity.MEDIUM), ("JS002", 3, Severity.MEDIUM), ("JS003", 4, Severity.LOW)]


def test_eslint_and_npm_audit_parsers(tmp_path):
    eslint = json.dumps([{"filePath": str(tmp_path / "web" / "a.js"), "messages": [
        {"ruleId": "no-undef", "severity": 2, "message": "'x' is not defined.", "line": 3, "endLine": 3},
        {"ruleId": None, "severity": 1, "message": "Parsing error", "line": 1}]}])
    first, second = extra_checks.parse_eslint(eslint, tmp_path)
    assert (first.rule_id, first.file_path, first.severity) == ("ES-no-undef", "web/a.js", Severity.MEDIUM)
    assert second.rule_id == "ES-syntax" and second.severity == Severity.LOW
    audit = json.dumps({"vulnerabilities": {"lodash": {"severity": "high", "range": "<4.17.21", "fixAvailable": True}}})
    (npm,) = extra_checks.parse_npm_audit(audit)
    assert npm.rule_id == "NPM-lodash" and npm.severity == Severity.HIGH and "npm audit fix" in npm.suggestion
    assert extra_checks.parse_eslint("oops", tmp_path) == [] and extra_checks.parse_npm_audit(None) == []


def test_discover_respects_project_excludes(tmp_path):
    for name in ("app/a.py", "tests/t.py", "src/generated/g.py", "src/real/r.py", "pkg/tests/x.py"):
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")
    assert len(discover(tmp_path)) == 5
    kept = [f.path for f in discover(tmp_path, ("tests", "src/generated"))]
    assert kept == ["app/a.py", "src/real/r.py"]


def test_catalog_assigns_each_finding_to_the_most_specific_check():
    ids = [c.id for c in catalog.CATALOG]
    assert len(ids) == len(set(ids)) and len(ids) >= 60
    rows = [make(rule_id="BLE001", source="ruff").to_dict(), make(rule_id="B006", source="ruff").to_dict(),
            make(rule_id="B608", source="bandit").to_dict(), make(rule_id="B999", source="bandit").to_dict(),
            make(rule_id="F401", source="ruff").to_dict(), make(rule_id="F632", source="ruff").to_dict(),
            make(rule_id="AI-logic", source="ai").to_dict(), make(rule_id="UNKNOWN", source="x").to_dict()]
    assert [catalog.check_for(r) for r in rows] == [
        "blind-except", "bugbear", "sqli", "bandit-other", "unused", "pyflakes", "ai-logic", ""]
    context = {"languages": ["python"], "mode": "standard", "has": [],
               "tools": {"ruff": "ran", "bandit": "ran", "ai": "ran", "semgrep": "skipped", "gitleaks": "failed"}}
    by_id = {r["id"]: r for r in catalog.evaluate(context, rows)}
    assert by_id["blind-except"]["count"] == 1 and by_id["bugbear"]["count"] == 1 and by_id["sqli"]["state"] == "found"
    assert by_id["semgrep"]["state"] == "notrun" and "pip install semgrep" in by_id["semgrep"]["reason"]
    assert by_id["gitleaks"]["state"] == "failed"
    assert by_id["js-eval"]["state"] == "na" and "JavaScript" in by_id["js-eval"]["reason"]
    assert by_id["ai-adversary"]["state"] == "notrun" and "深度檢測才會執行" in by_id["ai-adversary"]["reason"]
    assert by_id["pip-audit"]["state"] == "na" and "requirements.txt" in by_id["pip-audit"]["reason"]
    assert by_id["syntax"]["state"] == "clean"


def test_catalog_forecast_before_a_scan():
    plan = catalog.evaluate({"languages": ["python", "javascript"], "mode": "quick", "has": ["requirements"],
                             "unavailable": {"eslint": "沒有安裝 ESLint。", "semgrep": ""}, "ai_ready": False})
    by_id = {r["id"]: r for r in plan}
    assert by_id["syntax"]["state"] == "planned" and by_id["js-html"]["state"] == "planned"
    assert by_id["eslint"]["state"] == "notrun" and by_id["eslint"]["reason"] == "沒有安裝 ESLint。"
    assert by_id["ai-logic"]["state"] == "notrun" and by_id["npm-audit"]["state"] == "na"
    summary = catalog.summarize(plan)
    assert summary["total"] == len(catalog.CATALOG) == summary["ran"] + summary["na"] + summary["notrun"]
