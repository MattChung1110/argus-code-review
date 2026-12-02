"""第 2、3 階段的分析:多語言、密碼掃描、污點分析、資料庫結構、門檻、模糊比對、git、外部工具。"""
import json
import shutil

import pytest
from factories import FIXTURES, make

from codereview import gitinfo
from codereview.ai import extras
from codereview.ai.providers import FakeProvider
from codereview.analyzers import external
from codereview.analyzers.secrets import secret_findings
from codereview.dataflow import taint
from codereview.dbschema import extract as dbschema
from codereview.findings.diff import DiffResult, compare
from codereview.findings.gate import evaluate
from codereview.models import Severity
from codereview.parsing.generic_parser import parse_generic_files
from codereview.scan import ScanOptions, run_scan


def offline_runner(cmd, cwd):
    """不碰網路也不需要 git:Ruff 與 Bandit 回空結果,其他工具當成沒有輸出。"""
    if "ruff" in cmd:
        return "[]"
    if "bandit" in cmd:
        return '{"results": []}'
    return None


@pytest.fixture
def demo(tmp_path):
    destination = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", destination)
    return destination


def test_generic_parser_resolves_imports_per_language():
    parsed = {p.module: p for p in parse_generic_files([
        ("web/app.js", "javascript", 'import { a } from "./util.js";\nconst b = require("./lib/x");'),
        ("web/util.js", "javascript", "export const a = 1;"),
        ("web/lib/x/index.ts", "typescript", "export default 1;"),
        ("src/a/Order.java", "java", "package a;\nimport b.Repo;\nimport c.*;\nclass Order {}"),
        ("src/b/Repo.java", "java", "package b;\nclass Repo {}"),
        ("src/c/Util.java", "java", "package c;\nclass Util {}"),
        ("svc/Api.cs", "csharp", "using Shop.Data;\nnamespace Shop.Api { }"),
        ("svc/Db.cs", "csharp", "namespace Shop.Data { }"),
        ("cmd/main.go", "go", 'package main\nimport (\n  "fmt"\n  "example.com/shop/internal/store"\n)'),
        ("internal/store/store.go", "go", "package store"),
    ])}
    assert parsed["web.app"].imports == ["web.lib.x.index", "web.util"]
    assert parsed["src.a.Order"].imports == ["src.b.Repo", "src.c.Util"]
    assert parsed["svc.Api"].imports == ["svc.Db"]
    assert parsed["cmd.main"].imports == ["internal.store.store"]


def test_secret_scan_masks_values_and_skips_placeholders():
    text = 'ADMIN_PASSWORD = "S3cretPassw0rd!"\napi_key = "your_api_key"\nurl = "postgres://app:hunter22@db.local/x"\n'
    found = secret_findings("config.py", text)
    assert [(f.rule_id, f.line_start) for f in found] == [("SEC001", 1), ("SEC005", 3)]
    assert all("S3cret" not in f.snippet and "hunter22" not in f.snippet for f in found)
    assert found[0].cwe == "CWE-798"


def test_taint_finds_unvalidated_paths_and_respects_sanitizers():
    source = (FIXTURES / "demo_shop" / "shop" / "api.py").read_text(encoding="utf-8")
    flows, findings = taint.analyze_python("shop/api.py", source, "shop.api")
    assert {(f.rule_id, f.symbol) for f in findings} == {
        ("TAINT-SQL", "shop.api.list_orders"), ("TAINT-PATH", "shop.api.export"),
        ("TAINT-CMD", "shop.api.ping")}
    by_symbol = {fl.symbol: fl for fl in flows}
    assert by_symbol["shop.api.ping"].tainted
    assert not by_symbol["shop.api.show_user"].tainted and by_symbol["shop.api.show_user"].validated
    assert any(i["kind"] == "http" and i["tainted"] for i in by_symbol["shop.api.list_orders"].inputs)
    safe = 'def f(conn):\n    name = input()\n    conn.execute("SELECT 1 WHERE n = ?", (name,))\n'
    assert taint.analyze_python("m.py", safe, "m")[1] == []


def test_database_schema_from_sql_and_orm_with_checks():
    root = FIXTURES / "demo_shop"
    tables = dbschema.parse_sql("schema.sql", (root / "schema.sql").read_text(encoding="utf-8"))
    usages, findings = [], []
    for name in ("models.py", "repo.py"):
        orm, used, found = dbschema.analyze_python(
            f"shop/{name}", (root / "shop" / name).read_text(encoding="utf-8"), f"shop.{name[:-3]}")
        tables += orm
        usages += used
        findings += found
    schema, schema_findings = dbschema.build_schema(tables, usages)
    by_name = {t["name"]: t for t in schema["tables"]}
    assert set(by_name) == {"users", "orders", "audit_log", "products", "suppliers"}
    assert not by_name["audit_log"]["hasPk"] and by_name["audit_log"]["writers"] == ["shop.repo.log"]
    assert next(c for c in by_name["orders"]["columns"] if c["name"] == "user_id")["fk"] == "users.id"
    assert next(c for c in by_name["users"]["columns"] if c["name"] == "name")["indexed"]
    assert {"from": "orders", "to": "users", "column": "user_id"} in schema["relations"]
    rules = sorted(f.rule_id for f in findings + schema_findings)
    assert rules == ["DB001", "DB002", "DB002", "DB003", "DB004", "DB005"]


def test_quality_gate_levels():
    assert evaluate([make(severity=Severity.CRITICAL)], None, 50, None)["result"] == "fail"
    assert evaluate([make(severity=Severity.LOW)], None, 90, None)["result"] == "pass"
    high = make(severity=Severity.HIGH, rule_id="N")
    assert evaluate([high], DiffResult(new=[high]), 80, 81)["result"] == "warn"
    quiet = evaluate([high], DiffResult(persisting=[high]), 80, 90)
    assert quiet["result"] == "warn" and "下降" in quiet["reasons"][0]["text"]
    critical = make(severity=Severity.CRITICAL, rule_id="C")
    assert evaluate([critical], DiffResult(reappeared=[critical]), 80, 80)["label"] == "失敗"


def test_compare_treats_slightly_moved_ai_finding_as_persisting():
    old = make(rule_id="AI-logic", source="ai", category="logic",
               snippet="if total > limit:\n    charge(total)\n    notify(user)")
    moved = make(rule_id="AI-logic", source="ai", category="logic",
                 snippet="if total > limit:\n    charge(total)\n    notify(user)\n    audit(user)")
    other = make(rule_id="AI-logic", source="ai", category="logic", snippet="return cache[key]")
    result = compare([moved, other], [old.to_dict()], set())
    assert result.summary() == {"new": 1, "persisting": 1, "reappeared": 0, "fixed": 0, "carried": 0}


def test_external_tool_parsers(tmp_path):
    semgrep = json.dumps({"results": [{
        "check_id": "python.lang.security.audit.eval-detected", "path": "app/x.py",
        "start": {"line": 3}, "end": {"line": 4},
        "extra": {"message": "Detected eval. Avoid it.", "severity": "ERROR",
                  "metadata": {"cwe": ["CWE-95: Eval Injection"], "category": "security"}}}]})
    (f,) = external.parse_semgrep(semgrep, tmp_path)
    assert (f.rule_id, f.severity, f.cwe, f.file_path, f.line_end) == (
        "SG-eval-detected", Severity.HIGH, "CWE-95", "app/x.py", 4)
    gitleaks = json.dumps([{"RuleID": "aws-access-token", "Description": "AWS", "File": "c.py", "StartLine": 2}])
    (g,) = external.parse_gitleaks(gitleaks, tmp_path)
    assert g.rule_id == "GL-aws-access-token" and g.snippet == "<REDACTED>"
    audit = json.dumps({"dependencies": [{"name": "flask", "version": "0.5", "vulns": [
        {"id": "PYSEC-1", "fix_versions": ["1.0"], "description": "bad"}]}]})
    (d,) = external.parse_pip_audit(audit, "requirements.txt")
    assert d.rule_id == "DEP-PYSEC-1" and "1.0" in d.suggestion
    assert external.parse_semgrep("not json", tmp_path) == [] and external.parse_gitleaks(None, tmp_path) == []


def test_git_history_and_hotspots(tmp_path):
    def runner(cmd, cwd):
        if "--is-inside-work-tree" in cmd:
            return "true\n"
        if "--show-prefix" in cmd:
            return "svc/\n"
        if "--since=90.days" in cmd:
            return "svc/a.py\n\nsvc/a.py\nother/b.py\n"
        return "@@May\nsvc/a.py\n\n@@Ken\nsvc/a.py\nsvc/c.py\n"

    history = gitinfo.read_history(tmp_path, runner)
    assert history == {"available": True, "churn": {"a.py": 2}, "authors": {"a.py": "May", "c.py": "Ken"}}
    assert gitinfo.read_history(tmp_path, lambda cmd, cwd: None)["available"] is False
    rows = gitinfo.hotspots([
        {"path": "a.py", "loc": 100, "complexity": 20, "churn": 4, "weighted": 10.0, "author": "May"},
        {"path": "b.py", "loc": 100, "complexity": 5, "churn": 1, "weighted": 10.0},
        {"path": "c.py", "loc": 100, "complexity": 9, "churn": 9, "weighted": 0.0}])
    assert [r["path"] for r in rows] == ["a.py", "b.py"] and rows[0]["ratio"] == 1.0


def test_full_scan_of_demo_project_fills_every_section(demo, store):
    result = run_scan(demo, store, mode="quick", runner=offline_runner)
    rules = {f.rule_id for f in result.findings}
    assert {"TAINT-SQL", "TAINT-CMD", "TAINT-PATH", "SEC001", "SEC002", "DB001", "DB003", "DB005",
            "ARCH001"} <= rules
    extra = store.scan_info(result.scan_id)["extra"]
    assert extra["gate"]["result"] == "fail" and result.gate == extra["gate"]
    assert extra["tools"]["secrets"] == "ran" and extra["tools"]["ai"] == "skipped"
    assert extra["tools"]["git"] == "skipped" and extra["tools"]["pip-audit"] == "skipped"
    assert extra["languages"] == {"sql": 1, "python": 6, "javascript": 2}
    assert len(extra["schema"]["tables"]) == 5 and extra["dataflow"][0]["tainted"]
    assert extra["summary"]["by_ai"] is False and "健康分數" in extra["summary"]["summary"]
    assert extra["hotspots"] and extra["directories"][0]["path"] == "shop"
    assert result.changed_files == []
    graph_ids = {n["data"]["id"] for n in store.scan_info(result.scan_id)["graph"]["nodes"]}
    assert {"web.app", "web.util", "shop.api"} <= graph_ids

    for _ in range(2):
        again = run_scan(demo, store, mode="quick", runner=offline_runner)
    extra = store.scan_info(again.scan_id)["extra"]
    assert extra["stale"] and extra["stale"][0]["streak"] == 3            # 連續三次都沒處理
    assert extra["gate"]["result"] == "warn" and "還有 3 個嚴重問題" in extra["gate"]["reasons"][0]["text"]
    assert extra["archDiff"]["addedModules"] == []


def test_deep_scan_uses_context_learning_adversary_and_cost_cap(demo, store):
    first = run_scan(demo, store, mode="quick", runner=offline_runner)
    cycle = next(f for f in first.findings if f.rule_id == "ARCH001")
    store.set_mark(demo, cycle.fingerprint, "false_positive", "啟動時才匯入,不會出錯")

    def handler(user):
        if user.startswith("檔案:shop/service.py") and "被提出的問題" not in user:
            return {"findings": [{
                "title": "例外被吞掉", "category": "error-handling", "severity": "high",
                "line_start": 18, "line_end": 19, "evidence": "except Exception:", "message": "m",
                "risk": "r", "suggestion": "s", "cwe": "CWE-703", "confidence": 0.9}]}
        if "被提出的問題" in user and "shop/service.py" in user:
            return {"verdicts": [{"index": 0, "verdict": "refuted", "reason": "呼叫端已處理 None"}]}
        if "被提出的問題" in user:
            return {"verdicts": []}
        if "專案:" in user and "健康分數" in user:                    # 第 15 代起檢測結果放在標記之間
            return {"summary": "狀況不佳。", "priorities": ["先修 shop/api.py 的注入"], "diff_note": "多了一個問題。"}
        return {"findings": []}

    provider = FakeProvider(handler)
    result = run_scan(demo, store, mode="deep", provider=provider, runner=offline_runner)
    reviews = [c for c in provider.calls if c.startswith("檔案:") and "被提出的問題" not in c]
    service_review = next(c for c in reviews if c.startswith("檔案:shop/service.py"))
    assert "啟動時才匯入,不會出錯" in service_review                      # 誤報理由成為反例
    assert "匯入 shop.api" in service_review and "被匯入 shop.api" in service_review
    assert any(c.startswith("檔案:web/app.js") for c in reviews)          # JS 也送 AI
    ai = next(f for f in result.findings if f.source == "ai")
    assert not ai.verified and "呼叫端已處理 None" in ai.message           # 被反方推翻 → 待確認
    assert result.extra["summary"] == {"summary": "狀況不佳。", "priorities": ["先修 shop/api.py 的注入"],
                                       "diff_note": "多了一個問題。", "by_ai": True}

    class Pricey(FakeProvider):
        def complete_json(self, system, user, schema):
            data, usage = super().complete_json(system, user, schema)
            usage.cost_usd = 0.4
            return data, usage

    pricey = Pricey(lambda user: {"findings": []})
    store.ai_cache.get = lambda key: None                                   # 這次不用快取
    capped = run_scan(demo, store, mode="standard", provider=pricey, runner=offline_runner,
                      options=ScanOptions(cost_cap_usd=1.0))
    assert capped.extra["costCapped"] and any(f.rule_id == "AI-CAP" for f in capped.findings)
    assert len(pricey.calls) == 3 and capped.extra["summary"]["by_ai"] is False


def test_question_answering_uses_scan_context():
    rows = [make(file_path="shop/api.py", line_start=16, title="SQL 注入").to_dict()]
    nodes = [{"id": "shop.api", "path": "shop/api.py", "loc": 40, "dependsOn": ["shop.repo"]}]
    tables = [{"name": "orders", "columns": [{"name": "id"}], "readers": ["shop.api.list_orders"], "writers": []}]
    context = extras.build_qa_context(rows, nodes, tables)
    assert "shop/api.py:16" in context and "shop.repo" in context and "orders | id" in context
    provider = FakeProvider(lambda user: {"answer": "list_orders 有注入風險。", "references": [
        {"file": "shop/api.py", "line": 16, "note": "字串組 SQL"}]})
    answer, usage = extras.answer_question(provider, "哪裡有 SQL 注入?", context)
    assert answer["references"][0]["line"] == 16 and "哪裡有 SQL 注入?" in provider.calls[0]
    assert usage.input_tokens == 10
