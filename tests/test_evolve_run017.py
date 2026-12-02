"""第 17 輪:專案管制表可以用鍵盤操作、匯出失敗時說原因;語言總覽可以用鍵盤捲動。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def test_control_export_failure_says_what_to_do(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    folder = tmp_path / "已經是資料夾.csv"
    folder.mkdir()                                                    # 寫不進去:同名的是資料夾
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(folder), "")))
    backend.exportControlTable()
    assert "存不了" in backend.property("notice") and "換一個檔名" in backend.property("notice")
    assert not [r for r in store.audit_rows() if r["action"] == "export"]          # 沒有存成功就不記匯出


def test_control_rows_and_language_board_work_with_the_keyboard():
    control = (UI / "ControlPage.qml").read_text(encoding="utf-8")
    start = control.index('objectName: "controlRow"')
    block = control[start:start + 1400]
    assert "activeFocusOnTab: true" in block and "Qt.Key_Return" in block and "nextItemInFocusChain" in block
    board = (UI / "LanguageBoard.qml").read_text(encoding="utf-8")
    assert "Constants.scrollKeys(event, boardScroll)" in board and "activeFocusOnTab: true" in board
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    assert "function scrollKeys(" in constants and "Qt.Key_PageDown" in constants
