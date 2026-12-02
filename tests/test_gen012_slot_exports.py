"""第 12 代:每一個動作再按一次,這次存檔對話框回答一個真的位置(專案以外),匯出的路徑都走過一遍。

開檔的對話框回答一個不存在的檔案(讀不到時要說明,不能出錯);開新行程、連網、用 AI、動到金鑰的仍然不按。
"""
from __future__ import annotations

import re

import pytest


@pytest.fixture
def scanned(store, tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QFileDialog

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    out = tmp_path / "out"
    out.mkdir()
    counter = {"n": 0}

    def save_name(_parent=None, _title="", default="", pattern="", *a, **k):
        counter["n"] += 1
        found = re.search(r"\*\.([\w.]+)", pattern or "") or re.search(r"\.(\w+)$", default or "")
        suffix = found.group(1) if found else "txt"
        return str(out / f"file{counter['n']}.{suffix}"), pattern

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save_name))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(tmp_path / "missing.md"), "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n\n\n"
                                         "def load(x):\n    return eval(x)\n", encoding="utf-8")
    (root / "requirements.txt").write_text("requests==2.31.0\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root, out


def test_every_slot_with_real_save_locations(scanned):
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.backend import Backend, wait_for_threads
    from tests_helpers_slots import arguments, slots

    backend, root, out = scanned
    failures = []
    for name in slots(extra_skip={"exportDiagnostics", "backupData"}):          # 這兩個要讀整個資料夾、壓縮:另外測
        try:
            getattr(backend, name)(*arguments(Backend.__dict__[name], backend, root))
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
        for _ in range(3):
            QCoreApplication.processEvents()
        if backend._project_path != str(root):
            backend.openProject(str(root))
    wait_for_threads(30.0)
    for _ in range(20):
        QCoreApplication.processEvents()
    assert not failures, failures[:30]
    written = sorted(p.suffix for p in out.iterdir())
    assert {".csv", ".md", ".json"} <= set(written), written      # Excel 與 PDF 在背景寫,這裡不等
    # 匯出不能寫進被檢測的專案資料夾:專案裡不能出現匯出的檔案類型(專案本身只有程式檔)
    exported = {".csv", ".md", ".json", ".xlsx", ".pdf", ".html", ".sarif", ".zip"}
    assert not [p for p in root.rglob("*") if p.suffix in exported], [p for p in root.rglob("*") if p.suffix in exported]
