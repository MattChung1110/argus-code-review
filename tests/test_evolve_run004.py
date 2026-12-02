"""第 4 輪(效能):開大專案時不要在畫面的執行緒上做重複的工作。"""
from __future__ import annotations

import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from codereview.checks import catalog
from codereview.storage.db import FindingRow, _row_dict


def test_findings_of_matches_the_orm_rows(store, sample_project):
    from codereview.scan import run_scan

    scan_id = run_scan(sample_project, store=store, mode="quick").scan_id
    fast = store.findings_of(scan_id)
    with Session(store.engine) as session:
        slow = [_row_dict(r) for r in session.scalars(select(FindingRow).where(FindingRow.scan_id == scan_id)
                                                      .order_by(FindingRow.id))]
    assert fast == slow and fast
    assert all(isinstance(d["verified"], bool) and isinstance(d["confidence"], float) for d in fast)


def test_check_for_is_remembered_and_fast():
    finding = {"source": "ruff", "rule_id": "F821"}
    expected = catalog._check_for.__wrapped__("ruff", "F821")
    assert catalog.check_for(finding) == expected
    start = time.perf_counter()
    for _ in range(33_000):
        catalog.check_for(finding)
    assert time.perf_counter() - start < 0.5


def test_project_list_reuses_stats_until_the_scan_or_marks_change(store, sample_project, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.scan import run_scan

    run_scan(sample_project, store=store, mode="quick")
    backend = Backend(store)
    first = backend._read_projects()
    calls = []
    original = backend._project_stats_for
    monkeypatch.setattr(backend, "_project_stats_for", lambda *a: calls.append(1) or original(*a))
    assert backend._read_projects() == first and calls == []          # 沒有變:不重讀問題
    some = store.findings_of(store.latest_scan_id(str(sample_project)))[0]
    store.set_mark(str(sample_project), some["fingerprint"], "false_positive", "測試")
    again = backend._read_projects()
    assert calls == [1] and again[0]["total"] == first[0]["total"] - (1 if some["verified"] else 0)


def test_tool_lookups_are_remembered_for_a_while(monkeypatch):
    # 從乾淨的暫存開始,結束後換回原本的:前面的測試查過的不會讓這裡數到 0,這裡留下的「全部找不到」也不會留給後面
    monkeypatch.setattr(catalog, "_WHICH", {})
    calls = []
    monkeypatch.setattr(catalog.shutil, "which", lambda name: calls.append(name) or None)
    first = catalog.tool_availability()
    count = len(calls)
    assert count > 0 and catalog.tool_availability() == first and len(calls) == count     # 第二次不再找 PATH
    monkeypatch.setattr(catalog, "WHICH_SECONDS", -1)                                       # 過期就重新找
    catalog.tool_availability()
    assert len(calls) == 2 * count


def test_check_catalog_counts_use_the_remembered_lookup():
    findings = [{"source": "ruff", "rule_id": "F821"}] * 5000 + [{"source": "bandit", "rule_id": "B608"}] * 5000
    start = time.perf_counter()
    rows = catalog.evaluate({"languages": {"python"}, "mode": "quick", "tools": {"ruff": "ran", "bandit": "ran"}}, findings)
    assert time.perf_counter() - start < 1.0
    expected = {catalog.check_for(f) for f in findings[:1] + findings[-1:]} - {""}
    counted = {r["id"]: r["count"] for r in rows if r["state"] == "found"}
    assert expected and expected <= set(counted) and sum(counted[i] for i in expected) == 10000


def test_files_of_matches_the_orm_rows(store, sample_project):
    from codereview.scan import run_scan
    from codereview.storage.db import FileRow

    scan_id = run_scan(sample_project, store=store, mode="quick").scan_id
    with Session(store.engine) as session:
        slow = [{"path": r.path, "language": r.language, "loc": r.loc, "sha256": r.sha256}
                for r in session.scalars(select(FileRow).where(FileRow.scan_id == scan_id).order_by(FileRow.path))]
    assert store.files_of(scan_id) == slow and slow
