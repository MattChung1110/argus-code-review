"""資料很多時畫面不能卡:進程圖只建立看得到的列、狀態圖畫在同一張畫布上而且有上限、
選單與大份資料不會每次畫面更新都重算或重搬。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]

HEAD = textwrap.dedent('''
    import os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    from PySide6.QtCore import QMetaObject, Q_ARG, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    ROOT = Path(sys.argv[1])
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlEngine()
    for path in (ROOT / "ui", ROOT / "ui" / "mock"):
        engine.addImportPath(str(path))

    alive = []

    def load(source=None, file=None):
        component = QQmlComponent(engine)
        if source is not None:
            component.setData(source, QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / "Inline.qml")))
        else:
            component.loadUrl(QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / file)))
        item = component.create()
        assert item is not None, component.errors()
        alive.append(component)              # 元件要留著,建出來的東西才不會跟著被收掉
        return item

    def val(item, name):                     # QML 的 var 屬性(JS 的陣列、物件)要轉成 Python 的
        value = item.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def count(item):
        return 1 + sum(count(c) for c in item.childItems())

    window = QQuickWindow()
    window.resize(1440, 900)

    def show(item):
        item.setParentItem(window.contentItem())
        item.setWidth(1440)
        item.setHeight(900)
        window.show()
        app.processEvents()
''')

PROGRESS = HEAD + textwrap.dedent('''
    helper = load(source=b"""import QtQuick
    import CodeReviewBackend
    QtObject {
        function fill(issues, rounds) {
            var rs = [], gs = [], states = ["back", "solved", "waiting", "sent", "done", ""]
            for (var r = 1; r <= rounds; r++)
                rs.push({"round": r, "batch": "B" + r, "dateText": "11-23 14:02", "sent": issues, "solved": 3, "back": 4,
                         "waiting": 2, "pending": 0, "solvedTotal": 3 * r})
            for (var g = 0; g < 8; g++) {
                var list = []
                for (var i = 0; i < issues / 8; i++) {
                    var cells = []
                    for (var c = 0; c < rounds; c++) cells.push(states[(i + c + g) % states.length])
                    list.push({"fingerprint": "f" + g + "_" + i, "title": "issue " + g + " " + i, "severity": "high",
                               "location": "a.py:1", "cells": cells, "now": "x", "phase": "plan", "followup": false, "rounds": rounds})
                }
                gs.push({"category": "c" + g, "label": "Group " + g, "solved": 1, "issues": list})
            }
            Backend.progressChart = {"issues": issues, "solved": 5, "rounds": rs, "groups": gs, "shown": issues}
        }
    }
    """)
    chart = load(file="ProgressChart.qml")
    show(chart)
    QMetaObject.invokeMethod(helper, "fill", Q_ARG("QVariant", 3200), Q_ARG("QVariant", 20))
    app.processEvents()
    rows = len(val(chart, "rows"))
    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    strips = [c for c in walk(chart) if c.objectName() == "progressStrip"]
    shown = sorted(s.property("rowIndex") for s in strips if s.isVisible())
    print("ITEMS", count(chart), "ROWS", rows, "STRIPS", len(strips), "FIRST", shown[0], "LAST", shown[-1])
    body = strips[0].parentItem().parentItem().parentItem()          # 格子所在的 Flickable
    body.setProperty("contentY", body.property("contentHeight") - body.height())
    app.processEvents()
    shown = sorted(s.property("rowIndex") for s in strips if s.isVisible())
    titles = {val(s, "modelData")["title"] for s in strips if s.isVisible()}
    print("END", shown[-1], len(set(shown)) == len(shown), "issue 7 399" in titles, count(chart))
''')

ORBIT = HEAD + textwrap.dedent('''
    helper = load(source=b"""import QtQuick
    import CodeReviewBackend
    QtObject {
        function fill(n) {
            var dots = [], phases = ["plan", "do", "check", "act"], levels = ["critical", "high", "medium", "low"]
            for (var i = 0; i < n; i++)
                dots.push({"fingerprint": "f" + i, "phase": phases[i % 4], "severity": levels[i % 4], "title": "t" + i,
                           "location": "a.py:" + i, "angle": (i * 7) % 360, "radius": 0.4 + (i % 50) / 100,
                           "resolution": "", "round": 1})
            Backend.loopDots = dots
            Backend.filterChanged()
        }
    }
    """)
    orbit = load(file="PdcaOrbit.qml")
    show(orbit)
    before = count(orbit)
    QMetaObject.invokeMethod(helper, "fill", Q_ARG("QVariant", 3000))
    app.processEvents()
    window.grabWindow()
    app.processEvents()
    placed = val(orbit, "placed")
    print("ITEMS", before, count(orbit), "POINTS", len(val(orbit, "points")), "PLACED", len(placed))
    spot = placed[len(placed) - 1]
    from PySide6.QtQml import QQmlExpression

    def dot_at(x, y):
        return int(QQmlExpression(engine.rootContext(), orbit, f"dotAt({x}, {y})").evaluate()[0])

    print("HIT", dot_at(spot["x"], spot["y"]) == int(spot["i"]), dot_at(-50, -50))
    orbit.setVisible(False)
    QMetaObject.invokeMethod(helper, "fill", Q_ARG("QVariant", 10))
    app.processEvents()
    print("HIDDEN", len(val(orbit, "points")))
''')


def _run(script: str) -> str:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", script, str(ROOT)], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180, env=env, check=False)
    assert done.returncode == 0, done.stdout[-1500:] + done.stderr[-3000:]
    return done.stdout


def test_progress_chart_builds_only_the_rows_on_screen():
    """3200 個問題、20 輪:以前是 3200 × 20 個格子(加上名稱共十幾萬個項目),現在只有看得到的幾十列。"""
    words = _run(PROGRESS).split()
    items, rows, strips = int(words[1]), int(words[3]), int(words[5])
    assert rows == 3208 and strips < 80 and items < 6000, words            # 8 個分類標題 + 3200 個問題
    assert int(words[7]) == 0 and int(words[9]) < strips                    # 一開始顯示最前面的幾列
    end = words[words.index("END") + 1:]
    # 捲到最底:最後一列(第 3207 列)看得到、沒有兩個項目顯示同一列、內容是最後一個問題、項目還是只有那幾十列
    assert end[0] == "3207" and end[1] == "True" and end[2] == "True" and int(end[3]) < 6000, words


def test_orbit_draws_every_dot_on_one_canvas():
    """3000 個問題:以前一個問題一組項目(七個),現在全部畫在一張畫布上;滑鼠用位置找光點;藏起來就把資料放掉。"""
    words = _run(ORBIT).split()
    before, after = int(words[1]), int(words[2])
    assert after - before < 20 and words[4] == "3000" and words[6] == "3000", words
    assert words[8] == "True" and words[9] == "-1", words                   # 點得到最上面的光點;空白的地方沒有
    assert words[11] == "0", words                                          # 沒在看:不留資料,不會白畫


def test_orbit_keeps_the_most_important_dots_when_there_are_too_many():
    from codereview.desktop.backend import Backend

    rows = ([{"fingerprint": f"low{i}", "severity": "low", "phase": "plan", "reference": False, "title": "t", "location": "a:1",
              "resolution": "", "round": 0} for i in range(30)]
            + [{"fingerprint": f"done{i}", "severity": "critical", "phase": "act", "reference": False, "title": "t",
                "location": "a:1", "resolution": "fixed", "round": 1} for i in range(30)]
            + [{"fingerprint": f"crit{i}", "severity": "critical", "phase": "plan", "reference": False, "title": "t",
                "location": "a:1", "resolution": "", "round": 0} for i in range(10)])
    fake = SimpleNamespace(_findings=SimpleNamespace(rows=lambda: rows, view=lambda: ""), ORBIT_LIMIT=25)
    data = Backend._compute_orbit(fake)
    kept = {d["fingerprint"] for d in data["dots"]}
    assert data["hidden"] == 45 and len(kept) == 25
    assert {f"crit{i}" for i in range(10)} <= kept and not any(k.startswith("done") for k in kept)   # 沒解決的、嚴重的先留
    fake.ORBIT_LIMIT = 3000
    assert Backend._compute_orbit(fake)["hidden"] == 0 and len(Backend._compute_orbit(fake)["dots"]) == 70


def test_filter_menus_are_computed_once_per_list():
    from codereview.desktop.findings_model import FindingsModel

    model = FindingsModel()
    calls = {"n": 0}
    real = model._sources

    def counted():
        calls["n"] += 1
        return real()

    model._sources = counted
    model.set_rows([])
    first = model.sources()
    assert model.sources() == first and calls["n"] == 1                     # 同一份清單:第二次不重算
    first.append({"value": "x", "text": "x"})
    assert len(model.sources()) == 1                                        # 拿到的是複本,改它不會改到記住的
    model.set_rows([])
    model.sources()
    assert calls["n"] == 2                                                  # 換了一份清單才重算


def test_big_scan_data_is_announced_only_when_it_is_replaced():
    from codereview.desktop.backend import Backend

    emitted = []
    fake = SimpleNamespace(_scan={"id": 1}, _flow_rows=[{"symbol": "a"}], _scan_data_key=(),
                           scanDataChanged=SimpleNamespace(emit=lambda: emitted.append(1)))
    Backend._scan_data_tick(fake)
    Backend._scan_data_tick(fake)
    assert emitted == [1]                                                   # 資料沒換:畫面不用重新搬一次
    fake._flow_rows = [{"symbol": "b"}, {"symbol": "c"}]
    Backend._scan_data_tick(fake)
    fake._scan = {"id": 2}
    Backend._scan_data_tick(fake)
    assert emitted == [1, 1, 1]
