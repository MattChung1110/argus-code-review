"""第 9 代:匯出加上負責人與放了幾天、實驗功能一覽、週報。"""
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
    (root / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                 encoding="utf-8")
    (root / "CODEOWNERS").write_text("*.py @core\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_csv_and_excel_have_owner_and_age(opened, tmp_path):
    import csv

    from openpyxl import load_workbook

    backend, _root = opened
    out = tmp_path / "out.csv"
    assert backend.write_csv(str(out))
    rows = list(csv.reader(out.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0][-3:] == ["負責人", "放了幾天", "修改包第幾批"] and all(r[-3] == "'@core" for r in rows[1:])
    xlsx = tmp_path / "out.xlsx"
    assert backend.write_export("xlsx", str(xlsx))
    sheet = load_workbook(xlsx)["問題清單"]
    header = [c.value for c in sheet[1]]
    assert header[-3:] == ["負責人", "放了幾天", "修改包第幾批"] and sheet.cell(row=2, column=len(header) - 2).value == "'@core"   # @ 開頭的字加單引號,試算表才不會當成公式
    backend.setLanguage("en")
    assert backend.write_csv(str(out))
    assert out.read_text(encoding="utf-8-sig").splitlines()[0].endswith("Owner,Days open,Fix pack batch")


def test_weekly_text_counts_the_week():
    from datetime import datetime

    from codereview.reports.weekly import weekly_text

    now = datetime(2026, 11, 30, 12, 0)
    scans = [{"finished_at": "2026-11-01T10:00:00", "health_score": 70.0, "new": 9, "fixed": 0, "reappeared": 0},
             {"finished_at": "2026-11-25T10:00:00", "health_score": 72.0, "new": 3, "fixed": 2, "reappeared": 1},
             {"finished_at": "2026-11-29T10:00:00+08:00", "health_score": 75.5, "new": 1, "fixed": 4, "reappeared": 0},
             {"finished_at": "壞掉", "health_score": 1.0}]
    rows = [{"counted": True, "severity": "critical", "owner": "@a", "overdue": True, "ageDays": 9, "title": "SQL", "location": "a.py:1"},
            {"counted": True, "severity": "low", "author": "Ken"},
            {"counted": True, "severity": "high", "snoozedUntil": "2026-12-05"},
            {"counted": False, "severity": "high"}, {"counted": True, "severity": "high", "gone": True}]
    text = weekly_text("shop", scans, rows, now=now)
    assert text.startswith("# 週報:shop(2026-11-23 到 2026-11-30)")
    assert "這一週檢測 2 次;健康分數 70.0 → 75.5(+5.5)" in text and "新出現 4 個、修好 6 個、復發 1 個" in text
    assert "現在待處理 2 個(嚴重 1、高 0);放太久 1 個、暫緩中 1 個" in text
    assert "- @a:1 個(嚴重與高 1)" in text and "- Ken:1 個(嚴重與高 0)" in text
    assert "- [critical] SQL(a.py:1,已放 9 天)" in text
    english = weekly_text("shop", [], rows, "en", now=now)
    assert "No scans this week." in english and "[Critical] SQL (a.py:1, open 9 days)" in english


def test_weekly_report_from_the_backend(opened, monkeypatch):
    from PySide6.QtGui import QGuiApplication


    backend, _root = opened
    backend.copyWeeklyReport()
    text = QGuiApplication.clipboard().text()
    assert text.startswith("# 週報:proj") and "這一週檢測 1 次" in text and "@core" in text
    assert "已複製這一週的週報" in backend._notice


def test_csv_cells_cannot_become_formulas():
    from codereview.desktop.insights import findings_csv

    row = {"severity": "high", "rule_id": "R", "title": "=HYPERLINK(\"http://x\")", "file_path": "a.py", "line_start": 1,
           "message": "+1", "source": "ruff", "mark": "", "verified": True, "category": "bug", "owner": "@team"}
    line = findings_csv([row]).splitlines()[1]
    assert "'=HYPERLINK" in line and ",'+1," in line and line.endswith(",'@team,,")
