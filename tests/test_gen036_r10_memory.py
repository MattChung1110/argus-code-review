"""第 36 代 R10-1:大型專案的資料流頁不再多用記憶體。

R7-1 讓資料流 2D 圖可以把長欄折成小欄、縮到 0.45 倍放進畫面;連線畫布原本用「圖的座標」開大小,
縮到 0.45 倍時畫布是螢幕的 2.2 × 2.2 倍(約 5 倍像素),開大型專案時多用了約 30 MB。
另外頁面上「不畫測試檔」的勾選框與說明每讀一次 Backend.flowGraph.x,就把整張圖轉成一份新的 QML 物件。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

from codereview.desktop import flowmap

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"

CANVAS = textwrap.dedent('''
    import os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    from PySide6.QtCore import QMetaObject, Q_ARG, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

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
        alive.append(component)
        return item

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    helper = load(source="""import QtQuick
    import CodeReviewBackend
    QtObject {
        // 一欄 n 個檔案(像大專案的「接收資料的檔案」),每個都從同一個來源進來
        function fill(n) {
            var nodes = [{"id": "s:http", "kind": "source", "label": "HTTP", "detail": "", "tainted": false, "test": false,
                          "count": n, "column": 0, "row": 0, "functions": []}]
            var edges = []
            for (var i = 0; i < n; i++) {
                nodes.push({"id": "m:" + i, "kind": "module", "label": "f" + i + ".py", "detail": "", "tainted": false,
                            "test": false, "count": 1, "column": 1, "row": i, "functions": []})
                edges.push({"from": "s:http", "to": "m:" + i, "a": 0, "b": i + 1, "kind": "input", "tainted": false,
                            "count": 1, "label": ""})
            }
            Backend.flowGraph = {"nodes": nodes, "edges": edges, "rows": n, "hidden": 0, "tables": 0, "tablesTotal": 0,
                                 "testModules": 0, "testsHidden": false,
                                 "columns": [{"title": "來源", "count": 1}, {"title": "處理(接收資料的檔案)", "count": n},
                                             {"title": "處理(被呼叫的檔案)", "count": 0}, {"title": "資料表", "count": 0},
                                             {"title": "出口", "count": 0}]}
        }
    }
    """.encode("utf-8"))
    QMetaObject.invokeMethod(helper, "fill", Q_ARG("QVariant", int(sys.argv[2])))
    window = QQuickWindow()
    window.resize(1000, 600)
    flow = load(file="FlowMap.qml")
    flow.setParentItem(window.contentItem())
    flow.setWidth(1000)
    flow.setHeight(600)
    window.show()
    for _ in range(40):
        app.processEvents()
    wires = next(c for c in walk(flow) if c.objectName() == "flowWires")
    zoom = flow.property("zoom")
    print("ZOOM", round(zoom, 3), "CANVAS", round(wires.width()), round(wires.height()), "SCALE", round(wires.scale(), 3),
          "ONSCREEN", round(wires.width() * wires.scale() * zoom), round(wires.height() * wires.scale() * zoom))
''')


def _canvas(modules: int) -> dict:
    done = subprocess.run([sys.executable, "-c", CANVAS, str(ROOT), str(modules)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    words = done.stdout.split()
    return {"zoom": float(words[1]), "w": int(words[3]), "h": int(words[4]), "scale": float(words[6]),
            "screen_w": int(words[8]), "screen_h": int(words[9])}


def test_wire_canvas_is_screen_sized_when_the_map_is_zoomed_out():
    big = _canvas(400)                         # 400 個檔案:縮到最小也放不下,要折成好幾欄
    assert big["zoom"] < 0.7
    # 畫布的點陣圖不超過看得到的範圍加一點邊(圖上的 80 個單位 × zoom),不會因為縮小而變成好幾倍
    assert 0 < big["w"] <= 1000 + 80 * big["zoom"] + 2 and 0 < big["h"] <= 600 + 80 * big["zoom"] + 2
    assert abs(big["scale"] * big["zoom"] - 1) < 0.01         # 反過來放大,在螢幕上是一比一
    assert big["screen_w"] == big["w"] and big["screen_h"] == big["h"]


def test_wire_canvas_still_covers_a_small_map():
    small = _canvas(3)
    assert small["zoom"] >= 0.72
    assert 0 < small["w"] <= 1000 + 80 * small["zoom"] + 2 and small["h"] > 0


def test_wire_canvas_draws_in_sheet_coordinates():
    qml = (UI / "FlowMap.qml").read_text(encoding="utf-8")
    paint = qml[qml.index("onPaint: {", qml.index('objectName: "flowWires"')):]
    assert paint.index("ctx.scale(map.zoom, map.zoom)") < paint.index("ctx.translate(-sheetX, -sheetY)")
    assert "onScaleChanged: requestPaint()" in qml


def test_dataflow_page_reads_only_the_graph_numbers():
    page = (UI / "DataflowPage.qml").read_text(encoding="utf-8")
    assert "Backend.flowGraph." not in page                  # 整張圖只給畫圖的元件讀
    assert "Backend.flowGraphInfo.testModules" in page and "Backend.flowGraphInfo.tablesTotal" in page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "property var flowGraphInfo" in mock


def test_backend_graph_info_has_the_numbers_and_nothing_else():
    from codereview.desktop.backend import FLOW_GRAPH_INFO, Backend

    flows = [{"symbol": f"{p}.f", "path": p, "line": 1, "tainted": False, "inputs": [{"kind": "http", "tainted": False}],
              "outputs": [{"kind": "log", "tainted": False}], "tablesRead": [], "tablesWritten": []}
             for p in ("src/app/api.py", "tests/test_api.py")]
    graph = flowmap.build(flows, {"tables": []}, [])
    info = Backend.flowGraphInfo.fget(SimpleNamespace(flowGraph=graph))
    assert set(info) == set(FLOW_GRAPH_INFO)
    assert info["testModules"] == 1 and info["testsHidden"] is False and info["rows"] == graph["rows"]
    assert "nodes" not in info and "edges" not in info
    assert Backend.flowGraphInfo.fget(SimpleNamespace(flowGraph={}))["hidden"] == 0       # 還沒有圖:都是 0


def test_released_pages_let_the_js_memory_go():
    qml = (UI / "PageSlot.qml").read_text(encoding="utf-8")
    assert "if (!slot.shown && !slot.preload) slot.visited = false" in qml     # 拿掉的時機照舊(R10-2:建好才拿)
    assert "onVisitedChanged: if (!visited) gcTimer.restart()" in qml                        # 拿掉之後整理一次
    assert "onTriggered: gc()" in qml
