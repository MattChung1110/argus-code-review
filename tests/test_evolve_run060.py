"""第 60 輪(BL-32):總覽頁的品質門檻(印章與原因)跟著介面語言。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_stamp_label_goes_through_the_label_translation():
    stamp = (ROOT / "ui" / "CodeReviewContent" / "Stamp.qml").read_text(encoding="utf-8")
    assert "text: Constants.tx(stamp.label)" in stamp


def test_gate_reasons_follow_the_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text('PASSWORD = "hunter2-admin-password-123"\n', encoding="utf-8")  # argus: ignore[SEC001] 測試用的假密碼:驗證遮罩與偵測真的抓得到
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    original = [r["text"] for r in backend.property("gate")["reasons"]]
    assert original and all(any("一" <= ch <= "鿿" for ch in t) for t in original)
    backend.setLanguage("en")
    english = [r["text"] for r in backend.property("gate")["reasons"]]
    assert len(english) == len(original) and english != original
    assert any(t.endswith("critical finding(s).") or t.startswith("No ") for t in english), english
    backend.setLanguage("zh_CN")
    assert [r["text"] for r in backend.property("gate")["reasons"]] != original
    backend.setLanguage("zh_TW")
    assert [r["text"] for r in backend.property("gate")["reasons"]] == original


def test_scan_gate_warnings_have_english():
    from codereview.desktop.sentences import finding_text

    text = ("有 3 個改過的檔案不在這次的範圍:a.py、b.py、c.py…。它們的問題是上一次的,裡面改了什麼這次沒有檢查。")
    assert finding_text(text, "en").startswith("3 changed file(s) are outside this scan's scope: a.py、b.py、c.py…")
    assert finding_text("這次只檢查了 4 個檔案(按模組),其餘 20 個檔案沿用上一次的結果。", "en") == \
        "Only 4 file(s) were checked this time (by module); the other 20 keep last time's results."
