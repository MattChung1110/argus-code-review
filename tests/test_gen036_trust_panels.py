"""第 36 代 R1-1:可信度頁的重計算(篩掉的誤報、每種檢測方式、CWE Top 25、不準的規則、稽核紀錄)改在背景算。

切到可信度頁時 trustPanels 先回傳 loading,不在畫面執行緒算;算好之後內容和單獨讀各屬性一樣,
而且各屬性的快取也換成背景算好的那一份(不會再在畫面執行緒重算一次)。
"""
from __future__ import annotations

import time

import pytest

APP = '''import subprocess


def run(cmd):
    return subprocess.call(cmd, shell=True)


def load(name):
    return eval(name)
'''

PARTS = ("noiseFilter", "modeCoverage", "ruleStats", "cwe25", "audit", "auditCheck")


@pytest.fixture
def opened(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text(APP, encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend


def _wait(backend) -> dict:
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + 20
    panels = backend.property("trustPanels")
    while panels.get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
        panels = backend.property("trustPanels")
    return panels


def test_trust_panels_compute_off_the_gui_thread(opened, monkeypatch):
    import threading

    from codereview.trust import coverage

    backend = opened
    for name in PARTS:
        backend._cache.pop(name, None)
    gui = threading.current_thread()
    threads = []
    real = coverage.by_mode
    monkeypatch.setattr(coverage, "by_mode", lambda *a, **k: threads.append(threading.current_thread()) or real(*a, **k))

    first = backend.property("trustPanels")
    assert first["loading"] is True                          # 第一次讀:不等,先給空的並標上 loading
    assert first["cwe25"] == [] and first["modeCoverage"]["rows"] == []
    panels = _wait(backend)
    assert panels["loading"] is False
    assert threads and all(t is not gui for t in threads)    # 重計算在背景執行緒

    calls = len(threads)
    # 各屬性讀到的就是背景算好的那一份,不再在畫面執行緒重算
    assert backend.property("modeCoverage") == panels["modeCoverage"]
    assert backend.property("cweCoverage") == panels["cwe25"]
    assert backend.property("noiseFilter") == panels["noiseFilter"]
    assert backend.property("ruleStats") == panels["ruleStats"]
    assert backend.property("auditCheck")["ok"] is True
    assert [r["action"] for r in backend.property("auditRows")] == [r["action"] for r in panels["audit"]]
    assert len(threads) == calls
    assert panels["cwe25"] and panels["noiseFilter"]["rules"]


def test_trust_panels_recompute_when_inputs_change(opened):
    backend = opened
    _wait(backend)
    assert backend.property("trustPanels")["loading"] is False   # 算好了:再讀直接用快取
    backend.setNoiseRule("rate", False)                           # 換了設定:重算,算好之後是新的
    panels = _wait(backend)
    assert next(r for r in panels["noiseFilter"]["rules"] if r["key"] == "rate")["enabled"] is False


def test_trust_parts_still_work_without_the_page(opened):
    backend = opened
    for name in PARTS:
        backend._cache.pop(name, None)
    # 沒有經過可信度頁(例如測試、其他呼叫的地方):單獨讀照樣當場算出來
    assert backend.property("modeCoverage")["modes"]
    assert backend.property("cweCoverage")
    assert backend.property("auditCheck")["ok"] is True
