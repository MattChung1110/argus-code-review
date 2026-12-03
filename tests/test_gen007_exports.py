"""第 7 代第 5 輪:補測試(後端的匯出:存的位置不能在專案裡、檔名、沒有東西時說明)。

存檔對話框換成固定的路徑;開瀏覽器換成記下網址。
"""
from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def opened(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                 encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    target = {"path": ""}
    monkeypatch.setattr(Backend, "_ask_target", lambda self, *a, **k: target["path"])
    return backend, root, target


def test_trial_tests_export(opened, tmp_path, monkeypatch):
    backend, root, target = opened
    monkeypatch.setattr(type(backend), "trial_tests", lambda self: "")
    backend.exportTrialTests()
    assert "還沒有執行過的測試" in backend._notice
    monkeypatch.setattr(type(backend), "trial_tests", lambda self: "def test_x():\n    assert True\n")
    target["path"] = ""
    backend.exportTrialTests()                                        # 取消存檔:什麼都不做
    target["path"] = str(root / "tests" / "x.py")
    backend.exportTrialTests()
    assert "不寫入被檢測的專案" in backend._notice and not (root / "tests").exists()
    target["path"] = str(tmp_path / "out" / "trial.py")
    (tmp_path / "out").mkdir()
    backend.exportTrialTests()
    assert (tmp_path / "out" / "test_trial.py").read_text(encoding="utf-8").startswith("def test_x")


def test_batch_report_export(opened, tmp_path, monkeypatch):
    backend, root, target = opened
    backend.exportBatchReport("沒有這一批")                            # 找不到批次:不問存在哪裡
    monkeypatch.setattr(type(backend), "batch_report_text", lambda self, batch: f"# {batch}\n")
    target["path"] = str(root / "r.md")
    backend.exportBatchReport("B1")
    assert "不能存在被檢測的專案資料夾裡" in backend._notice and not (root / "r.md").exists()
    target["path"] = str(tmp_path / "r.md")
    backend.exportBatchReport("B1")
    assert (tmp_path / "r.md").read_text(encoding="utf-8") == "# B1\n" and "r.md" in backend._notice


def _wait_job(backend, timeout=60):
    import time

    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while backend.job and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert not backend.job


def test_open_report_writes_html(opened, monkeypatch):
    from codereview.desktop import backend as module

    backend, _root, _target = opened
    urls = []
    monkeypatch.setattr(module.QDesktopServices, "openUrl", lambda url: urls.append(url.toLocalFile()))
    path = backend.openReport()                    # 第 38 代起在背景寫,寫好才打開
    _wait_job(backend)
    assert path.endswith(".html") and urls and "<html" in Path(path).read_text(encoding="utf-8").lower()
    empty = module.Backend(backend._store)
    assert empty.openReport() == ""


def test_followup_and_fix_plan_refuse_bad_places(opened, tmp_path, monkeypatch):
    backend, root, target = opened
    monkeypatch.setattr(type(backend), "_followup_rows", lambda self: [])
    backend.exportFollowupPlan()
    assert "沒有需要延伸的問題" in backend._notice
    target["path"] = str(root / "plan.md")
    backend.exportFixPlan()
    assert "不能存在被檢測的專案資料夾裡" in backend._notice and not (root / "plan.md").exists()
    target["path"] = ""
    backend.exportFixPlan()                                            # 取消:沒有新的訊息
    assert "不能存在" in backend._notice


def test_diagnostics_export_cancelled(opened, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    backend, _root, _target = opened
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    before = backend._notice
    backend.exportDiagnostics()
    assert backend._notice == before
