"""第 8 代第 8 輪:補測試(植入測試從介面跑、舊格式的植入結果、題庫結果)。"""
from __future__ import annotations

import time


def _wait(until, timeout=120):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert until()


def test_seeded_test_runs_from_the_backend(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import sqlite3\n\n\ndef find(db, name):\n    if not name:\n        return None\n"
                                 "    return db.execute('SELECT * FROM t WHERE n = ?', (name,))\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    backend.runSeededTest(False)
    assert backend.seededBusy
    backend.runSeededTest(False)                                           # 跑的時候再按:不會開第二個
    _wait(lambda: not backend.seededBusy)
    view = backend.seededTest
    assert view["ready"] and view["total"]["planted"] >= 1 and view["withAi"] is False


def test_old_seeded_results_are_read(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.trust import seeded

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend._project_path = str(tmp_path)
    old = {"root": str(tmp_path), "at": "2026-01-01T10:00:00", "mode": "quick",
           "seeds": [{"kind": "sql", "outcome": "caught", "by": ["B608"]}, {"kind": "sql", "outcome": "missed", "by": []}],
           "kinds": [{"kind": "sql", "label": "SQL"}], "total": {"planted": 2}}
    monkeypatch.setattr(seeded, "load", lambda root: old)
    view = backend._seeded_view()
    assert view["ready"] and [s["program"] for s in view["seeds"]] == [True, False]
    assert view["kinds"][0]["kind"] == "sql" and view["withAi"] is False


def test_benchmark_results_are_saved_and_reported(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.trust import benchmark

    QApplication.instance() or QApplication([])
    saved = []
    monkeypatch.setattr(benchmark, "save", saved.append)
    backend = Backend(store)
    backend._on_benchmark({"overall": {"cases": 40, "recall": 0.9, "precision": 0.8}})
    assert saved and "召回率 90%" in backend._notice
    backend._on_benchmark_failed("逾時")
    assert "題庫沒有跑完:逾時" in backend._notice
