"""第 11 代第 5 輪:補測試(網狀圖的函式呼叫與資料流配對、檢測範圍的模組圖)。"""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def scanned(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    for folder in ("api", "core"):
        (root / folder).mkdir(parents=True)
        (root / folder / "__init__.py").write_text("", encoding="utf-8")
    (root / "core" / "db.py").write_text("import sqlite3\n\n\ndef save(conn, x):\n    conn.execute('INSERT INTO orders VALUES (?)', (x,))\n\n\n"
                                         "def find(x):\n    return eval(x)\n", encoding="utf-8")
    (root / "api" / "views.py").write_text("from core.db import find, save\n\n\ndef show(conn, x):\n"
                                           "    save(conn, x)\n    return find(x)\n\n\ndef read(conn):\n"
                                           "    return conn.execute('SELECT * FROM orders').fetchall()\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_neuro_calls_from_files_for_old_scans(scanned):
    backend, _root = scanned
    stored = backend._neuro_calls()
    backend._scan.setdefault("extra", {}).pop("calls", None)               # 舊的檢測沒有存呼叫:從檔案算
    rebuilt = backend._neuro_calls()
    assert isinstance(rebuilt, list) and all(len(item) == 4 for item in rebuilt)
    assert len(rebuilt) >= len(stored) or rebuilt == stored
    backend._state = "scanning"
    assert backend._neuro_calls() == [] and backend._neuro_data_pairs() == [] and backend._neuro_symbols() == []


def test_neuro_data_pairs_link_writers_and_readers(scanned):
    backend, _root = scanned
    paths = [block["path"] for block in backend._neuro.blocks()]
    assert "core/db.py" in paths and "api/views.py" in paths
    real = list(backend._flow_rows)
    backend._flow_rows = real + [{**(real[0] if real else {}), "path": "core/db.py", "symbol": "core.db.save",
                                  "tablesWritten": ["orders"], "tablesRead": []},
                                 {**(real[0] if real else {}), "path": "api/views.py", "symbol": "api.views.read",
                                  "tablesRead": ["orders"], "tablesWritten": []}]
    backend._cache.clear()
    pairs = backend._neuro_data_pairs()
    assert [paths.index("core/db.py"), paths.index("api/views.py")] in pairs


def test_module_map_follows_the_scope(scanned):
    from PySide6.QtCore import QCoreApplication

    backend, _root = scanned
    deadline = time.monotonic() + 30
    while backend._module_map().get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    shape = backend._module_map()
    keys = {n["key"] for n in shape["nodes"]}
    assert {"api", "core"} <= keys and all(n["selected"] for n in shape["nodes"])     # 全專案:全部算選到
    backend.setScanScopeKind("modules")
    backend.toggleScanModule("core")
    shape = backend._module_map()
    chosen = {n["key"] for n in shape["nodes"] if n["selected"]}
    assert "core" in chosen and "api" not in chosen
