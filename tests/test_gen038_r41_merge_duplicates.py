"""第 38 代 R4-1:同一行 Bandit 和自己的規則報了同一件事,合成一個問題。

大型專案實測:B602+TAINT-CMD、B608+TAINT-SQL、B105+SEC001、B110+BLE001 在同一個檔案、同一行重複出現。
1. 只合併表裡列出的組合;同一行的其他規則不合併,不同行的也不合併。
2. 主規則是表裡的主規則(帶資料流證據的那個),指紋就是它的指紋;嚴重度取較高的。
3. 標記標在任何一個規則的指紋上都算數(以前標在 B105 上的誤報,合併後的 SEC001 也是)。
4. 修改包、HTML、CSV、Excel、SARIF 都只有一個問題,兩個規則代號都在。
5. 連續兩次檢測:合併的問題是「還沒處理」,不會有修好;從還沒合併的舊紀錄升級時,併進去的那一筆不算修好。
"""
from __future__ import annotations

import json

import pytest

from codereview.findings import merge
from codereview.models import Finding, Severity

CODE = ('import sqlite3\nimport subprocess\n\nfrom flask import Flask, request\n\napp = Flask(__name__)\n\n\n'
        '@app.route("/run")\ndef run():\n    cmd = request.args.get("cmd")\n    return subprocess.call(cmd, shell=True)\n\n\n'
        '@app.route("/find")\ndef find():\n    name = request.args.get("name")\n    db = sqlite3.connect("x.db")\n'
        '    return str(db.execute("SELECT * FROM users WHERE name = \'" + name + "\'").fetchall())\n\n\n'
        'def connect():\n    db_password = "hunter2-local-value"\n    return db_password\n\n\n'
        'def risky(work):\n    try:\n        work()\n    except Exception:\n        pass\n')
MERGED = {"TAINT-CMD": "B602", "TAINT-SQL": "B608", "SEC001": "B105", "BLE001": "B110"}


def _f(rule: str, source: str, line: int = 10, severity: Severity = Severity.MEDIUM, path: str = "app.py",
       snippet: str = "x = 1") -> Finding:
    return Finding(rule_id=rule, source=source, category="security", severity=severity, title=rule, message="",
                   file_path=path, line_start=line, line_end=line, snippet=snippet)


# ---------------------------------------------------------------- 合併表
@pytest.mark.parametrize("primary,source,other", [("TAINT-CMD", "taint", "B602"), ("TAINT-SQL", "taint", "B608"),
                                                  ("SEC001", "secrets", "B105"), ("BLE001", "ruff", "B110")])
def test_listed_pairs_on_the_same_line_become_one_finding_with_both_rule_ids(primary, source, other):
    main, dup = _f(primary, source), _f(other, "bandit", snippet="y = 2")
    fingerprint = main.fingerprint
    result, merged = merge.merge([dup, main])
    assert merged == 1 and result == [main]
    assert main.rule_id == primary and main.fingerprint == fingerprint          # 指紋是主規則原本的指紋
    assert merge.parse(main.also_reported) == [{"source": "bandit", "rule_id": other, "fingerprint": dup.fingerprint}]
    assert merge.rule_text(main.to_dict()) == f"{primary} + {other}"
    assert merge.label(main.also_reported) == f"Bandit {other}"


def test_pairs_not_in_the_table_and_other_lines_are_not_merged():
    findings = [_f("TAINT-CMD", "taint"), _f("SEC001", "secrets", line=10), _f("B603", "bandit"),
                _f("PLW1510", "ruff"), _f("B608", "bandit", line=10), _f("B602", "bandit", line=11),
                _f("B105", "bandit", path="other.py")]
    result, merged = merge.merge(list(findings))
    assert merged == 0 and result == findings and all(not f.also_reported for f in findings)
    # 同一個規則代號但不是 Bandit 報的(例如匯入的 SARIF),也不合併
    result, merged = merge.merge([_f("SEC001", "secrets"), _f("B105", "import")])
    assert merged == 0 and len(result) == 2


def test_the_higher_severity_wins_and_the_primary_rule_stays_primary():
    main = _f("BLE001", "ruff", severity=Severity.LOW)
    dup = _f("B110", "bandit", severity=Severity.HIGH)
    dup.cwe = "CWE-703"
    result, _ = merge.merge([main, dup])
    assert result == [main] and main.severity == Severity.HIGH and main.rule_id == "BLE001" and main.cwe == "CWE-703"
    main = _f("SEC001", "secrets", severity=Severity.HIGH)
    merge.merge([main, _f("B105", "bandit", severity=Severity.LOW)])
    assert main.severity == Severity.HIGH


def test_mark_on_either_fingerprint_applies():
    main, dup = _f("SEC001", "secrets"), _f("B105", "bandit", snippet="other")
    merge.merge([main, dup])
    assert merge.mark_of(main, {dup.fingerprint: {"mark": "false_positive"}}) == "false_positive"
    assert merge.mark_of(main, {main.fingerprint: {"mark": "accepted_risk"},
                                dup.fingerprint: {"mark": "false_positive"}}) == "accepted_risk"
    assert merge.mark_of(main, {}) == ""


def test_old_rows_without_the_column_parse_as_nothing():
    assert merge.parse(None) == [] and merge.parse("") == [] and merge.rule_text({"rule_id": "SEC001"}) == "SEC001"
    assert Finding.from_dict({**_f("SEC001", "secrets").to_dict(), "also_reported": ""}).also_reported == ""


# ---------------------------------------------------------------- 真的檢測
def _project(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text(CODE, encoding="utf-8")
    return project


def _scan(project, store):
    from codereview.scan import ScanOptions, run_scan

    return run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))


@pytest.fixture()
def scanned(store, tmp_path):
    project = _project(tmp_path)
    return project, _scan(project, store)


def test_a_real_scan_merges_all_four_pairs_once(scanned):
    _project_path, result = scanned
    rules = [f.rule_id for f in result.findings]
    for primary, other in MERGED.items():
        assert rules.count(primary) == 1, primary
        assert other not in rules, other
        found = next(f for f in result.findings if f.rule_id == primary)
        assert merge.rules_of(found.also_reported) == [other]
    tiers = result.extra["trust"]
    taint = next(f for f in result.findings if f.rule_id == "TAINT-CMD")
    assert tiers[taint.fingerprint]["tier"] == "confirmed" and "bandit" in tiers[taint.fingerprint]["sources"]


def test_history_is_stable_across_two_scans(store, scanned):
    project, first = scanned
    second = _scan(project, store)
    assert second.diff is not None and not second.diff.fixed and not second.diff.new
    assert {f.fingerprint for f in first.findings} == {f.fingerprint for f in second.findings}
    rows = store.findings_of(second.scan_id)
    assert {d["rule_id"]: d["also_reported"] for d in rows if d["also_reported"]}.keys() == MERGED.keys()


def test_upgrading_from_unmerged_records_does_not_count_the_absorbed_rule_as_fixed(store, tmp_path, monkeypatch):
    import codereview.scan as scan_module
    from codereview.scan_compare import compare

    project = _project(tmp_path)
    monkeypatch.setattr(scan_module, "merge_same_line", lambda findings: (findings, 0))   # 還沒有合併的舊版
    old = _scan(project, store)
    assert {"B602", "B105", "B110"} <= {f.rule_id for f in old.findings}
    monkeypatch.undo()
    new = _scan(project, store)
    assert not new.diff.fixed and not new.diff.new and not new.diff.carried
    # 歷史頁的比較(不相鄰時用的重新比對)也一樣
    result = compare(store.findings_of(old.scan_id), store.findings_of(new.scan_id))
    assert result["fixedCount"] == 0 and result["newCount"] == 0


def test_a_mark_on_the_bandit_rule_applies_to_the_merged_finding(store, scanned):
    project, first = scanned
    secret = next(f for f in first.findings if f.rule_id == "SEC001")
    bandit_fp = merge.fingerprints_of(secret.also_reported)[0]
    store.set_mark(project, bandit_fp, "false_positive", "測試用的值")          # 以前標在 B105 上的誤報
    second = _scan(project, store)
    merged = next(f for f in second.findings if f.rule_id == "SEC001")
    assert merged.mark == "false_positive"
    assert store.marks(project)[merged.fingerprint] == "false_positive"         # 寫進標記表:畫面與匯出也看得到
    row = next(d for d in store.current_findings(second.scan_id) if d["rule_id"] == "SEC001")
    assert row["mark"] == "false_positive"
    # 反過來:標在合併後的問題上,另一個規則的指紋也補上(哪天只剩 Bandit 回報也還是誤報)
    taint = next(f for f in second.findings if f.rule_id == "TAINT-CMD")
    store.set_mark(project, taint.fingerprint, "accepted_risk", "內部工具")
    _scan(project, store)
    assert store.marks(project)[merge.fingerprints_of(taint.also_reported)[0]] == "accepted_risk"


def test_exports_show_the_merged_finding_once_with_both_rule_ids(store, scanned, tmp_path):
    from codereview.desktop.insights import findings_csv
    from codereview.reports.exports import _row, scan_sarif
    from codereview.reports.fixprompt import _problem
    from codereview.reports.html import build_report_context, render_report

    _project_path, result = scanned
    rows = store.current_findings(result.scan_id)
    csv_text = findings_csv(rows)
    for primary, other in MERGED.items():
        lines = [line for line in csv_text.splitlines() if primary in line or other in line]
        assert len(lines) == 1 and f",{primary} + {other}," in lines[0], (primary, lines)
    secret = next(d for d in rows if d["rule_id"] == "SEC001")
    assert _row(secret)[1] == "SEC001 + B105"
    plain = next(d for d in rows if not d["also_reported"])
    assert _row(plain)[1] == plain["rule_id"]

    sarif = scan_sarif(store, result.scan_id)
    results = sarif["runs"][0]["results"]
    assert not {r["ruleId"] for r in results} & set(MERGED.values())
    merged = next(r for r in results if r["ruleId"] == "TAINT-CMD")
    assert merged["properties"]["alsoReportedBy"] == ["bandit:B602"]

    for language in ("zh_TW", "en"):
        html = render_report(build_report_context(store, result.scan_id, language), language=language)
        for primary, other in MERGED.items():
            assert html.count(f"[{primary} + {other}]") == 1, (language, primary)
            assert f"[{other}]" not in html

    assert "規則:SEC001(同一行 Bandit B105 也回報了同一個問題)" in "\n".join(_problem(secret))
    assert "rule: SEC001 (also reported on the same line by Bandit B105)" in "\n".join(_problem(secret, "en"))
    json_rows = json.loads(json.dumps(rows))
    assert sum(1 for d in json_rows if d["rule_id"] in MERGED.values()) == 0


def test_findings_list_row_carries_the_other_rule(store, scanned):
    from codereview.desktop.findings_model import build_rows

    _project_path, result = scanned
    rows = build_rows(store.current_findings(result.scan_id))
    row = next(r for r in rows if r["ruleId"] == "TAINT-SQL")
    assert row["alsoReported"] == "Bandit B608"
    assert all(r["alsoReported"] == "" for r in rows if r["ruleId"] not in MERGED)


def test_disabling_one_rule_keeps_the_other_alone(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    project = _project(tmp_path)
    options = ScanOptions(behaviour=False, run_tests=False, disabled_rules=[{"rule": "SEC001", "reason": "測試"}])
    result = run_scan(project, store, "quick", options=options)
    rules = [f.rule_id for f in result.findings]
    assert "SEC001" not in rules and rules.count("B105") == 1
    assert not next(f for f in result.findings if f.rule_id == "B105").also_reported
