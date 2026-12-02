"""第 30 輪:歷史頁回看舊的檢測時,和開專案一樣一段一段載入、顯示進度。"""
from __future__ import annotations

import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_history_rows_load_smoothly():
    for name in ("HistoryPage.qml", "VersionDrawer.qml"):
        text = (ROOT / "ui" / "CodeReviewContent" / name).read_text(encoding="utf-8")
        assert "Backend.loadScanSmooth(modelData.id)" in text and "Backend.loadScan(modelData.id)" not in text, name
    assert "function loadScanSmooth(id)" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")


def test_load_scan_smooth_shows_progress_then_loads(store, tmp_path):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.scan import run_scan

    project = tmp_path / "p"
    project.mkdir()
    (project / "a.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    first = run_scan(project, store, mode="quick").scan_id
    (project / "a.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
    run_scan(project, store, mode="quick")
    backend = Backend(store)
    backend.openProject(str(project))
    steps = []
    backend.openingChanged.connect(lambda: steps.append(backend.property("openingStep")))
    backend.loadScanSmooth(first)
    assert backend.property("opening") != ""
    end = time.monotonic() + 20
    while backend.property("opening") and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert backend._scan["id"] == first and "讀取檢測紀錄" in steps and "完成" in steps
