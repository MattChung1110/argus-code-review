"""第 38 代 R5-1:立體圖離開就釋放、閒置不動畫、搜尋包含沒畫出來的檔案、資料庫 3D 的名稱不疊在一起。

使用者在大型專案(5,945 個檔案)的實際視窗裡走過每一頁:
- 立體圖閒著也每秒重畫 50 到 120 格(一直在轉、在脈動、光點在流);
- 資料庫的立體圖建過就一直留著,換回平面、離開這一頁都不還記憶體;
- 架構圖的 3D 只畫行數最多的 320 個檔案,搜尋與篩選只看畫出來的,「嚴重」加「asset」說沒有符合的檔案;
- 資料庫 3D 按「標出全部名稱」名稱擠成一團;轉動之後左邊的層說明對不上那一圈;下面的說明跑到按鈕底下。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
from pathlib import Path

from codereview.desktop import neuro

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
GRAPHS = ("NeuroGraph.qml", "FlowMap3D.qml", "SchemaGraph3D.qml", "RelationGraph3D.qml")


def _qml(name: str) -> str:
    return (UI / name).read_text(encoding="utf-8")


# ---------- 離開就釋放 ----------

def test_3d_loaders_unload_when_the_page_or_the_3d_mode_is_left():
    arch = _qml("ArchitecturePage.qml")
    assert 'active: page.viewMode === "3d" && page.visible' in arch            # 架構圖:離開 3D 或離開這一頁就拿掉
    flow = _qml("DataflowPage.qml")
    assert 'active: page.viewMode === "3d" && page.visible' in flow            # 資料流:同上
    db = _qml("DatabasePage.qml")
    block = db[db.index('objectName: "schemaSolid"'):][:900]
    assert "active: wanted && page.visible" in block                           # 資料庫:離開這一頁就拿掉
    assert "onTriggered: if (!solidSlot.shown) solidSlot.wanted = false" in block   # 換回平面:淡出後拿掉
    mod = _qml("ModuleMap.qml")
    assert 'active: map.mode === "3d" && map.visible' in mod and "made = true" not in mod


def test_page_slot_release_and_gc_are_kept():
    slot = _qml("PageSlot.qml")
    assert "if (!slot.shown && !slot.preload) slot.visited = false" in slot     # R10-2:建好才拿掉
    assert "onVisitedChanged: if (!visited) gcTimer.restart()" in slot and "onTriggered: gc()" in slot


# ---------- 閒置不動畫 ----------

def test_every_endless_animation_in_the_3d_graphs_stops_when_idle():
    for name in GRAPHS:
        qml = _qml(name)
        # 「醒著」才動:alive 綁在 IdleWake 上
        assert "IdleWake { id: wake }" in qml, name
        assert re.search(r"readonly property bool alive: visible && !Backend\.reduceMotion && \(?wake\.awake", qml), name
        # 每一個無限循環的動畫,running 都要看 alive(睡著就停)
        for match in re.finditer(r"loops: Animation\.Infinite", qml):
            around = qml[max(0, match.start() - 300):match.end() + 300]
            running = re.findall(r"running: ([^\n;}]+)", around)
            assert running and any(".alive" in r for r in running), (name, around)
        # 每一格都跑的 FrameAnimation:要看 alive,或只在鏡頭剛動過的那幾格(settling)跑
        for match in re.finditer(r"FrameAnimation \{\s*running: ([^\n]+)", qml):
            assert "alive" in match.group(1) or "settling" in match.group(1) or "turning" in match.group(1), (name, match.group(1))
    neuro_qml = _qml("NeuroGraph.qml")
    assert "readonly property bool turning: alive" in neuro_qml


def test_user_actions_wake_the_graphs():
    for name in GRAPHS:
        qml = _qml(name)
        assert qml.count("wake.poke()") >= 4, name                 # 拖曳、滾輪或縮放、選取、出現時都會叫醒
    assert "onTranslationChanged: {\n            wake.poke()" in _qml("NeuroGraph.qml")


def test_hidden_spinners_and_the_idle_brand_mark_do_not_keep_the_window_redrawing():
    # 每一頁都有「正在打開這一頁…」的轉圈;藏起來也在轉的話,整個視窗每一格都要重畫(閒著每秒 130 格以上)
    assert "running: !Backend.reduceMotion && spinner.visible" in _qml("Spinner.qml")
    # 標誌的光暈亮度是 power 乘上去的:待命時看不到呼吸,就不要跑
    assert "loops: Animation.Infinite; running: mark.moving && mark.power > 0" in _qml("BrandMark.qml")


def test_leaving_a_3d_scene_tidies_js_and_graphics_memory():
    # 實測:架構圖 3D 換回平面,不整理時記憶體一點都沒少;JS 垃圾回收加上繪圖快取釋放之後還給系統約 100 MB
    for page in ("ArchitecturePage.qml", "DataflowPage.qml", "DatabasePage.qml", "ModuleMap.qml"):
        assert "onActiveChanged: if (!active) Backend.tidyMemory(true)" in _qml(page), page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function tidyMemory(graphics)" in mock


def test_backend_tidy_memory_coalesces_into_one_gc_and_releases_graphics(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop import backend as backend_module

    backend = backend_module.Backend(store)
    calls = []

    class Engine:
        def collectGarbage(self):
            calls.append("gc")

    backend._qml_engine = Engine()
    backend.tidyMemory(False)
    backend.tidyMemory(True)                      # 0.4 秒內的幾個要求併成一次
    assert backend._tidy_timer.isActive() and backend._tidy_graphics is True
    released = []
    from PySide6.QtQuick import QQuickWindow

    monkeypatch.setattr(QQuickWindow, "releaseResources", lambda self: released.append(1))
    window = QQuickWindow()
    window.show()
    backend._tidy_timer.stop()
    backend._tidy_now()
    window.close()
    assert released and backend._tidy_graphics is False and calls == []      # 先放繪圖快取,0.5 秒後才回收
    backend._collect_js()
    assert calls == ["gc"]


def test_function_cells_are_built_by_cellmesh_not_as_100k_js_vectors():
    from codereview.desktop.cellmesh import octahedra

    vertices, bounds = octahedra([0, 0, 0, 1, 10, 0, 0, 2])
    assert len(vertices) == 2 * 24 * 3                                 # 每個函式節點一個八面體:8 個三角形
    first = [tuple(vertices[i:i + 3]) for i in range(0, 72, 3)]
    assert first[:3] == [(0, 1, 0), (1, 0, 0), (0, 0, 1)]              # 和原本 QML 的頂點順序一樣(上、右、前)
    assert {abs(sum(v)) for v in first} == {1}                         # 每個頂點都在半徑 1 的尖端上
    assert bounds == (-1, -2, -2, 12, 2, 2)
    assert octahedra([])[0].tobytes() == b""
    qml = _qml("NeuroGraph.qml")
    assert "out.push(p.x, p.y, p.z, e)" in qml and "Qt.vector3d(p.x + e, p.y, p.z)" not in qml
    assert qml.count("geometry: CellMesh { cells: graph.cells.") == 3
    app = (ROOT / "src" / "codereview" / "desktop" / "app.py").read_text(encoding="utf-8")
    assert 'qmlRegisterType(CellMesh, "CodeReviewBackend", 1, 0, "CellMesh")' in app
    assert "CellMesh 1.0 CellMesh.qml" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "qmldir").read_text(encoding="utf-8")


IDLE = textwrap.dedent('''
    import os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    from PySide6.QtCore import QObject, QUrl, QTimer, QEventLoop
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    ROOT = Path(sys.argv[1])
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlEngine()
    for path in (ROOT / "ui", ROOT / "ui" / "mock"):
        engine.addImportPath(str(path))
    component = QQmlComponent(engine)
    component.setData(b"""import QtQuick
    Item {
        property alias awake: wake.awake
        property bool alive: visible && wake.awake
        property real beat: 0
        function poke() { wake.poke() }
        IdleWake { id: wake; idleMs: 250 }
        SequentialAnimation on beat {
            running: alive
            loops: Animation.Infinite
            NumberAnimation { from: 0; to: 1; duration: 100 }
            NumberAnimation { from: 1; to: 0; duration: 100 }
        }
    }
    """, QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / "Inline.qml")))
    item = component.create()
    assert item is not None, component.errors()

    def wait(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def running():
        return sum(1 for o in item.findChildren(QObject)
                   if "Animation" in o.metaObject().className() and o.property("running"))

    out = [item.property("awake"), running()]
    wait(500)
    out += [item.property("awake"), running()]
    item.poke()
    wait(50)
    out += [item.property("awake"), running()]
    print("RESULT", out)
''')


def test_idle_wake_falls_asleep_and_stops_the_animations_then_wakes_on_poke():
    done = subprocess.run([sys.executable, "-c", IDLE, str(ROOT)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(x for x in done.stdout.splitlines() if x.startswith("RESULT"))
    awake0, run0, awake1, run1, awake2, run2 = eval(line[len("RESULT"):])     # noqa: S307 自己印出來的清單
    assert awake0 is True and run0 >= 1                     # 一開始醒著,動畫在跑
    assert awake1 is False and run1 == 0                    # 停手之後睡著:沒有任何動畫在跑
    assert awake2 is True and run2 >= 1                     # 使用者一動就醒


# ---------- 搜尋包含沒畫出來的檔案 ----------

def _big_project(n: int = 400):
    files = [{"path": f"src/mod{i:03}.py", "loc": 1000 - i, "language": "python"} for i in range(n)]
    files.append({"path": "src/asset_store.py", "loc": 3, "language": "python"})      # 很小:不會被畫出來
    files.append({"path": "src/empty.py", "loc": 0, "language": "python"})
    findings = [{"verified": True, "mark": "", "file_path": "src/asset_store.py", "severity": "critical",
                 "category": "security"},
                {"verified": True, "mark": "", "file_path": "src/mod001.py", "severity": "high", "category": "security"}]
    links = [{"source": f"src/mod{i:03}.py", "target": "src/asset_store.py", "cycle": False} for i in range(5, 10)]
    return files, links, findings


def test_search_and_filter_find_files_that_are_not_drawn():
    files, links, findings = _big_project()
    layout = neuro.brain_layout(files, links, findings)
    drawn = {node["path"] for node in layout["nodes"]}
    assert len(drawn) == neuro.MAX_NODES and "src/asset_store.py" not in drawn and layout["hidden"] == 81
    facts = neuro.file_facts(files, links, findings)
    assert "src/empty.py" not in facts                              # 沒有內容的檔案本來就不算
    hit = neuro.find_hidden(facts, drawn, "asset", "critical")      # 使用者回報的那一組:「嚴重」+「asset」
    assert hit["total"] == 1 and hit["rows"][0]["path"] == "src/asset_store.py"
    assert hit["rows"][0]["severity"] == "critical" and hit["rows"][0]["usedBy"] == 5 and hit["rows"][0]["core"] is True
    assert neuro.find_hidden(facts, drawn, "", "core")["total"] == 1
    assert neuro.find_hidden(facts, drawn, "ASSET", "")["total"] == 1                 # 不分大小寫
    assert neuro.find_hidden(facts, drawn, "", "")["total"] == 0                      # 沒有在搜尋:不列
    assert neuro.find_hidden(facts, drawn, "mod", "")["total"] == 80                  # 只算沒畫出來的
    assert len(neuro.find_hidden(facts, drawn, "mod", "", limit=10)["rows"]) == 10
    assert neuro.find_hidden(facts, drawn, "mod001", "high")["total"] == 0           # 畫出來的不重複列


def test_hidden_files_can_be_drawn_on_request():
    files, links, findings = _big_project()
    layout = neuro.brain_layout(files, links, findings, include=["src/asset_store.py"])
    drawn = [node["path"] for node in layout["nodes"]]
    assert "src/asset_store.py" in drawn and len(drawn) == neuro.MAX_NODES
    assert "src/mod319.py" not in drawn                              # 讓出位置的是行數最少的那一個
    assert layout["hidden"] + len(drawn) == layout["total"]
    assert drawn == sorted(drawn)                                    # 節點的順序照舊依路徑
    normal = neuro.brain_layout(files, links, findings)
    assert [n["path"] for n in normal["nodes"]] != drawn


def test_backend_finds_and_draws_hidden_files(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    files, links, findings = _big_project()
    backend = Backend(store)
    backend._set_neuro(files, links, findings, level=3, reveal=True)
    assert backend.neuroHidden == 81
    found = backend.neuroFindHidden("asset", "critical")
    assert found["total"] == 1 and found["rows"][0]["path"] == "src/asset_store.py"
    assert backend.neuroFindHidden("", "")["total"] == 0
    seen = []
    backend.neuroChanged.connect(lambda: seen.append(1))
    backend.neuroInclude(["src/asset_store.py"])
    assert seen and "src/asset_store.py" in [b["path"] for b in backend._neuro.blocks()]
    assert backend.neuroFindHidden("asset", "critical")["total"] == 0          # 畫出來之後在圖上的清單裡
    count = len(seen)
    backend.neuroInclude(["src/asset_store.py"])                               # 已經畫出來:不重排
    assert len(seen) == count


def test_neuro_graph_lists_hidden_matches_instead_of_no_match():
    qml = _qml("NeuroGraph.qml")
    assert "Backend.neuroFindHidden(filterText, filterKind)" in qml
    assert "readonly property int matchTotal: matches.length + hiddenHits.total" in qml
    assert 'text: graph.matchTotal === 0 ? qsTr("沒有符合的檔案")' in qml         # 全部都找過了才說沒有
    assert "model: graph.matchRows" in qml and "Backend.neuroInclude(paths)" in qml
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function neuroFindHidden(text, kind)" in mock and "function neuroInclude(paths)" in mock


# ---------- 資料庫 3D:名稱不疊在一起、層的說明對齊、說明不在按鈕底下 ----------

DECLUTTER = textwrap.dedent('''
    import json, sys
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQml import QJSEngine
    app = QCoreApplication(sys.argv[:1])
    engine = QJSEngine()
    source = Path(sys.argv[1]).read_text(encoding="utf-8").replace(".pragma library", "")
    engine.evaluate(source)
    rects = json.loads(sys.argv[2])
    blocked = json.loads(sys.argv[3])
    result = engine.evaluate("JSON.stringify(keep(" + json.dumps(rects) + ", 4, " + json.dumps(blocked) + "))")
    print("RESULT", result.toString())
''')


def _declutter(rects: list[dict], blocked: list[dict] | None = None) -> set[int]:
    done = subprocess.run([sys.executable, "-c", DECLUTTER, str(UI / "Declutter.js"), json.dumps(rects),
                           json.dumps(blocked or [])],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(x for x in done.stdout.splitlines() if x.startswith("RESULT"))
    return {int(k) for k in json.loads(line[len("RESULT"):])}


def test_overlapping_labels_are_hidden_and_important_ones_win():
    rects = [{"i": 0, "x": 0, "y": 0, "w": 100, "h": 22, "prio": 0},
             {"i": 1, "x": 50, "y": 10, "w": 100, "h": 22, "prio": 0},       # 疊在 0 上面:後來的不顯示
             {"i": 2, "x": 300, "y": 0, "w": 80, "h": 22, "prio": 0},        # 離得遠:顯示
             {"i": 3, "x": 60, "y": 5, "w": 80, "h": 22, "prio": 3},         # 選到的:一定顯示,蓋掉 0 和 1
             {"i": 4, "x": 0, "y": 24, "w": 100, "h": 22, "prio": 0}]        # 上下只差 2 像素(小於間隔):不顯示
    assert _declutter(rects) == {2, 3}
    # 一堆疊在同一個位置的名稱(「標出全部名稱」時):只留一個
    pile = [{"i": i, "x": 200 + i % 3, "y": 200 + i % 2, "w": 120, "h": 22, "prio": 0} for i in range(40)]
    assert _declutter(pile) == {0}
    assert _declutter([]) == set()
    # 已經佔住的地方(層的說明、下面的說明文字、按鈕):一般的名稱讓開,選到的照樣顯示
    hint = [{"x": 0, "y": 500, "w": 600, "h": 30}]
    under = [{"i": 0, "x": 100, "y": 505, "w": 80, "h": 22, "prio": 0},
             {"i": 1, "x": 300, "y": 505, "w": 80, "h": 22, "prio": 3},
             {"i": 2, "x": 100, "y": 300, "w": 80, "h": 22, "prio": 0}]
    assert _declutter(under, hint) == {1, 2}


def test_schema_labels_use_the_declutter_rule_and_layers_follow_the_rings():
    qml = _qml("SchemaGraph3D.qml")
    assert 'import "Declutter.js" as Declutter' in qml and "return Declutter.keep(rects, 4, blocked)" in qml
    assert "blocked.push({ \"x\": hintText.x, \"y\": hintText.y" in qml           # 名稱不壓在說明文字上
    assert "visible: at.z > 0 && graph.labelShown[index] === true" in qml
    layer = qml[qml.index('objectName: "layerLabel"'):][:1400]
    assert "p.x < best.x" in layer                                  # 貼在那一圈畫面上最左邊的點旁邊
    assert "x: Math.max(8, Math.round(at.x - implicitWidth - 10))" in layer
    hint = qml[qml.index('objectName: "schemaHint"') - 400:][:600]
    assert "anchors.rightMargin: namesButton.visible ? namesButton.width + 30 : 16" in hint
    # 閒著時名稱不必每一格重算:鏡頭動了才補算幾格
    assert "running: graph.visible && (graph.alive || graph.settling > 0)" in qml
