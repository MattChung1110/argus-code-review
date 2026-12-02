"""第 53 輪(BL-31):唯讀的長清單用鍵盤捲動:稽核紀錄、每一次執行、修改紀錄、問題的說明、用量頁;
外框改成共用的 ScrollFocus。

QML 的實際操作在另一個行程裡跑(同一個行程建第二個 QML 引擎會弄壞主畫面的測試,見 test_brand_mark.py)。
"""
from __future__ import annotations

import ast
import os
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"

VIEWS = {
    "TrustPage.qml": "Constants.scrollKeys(event, auditList)",
    "ScanRuns.qml": "Constants.scrollKeys(event, list)",
    "FixHistory.qml": "Constants.scrollKeys(event, list)",
    "FindingDetail.qml": "Constants.scrollKeys(event, scroller.contentItem)",
    "UsagePage.qml": "Constants.scrollKeys(event, page)",
    "LanguageBoard.qml": "Constants.scrollKeys(event, boardScroll)",
}


def test_read_only_views_scroll_with_keys_and_show_focus():
    for name, call in VIEWS.items():
        text = (UI / name).read_text(encoding="utf-8")
        assert call in text, name
        start = text.index(call)
        around = text[max(0, start - 600):start + 200]
        assert "activeFocusOnTab: true" in around and "Accessible.name" in around and "ScrollFocus {" in around, name
    for name in ("TrustPage.qml", "LanguageBoard.qml"):            # 舊的外框寫法換成共用元件
        assert "border.color: Constants.focus\n                    z: 10" not in (UI / name).read_text(encoding="utf-8")


SCRIPT = textwrap.dedent('''
    import sys
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, QObject, Qt, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    ui = Path(sys.argv[1])
    app = QApplication([])
    engine = QQmlEngine()
    engine.addImportPath(str(ui))
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import QtQuick.Controls
    import CodeReview
    Window {
        width: 400; height: 300; visible: true
        ListView {
            id: list
            objectName: "list"
            anchors.fill: parent
            clip: true
            activeFocusOnTab: true
            model: 200
            delegate: Text { required property int index; height: 30; text: index }
            Keys.onPressed: function (event) { event.accepted = Constants.scrollKeys(event, list) }
            ScrollFocus { objectName: "frame"; area: list }
        }
    }
    """, QUrl.fromLocalFile(str(ui / "CodeReviewContent" / "probe.qml")))
    window = component.create()
    assert window is not None, component.errorString()
    view = window.findChild(QObject, "list")
    frame = window.findChild(QObject, "frame")

    def settle():
        for _ in range(20):
            QCoreApplication.processEvents()

    settle()
    before = frame.property("shown")
    view.forceActiveFocus()
    settle()
    print("FRAME", before, frame.property("shown"))
    print("FOCUS", view.property("activeFocus"))
    positions = []
    for key in (Qt.Key.Key_PageDown, Qt.Key.Key_Down, Qt.Key.Key_End, Qt.Key.Key_PageUp, Qt.Key.Key_Home):
        QTest.keyClick(window, key)
        settle()
        positions.append(round(view.property("contentY")))
    print("POSITIONS", positions, "BOTTOM", round(view.property("contentHeight") - view.property("height")))
''')


def test_keys_move_a_real_list_and_focus_shows_the_frame():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT / "ui")], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=120, cwd=ROOT, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    lines = {line.split(" ", 1)[0]: line for line in done.stdout.splitlines()}
    assert lines["FOCUS"].endswith("True"), done.stdout
    assert lines["FRAME"].split()[1:] == ["False", "True"], done.stdout             # 外框只在焦點在時出現
    positions = ast.literal_eval(lines["POSITIONS"].split(" ", 1)[1].split(" BOTTOM")[0])   # 只是一串數字
    bottom = int(lines["POSITIONS"].rsplit(" ", 1)[1])
    page = 300 - 60
    assert positions[0] == page and positions[1] == page + 60                         # PageDown 一頁、下鍵一小段
    assert positions[2] == bottom and positions[3] == bottom - page and positions[4] == 0


def test_scope_layers_are_not_rebuilt_on_every_read_before_hashes_are_ready(store, tmp_path):
    """BL-21:開專案的雜湊還沒算好時,範圍圖的快取鍵用的是每次新建的空字典的 id,每讀一次就重算一次
    (大專案按「開始檢測」時畫面因此多停 0.1 到 0.3 秒)。"""
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    (root / "core").mkdir(parents=True)
    (root / "core" / "util.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
    (root / "api.py").write_text("from core.util import run\n\n\ndef handle(t):\n    return run(t)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    backend._preview["hashes"] = None                     # 和開大專案時一樣:雜湊還在背景算
    kept = []                                             # 留住每一次的結果,id 才不會被重複使用(否則舊寫法有時碰巧命中)
    unknown = backend._changes
    backend._changes = lambda: kept.append(unknown()) or kept[-1]
    calls = []
    original = backend._file_graph
    backend._file_graph = lambda latest: calls.append(latest) or original(latest)
    first = backend.scopeLayers
    second = backend.scopeLayers
    third = backend.scopeLayers
    assert kept and not kept[0]["known"]
    assert first == second == third and len(calls) == 1
