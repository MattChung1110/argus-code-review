"""功能地圖:從介面上的按鈕找到它呼叫的程式、讀寫的資料表、資料流,再往外 1 到 5 階。"""
from __future__ import annotations

import textwrap
import time
from pathlib import Path

import pytest

from codereview.desktop import featuremap


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


@pytest.fixture
def app_project(tmp_path):
    """一個小小的 QML + Python 專案:兩種常見的寫法都有。
    Main.qml 直接呼叫 Backend.xxx;Other.qml 透過 Api 單例用名稱轉呼叫(Api.call("listCases")),按鈕再透過頁面裡的函式呼叫。"""
    root = tmp_path / "app"
    _write(root, "ui/Main.qml", '''
        import QtQuick
        import QtQuick.Controls
        Item {
            Txt { text: qsTr("訂單管理") }
            Txt { text: Backend.summary }
            Txt { text: qsTr("今天沒有訂單") }
            Button {
                text: Backend.busy ? qsTr("處理中…") : qsTr("開始%1匯出").arg(Backend.kind)
                onClicked: Backend.exportOrders()
            }
            CheckBox {
                text: qsTr("只看今天")
                onToggled: Backend.setToday(checked)
            }
            Rectangle { color: "red" }
        }
    ''')
    _write(root, "ui/Api.qml", '''
        pragma Singleton
        import QtQuick
        QtObject {
            function call(method, args) { return backend.call(method, JSON.stringify(args || {})) }
        }
    ''')
    _write(root, "ui/Other.qml", '''
        import QtQuick
        Item {
            function reload() { Api.call("listCases", {}) }
            DvButton { tooltip: "重新整理:再讀一次"; iconName: "refresh"; Accessible.name: "重新整理"; onClicked: page.reload() }
            DvButton { text: lang === "en" ? "Save" : "儲存"; onClicked: Api.call("saveCase", {}) }
        }
    ''')
    _write(root, "ui/Pretty.qml", '''
        import QtQuick
        Rectangle { color: "blue" }
    ''')
    _write(root, "app/__init__.py", "")
    _write(root, "app/main.py", '''
        def boot(engine, bridge):
            engine.rootContext().setContextProperty("backend", bridge)
    ''')
    _write(root, "app/backend.py", '''
        from PySide6.QtCore import QObject, Property, Signal, Slot


        class Backend(QObject):
            changed = Signal()

            @Slot()
            def exportOrders(self):
                return self._write_rows()

            @Slot(bool)
            def setToday(self, value):
                self.today = value

            def _write_rows(self):
                return 1

            def _summary(self):
                return "ok"

            summary = Property(str, _summary, notify=changed)
    ''')
    _write(root, "app/vault.py", '''
        class Vault:
            def listCases(self):
                return []

            def saveCase(self):
                return 1
    ''')
    return root


def _files(root: Path) -> list[dict]:
    out = []
    for path in sorted(root.rglob("*")):
        if path.suffix in (".py", ".qml"):
            out.append({"path": path.relative_to(root).as_posix(), "language": "qml" if path.suffix == ".qml" else "python"})
    return out


def _graph(root: Path) -> dict:
    symbols = {
        "app/backend.py": [["Backend.exportOrders", "method", 8], ["Backend.setToday", "method", 12],
                           ["Backend._write_rows", "method", 15], ["Backend._summary", "method", 18]],
        "app/vault.py": [["Vault.listCases", "method", 2], ["Vault.saveCase", "method", 5]],
    }
    calls = [("app/backend.py", 0, "app/backend.py", 2)]                       # exportOrders → _write_rows
    tables = [{"name": "orders", "columns": ["id"], "writers": ["app.backend.Backend._write_rows"], "readers": []}]
    flows = [{"symbol": "app.backend.Backend.exportOrders", "inputs": [{"kind": "param"}], "outputs": [{"kind": "file"}]}]
    return featuremap.build(root, _files(root), symbols, calls, tables, flows)


def test_reads_screens_buttons_and_their_chinese_labels(app_project):
    graph = _graph(app_project)
    assert graph["hasUi"]
    screens = {graph["nodes"][s]["label"] for s in graph["screens"]}
    assert screens == {"Main", "Other"}                    # 純外觀的 Pretty 與入口單例 Api 不算畫面
    main = featuremap.screen_actions(graph, "screen:ui/Main.qml")
    labels = [a["label"] for a in main]
    assert labels == ["開始…匯出", "只看今天"]              # 條件式取平常看到的那一句;%1 換成「…」
    other = [a["label"] for a in featuremap.screen_actions(graph, "screen:ui/Other.qml")]
    assert other == ["重新整理", "儲存"]                     # 只有圖示的按鈕用 Accessible.name;拿來比較的 "en" 不算


def test_buttons_link_to_python_tables_and_data(app_project):
    graph = _graph(app_project)
    out = graph["out"]
    export = next(a for a in featuremap.screen_actions(graph, "screen:ui/Main.qml") if a["label"] == "開始…匯出")
    assert ("app.backend.Backend.exportOrders", "calls") in out[export["id"]]
    assert ("app.backend.Backend._write_rows", "calls") in out["app.backend.Backend.exportOrders"]
    assert ("table:orders", "writes") in out["app.backend.Backend._write_rows"]
    assert ("data:out:file", "flows") in out["app.backend.Backend.exportOrders"]
    assert not any(target.startswith("data:in:param") for target, _k in out.get("app.backend.Backend.exportOrders", ()))
    assert "data:in:param" not in graph["nodes"]                                # 參數不算資料來源
    assert ("app.backend.Backend._summary", "shows") in out["screen:ui/Main.qml"]   # 畫面讀的屬性連到算它的方法
    refresh, save = featuremap.screen_actions(graph, "screen:ui/Other.qml")
    assert ("app.vault.Vault.listCases", "calls") in out[refresh["id"]]         # 透過頁面函式 + Api.call("名稱")
    assert ("app.vault.Vault.saveCase", "calls") in out[save["id"]]


def test_search_finds_buttons_by_the_words_on_screen(app_project):
    graph = _graph(app_project)
    hits = featuremap.search(graph, "開始匯出")             # 中間有變數的字也找得到
    assert hits[0]["kind"] == "action" and hits[0]["label"] == "開始…匯出"
    hits = featuremap.search(graph, "訂單管理")
    assert hits[0]["id"] == "screen:ui/Main.qml" and hits[0]["match"] == ""   # 畫面的標題直接符合
    hits = featuremap.search(graph, "沒有訂單")
    assert hits[0]["id"] == "screen:ui/Main.qml" and hits[0]["match"] == "今天沒有訂單"   # 只因為畫面上有這段字:說出是哪段字
    assert featuremap.search(graph, "orders")[0]["kind"] == "table"
    assert featuremap.search(graph, "   ") == []


def test_neighbourhood_grows_one_hop_at_a_time_with_directions(app_project):
    graph = _graph(app_project)
    export = next(a for a in featuremap.screen_actions(graph, "screen:ui/Main.qml") if a["label"] == "開始…匯出")
    sizes = []
    for depth in range(1, 6):
        view = featuremap.neighbourhood(graph, export["id"], depth)
        sizes.append(len(view["nodes"]))
        assert view["nodes"][0]["id"] == export["id"] and view["nodes"][0]["hop"] == 0
        assert max(n["hop"] for n in view["nodes"]) <= depth
        for e in view["edges"]:                              # 線有方向,兩端都在圖上
            assert 0 <= e["a"] < len(view["nodes"]) and 0 <= e["b"] < len(view["nodes"])
            assert e["hop"] == max(view["nodes"][e["a"]]["hop"], view["nodes"][e["b"]]["hop"])
        for n in view["nodes"]:                              # 第 k 階在半徑 k × 110 的球面上
            radius = (n["x"] ** 2 + n["y"] ** 2 + n["z"] ** 2) ** 0.5
            assert abs(radius - 110 * n["hop"]) < 1
    assert sizes == sorted(sizes) and sizes[0] < sizes[-1]
    ids = {n["id"] for n in featuremap.neighbourhood(graph, export["id"], 3)["nodes"]}
    assert {"app.backend.Backend.exportOrders", "app.backend.Backend._write_rows", "table:orders"} <= ids
    # 畫面只是「在哪裡」:不從畫面再擴到它上面的其他按鈕
    assert not any(i.startswith("action:ui/Main.qml") and i != export["id"] for i in ids)


def test_neighbourhood_is_capped_for_huge_graphs():
    nodes = {"c": {"id": "c", "kind": "function", "label": "c", "sub": "", "path": "", "line": 0}}
    out, into = {"c": []}, {}
    for i in range(500):
        nid = f"f{i}"
        nodes[nid] = {"id": nid, "kind": "function", "label": nid, "sub": "", "path": "", "line": 0}
        out["c"].append((nid, "calls"))
        into[nid] = [("c", "calls")]
    view = featuremap.neighbourhood({"nodes": nodes, "out": out, "into": into}, "c", 5)
    assert len(view["nodes"]) == 1 + featuremap.PER_HOP and view["hidden"] == 500 - featuremap.PER_HOP


def test_backend_builds_the_map_in_the_background(qt_app, store, app_project):
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    run_scan(app_project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(app_project))
    assert backend.featureMap["ready"] is False and backend.featureMap["busy"] is False   # 還沒打開這一頁:不算
    backend.setPage("features")
    # 第 29 代:圖在另一個行程裡算,而且優先權比較低;整套測試一起跑、電腦很忙時,30 秒偶爾不夠(第 26 代失敗過一次)。
    # 等到算好或出錯為止(最多 180 秒),失敗時把狀態印出來
    end = time.monotonic() + 180
    while not backend.featureMap["ready"] and not backend.featureMap.get("error") and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    fmap = backend.featureMap
    assert fmap["ready"] and fmap["hasUi"], {k: fmap.get(k) for k in ("ready", "busy", "error", "hasUi")}
    assert {s["label"] for s in fmap["screens"]} == {"Main", "Other"}
    items = backend.featureItems("screen:ui/Main.qml")
    assert [i["label"] for i in items] == ["開始…匯出", "只看今天"]
    hits = backend.searchFeatures("開始匯出")
    backend.selectFeature(hits[0]["id"])
    view = backend.featureGraph
    assert view["centre"] == hits[0]["id"] and view["depth"] == 2 and len(view["nodes"]) >= 2
    backend.setFeatureDepth(9)
    assert backend.featureGraph["depth"] == 5                # 最多 5 階
    backend.setFeatureDepth(0)
    assert backend.featureGraph["depth"] == 1


def test_python_calls_are_read_from_the_source_not_only_the_stored_list(tmp_path):
    """檢測時存的函式清單有上限;關聯圖直接讀原始碼,self.、匯入的模組、建立物件、當參數傳出去的方法都接得起來。"""
    root = tmp_path / "p"
    _write(root, "src/pkg/__init__.py", "")
    _write(root, "src/pkg/util.py", '''
        class Store:
            def __init__(self):
                self.rows = []

            def save(self, row):
                self.rows.append(row)


        def helper():
            return 1
    ''')
    _write(root, "src/pkg/app.py", '''
        from pkg import util
        from pkg.util import Store, helper


        class App:
            def run(self):
                self._step()
                util.helper()
                self.store = Store()
                self.later(self._done)

            def _step(self):
                return helper()

            def later(self, fn):
                return fn

            def _done(self):
                return 2
    ''')
    files = [{"path": p.relative_to(root).as_posix(), "language": "python"} for p in root.rglob("*.py")]
    graph = featuremap.build(root, files, {}, [], [], [])
    out = {a: {b for b, kind in edges if kind == "calls"} for a, edges in graph["out"].items()}
    run = out["src.pkg.app.App.run"]
    assert {"src.pkg.app.App._step", "src.pkg.util.helper", "src.pkg.util.Store.__init__", "src.pkg.app.App.later",
            "src.pkg.app.App._done"} <= run                   # self.、模組.函式、建立物件、callback
    assert "src.pkg.util.helper" in out["src.pkg.app.App._step"]
    assert graph["nodes"]["src.pkg.app.App._done"]["line"] > 0


def test_buttons_that_open_a_dialog_link_to_it(tmp_path):
    root = tmp_path / "ui"
    _write(root, "Main.qml", '''
        import QtQuick
        import QtQuick.Controls
        Item {
            Text { text: Backend.title }
            Button {
                text: qsTr("設定")
                onClicked: settingsDialog.open()
            }
            SettingsDialog {
                id: settingsDialog
            }
        }
    ''')
    _write(root, "SettingsDialog.qml", '''
        import QtQuick
        import QtQuick.Controls
        Popup {
            Button { text: qsTr("儲存"); onClicked: Backend.save() }
        }
    ''')
    graph = featuremap.build(root, _files(root), {}, [], [], [])
    button = featuremap.screen_actions(graph, "screen:Main.qml")[0]
    assert button["label"] == "設定"
    assert ("screen:SettingsDialog.qml", "opens") in graph["out"][button["id"]]


def test_screen_shot_marks_controls_on_a_copy_only(app_project):
    from codereview.desktop import uishot

    original = (app_project / "ui/Main.qml").read_text(encoding="utf-8")
    lines = [i + 1 for i, row in enumerate(original.split("\n")) if row.strip().startswith(("Button {", "CheckBox {"))]
    marked = uishot.mark_controls(original, lines).split("\n")
    for line in lines:
        assert f"{{ property int argusLine: {line};" in marked[line - 1]
    assert (app_project / "ui/Main.qml").read_text(encoding="utf-8") == original     # 原本的檔案沒有動
    _write(app_project, "ui/app.qmlproject", 'Project {\n    importPaths: [ ".", "mock" ]\n}\n')
    (app_project / "ui/mock").mkdir()
    assert uishot.ui_root_of(app_project, "ui/Main.qml") == app_project / "ui"
    assert [p.name for p in uishot.import_paths(app_project / "ui")] == ["ui", "mock"]


def test_screen_shot_renders_a_real_qml_screen_and_finds_buttons(tmp_path):
    from codereview.desktop import uishot

    root = tmp_path / "proj"
    _write(root, "ui/Main.qml", '''
        import QtQuick
        import QtQuick.Controls
        Rectangle {
            color: "#202020"
            Button {
                x: 40; y: 30; width: 200; height: 50
                text: qsTr("匯出")
                onClicked: Backend.exportOrders()
            }
            Button {
                x: 40; y: 120; width: 200; height: 50
                visible: false
                text: qsTr("藏起來的")
                onClicked: Backend.hidden()
            }
        }
    ''')
    before = sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))
    out = tmp_path / "shots" / "main.png"
    _screens, actions = featuremap.read_ui(root, ["ui/Main.qml"])
    lines = [a["line"] for a in actions]
    assert len(lines) == 2
    result = uishot.render(root, "ui/Main.qml", lines, [], out)
    assert result["ok"], result
    assert out.is_file() and out.stat().st_size > 0
    assert [h["line"] for h in result["hotspots"]] == lines[:1]                   # 看不到的按鈕不算
    spot = result["hotspots"][0]
    assert abs(spot["x"] * result["width"] - 40) < 3 and abs(spot["w"] * result["width"] - 200) < 3
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == before   # 專案裡沒有多出任何檔案


def test_screen_shot_reports_a_broken_screen(tmp_path):
    from codereview.desktop import uishot

    root = tmp_path / "proj"
    _write(root, "ui/Broken.qml", "import QtQuick\nItem { NoSuchType { } }\n")
    result = uishot.render(root, "ui/Broken.qml", [], [], tmp_path / "x.png")
    assert result["ok"] is False and "NoSuchType" in result["reason"]


def test_design_studio_mock_backend_loads(qt_app):
    """Qt Design Studio 預覽用的假後端要能載入(曾經因為重複的屬性與訊號,預覽整個載入失敗)。"""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine

    ui = Path(__file__).resolve().parents[1] / "ui"
    mock = ui / "mock" / "CodeReviewBackend" / "Backend.qml"
    # 直接把檔案當一般元件建立(其他測試可能已經把真正的 Backend 註冊成 CodeReviewBackend,不能靠 import)
    source = mock.read_text(encoding="utf-8").replace("pragma Singleton\n", "", 1)
    engine = QQmlEngine()
    engine.addImportPath(str(ui))
    component = QQmlComponent(engine)
    component.setData(source.encode("utf-8"), QUrl.fromLocalFile(str(mock.with_name("MockProbe.qml"))))
    obj = component.create()
    assert obj is not None, [e.toString() for e in component.errors()]
    assert obj.property("featureShot") is not None and obj.property("featureMap") is not None
