"""第 38 代 R10-2:離開較重的頁(知識庫、檢查項目)後 15 秒內換語言,頁面重新建立到一半時不會被「離開後拿掉」打斷。

以前:換語言時沒在看的頁也重新翻譯、裡面的清單分批重建;PageSlot 的拿掉計時器剛好在這時候到,整頁被拿掉,
QML 出「Object or context destroyed during incubation」(打包版冒煙測試 R9-1 抓到的)。
現在:拿掉之前先看有沒有東西還在建立(Loader 還在載入,或 Backend.building()),有就過一下再拿。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def test_page_slot_waits_for_building_before_releasing():
    slot = (UI / "PageSlot.qml").read_text(encoding="utf-8")
    assert "property alias releaseDelay: releaseTimer.interval" in slot and "interval: 15000" in slot
    assert "slot.status === Loader.Loading || Backend.building()" in slot
    assert "retryTimer.restart()" in slot and "retryTimer.stop()" in slot      # 回到這一頁就不再拿掉
    assert "if (!slot.shown && !slot.preload) slot.visited = false" in slot


def test_backend_building_is_false_without_an_engine(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    assert backend.building() is False


def test_smoke_no_longer_releases_pages_by_hand():
    """冒煙測試不再自己先拿掉頁面、也不再等頁面建好才換語言:測的是使用者實際會遇到的情形。"""
    smoke = (ROOT / "src" / "codereview" / "desktop" / "smoke.py").read_text(encoding="utf-8")
    assert "_release_pages" not in smoke and "_settle" not in smoke


SCRIPT = textwrap.dedent('''
    import json, sys, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import app as desktop_app, smoke
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan
    from codereview.storage.db import Store, data_dir

    home = Path(sys.argv[1])
    project = home / "demo"
    smoke._write_sample(project)
    store = Store()
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    app = QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(data_dir() / "settings.json"))
    warnings = []
    engine = desktop_app.create_engine(backend, on_warnings=warnings.extend)
    window = engine.rootObjects()[0]
    window.show()

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)
            if (backend.property("trustRequest") or {}).get("kind"):
                backend.declineTrust()

    def loading():
        return any(i.inherits("QQuickLoader") and i.property("active") and i.property("item") is None
                   for i in window.findChildren(QQuickItem))

    pump(1)
    backend.openProject(str(project))
    pump(1.5)
    slots = {}
    for item in window.findChildren(QQuickItem):
        if item.inherits("QQuickLoader") and item.property("release") is True:
            slots[item.objectName() or str(id(item))] = item
    rounds = []
    for language in ("ja", "de", "en"):
        for s in slots.values():
            s.setProperty("releaseDelay", 3000)                 # 15 秒太久:測試用 3 秒
        for page in ("knowledge", "checks", "overview"):
            backend.setPage(page)
            pump(0.3)
            end = time.monotonic() + 20
            while loading() and time.monotonic() < end:
                pump(0.05)
        left = [s for s in slots.values() if s.property("visited") and not s.property("shown")]
        before = len(warnings)
        backend.setLanguage(language)            # 剛離開知識庫、檢查項目:它們跟著重新翻譯、清單分批重建
        time.sleep(3.2)                          # 畫面的執行緒被佔住:拿掉的時間到了,重建還沒做完
        pump(4)
        rounds.append({"language": language, "left": len(left), "warnings": warnings[before:],
                       "releasedLater": [not s.property("visited") for s in left]})
    revisit = {}
    for page in ("knowledge", "checks"):
        backend.setPage(page)
        pump(0.3)
        end = time.monotonic() + 20
        while loading() and time.monotonic() < end:
            pump(0.05)
        shown = [s for s in slots.values() if s.property("shown")]
        revisit[page] = bool(shown) and all(s.property("visited") and s.property("item") is not None for s in shown)
    backend.setPage("overview")
    backend.setLanguage("zh_TW")
    pump(1)
    print("RESULT" + json.dumps({"rounds": rounds, "revisit": revisit, "warnings": warnings}, ensure_ascii=False))
''')


@pytest.fixture(scope="module")
def walk(tmp_path_factory):
    home = tmp_path_factory.mktemp("r10_release")
    script = home / "walk.py"
    script.write_text(SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QPA_FONTDIR": r"C:\Windows\Fonts",
           "CODEREVIEW_HOME": str(home / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_MEMORY_RESERVE_MB": "200", "CODEREVIEW_LANG": "zh_TW", "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, str(script), str(home)], capture_output=True, text=True, encoding="utf-8",
                          env=env, timeout=600, cwd=str(home))
    line = next((l for l in done.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, done.stdout[-2000:] + done.stderr[-3000:]
    return json.loads(line[len("RESULT"):])


def test_switching_language_right_after_leaving_heavy_pages_has_no_incubation_warning(walk):
    for one in walk["rounds"]:
        assert one["left"] >= 2, one                         # 知識庫與檢查項目都剛離開、還沒拿掉
        assert one["warnings"] == [], one
    assert not any("incubation" in w for w in walk["warnings"]), walk["warnings"]


def test_left_pages_are_still_released_after_rebuilding(walk):
    for one in walk["rounds"]:
        assert all(one["releasedLater"]), one                # 建好之後照樣拿掉,記憶體一樣省下來


def test_released_pages_load_again_when_visited(walk):
    assert walk["revisit"] == {"knowledge": True, "checks": True}
