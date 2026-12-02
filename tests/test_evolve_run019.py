"""第 19 輪:檢查出錯的檔案會讓圖不完整,架構圖與資料流頁說明;資料流的清單可以用鍵盤。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def test_analysis_problems_list_each_file_once(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    assert backend.property("analysisProblems")["count"] == 0
    backend._scan = {"id": 1, "extra": {"analysisErrors": [
        {"check": "解析程式", "path": "a.py", "error": "SyntaxError"},
        {"check": "資料流", "path": "a.py", "error": "RecursionError"},
        {"check": "解析程式", "path": "b.py", "error": "UnicodeError"}]}}
    problems = backend.property("analysisProblems")
    assert problems["count"] == 2 and problems["files"] == ["a.py", "b.py"] and problems["checks"] == ["解析程式", "資料流"]


def test_both_graph_pages_show_the_notice_and_dataflow_lists_take_keys():
    notice = (UI / "AnalysisNotice.qml").read_text(encoding="utf-8")
    assert 'Backend.setPage("history")' in notice and "notice.visualFocus" in notice
    for name in ("ArchitecturePage.qml", "DataflowPage.qml"):
        assert "AnalysisNotice {" in (UI / name).read_text(encoding="utf-8"), name
    dataflow = (UI / "DataflowPage.qml").read_text(encoding="utf-8")
    for item in ("row", "hop", "fnRow"):
        assert f"Constants.rowKeys(event, {item}" in dataflow and f"{item}.visualFocus" in dataflow
    assert "analysisProblems" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
