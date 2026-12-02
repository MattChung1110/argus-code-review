"""第 11 代:每一個介面按得到的動作(Slot),在真的檢測結果上用「空的」或「第一個問題」當參數按一次,不丟例外。

畫面上的按鈕都接到這些動作;一個動作在某種資料下出錯(少了欄位、空的清單),按下去就沒反應或整個程式出錯。
會開對話框的換成「取消」,開瀏覽器或編輯器的換成什麼都不做;會開新行程、連網、用 AI、動到金鑰的不在這裡按。
"""
from __future__ import annotations

import inspect

import pytest

SKIP = {
    # 開新的行程或跑很久
    "startScan", "startVerifyScan", "runSeededTest", "runBenchmark", "startLiveUi", "runTrial", "runTrialCase",
    "runAllTrials", "refreshTools", "runCleanup",
    # 連網或用 AI
    "testAiConnection", "testOllama", "checkUpdate", "askQuestion", "suggestFix", "suggestModulesWithAi",
    "reviewFixReportWithAi",
    # 金鑰、還原備份、開編輯器
    "saveApiKey", "clearApiKey", "restoreData", "openInEditor",
}


@pytest.fixture
def scanned(store, tmp_path, monkeypatch):
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QFileDialog

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))
    root = tmp_path / "proj"
    (root / "pkg").mkdir(parents=True)
    (root / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (root / "pkg" / "app.py").write_text("import subprocess\nimport sqlite3\n\n\ndef run(cmd):\n"
                                         "    return subprocess.call(cmd, shell=True)\n\n\n"
                                         "def find(db, name):\n    return db.execute(\"SELECT * FROM u WHERE n = '\" + name + \"'\")\n",
                                         encoding="utf-8")
    (root / "pkg" / "views.py").write_text("from pkg.app import run\n\n\ndef show(x):\n    return run(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def _slots():
    from codereview.desktop.backend import Backend

    return sorted(name for name, value in Backend.__dict__.items()
                  if callable(value) and hasattr(value, "_slots") and name not in SKIP)


def _arguments(function, backend, root) -> list:
    fingerprint = backend._rows[0]["fingerprint"] if backend._rows else ""
    out = []
    for name, param in list(inspect.signature(function).parameters.items())[1:]:
        if param.default is not inspect.Parameter.empty:
            break
        kind = param.annotation if isinstance(param.annotation, str) else getattr(param.annotation, "__name__", "")
        lowered = name.lower()
        if "int" in kind:
            out.append(0)
        elif "bool" in kind:
            out.append(False)
        elif "float" in kind:
            out.append(0.0)
        elif "list" in kind:
            out.append([])
        elif "fingerprint" in lowered:
            out.append(fingerprint)
        elif lowered in ("path", "root", "root_path", "folder"):
            out.append(str(root))
        else:
            out.append("")
    return out


def test_every_slot_can_be_pressed(scanned):
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.backend import Backend, wait_for_threads

    backend, root = scanned
    names = _slots()
    assert len(names) > 120
    failures = []
    for name in names:
        function = Backend.__dict__[name]
        try:
            getattr(backend, name)(*_arguments(function, backend, root))
        except Exception as exc:  # noqa: BLE001 - 收集起來一次報
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
        QCoreApplication.processEvents()
        if backend._project_path != str(root):                       # 有的動作會關掉專案:再打開,下一個才有資料
            backend.openProject(str(root))
    wait_for_threads(20.0)
    assert not failures, failures[:30]


def test_every_slot_without_a_project(store, monkeypatch):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtGui import QDesktopServices
    from PySide6.QtWidgets import QApplication, QFileDialog

    from codereview.desktop.backend import Backend, wait_for_threads

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: ("", "")))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    monkeypatch.setattr(QDesktopServices, "openUrl", staticmethod(lambda *a, **k: True))
    backend = Backend(store)
    failures = []
    for name in _slots():
        if name in ("removeProject", "openProject", "openProjectSmooth", "setProjectPath", "addProjectPath"):
            continue
        try:
            getattr(backend, name)(*_arguments(Backend.__dict__[name], backend, ""))
        except Exception as exc:  # noqa: BLE001
            failures.append(f"{name}: {type(exc).__name__}: {exc}")
        QCoreApplication.processEvents()
    wait_for_threads(20.0)
    assert not failures, failures[:30]
