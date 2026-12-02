"""評級(A 到 E)、分數跟著標記即時更新、總覽「和上次比」只算確認的問題、每一格的數字等於點下去的數量。"""
from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from codereview.desktop.backend import Backend
from codereview.findings import scoring
from codereview.reports import exports


def test_grade_follows_the_score_and_is_capped_by_open_serious_findings():
    assert [scoring.grade(s)["letter"] for s in (100, 90, 89.9, 75, 60, 40, 39.9, 0)] == ["A", "A", "B", "B", "C", "D", "E", "E"]
    capped = scoring.grade(96, open_critical=1)
    assert capped["letter"] == "C" and capped["byScore"] == "A" and "嚴重" in capped["capped"]
    assert scoring.grade(96, open_critical=3)["letter"] == "D" and scoring.grade(96, open_high=2)["letter"] == "B"
    assert scoring.grade(50, open_high=2)["letter"] == "D" and scoring.grade(50, open_high=2)["capped"] == ""   # 上限不會把評級往上拉
    assert [g["letter"] for g in scoring.GRADES] == ["A", "B", "C", "D", "E"] and all(g["meaning"] and g["action"] for g in scoring.GRADES)


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_score_grade_and_overview_follow_marks_without_a_rescan(qt_app, store, sample_project):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    before, stored = backend.healthScore, backend.grade["stored"]
    assert before == stored and backend.grade["letter"] in ("A", "B", "C", "D", "E") and backend.gradeTable[0]["letter"] == "A"
    open_rows = [d for d in backend._rows if d["verified"] and not d["mark"]]
    summary = backend.diffSummary
    assert summary["open"] == len(open_rows) == summary["new"] + summary["reappeared"] + summary["persisting"]
    assert summary["reference"] == sum(1 for d in backend._rows if not d["verified"] and not d["mark"])
    for d in open_rows:                                               # 全部標記掉:分數到 100、評級 A、門檻通過,不用重新檢測
        backend.markFinding(d["fingerprint"], "accepted_risk", "測試:全部接受")
    assert backend.healthScore == 100.0 and backend.grade["letter"] == "A" and backend.grade["changedSinceScan"] == round(100 - stored, 1)
    assert backend.diffSummary["open"] == 0 and backend.diffSummary["marked"] >= len(open_rows)
    assert backend.gate["result"] in ("pass", "warn") and not any(r["level"] == "fail" for r in backend.gate["reasons"])
    assert backend.scoreBreakdown["complexityPenalty"] == 0 and backend.scoreBreakdown["cyclePenalty"] == 0   # 標記後不再扣架構分
    row = next(r for r in backend.projects if r["current"])
    assert row["grade"] == "A" and row["total"] == 0                   # 側邊欄與專案頁也跟著變
    data = exports.scan_json(store, backend._scan["id"])               # 匯出的也是現在的標記與分數
    assert data["scan"]["health_score"] == 100.0 and data["scan"]["grade"] == "A" and data["scan"]["health_score_at_scan"] == stored
    assert all(d["mark"] for d in data["findings"] if d["verified"])
    backend.clearMark(open_rows[0]["fingerprint"])
    assert backend.healthScore < 100.0 and backend.diffSummary["open"] == 1


def test_every_tile_number_equals_what_the_list_shows(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    confirmed = [d for d in backend._rows if d["verified"] and not d["mark"]]
    backend.setFilter("", confirmed[0]["file_path"], "", "")           # 只派出一個檔案的問題,其他的留在待處理
    backend.write_fix_plan(str(out / "r1.md"))
    backend.setFilter("", "", "", "")
    counts = backend.loopCounts
    assert counts["do"] >= 1 and counts["fresh"] >= 1
    for view, key in (("fresh", "fresh"), ("followup", "followup"), ("resolved", "act"), ("open", "open"), ("parked", "parked"),
                      ("reference", "reference")):
        backend.setView(view)
        assert backend.findings.count == counts[key], view
    backend.setView("")
    assert backend.findings.count == counts["total"] + counts["reference"]
    for phase in ("do", "check"):
        backend.setPhase(phase)
        assert backend.findings.count == counts[phase], phase
        backend.setPhase(phase)
    assert counts["fresh"] + counts["do"] + counts["followup_plan"] + counts["parked"] + counts["check"] + counts["act"] == counts["total"]
    # 狀態圖不畫僅供參考的(它們不是流程裡的問題)
    backend.setPage("findings")
    backend.setFindingsMode("orbit")
    assert len(backend.loopDots) == counts["total"]
    backend.showStatus("new")
    assert backend.page == "findings" and backend.filterView == "open" and backend.filterStatus == "new"
