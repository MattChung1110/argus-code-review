"""第 3 代第 7 輪:補後端的測試(之前沒測到的設定、匯出與搜尋)。

用真的檢測在暫存資料夾做一個專案,打開它,再呼叫畫面會呼叫的動作;存檔對話框換成固定的路徑。
"""
from __future__ import annotations

from pathlib import Path

import pytest

APP = '''import os
import subprocess


def run(cmd):
    return subprocess.call(cmd, shell=True)


def load(name):
    return eval(name)


def total(items):
    return sum(items)
'''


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
    out = tmp_path / "out"
    out.mkdir()
    return backend, root, out


def _target(backend, monkeypatch, path: Path) -> None:
    monkeypatch.setattr(backend, "_ask_target", lambda *a, **k: str(path))


def test_noise_rule_switch_is_saved_per_project(opened):
    backend, root, _ = opened
    backend.setNoiseRule("rate", False)
    view = backend.property("noiseFilter")
    assert next(r for r in view["rules"] if r["key"] == "rate")["enabled"] is False
    backend.setNoiseRule("rate", False)                                   # 已經是關的:不重複存
    backend.setNoiseRule("nope", False)                                   # 不認得的類別:不理
    backend.setNoiseRule("rate", True)
    assert next(r for r in backend.property("noiseFilter")["rules"] if r["key"] == "rate")["enabled"] is True
    backend.setNoiseFilter(False)
    assert backend.property("noiseFilter")["on"] is False


def test_test_settings_and_custom_rules(opened, tmp_path):
    backend, _, _ = opened
    backend.saveTestSettings("pytest -q", str(tmp_path / "missing" / "python.exe"))   # 找不到的 Python:不存
    assert backend.testCommand != "pytest -q"
    backend.saveTestSettings("pytest -q", "")
    assert backend.testCommand == "pytest -q"
    backend.saveTestSettings("pytest -q", "")                                          # 一樣的設定:不重複存
    assert backend.saveCustomRules("沒有冒號的一行") != ""
    assert backend.saveCustomRules("") == ""


def test_search_functions(opened):
    backend, _, _ = opened
    every = backend.searchFunctions("")
    assert {"run", "load", "total"} <= {row["name"] for row in every}
    hits = backend.searchFunctions("TO")
    assert [row["name"] for row in hits] == ["total"]


def test_exports_go_where_asked_and_never_into_the_project(opened, monkeypatch):
    backend, root, out = opened
    _target(backend, monkeypatch, root / "inside.md")
    backend.exportLoopReport("progress")
    assert not (root / "inside.md").exists()
    _target(backend, monkeypatch, out / "progress.md")
    backend.exportLoopReport("progress")
    assert (out / "progress.md").read_text(encoding="utf-8").strip()
    _target(backend, monkeypatch, out / "trace.csv")
    backend.exportLoopReport("csv")
    assert (out / "trace.csv").is_file()
    backend.exportLoopReport("no-such-kind")
    _target(backend, monkeypatch, out / "tests.py")
    backend.exportTrialTests()                               # 還沒有執行過模擬資料:不存
    assert not (out / "test_tests.py").exists() and not (out / "tests.py").exists()   # 改名或照對話框的名字都不能寫
    _target(backend, monkeypatch, out / "followup.md")
    backend.exportFollowupPlan()                             # 沒有要延伸的問題
    assert not (out / "followup.md").exists()
    _target(backend, monkeypatch, out / "batch.md")
    backend.exportBatchReport("ARGUS-NONE")                  # 沒有這個批次
    assert not (out / "batch.md").exists() and not list(out.glob("修改結果報告*"))


def test_scan_clock_and_treemap_when_idle(opened):
    backend, _, _ = opened
    assert backend._scan_clock()["running"] is False
    tiles = backend._treemap_view()
    assert "tiles" in tiles and tiles["measured"] is False


def test_variants_through_the_backend(opened):
    import time

    from PySide6.QtCore import QCoreApplication

    backend, _, _ = opened
    row = next(r for r in backend._rows if "subprocess.call" in (r.get("snippet") or "") or "eval(" in (r.get("snippet") or ""))
    assert backend.property("variants")["active"] is False
    backend.findVariants("no-such-fingerprint")
    assert backend.property("variants")["active"] is False
    backend.findVariants(row["fingerprint"])
    end = time.monotonic() + 10
    view = backend.property("variants")
    while view.get("loading") and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
        view = backend.property("variants")
    assert view["active"] and view["fingerprint"] == row["fingerprint"] and "total" in view
