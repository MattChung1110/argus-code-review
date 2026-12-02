"""第 5 輪:P0 功能補齊鍵盤操作、三種狀態、錯誤說明、稽核紀錄;安裝與解除安裝有實際執行的測試。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


@pytest.mark.skipif(sys.platform != "win32" or shutil.which("powershell") is None, reason="只有 Windows 有安裝腳本")
def test_installer_installs_and_uninstalls_without_touching_the_records(tmp_path):
    source = tmp_path / "Argus"
    source.mkdir()
    (source / "Argus.exe").write_bytes(b"")
    for name in ("install.ps1", "uninstall.ps1"):
        shutil.copy(ROOT / "packaging" / name, source / name)
    local, roaming, desktop = tmp_path / "local", tmp_path / "roaming", tmp_path / "desktop"
    start_menu = roaming / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    for folder in (local, start_menu, desktop):
        folder.mkdir(parents=True)
    env = {**os.environ, "LOCALAPPDATA": str(local), "APPDATA": str(roaming)}

    def run(script: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
                               "-Desktop", str(desktop)], env=env, capture_output=True, timeout=120, check=False)

    done = run(source / "install.ps1")
    target = local / "Programs" / "Argus"
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert (target / "Argus.exe").is_file() and (target / "uninstall.ps1").is_file()
    assert (start_menu / "Argus.lnk").is_file() and (desktop / "Argus.lnk").is_file()

    records = local / "CodeReviewApp"
    records.mkdir()
    (records / "codereview.db").write_bytes(b"keep")
    done = run(target / "uninstall.ps1")
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    assert not target.exists() and not (start_menu / "Argus.lnk").exists() and not (desktop / "Argus.lnk").exists()
    assert (records / "codereview.db").read_bytes() == b"keep"                   # 檢測紀錄保留


def test_installer_scripts_keep_the_bom_for_windows_powershell():
    for name in ("install.ps1", "uninstall.ps1"):
        assert (ROOT / "packaging" / name).read_bytes().startswith(b"\xef\xbb\xbf")   # 5.1 沒有 BOM 會把中文讀壞


def test_adding_a_new_project_is_audited_once(store, sample_project):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend.addProjectPath(str(sample_project))
    backend.addProjectPath(str(sample_project))                   # 再選一次只是打開,不是新增
    added = [r for r in store.audit_rows() if r["action"] == "project_added"]
    assert len(added) == 1 and added[0]["actionLabel"] == "新增專案"
    assert added[0]["target"] == str(Path(sample_project).resolve())


def test_most_clickable_things_have_an_accessible_name():
    import static_metrics

    ux = static_metrics.ux_metrics()
    assert ux["a11y_pct"] >= 60, ux["a11y_pct"]


def test_overview_and_findings_explain_failed_tools_and_point_to_checks():
    for name in ("OverviewPage.qml", "FindingsPage.qml"):
        text = (UI / name).read_text(encoding="utf-8")
        assert 't.state === "failed"' in text and 'Backend.setPage("checks")' in text
    findings = (UI / "FindingsPage.qml").read_text(encoding="utf-8")
    assert "正在載入問題" in findings and "清除篩選" in findings and "Spinner" in findings
    assert "正在開啟" in (UI / "ProjectsPage.qml").read_text(encoding="utf-8")


def test_keyboard_helpers_exist_where_the_p0_features_are():
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    assert "function rowKeys(" in constants and "function revealInFlickable(" in constants
    assert "Keys.onReturnPressed" in (UI / "ActionButton.qml").read_text(encoding="utf-8")
    assert "Keys.onLeftPressed" in (UI / "Segmented.qml").read_text(encoding="utf-8")
    launch = (UI / "LaunchPage.qml").read_text(encoding="utf-8")
    assert "scopes.step(tab.index, 1)" in launch and "tab.visualFocus" in launch
    for name in ("ProjectsPage.qml", "OverviewPage.qml", "HistoryPage.qml"):
        assert "Constants.rowKeys(" in (UI / name).read_text(encoding="utf-8"), name


SCRIPT = textwrap.dedent('''
    import os, shutil, sys, tempfile, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from codereview.desktop import app as desktop_app
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store
    home = Path(os.environ.get("CODEREVIEW_HOME") or tempfile.mkdtemp()) / "work"   # 放在測試的暫存資料夾底下,跑完會被清掉
    home.mkdir(parents=True, exist_ok=True)
    store = Store(f"sqlite:///{(home / 'db.sqlite').as_posix()}")
    backend = Backend(store, settings=Settings(home / "settings.json"))
    roots = []
    for name in ("alpha", "beta"):
        shutil.copytree(sys.argv[1], home / name)
        store.add_project(str(home / name))
        roots.append(str((home / name).resolve()))
    engine = desktop_app.create_engine(backend)
    window = engine.rootObjects()[0]
    window.show(); window.requestActivate()

    def pump(seconds=0.4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents(); time.sleep(0.005)

    pump(1.5)
    backend.setPage("projects"); pump(1.0)
    def items(root):                                  # 清單的列不是視窗的 QObject 子物件,要走畫面上的樹
        for child in root.childItems():
            yield child
            yield from items(child)

    rows = {}
    for item in items(window.contentItem()):
        data = item.property("modelData")
        if isinstance(data, dict) and "rootPath" in data and item.property("hoverEnabled") is not None and item.isVisible():
            rows[str(Path(data["rootPath"]).resolve())] = item
    print("ROWS", len([r for r in roots if r in rows]))
    ordered = sorted((r for r in roots if r in rows), key=lambda r: rows[r].property("index"))   # 清單上的順序
    first, second = rows[ordered[0]], rows[ordered[1]]
    first.forceActiveFocus(Qt.FocusReason.TabFocusReason); pump(0.3)
    print("FOCUS0", first.hasActiveFocus())
    QTest.keyClick(window, Qt.Key.Key_Down); pump(0.3)
    print("FOCUS1", second.hasActiveFocus())
    QTest.keyClick(window, Qt.Key.Key_Return); pump(3.0)
    print("OPENED", str(Path(backend.property("projectPath")).resolve()) == ordered[1])
    sys.stdout.flush()
    os._exit(0)
''')


def test_project_list_works_with_the_keyboard(tmp_path):
    from factories import FIXTURES

    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(FIXTURES / "demo_shop")], env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=180, check=False)
    lines = [line for line in done.stdout.splitlines() if line.startswith(("ROWS", "FOCUS", "OPENED"))]
    assert lines == ["ROWS 2", "FOCUS0 True", "FOCUS1 True", "OPENED True"], done.stdout + done.stderr[-2000:]


def test_backup_and_restore_are_audited_by_file_name_only(tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication, QFileDialog

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.storage.db import Store

    store = Store()                                   # 備份的是資料夾裡那一份資料庫(測試用暫存的資料夾)
    backend = Backend(store)
    target = tmp_path / "out" / "backup.zip"
    target.parent.mkdir()
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(target), "")))
    backend.backupData()
    end = time.monotonic() + 20
    while time.monotonic() < end and not any(r["action"] == "backup" for r in store.audit_rows()):
        QCoreApplication.processEvents()
        time.sleep(0.02)
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(target), "")))
    backend.restoreData()
    rows = {r["action"]: r for r in store.audit_rows()}
    assert target.is_file() and "backup" in rows and "restore_staged" in rows
    assert rows["backup"]["detail"] == {"file": "backup.zip"}                 # 只記檔名,不記完整路徑


def test_tour_and_incident_list_can_be_used_with_the_keyboard():
    tour = (UI / "TourDialog.qml").read_text(encoding="utf-8")
    assert "onOpened: nextButton.forceActiveFocus" in tour and "CloseOnEscape" in tour
    settings = (UI / "SettingsPage.qml").read_text(encoding="utf-8")
    start = settings.index('objectName: "incidentRow"')
    block = settings[start:start + 1200]
    assert "activeFocusOnTab: true" in block and "Qt.Key_Space" in block and "nextItemInFocusChain" in block
