"""第 8 代:總覽的「放太久」、各負責人的待處理數量、匯入的問題確認後進修改流程。"""
from __future__ import annotations

import pytest


@pytest.fixture
def opened(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n\n\n"
                                 "def load(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_overview_counts_overdue(opened):
    backend, _root = opened
    assert backend.changes["overdueCount"] == 0
    backend._rows[0]["overdue"] = True
    backend._cache.clear()
    assert backend._changes_view()["overdueCount"] == 1


def test_imported_finding_joins_the_fix_loop_after_confirmation(opened, tmp_path, monkeypatch):
    import json


    backend, root = opened
    sarif = {"version": "2.1.0", "runs": [{"tool": {"driver": {"name": "CodeQL"}}, "results": [
        {"ruleId": "py/sql-injection", "level": "error", "message": {"text": "SQL 拼接"},
         "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app.py"}, "region": {"startLine": 5}}}]}]}]}
    source = tmp_path / "codeql.sarif"
    source.write_text(json.dumps(sarif), encoding="utf-8")
    assert backend.import_sarif_file(str(source))
    imported = next(d for d in backend._rows if d["source"] == "import")
    before = {d["fingerprint"]: d for d in backend._plan_rows()}
    assert before[imported["fingerprint"]]["verified"] is False                        # 還沒確認:僅供參考,不派工
    backend.confirmFinding(imported["fingerprint"])
    planned = {d["fingerprint"]: d for d in backend._plan_rows()}
    assert imported["fingerprint"] in planned and planned[imported["fingerprint"]]["verified"] is True
    out = tmp_path / "plan.md"
    template = backend.write_fix_plan(str(out), [planned[imported["fingerprint"]]], None)
    assert "CodeQL:py/sql-injection" in out.read_text(encoding="utf-8") and template


def test_owner_load_counts_open_findings_per_owner(opened, monkeypatch):

    backend, root = opened
    (root / "CODEOWNERS").write_text("*.py @team @lead\n", encoding="utf-8")
    backend.openProject(str(root))
    load = {item["owner"]: item for item in backend.ownerLoad}
    counted = [r for r in backend._findings._all if r["counted"]]
    assert set(load) == {"@team", "@lead"} and load["@team"]["open"] == len(counted)
    assert load["@team"]["severe"] == sum(r["severity"] in ("critical", "high") for r in counted)
    backend.markFinding(counted[0]["fingerprint"], "false_positive", "測試")
    assert {item["owner"]: item for item in backend.ownerLoad}["@team"]["open"] == len(counted) - 1


def test_age_with_time_zones_and_unverified_rows():
    from datetime import datetime, timedelta, timezone

    from codereview.desktop.backend import _mark_age

    aware = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat(timespec="seconds")
    rows = [{"fingerprint": "a", "severity": "critical", "mark": ""},
            {"fingerprint": "b", "severity": "critical", "mark": "", "verified": False}]
    _mark_age(rows, {"a": 1, "b": 1}, {1: aware, 2: 12345}, 2)
    assert rows[0]["ageDays"] in (19, 20) and rows[0]["overdue"] is True
    assert rows[1]["overdue"] is False                                     # 僅供參考的不催
