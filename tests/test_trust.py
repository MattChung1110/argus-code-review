"""讓結果可以被信任的機制(docs/trust/01-規劃 的驗收條件)。

每一個測試對應一個「員工會拿來挑戰這套工具的問題」:你憑什麼說通過?你漏了什麼?我的程式碼被送去哪裡?
誰把這個問題標成誤報的?紀錄有沒有被改過?
"""
import os
import sqlite3

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from codereview.ai.providers import FakeProvider, OllamaProvider  # noqa: E402
from codereview.ai.redact import mask_sensitive  # noqa: E402
from codereview.desktop.settings import PolicyBlocked, Settings  # noqa: E402
from codereview.findings import gate  # noqa: E402
from codereview.scan import ScanOptions, run_scan  # noqa: E402
from codereview.trust import benchmark, coverage, feedback, selfcheck, tiers  # noqa: E402


def fake_runner(cmd, cwd):
    return "[]" if "ruff" in cmd else '{"results": []}'


def quiet(user):
    return {"findings": []}


# ---------- 1. 工具會檢查自己 ----------
def test_self_check_passes_on_a_healthy_install():
    result = selfcheck.run()
    assert result["ok"] and result["passed"] == result["total"] >= 5


def test_broken_engine_is_noticed_and_the_gate_cannot_say_pass(sample_project, store, monkeypatch):
    healthy = selfcheck.run
    monkeypatch.setattr(selfcheck, "run", lambda: healthy(broken={"secrets", "taint"}))
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    assert not result.extra["selfCheck"]["ok"]
    assert result.gate["result"] != "pass"
    assert any("自我檢查" in reason["text"] for reason in result.gate["reasons"])


# ---------- 2. 每個問題都說明把握有多大、憑什麼 ----------
def _finding(fingerprint, source, rule, line=10, category="security", **more):
    return {"fingerprint": fingerprint, "source": source, "rule_id": rule, "file_path": "a.py", "line_start": line,
            "line_end": line, "category": category, "verified": True, "confidence": 1.0, **more}


def test_tiers_follow_the_kind_of_evidence_not_the_ai_confidence():
    grades = tiers.grade([
        _finding("two-a", "bandit", "B608"), _finding("two-b", "taint", "TAINT-SQL"),        # 兩個獨立來源同一處
        _finding("pattern", "patterns", "PX-CRYPTO-JAVA", line=40),                          # 逐行比對
        _finding("ai-sure", "ai", "AI-1", line=80, confidence=0.99),                         # AI 再有信心也只有單一來源
        _finding("ai-doubt", "ai", "AI-2", line=120, verified=False, confidence=0.4),
        _finding("fact", "architecture", "ARCH001", line=200, category="architecture"),      # 結構上的事實
    ])
    assert grades["two-a"]["tier"] == grades["two-b"]["tier"] == "confirmed"
    assert grades["pattern"]["tier"] == "review"
    assert grades["ai-sure"]["tier"] == "likely"
    assert grades["ai-doubt"]["tier"] == "review"
    assert grades["fact"]["tier"] == "confirmed"
    assert all(g["basis"] for g in grades.values())          # 每一個都寫了依據


def test_reproducing_a_finding_with_test_data_confirms_it():
    grades = tiers.grade([_finding("x", "patterns", "PX-SQL-JAVA")], reproduced={"x"})
    assert grades["x"]["tier"] == "confirmed"


def test_every_finding_of_a_scan_has_a_tier(sample_project, store):
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    assert result.findings and {f.fingerprint for f in result.findings} <= set(result.extra["trust"])
    assert sum(result.extra["trustCounts"].values()) <= len(result.findings)


# ---------- 3. 程式碼送去哪裡:可以擋、會遮、有紀錄 ----------
def test_personal_data_and_secrets_are_masked_before_leaving():
    text = ("owner = 'wang.daming@corp-mail.tw'\nphone = '0912-345-678'\nid_no = 'A123456789'\n"
            "demo = 'user@example.com'\n")
    masked, counts = mask_sensitive(text)
    assert "wang.daming" not in masked and "0912-345-678" not in masked and "A123456789" not in masked
    assert "user@example.com" in masked                       # 範例網域不是個資
    assert counts["email"] == 1 and len(masked.splitlines()) == len(text.splitlines())


def test_excluded_paths_never_reach_the_ai_and_the_egress_is_recorded(sample_project, store):
    provider = FakeProvider(quiet)
    result = run_scan(sample_project, store, provider=provider, runner=fake_runner,
                      options=ScanOptions(ai_excludes=("app/db.py",)))
    assert not any(call.startswith("檔案:app/db.py") for call in provider.calls)
    egress = result.extra["aiEgress"]
    assert "app/db.py" in egress["withheld"] and egress["files"] > 0 and "app/db.py" not in egress["paths"]
    recorded = [row for row in store.audit_rows() if row["action"] == "ai_egress"]
    assert recorded and recorded[0]["detail"]["files"] == egress["files"]


def test_quick_mode_sends_nothing(sample_project, store):
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    assert result.extra["aiEgress"]["files"] == 0
    assert not [row for row in store.audit_rows() if row["action"] == "ai_egress"]


def test_local_only_policy_never_builds_a_cloud_provider(tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.update(provider="claude", ai_policy="local")
    assert isinstance(settings.make_provider(), OllamaProvider)
    assert isinstance(settings.make_provider("claude"), OllamaProvider)       # 指名要雲端也不行
    settings.update(ollama_host="http://10.0.0.8:11434")                      # 「本機」不能指到別台電腦
    with pytest.raises(PolicyBlocked):
        settings.make_provider()


# ---------- 4. 人做的決定留下紀錄,而且改不掉 ----------
def test_audit_log_detects_edits_and_deletions(store, tmp_path):
    for number in range(5):
        store.audit("mark", "C:/project", fingerprint=f"f{number}", reason="測試")
    assert store.verify_audit() == {**store.verify_audit(), "ok": True, "count": 5, "brokenAt": 0}

    path = store.engine.url.database
    with sqlite3.connect(path) as raw:
        table = next(name for (name,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")
                     if "audit" in name.lower())
        third = raw.execute(f"SELECT id FROM {table} ORDER BY id").fetchall()[2][0]
        raw.execute(f"UPDATE {table} SET detail_json = '{{\"reason\": \"改過\"}}' WHERE id = ?", (third,))
    edited = store.verify_audit()
    assert not edited["ok"] and edited["brokenAt"] == third

    with sqlite3.connect(path) as raw:
        raw.execute(f"DELETE FROM {table} WHERE id = ?", (third,))
    assert not store.verify_audit()["ok"]                     # 刪掉中間一筆也看得出來


def test_scan_writes_who_ran_what_into_the_audit_log(sample_project, store):
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    row = next(r for r in store.audit_rows() if r["action"] == "scan")
    assert row["detail"]["scan"] == result.scan_id and row["actor"] and row["detail"]["gatePolicy"]


# ---------- 5. 同樣的輸入,同樣的結果;環境不同時講清楚 ----------
def test_provenance_is_stored_and_environment_changes_are_explained(sample_project, store):
    first = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    info = first.extra["provenance"]
    assert info["app"] and info["python"] and info["catalogHash"] and "ruff" in info["tools"]
    assert first.extra["provenanceDiff"] == []
    second = run_scan(sample_project, store, mode="quick", runner=fake_runner,
                      options=ScanOptions(disabled_rules=({"rule": "HYG004", "reason": "測試放在別的地方"},)))
    assert second.extra["provenanceDiff"]                      # 設定不一樣了,要說出來
    third = run_scan(sample_project, store, mode="quick", runner=fake_runner,
                     options=ScanOptions(disabled_rules=({"rule": "HYG004", "reason": "測試放在別的地方"},)))
    assert third.extra["provenanceDiff"] == []
    assert sorted(f.fingerprint for f in third.findings) == sorted(f.fingerprint for f in second.findings)


# ---------- 6. 門檻規則是明講的、可以調的 ----------
def test_gate_policy_is_explicit_and_changes_the_verdict(sample_project, store):
    default = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    assert default.gate["policyText"] == gate.describe({})
    strict = run_scan(sample_project, store, mode="quick", runner=fake_runner,
                      options=ScanOptions(gate_policy={"min_score": 100}))
    assert default.health < 100 and strict.gate["result"] == "fail"
    assert any("最低分數" in reason["text"] for reason in strict.gate["reasons"])


def test_score_can_be_recalculated_by_hand(sample_project, store):
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    parts = result.extra["scoreBreakdown"]
    expected = parts["densityScore"] * (1 - (parts["cyclePenalty"] + parts["complexityPenalty"]) / 100)
    assert abs(expected - result.health) <= 0.11 and parts["formula"]


# ---------- 7. 誤報回饋回到規則上,但不會自動關掉任何東西 ----------
def test_noisy_rules_are_reported_and_disabling_needs_a_reason_and_stays_visible(sample_project, store):
    rows = [{"rule_id": "PX-LOG-PY", "title": "t", "source": "patterns", "fingerprint": f"f{n}", "mark": ""}
            for n in range(4)]
    stats = feedback.rule_stats(rows, {f"f{n}": {"mark": "false_positive"} for n in range(3)})
    assert stats[0]["rule"] == "PX-LOG-PY" and stats[0]["noisy"] and stats[0]["falsePositive"] == 3
    assert feedback.parse_disabled("HYG004\nPX-LOG-PY 只記錄遮罩後的值") == [
        {"rule": "PX-LOG-PY", "reason": "只記錄遮罩後的值"}]          # 沒寫理由的不接受

    before = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    rule = before.findings[0].rule_id
    after = run_scan(sample_project, store, mode="quick", runner=fake_runner,
                     options=ScanOptions(disabled_rules=({"rule": rule, "reason": "這個專案不適用"},)))
    assert rule not in {f.rule_id for f in after.findings}
    assert after.extra["disabledRules"][0]["skipped"] >= 1     # 略過了幾個看得到,不是悄悄消失


# ---------- 8. 明講沒有檢查什麼 ----------
def test_coverage_matrix_admits_what_is_not_checked():
    rows = coverage.matrix({"pip-audit": "skipped"})
    assert len(rows) == 10 and all(row["gap"] for row in rows)
    assert [row for row in rows if row["level"] == "none"]     # 有幾類就是沒辦法檢查,要寫出來
    supply = next(row for row in rows if row["id"] == "A06")
    assert supply["level"] == "partial" and "沒有執行" in supply["note"]      # 套件宣告的檢查還是有做,但要講明漏洞比對沒做


def test_multi_service_projects_are_told_what_the_graph_misses(tmp_path, store):
    for service in ("orders", "billing", "web"):
        folder = tmp_path / "shop" / service
        folder.mkdir(parents=True)
        (folder / "Dockerfile").write_text("FROM python:3.12-slim\nUSER app\n", encoding="utf-8")
        (folder / "app.py").write_text("def handle():\n    return 1\n", encoding="utf-8")
    result = run_scan(tmp_path / "shop", store, mode="quick", runner=fake_runner)
    units = result.extra["units"]
    assert units["style"] == "multi_service" and len(units["units"]) == 3 and units["limits"]


# ---------- 9. 準確度是量出來的 ----------
@pytest.fixture(scope="module")
def measured():
    return benchmark.run()


def test_benchmark_recall_and_precision_stay_above_the_floor(measured):
    overall = measured["overall"]
    assert overall["vulnerable"] >= 35 and overall["safe"] >= 15
    assert overall["recall"] >= benchmark.MIN_RECALL, benchmark.summary_text(measured)
    assert overall["precision"] >= benchmark.MIN_PRECISION, benchmark.summary_text(measured)


def test_benchmark_keeps_the_cases_the_tool_cannot_catch(measured):
    # 題庫裡留著目前抓不到的題目;如果有一天全部抓到了,這個測試會提醒把說明更新
    assert measured["missed"], "題庫裡已經沒有漏掉的題目:請加入更難的題目,並更新文件裡的限制說明。"
    assert all(case["note"] for case in measured["missed"])    # 每一題漏掉的都寫了原因
    assert "題庫" in measured["note"]


# ---------- 10. the desktop app: settings reach the scan, decisions reach the audit log ----------
@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _desktop_scan(backend, project):
    import time

    from PySide6.QtCore import QCoreApplication

    backend.setProjectPath(str(project))
    backend.setScanMode("quick")
    backend.startScan()
    deadline = time.monotonic() + 60
    while backend.state == "scanning" and time.monotonic() < deadline:
        backend.wait_for_scan(50)
        QCoreApplication.processEvents()
    assert backend.state == "results", backend.errorText


def test_desktop_trust_settings_rules_marks_and_audit(qt_app, store, sample_project, tmp_path):
    from codereview.desktop.backend import Backend

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    _desktop_scan(backend, sample_project)
    assert backend.trustReady and backend.selfCheck["ok"]
    rows = [backend.findings.row_at(i) for i in range(backend.findings.rowCount())]
    assert rows and all(row["tier"] in ("confirmed", "likely", "review") and row["tierBasis"] for row in rows)
    assert len(backend.owaspCoverage) == 10 and backend.scoreBreakdown["formula"]

    backend.saveTrustSettings("any_critical", "95", "solid", "app/db.py、*.env")
    assert backend.gatePolicy["fail_on"] == "any_critical" and backend.gatePolicy["min_score"] == 95
    assert backend.aiExcludes == "app/db.py、*.env" and backend.egressNotice["excludes"] == ["app/db.py", "*.env"]

    rule = rows[0]["ruleId"]
    assert not backend.disableRule(rule, "   ")                       # no reason, no disabling
    assert backend.disableRule(rule, "not applicable here")
    backend.markFinding(rows[-1]["fingerprint"], "false_positive", "reviewed with the team")
    _desktop_scan(backend, sample_project)
    assert backend.gate["result"] == "fail" and "95" in backend.gate["policyText"]
    assert backend.disabledRules[0]["rule"] == rule and backend.disabledRules[0]["skipped"] >= 1
    assert rule not in {backend.findings.row_at(i)["ruleId"] for i in range(backend.findings.rowCount())}
    assert backend.provenanceDiff                                    # settings changed since the last scan

    actions = [row["action"] for row in backend.auditRows]
    assert actions.count("scan") == 2 and actions.count("project_settings") == 2 and "mark" in actions
    marked = next(row for row in backend.auditRows if row["action"] == "mark")
    assert "reviewed with the team" in marked["detailText"] and marked["actor"]
    assert backend.auditCheck["ok"]

    inside = sample_project / "audit.csv"
    assert not backend.write_audit(str(inside)) and not inside.exists()      # never write into the scanned project
    target = tmp_path / "audit.csv"
    assert backend.write_audit(str(target)) and "reviewed with the team" in target.read_text(encoding="utf-8-sig")

    backend.setAiPolicy("local")
    assert backend.aiPolicy == "local" and not backend.egressNotice["leavesMachine"]
    assert backend.auditRows[0]["action"] == "settings"

    from codereview.reports.html import build_report_context, render_report

    report = render_report(build_report_context(store, backend.scanId))
    assert rule in report and "not applicable here" in report and "A01" in report


def test_cli_benchmark_and_audit(tmp_path, capsys, monkeypatch):
    from codereview import cli
    from codereview.trust import benchmark as bench

    monkeypatch.setattr(bench, "result_path", lambda: tmp_path / "benchmark.json")
    database = str(tmp_path / "cli.db")
    assert cli.main(["benchmark", "--db", database, "--json", str(tmp_path / "out.json")]) == 0
    printed = capsys.readouterr().out
    assert "%" in printed and (tmp_path / "out.json").exists() and bench.load()["overall"]["cases"] >= 50
    assert cli.main(["audit", "--db", database, "--export", str(tmp_path / "audit.csv")]) == 0
    assert (tmp_path / "audit.csv").read_text(encoding="utf-8-sig").count("\n") >= 3
