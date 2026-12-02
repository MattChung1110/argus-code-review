"""第 6 輪:顏色收進設計代號;命令面板(Ctrl+K)與跨頁搜尋。"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_hard_coded_colors_stay_under_the_level_three_limit():
    import static_metrics

    assert static_metrics.ui_metrics()["hardcoded_colors"] <= 120


def test_every_constants_name_used_by_the_pages_exists():
    constants = (UI / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    defined = set(re.findall(r"\bproperty\s+[\w<>]+\s+(\w+)\s*:", constants)) | set(re.findall(r"\bfunction\s+(\w+)\s*\(", constants))
    defined |= set(re.findall(r"^\s*property\s+[\w<>]+\s+(\w+)\s*$", constants, re.M))
    used: dict[str, str] = {}
    for path in (UI / "CodeReviewContent").glob("*.qml"):
        code = re.sub(r"//[^\n]*", "", path.read_text(encoding="utf-8"))          # 註解裡的例子不算
        for name in re.findall(r"\bConstants\.(\w+)", code):
            used.setdefault(name, path.name)
    missing = {name: where for name, where in used.items() if name not in defined}
    assert not missing, missing


def test_each_colour_token_is_defined_once():
    constants = (UI / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    names = re.findall(r"readonly property color (\w+):", constants)
    assert len(names) == len(set(names))


def _backend(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    return Backend(store)


def test_palette_search_finds_findings_files_and_projects(store, sample_project):
    from codereview.scan import run_scan

    run_scan(sample_project, store=store, mode="quick")
    backend = _backend(store)
    backend.openProject(str(sample_project))
    some = backend._rows[0]
    words = Path(some["file_path"]).name
    results = backend.paletteSearch(words)
    kinds = {r["kind"] for r in results}
    assert "file" in kinds and "finding" in kinds
    assert all(words.lower() in (r["label"] + r["detail"]).lower() for r in results if r["kind"] != "project")
    assert sum(r["kind"] == "finding" for r in results) <= backend.PALETTE_LIMIT
    assert backend.paletteSearch(Path(sample_project).name)[0]["kind"] == "project"
    assert backend.paletteSearch("   ") == []
    two = backend.paletteSearch(f"{some['rule_id']} {words}")                 # 幾個字都要符合
    assert two and all(r["kind"] != "finding" or r["key"] for r in two)


def test_palette_is_wired_to_ctrl_k_and_mirrored_in_the_mock():
    shortcuts = (UI / "CodeReviewContent" / "Shortcuts.qml").read_text(encoding="utf-8")
    assert '"Ctrl+K"' in shortcuts and "paletteRequested" in shortcuts
    assert "CommandPalette {" in (UI / "CodeReviewContent" / "Screen01.ui.qml").read_text(encoding="utf-8")
    assert "function paletteSearch(" in (UI / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")


SCRIPT = textwrap.dedent('''
    import os, shutil, sys, tempfile, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, QObject, Qt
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
    project = home / "demo"
    shutil.copytree(sys.argv[1], project)
    backend.setProjectPath(str(project))
    engine = desktop_app.create_engine(backend)
    window = engine.rootObjects()[0]
    window.show(); window.requestActivate()

    def pump(seconds=0.4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents(); time.sleep(0.005)

    pump(1.5)
    QTest.keyClick(window, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier); pump(0.5)
    palette = next(o for o in window.findChildren(QObject) if o.objectName() == "commandPalette")
    print("OPEN", palette.property("opened"))
    query = next(o for o in window.findChildren(QObject) if o.objectName() == "paletteQuery")
    print("FOCUS", query.property("activeFocus"))
    query.setProperty("text", sys.argv[2]); pump(0.6)
    print("RESULTS", len(palette.property("results").toVariant()) > 0)
    QTest.keyClick(window, Qt.Key.Key_Return); pump(0.6)
    print("PAGE", backend.property("page"), palette.property("opened"))
    sys.stdout.flush()
    os._exit(0)
''')


def test_ctrl_k_opens_the_palette_and_enter_goes_there(tmp_path):
    from factories import FIXTURES

    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(FIXTURES / "demo_shop"), "所有專案"], env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, check=False)
    lines = [line for line in done.stdout.splitlines() if line.startswith(("OPEN", "FOCUS", "RESULTS", "PAGE"))]
    assert lines == ["OPEN True", "FOCUS True", "RESULTS True", "PAGE projects False"], done.stdout + done.stderr[-2000:]
