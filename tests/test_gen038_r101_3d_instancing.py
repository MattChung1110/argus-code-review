"""第 38 代 R10-1:立體圖裡重複很多次的東西用 instancing 一次畫完、反鋸齒降一級、後端的大清單只讀一次、名稱不疊在一起。

使用者在大型專案(320 個檔案節點、220 個有問題、資料流 179 個節點 259 條線)的實際視窗裡走過每一頁與每一種 3D:
記憶體最高 1,424 MB(目標 1,200),架構圖切到 3D 停住 0.56 秒、資料流 3D 0.31 秒(目標 0.25 秒)。
原因之一:每一個光暈、箭頭、外環都是一個 QML 的 Model(加上材質、綁定與動畫),切到 3D 那一刻要一次建立上千個物件。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import re
import subprocess
import sys
import textwrap
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
GRAPHS = ("NeuroGraph.qml", "FlowMap3D.qml", "SchemaGraph3D.qml", "RelationGraph3D.qml")


def _qml(name: str) -> str:
    return (UI / name).read_text(encoding="utf-8")


ROWS = textwrap.dedent('''
    import os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    ROOT = Path(sys.argv[1])
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlEngine()
    engine.addImportPath(str(ROOT / "ui"))
    component = QQmlComponent(engine)
    component.setData("""import QtQuick
    import QtQuick3D
    Item {
        RowInstances {
            id: inst
            rows: [1, 2, 3,  2, 3, 4,  0, 0, 5,  1, 0.5, 0, 0.3,
                   7, 8, 9,  1, 1, 1,  0, 0, 0,  0, 0, 1, 1,
                   0, 0, 0,  1, 1, 1,  0, -2, 0, 1, 1, 1, 1]
        }
        RowInstances { id: spark; tracks: [0, 0, 0, 10, 0, 0, 0.25, 2, 0.5, 1, 1, 1, 0.8]; t: 0.25 }
        function entry(list, i) {
            var e = list.instances[i]
            return [e.position.x, e.position.y, e.position.z, e.scale.x, e.scale.y, e.scale.z,
                    e.rotation.scalar, e.rotation.x, e.rotation.y, e.rotation.z, e.color.r, e.color.g, e.color.b, e.color.a]
        }
        function upAxis(i) {                     // 這個實例的 +Y 轉到哪裡
            var q = inst.instances[i].rotation
            return q.times(Qt.vector3d(0, 1, 0))
        }
        property string result: ""
        Component.onCompleted: result = run()
        function run() {
            var out = {}
            out.count = inst.count
            out.first = entry(inst, 0)
            var up = upAxis(0)
            out.up0 = [up.x, up.y, up.z]
            up = upAxis(2)
            out.up2 = [up.x, up.y, up.z]
            out.second = entry(inst, 1)
            inst.facing = Qt.quaternion(0.7071068, 0, 0, 0.7071068)      // 繞 Z 轉 90 度
            out.facedSecond = entry(inst, 1)
            out.facedFirst = entry(inst, 0)
            var pool = inst.pool.length
            inst.rows = [5, 5, 5, 1, 1, 1, 0, 0, 0, 1, 1, 1, 1]
            out.shrunk = [inst.count, inst.instances.length, inst.pool.length === pool]
            inst.rows = []
            out.empty = [inst.count, inst.instances.length]
            out.spark = entry(spark, 0)
            spark.t = 0.75
            out.sparkLater = entry(spark, 0)
            return JSON.stringify(out)
        }
    }
    """.encode("utf-8"), QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / "Inline.qml")))
    item = component.create()
    assert item is not None, component.errors()
    print("RESULT", item.property("result"))
''')


def _run_rows() -> dict:
    import json

    done = subprocess.run([sys.executable, "-c", ROWS, str(ROOT)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120, check=False)
    assert done.returncode == 0, done.stderr[-2000:]
    line = next(x for x in done.stdout.splitlines() if x.startswith("RESULT"))
    return json.loads(line[len("RESULT"):].strip())


def test_row_instances_build_entries_from_rows_directions_facing_and_tracks():
    out = _run_rows()
    assert out["count"] == 3
    first = out["first"]
    assert first[:6] == [1, 2, 3, 2, 3, 4]                                      # 位置與縮放
    assert abs(first[10] - 1) < 0.01 and abs(first[11] - 0.5) < 0.01 and abs(first[13] - 0.3) < 0.01   # 顏色與透明度
    assert [round(v, 4) for v in out["up0"]] == [0, 0, 1]                      # 方向 (0, 0, 5):尖端轉到 +Z
    assert [round(v, 4) for v in out["up2"]] == [0, -1, 0]                     # 正好朝下也轉得對
    assert [round(v, 4) for v in out["second"][6:10]] == [1, 0, 0, 0]         # 方向是 0:用 facing(預設不轉)
    assert abs(out["facedSecond"][6] - 0.7071) < 1e-3 and abs(out["facedSecond"][9] - 0.7071) < 1e-3   # 鏡頭轉了:跟著轉
    assert out["facedFirst"][6:10] == out["first"][6:10]                       # 有方向的不受 facing 影響
    assert out["shrunk"] == [1, 1, True]                                       # 數量變少:實例留著重用
    assert out["empty"] == [0, 0]
    spark, later = out["spark"], out["sparkLater"]
    assert abs(spark[0] - 5.0) < 1e-6 and abs(spark[13] - 0.8) < 0.01         # 走到一半、兩端淡出的中間最亮
    assert abs(later[0]) < 1e-6 and later[13] < 0.01                          # 走回起點:淡出


# ---------- 架構圖(網狀圖)----------

def test_neuro_halos_are_one_instanced_model_not_a_loader_per_node():
    qml = _qml("NeuroGraph.qml")
    assert "Loader3D" not in qml                                               # 原本每個有問題的節點一個 Loader3D
    halo = qml[qml.index('objectName: "neuroHalos"') - 200:][:900]
    assert "instancing: RowInstances" in halo and "rows: graph.haloRows" in halo
    assert "facing: spin.sceneRotation.conjugated().times(camera.sceneRotation)" in halo    # 永遠正對鏡頭
    rows = qml[qml.index("readonly property var haloRows"):][:1800]
    assert "levelsOf(i, info[i].severity)" in rows and "1 + 0.16 * rank" in rows     # 一個等級一圈,同心
    # 節點本身:每個節點只有一個 Model,登場動畫用整張圖共用的時鐘
    nodes = qml[qml.index("// ---- 節點 ----"):qml.index('objectName: "neuroHalos"')]
    assert "delegate: Model {" in nodes and "SequentialAnimation" not in nodes and "delegate: Node {" not in nodes
    assert "readonly property int cellIndex: index" in nodes                   # 點選照樣認得是哪個檔案
    assert "graph.setFlag(index, flagged)" in nodes


def test_backend_lists_are_converted_once_per_graph():
    qml = _qml("NeuroGraph.qml")
    for name in ("neuroLevels", "neuroSymbols", "neuroCalls", "neuroDataPairs", "neuroMesh"):
        assert len(re.findall(r"Backend\." + name + r"\b", qml)) == 1, name


def test_three_d_antialiasing_is_medium_everywhere():
    for name in GRAPHS:
        qml = _qml(name)
        assert "antialiasingQuality: SceneEnvironment.Medium" in qml, name
        assert "SceneEnvironment.High" not in qml, name


def test_no_python_instancing_runs_on_the_render_thread():
    # QQuick3DInstancing.getInstanceBuffer 寫在 Python 裡:繪圖執行緒要呼叫 Python,主執行緒在 Python 裡等繪圖執行緒時
    # (截圖 grabWindow、整理記憶體 releaseResources)兩邊互相等住,程式卡死。實測切到資料流 3D 後截圖就卡死
    for path in (ROOT / "src").rglob("*.py"):
        assert "getInstanceBuffer" not in path.read_text(encoding="utf-8"), path


# ---------- 資料流 ----------

def test_flow_arrows_sparks_and_rings_are_instanced():
    qml = _qml("FlowMap3D.qml")
    assert "map.edges.length * 2" not in qml                                    # 原本一個箭頭一組 Node + Model
    assert "model: map.alive && map.edges.length <= 220 ? map.edges : []" not in qml
    for name, binding in (("flowArrows", "rows: map.arrowRows"), ("flowSparks", "tracks: map.sparkTracks; t: map.flowT"),
                          ("flowTaintRings", "rows: map.taintRows")):
        block = qml[qml.index(f'objectName: "{name}"'):][:600]
        assert "instancing: RowInstances" in block and binding in block, name
    arrows = qml[qml.index("readonly property var arrowRows"):][:1400]
    assert "e.twoWay ? 2 : 1" in arrows and "b.x - a.x" in arrows              # 雙向兩端各一個、尖端指向去的那一端
    nodes = qml[qml.index("// 節點:半透明"):][:700]
    assert "delegate: Model {" in nodes and "readonly property int nodeIndex: index" in nodes


def test_flow_labels_do_not_overlap():
    qml = _qml("FlowMap3D.qml")
    assert 'import "Declutter.js" as Declutter' in qml
    keep = qml[qml.index("readonly property var labelKeep"):][:1400]
    assert "Declutter.keep(rects, 2)" in keep
    assert "mine || hovered === i ? 3" in keep                                 # 選到的、滑鼠指著的一定顯示
    assert "visible: spot.z > 0 && map.labelKeep[index] === true" in qml
    # 拖曳時 rev 一次動作會加好幾次:名稱同一輪事件只重排一次(拖曳原本因此卡 0.34 秒)
    assert "onRevChanged: Qt.callLater(map.bumpLabels)" in qml and "var bump = labelRev, rects = []" in keep
    assert "project(" not in keep[:keep.index("Declutter.keep(")]


# ---------- 量測 ----------

def test_probe_can_walk_the_3d_views_and_reports_peak_memory():
    probe = (ROOT / "scripts" / "evolve" / "ui_probe.py").read_text(encoding="utf-8")
    assert '"--walk-3d"' in probe and "def walk_3d(" in probe and "rss_peak_mb" in probe
    assert "window.afterAnimating.connect(on_asked)" in probe              # 閒著沒重畫不算停頓(第 10 輪改成量一格畫多久)
    sys.path.insert(0, str(ROOT / "scripts" / "evolve"))
    import measure

    runs = [{"worst_stall": 0.2, "startup_s": 2.0, "pages": {"a": 0.2}, "rss_mb": 1100, "rss_peak_mb": 1180},
            {"worst_stall": 0.3, "startup_s": 2.2, "pages": {"a": 0.3}, "rss_mb": 1120, "rss_peak_mb": 1250},
            {"worst_stall": 0.1, "startup_s": 2.1, "pages": {"a": 0.1}, "rss_mb": 1090}]
    combined = measure.combine_probes(runs)
    assert combined["rss_peak_mb"] == 1250 and combined["rss_mb"] == 1120
    assert "--probe-3d" in (ROOT / "scripts" / "evolve" / "measure.py").read_text(encoding="utf-8")


# ---------- 第一次建立分段、切到 3D 前先空出記憶體 ----------

def test_first_build_is_staged_over_frames():
    # 一次全部建好,繪圖執行緒那一格要半秒;分成三格:背景 → 節點 → 連線、外框、光暈與名稱
    for name, me, nodes in (("NeuroGraph.qml", "graph", "model: graph.stage >= 1 ? Backend.neuro : null"),
                            ("FlowMap3D.qml", "map", "model: map.stage >= 1 ? map.nodes : []")):
        qml = _qml(name)
        assert "property int stage: 0" in qml and "readonly property bool built: stage >= 2" in qml, name
        stage = qml[qml.index("property int stage: 0"):][:400]
        assert f"target: {me}.Window.window" in stage and f"enabled: {me}.stage < 2" in stage, name
        assert f"function onFrameSwapped() {{ if ({me}.visible) {me}.stage++ }}" in stage, name   # 看不到時不往下建
        assert nodes in qml, name
    neuro = _qml("NeuroGraph.qml")
    assert "n = built ? Math.min(points.length, info.length) : 0" in neuro          # 光暈
    assert "if (!cellsOn || !settled || !built)" in neuro                         # 函式節點
    assert "positions: graph.built ? graph.frame(graph.meshRows.outer || []) : []" in neuro
    lines = neuro[neuro.index("readonly property var lines: {"):][:600]
    assert "if (!built)" in lines
    flow = _qml("FlowMap3D.qml")
    for prop in ("readonly property var lines: {", "readonly property var arrowRows", "readonly property var sparkTracks",
                 "readonly property var taintRows", "readonly property var labelKeep"):
        assert "built" in flow[flow.index(prop):][:500], prop


def test_entering_3d_releases_hidden_pages_a_moment_later():
    for page in ("ArchitecturePage.qml", "DataflowPage.qml", "DatabasePage.qml"):
        assert "onActiveChanged: if (!active) Backend.tidyMemory(true); else Backend.makeRoomFor3d()" in _qml(page), page
    slot = _qml("PageSlot.qml")
    room = slot[slot.index("function onMakeRoom()"):][:500]
    assert "roomTimer.restart()" in room and "interval: 1000" in room              # 不在切頁那一格拿掉(Qt 會崩潰)
    assert "onTriggered: if (!slot.shown && slot.release && !slot.preload && slot.visited) slot.visited = false" in room
    assert "interval: 15000" in slot                                               # 原本離開 15 秒後拿掉照舊
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "signal makeRoom()" in mock and "function makeRoomFor3d() { makeRoom() }" in mock


def test_backend_make_room_emits_the_signal():
    from codereview.desktop.backend import Backend

    got = []
    fake = SimpleNamespace(makeRoom=SimpleNamespace(emit=lambda: got.append(1)))
    Backend.makeRoomFor3d(fake)
    assert got == [1]
