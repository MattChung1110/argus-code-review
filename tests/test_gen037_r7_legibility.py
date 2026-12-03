"""第 37 代 R7-1:2D 圖看得清楚。

使用者用英文走一遍樣本專案時看到:
- 資料流 2D 的方塊字太小、名稱被切成「Databas…nknown)」,圖例被切掉(「Unvalidated exte」);
- 資料庫平面圖右邊的按鈕被切掉(「…defines this t」),也沒有架構 2D 那樣的縮放、符合畫面、搜尋;
- 架構圖寫「1 issues」;
- 設定 → 系統架構圖每個方塊的每一行都被 … 收起來。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"

PROBE = textwrap.dedent('''
    import json, os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    from PySide6.QtCore import QMetaObject, Q_ARG, QTranslator, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    ROOT = Path(sys.argv[1])
    CASE = sys.argv[2]
    app = QGuiApplication(sys.argv[:1])
    if CASE == "plural":
        translator = QTranslator()
        assert translator.load(str(ROOT / "ui" / "i18n" / "argus_en.qm"))
        app.installTranslator(translator)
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

    def named(root, name):
        return [c for c in walk(root) if c.objectName() == name]

    def show(file, w, h):
        window = QQuickWindow()
        window.resize(w, h)
        item = load(file=file)
        item.setParentItem(window.contentItem())
        item.setWidth(w)
        item.setHeight(h)
        window.show()
        alive.append(window)
        pump()
        return item

    def pump(n=60):
        for _ in range(n):
            app.processEvents()

    helper = load(source="""import QtQuick
    import CodeReviewBackend
    QtObject {
        function fill(n) {
            var nodes = [{"id": "s:http", "kind": "source", "label": "HTTP", "detail": "", "tainted": false, "test": false,
                          "count": n, "column": 0, "row": 0, "functions": []},
                         {"id": "k:db", "kind": "sink", "label": "Database (table unknown)", "detail": "", "tainted": true,
                          "test": false, "count": 1, "column": 4, "row": 0, "functions": []}]
            var edges = []
            for (var i = 0; i < n; i++) {
                nodes.push({"id": "m:" + i, "kind": "module", "label": "f" + i + ".py", "detail": "", "tainted": false,
                            "test": false, "count": 1, "column": 1, "row": i, "functions": []})
                edges.push({"from": "s:http", "to": "m:" + i, "a": 0, "b": i + 2, "kind": "input", "tainted": false,
                            "count": 1, "label": ""})
            }
            Backend.flowGraph = {"nodes": nodes, "edges": edges, "rows": n, "hidden": 0, "tables": 0, "tablesTotal": 0,
                                 "testModules": 0, "testsHidden": false,
                                 "columns": [{"title": "來源", "count": 1}, {"title": "處理(接收資料的檔案)", "count": n},
                                             {"title": "處理(被呼叫的檔案)", "count": 0}, {"title": "資料表", "count": 0},
                                             {"title": "出口", "count": 1}]}
        }
        function graph(counts) {
            var nodes = []
            for (var i = 0; i < counts.length; i++)
                nodes.push({"id": "m" + i, "label": "m" + i, "path": "m" + i + ".py", "package": "", "risk": 5, "loc": 10,
                            "issues": counts[i], "col": 0, "row": i, "dependsOn": [], "usedBy": [], "impact": [], "folder": ""})
            Backend.graph = {"columns": 1, "rows": counts.length, "nodes": nodes, "edges": []}
        }
    }
    """.encode("utf-8"))
    out = {}

    if CASE == "flow":
        for n in (3, 400):
            QMetaObject.invokeMethod(helper, "fill", Q_ARG("QVariant", n))
            window = QQuickWindow()
            window.resize(900, 600)
            flow = load(file="FlowMap.qml")
            flow.setParentItem(window.contentItem())
            flow.setWidth(900)
            flow.setHeight(600)
            window.show()
            alive.append(window)
            pump(200)
            zoom = flow.property("zoom")
            titles = named(flow, "flowNodeTitle")
            heads = named(flow, "flowColumnTitle")
            sink = [t for t in titles if t.property("text") == "Database (table unknown)"]
            out[str(n)] = {"zoom": zoom, "titles": len(titles),
                           "minTitle": min(t.property("font").pixelSize() * zoom for t in titles),
                           "minHead": min(h.property("font").pixelSize() * zoom for h in heads),
                           "sinkTruncated": sink[0].property("truncated") if sink else None,
                           "sinkLines": sink[0].property("lineCount") if sink else 0}
            window.hide()
        page = show("DataflowPage.qml", 1000, 700)
        legend = named(page, "flowLegend")[0]
        kids = [c for c in legend.childItems() if c.isVisible() and c.width() > 0]
        out["legend"] = {"width": legend.width(), "height": legend.height(),
                         "right": max(c.x() + c.width() for c in kids), "rows": len({round(c.y()) for c in kids}),
                         "items": len(kids)}

    elif CASE == "database":
        page = show("DatabasePage.qml", 1280, 760)
        names = ["mapSearch", "mapZoomOut", "mapZoomReset", "mapZoomIn", "mapFit"]
        tools = named(page, "dbTools")
        out["tools"] = len(tools) == 1 and tools[0].isVisible()
        out["controls"] = {n: len(named(tools[0], n)) for n in names}
        out["zoom0"] = page.property("zoom")
        QMetaObject.invokeMethod(named(tools[0], "mapZoomIn")[0], "clicked")
        pump()
        out["zoomIn"] = page.property("zoom")
        QMetaObject.invokeMethod(page, "fit")
        pump()
        out["fit"] = page.property("zoom")
        named(tools[0], "mapSearch")[0].setProperty("text", "user")
        pump()
        out["query"] = page.property("query")
        QMetaObject.invokeMethod(named(tools[0], "mapSearch")[0], "accepted")
        pump()
        out["picked"] = page.property("picked").toVariant()["name"] if hasattr(page.property("picked"), "toVariant") else page.property("picked")["name"]
        button = named(page, "tableFileIssues")[0]
        button.setProperty("text", "See issues in the file that defines this table, written long on purpose")
        pump()
        label = [c for c in walk(button) if c.metaObject().className().startswith("QQuickText")][0]
        out["button"] = {"height": button.height(), "labelWidth": label.width(), "contentWidth": label.property("contentWidth"),
                         "available": button.property("availableWidth"), "lines": label.property("lineCount")}
        arch = show("ArchitecturePage.qml", 1280, 760)
        archTools = named(arch, "archTools")
        out["archControls"] = {n: len(named(archTools[0], n)) for n in names} if archTools else {}

    elif CASE == "plural":
        QMetaObject.invokeMethod(helper, "graph", Q_ARG("QVariant", [1, 2]))
        page = show("ArchitecturePage.qml", 1280, 760)
        pump(200)
        out["stats"] = sorted(t.property("text") for t in named(page, "archNodeStats"))

    elif CASE == "system":
        page = show("SettingsPage.qml", 1280, 900)
        page.setProperty("section", "system")
        pump()
        page.setProperty("systemView", "components")
        pump(120)
        lines = [t for t in named(page, "diagramLine") + named(page, "diagramTitle") if t.isVisible()]
        out["count"] = len(lines)
        out["elided"] = [t.property("text") for t in lines if t.property("truncated")]
        out["wide"] = [t.property("text") for t in lines if t.property("contentWidth") > t.width() + 0.5]
        boxes = []
        for t in named(page, "diagramTitle"):
            if t.isVisible():
                column, box = t.parentItem(), t.parentItem().parentItem()
                boxes.append(column.y() + column.height() <= box.height() + 0.5)
        out["fits"] = boxes
    sys.stdout.write("R71 " + json.dumps(out) + "\\n")
    sys.stdout.flush()
    os._exit(0)
''')


def _probe(case: str) -> dict:
    done = subprocess.run([sys.executable, "-c", PROBE, str(ROOT), case], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=180, check=False)
    line = next((x for x in done.stdout.splitlines() if x.startswith("R71 ")), "")
    assert line, done.stderr[-3000:]
    return json.loads(line[4:])


def test_flow_labels_are_readable_at_the_default_zoom():
    result = _probe("flow")
    for n in ("3", "400"):
        got = result[n]
        assert got["titles"] > 0
        # 方塊名稱與欄標題在螢幕上至少 12 像素(縮到 0.45 倍的大專案也一樣)
        assert got["minTitle"] >= 11.9, got
        assert got["minHead"] >= 11.9, got
    assert result["400"]["zoom"] < 0.7                       # 大專案確實縮小了,上面那條才有意義
    # 「Database (table unknown)」放得下就整個顯示:折成兩行,不從中間切掉
    assert result["3"]["sinkTruncated"] is False and result["3"]["sinkLines"] >= 1, result["3"]


def test_flow_legend_wraps_instead_of_being_clipped():
    legend = _probe("flow")["legend"]
    assert legend["items"] >= 6
    assert legend["right"] <= legend["width"] + 0.5, legend          # 每一項都在圖例的寬度裡
    assert legend["rows"] >= 1 and legend["height"] > 0


def test_flow_page_keeps_the_gen36_memory_rules():
    page = (UI / "DataflowPage.qml").read_text(encoding="utf-8")
    assert "Backend.flowGraph." not in page                            # 頁面只讀 flowGraphInfo
    flow = (UI / "FlowMap.qml").read_text(encoding="utf-8")
    assert "scale: 1 / map.zoom" in flow and "ctx.scale(map.zoom, map.zoom)" in flow   # 連線畫布仍是螢幕大小
    assert 'objectName: "flowLegend"' in page and "anchors.bottomMargin: legend.height + 22" in page


def test_database_flat_view_has_the_architecture_tools():
    result = _probe("database")
    assert result["tools"] is True
    assert result["controls"] == {"mapSearch": 1, "mapZoomOut": 1, "mapZoomReset": 1, "mapZoomIn": 1, "mapFit": 1}
    assert result["archControls"] == result["controls"]               # 架構 2D 用的是同一個元件
    assert abs(result["zoomIn"] - result["zoom0"] * 1.2) < 1e-6
    assert 0.3 <= result["fit"] <= 1
    assert result["query"] == "user" and result["picked"] == "users"   # 搜尋按 Enter:選到那張表
    button = result["button"]
    # 很長的按鈕字折成兩行,按鈕變高,字不超出按鈕
    assert button["lines"] >= 2 and button["height"] > 36, button
    assert button["contentWidth"] <= button["labelWidth"] + 0.5 and button["labelWidth"] <= button["available"] + 0.5


def test_database_and_architecture_share_one_tools_component():
    db = (UI / "DatabasePage.qml").read_text(encoding="utf-8")
    arch = (UI / "ArchitecturePage.qml").read_text(encoding="utf-8")
    assert "MapTools {" in db and "MapTools {" in arch
    assert "icoZoomOut" not in db and "icoZoomOut" not in arch        # 沒有各寫一份
    assert "scale: 1 / page.zoom" in db                                # 資料庫的連線畫布也是螢幕大小


def test_architecture_issue_count_is_singular_or_plural():
    stats = _probe("plural")["stats"]
    assert "1 issue, 10 lines" in stats and "2 issues, 10 lines" in stats, stats
    arch = (UI / "ArchitecturePage.qml").read_text(encoding="utf-8")
    assert 'qsTr("%n 個問題,%1 行", "", node.modelData.issues)' in arch


def test_plural_translations_in_every_language():
    from PySide6.QtCore import QTranslator          # 不建立應用程式物件:同一個行程的其他測試要用 QApplication

    expected = {"en": ("1 issue, 10 lines", "2 issues, 10 lines"), "fr": ("1 problème, 10 lignes", "2 problèmes, 10 lignes"),
                "de": ("1 Befund, 10 Zeilen", "2 Befunde, 10 Zeilen"), "ja": ("1 件の問題、10 行", "2 件の問題、10 行")}
    for code, (one, two) in expected.items():
        translator = QTranslator()
        assert translator.load(str(ROOT / "ui" / "i18n" / f"argus_{code}.qm")), code
        assert translator.translate("ArchitecturePage", "%n 個問題,%1 行", "", 1).replace("%1", "10").replace("%n", "1") == one
        assert translator.translate("ArchitecturePage", "%n 個問題,%1 行", "", 2).replace("%1", "10").replace("%n", "2") == two
        assert translator.translate("ArchitecturePage", "個問題", "", 1) != translator.translate("ArchitecturePage", "個問題", "", 2) \
            or code == "ja"


def test_system_architecture_boxes_show_every_line():
    result = _probe("system")
    assert result["count"] >= 40                       # 11 個方塊:標題 + 每塊 3 行
    assert result["elided"] == [] and result["wide"] == [], result
    assert result["fits"] and all(result["fits"]), result
