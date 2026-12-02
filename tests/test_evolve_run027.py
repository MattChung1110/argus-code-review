"""第 27 輪:開完專案後把資料凍結,垃圾回收不再每次掃過幾十萬個物件;下一次載入前解除。"""
from __future__ import annotations

import gc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_load_steps_unfreeze_first_and_freeze_at_the_end():
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    load = source[source.index("    def _load_steps"):source.index("    def backToSetup")]
    assert load.index("gc.unfreeze()") < load.index("self._store.scan_info(scan_id)")
    assert load.rstrip().split("@Slot()")[0].rstrip().endswith("gc.freeze()")


def test_loading_a_scan_freezes_and_the_next_load_releases(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.scan import run_scan

    project = tmp_path / "p"
    project.mkdir()
    (project / "a.py").write_text("import os\n\ndef f(x):\n    return eval(x)\n", encoding="utf-8")
    result = run_scan(project, store, mode="quick")
    backend = Backend(store)
    gc.unfreeze()
    try:
        backend._load_scan(result.scan_id)
        assert gc.get_freeze_count() > 0
        steps = backend._load_steps(result.scan_id)
        next(steps)
        next(steps)                                   # 第一段之後:已經解除
        assert gc.get_freeze_count() == 0
    finally:
        gc.unfreeze()
