"""側欄的晶體是程式的狀態燈:按下按鈕會通知它、運算中有一個總開關。

按鈕的測試在另一個行程裡跑:同一個行程裡建立第二個 QML 引擎之後,主畫面會載入失敗
(Qt 的型別登錄只認第一個引擎),會連帶弄壞 tests/test_desktop.py。
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap

import pytest
from PySide6.QtWidgets import QApplication

from codereview.desktop.backend import Backend

SCRIPT = textwrap.dedent('''
    import os, sys
    from PySide6.QtCore import QCoreApplication, QObject, QPoint, QPointF, Qt, QUrl, Signal
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    from codereview.desktop import app as desktop_app

    class Fake(QObject):
        poked = Signal()

    app = QApplication([])
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import QtQuick.Controls
    Window {
        width: 400; height: 300; visible: true
        Button { objectName: "go"; x: 40; y: 40; width: 120; height: 40; text: "go" }
        Button { objectName: "off"; x: 40; y: 120; width: 120; height: 40; text: "off"; enabled: false }
        Rectangle { x: 240; y: 40; width: 100; height: 100; color: "gray" }
    }
    """, QUrl())
    window = component.create()
    assert window is not None, component.errorString()
    backend = Fake()
    watcher = desktop_app.ButtonWatcher(backend)
    window.installEventFilter(watcher)
    pokes = []
    backend.poked.connect(lambda: pokes.append(1))

    def press(x, y):
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(x, y))
        for _ in range(30):
            QCoreApplication.processEvents()
        return len(pokes)

    for _ in range(30):
        QCoreApplication.processEvents()
    found = desktop_app.ButtonWatcher.button_at(window, QPointF(100, 60))
    print("NAME", found.objectName() if found is not None else None)
    # 按鈕、不是按鈕的方塊、空白處、停用的按鈕、再按一次按鈕
    print("COUNTS", press(100, 60), press(290, 90), press(380, 280), press(100, 140), press(100, 60))
''')


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_pressing_a_button_pokes_the_mark_but_other_places_do_not():
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", SCRIPT], capture_output=True, text=True, encoding="utf-8",
                          timeout=120, env=env, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    assert "NAME go" in done.stdout
    assert "COUNTS 1 1 1 1 2" in done.stdout, done.stdout


def test_working_is_true_only_while_something_is_computing(qt_app, store):
    backend = Backend(store)
    assert backend.working is False
    backend._preview["busy"] = True
    assert backend.working is True
    backend._preview["busy"] = False
    backend._state = "scanning"
    assert backend.working is True


SPLASH_SCRIPT = textwrap.dedent('''
    import time
    from PySide6.QtWidgets import QApplication
    from codereview.desktop import splash
    app = QApplication([])
    window = splash.Splash("test")

    def advance(progress):
        window._fraction = window._shown = progress
        window._last_tick = time.monotonic() - 0.05          # 假裝距離上一次重畫過了 50 毫秒
        before = window._position
        window._tick()
        return window._position - before

    moved = [advance(0.05), advance(0.5), advance(1.0)]
    print("MOVED", *[round(x, 4) for x in moved])
    print("FULL", window._full_at > 0, "IMAGE", not window.grab().isNull())
''')


def test_splash_plays_faster_as_loading_gets_closer_to_done():
    """啟動畫面的水晶像在充能:進度越高,動畫播得越快;充滿時記下時間(放出一圈光用)。

    視窗的部分在另一個行程裡跑:啟動畫面會開背景執行緒讀圖,和其他測試的介面放在同一個行程會互相干擾。
    """
    from codereview.desktop import splash

    speeds = [splash.charge_speed(x / 10) for x in range(11)]
    assert speeds == sorted(speeds) and speeds[0] == splash.SLOWEST and abs(speeds[-1] - splash.FASTEST) < 1e-9
    assert splash.charge_speed(-1) == splash.SLOWEST and splash.charge_speed(5) == splash.charge_speed(1)
    assert speeds[10] - speeds[5] > speeds[5] - speeds[0]                 # 後半段加速得比前半段多

    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", SPLASH_SCRIPT], capture_output=True, text=True, encoding="utf-8",
                          timeout=120, env=env, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    slow, middle, fast = [float(x) for x in done.stdout.split("MOVED", 1)[1].splitlines()[0].split()]
    assert 0 < slow < middle < fast and fast > slow * 5
    assert "FULL True IMAGE True" in done.stdout


def test_brand_scene_satellites_are_free_crystals_without_links():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    scene = (root / "tools" / "brand_scene.qml").read_text(encoding="utf-8")
    block = scene[scene.index("周圍的小水晶:沒有線連到中間"):]
    assert "Qt.vector3d(0, 0, 0), modelData.p" not in scene              # 原本連到中間的那條線
    assert "stage.octa.positions" in block and '"laps"' in scene         # 是小水晶,各有各的軌道
    # 側欄的晶體:3D 的原稿在 tools/MarkScene.qml(算成動畫圖),側欄用著色器在繪圖執行緒上播放
    sidebar = (root / "ui" / "CodeReviewContent" / "BrandMark.qml").read_text(encoding="utf-8")
    assert "UniformAnimator" in sidebar and "mark_atlas.png" in sidebar and "FrameAnimation" not in sidebar
    assert (root / "ui" / "CodeReviewContent" / "images" / "mark_atlas.png").is_file()
    assert (root / "ui" / "CodeReviewContent" / "shaders" / "mark.frag.qsb").is_file()
    mark = (root / "tools" / "MarkScene.qml").read_text(encoding="utf-8")
    assert "modelData.rate" in mark and 'source: "#Sphere"\n                    position: Qt.vector3d(modelData.r' not in mark
