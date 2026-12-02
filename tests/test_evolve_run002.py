"""第 2 輪:每個按鈕都有圖示、快捷鍵(換頁、設定、側欄、清單)、錯誤訊息說出下一步。"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))

import static_metrics  # noqa: E402


def test_every_button_has_an_icon():
    ui = static_metrics.ui_metrics()
    assert ui["missing_icons"] == [] and ui["icon_pct"] == 100.0


def test_shortcut_tabs_follow_the_header_order():
    header = (UI / "ProjectHeader.qml").read_text(encoding="utf-8")
    pages = re.findall(r'\{ "page": "([\w-]+)"', header)
    keys = (UI / "Shortcuts.qml").read_text(encoding="utf-8")
    listed = re.findall(r'"([\w-]+)"', re.search(r"tabs: \[(.*?)\]", keys, re.S).group(1))
    assert listed == pages


def test_no_key_sequence_is_bound_twice():
    """同一組按鍵同時有兩個 Shortcut,Qt 兩個都不會觸發。"""
    seen: dict[str, str] = {}
    for path in UI.glob("*.qml"):
        text = path.read_text(encoding="utf-8")
        for single in re.findall(r'\bsequence:\s*"([^"]+)"', text):
            assert single not in seen, f"{single} 在 {seen.get(single)} 和 {path.name} 都有"
            seen[single] = path.name
        for many in re.findall(r"\bsequences:\s*\[([^\]]+)\]", text):
            for item in re.findall(r'"([^"]+)"|(StandardKey\.\w+)', many):
                key = item[0] or item[1]
                assert key not in seen, f"{key} 在 {seen.get(key)} 和 {path.name} 都有"
                seen[key] = path.name
    assert len(seen) >= 8


def test_error_messages_mostly_say_what_to_do_next():
    assert static_metrics.ux_metrics()["guidance_pct"] >= 70


SCRIPT = textwrap.dedent('''
    import os, shutil, sys, tempfile, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, Qt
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

    def press(key, mods=Qt.KeyboardModifier.ControlModifier):
        QTest.keyClick(window, key, mods)
        pump()

    pump(1.5)
    press(Qt.Key.Key_2); print("PAGE", backend.property("page"))
    press(Qt.Key.Key_Tab); print("PAGE", backend.property("page"))
    press(Qt.Key.Key_Comma); print("PAGE", backend.property("page"))
    before = backend.property("sidebarCollapsed")
    press(Qt.Key.Key_B); print("SIDEBAR", before != backend.property("sidebarCollapsed"))
    press(Qt.Key.Key_F1, Qt.KeyboardModifier.NoModifier)
    from PySide6.QtCore import QObject
    help = next(o for o in window.findChildren(QObject) if o.objectName() == "shortcutHelp")
    print("HELP", help.property("opened"))
    sys.stdout.flush()
    os._exit(0)
''')


def test_shortcuts_switch_pages_and_open_the_list(tmp_path):
    from factories import FIXTURES

    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(FIXTURES / "demo_shop")], env=env, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", timeout=120, check=False)
    lines = [l for l in done.stdout.splitlines() if l.startswith(("PAGE", "SIDEBAR", "HELP"))]
    assert lines == ["PAGE overview", "PAGE features", "PAGE settings", "SIDEBAR True", "HELP True"], done.stdout + done.stderr[-1500:]
