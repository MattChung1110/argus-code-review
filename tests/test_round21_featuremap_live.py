"""功能地圖第三版:建圖在另一個行程並存檔、打包與複本不算、QML 單例的邏輯層、用選的查、可以操作的介面。"""
from __future__ import annotations

import subprocess
import textwrap
import threading
import time
from pathlib import Path

import pytest

from codereview.desktop import featurejob, featuremap, uilive


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body).lstrip("\n"), encoding="utf-8")


def _files(root: Path) -> list[dict]:
    return [{"path": p.relative_to(root).as_posix(), "language": "qml" if p.suffix == ".qml" else "python"}
            for p in sorted(root.rglob("*")) if p.suffix in (".qml", ".py")]


@pytest.fixture
def store_app(tmp_path):
    """介面邏輯寫在 QML 單例(Store)裡,再由 Store 呼叫 Python 的專案;外加一份隱藏的工作副本與打包出來的檔案。"""
    root = tmp_path / "app"
    _write(root, "app.qmlproject", 'Project {\n    mainFile: "content/Main.qml"\n    importPaths: [ "." ]\n}\n')
    _write(root, "content/qmldir", "singleton Store 1.0 Store.qml\nMain 1.0 Main.qml\n")
    _write(root, "content/Store.qml", '''
        pragma Singleton
        import QtQuick
        QtObject {
            function issue() { return save("x") }
            function save(v) { return bridge.saveAsset(v) }
        }
    ''')
    _write(root, "content/Main.qml", '''
        import QtQuick
        import QtQuick.Controls
        Rectangle {
            width: 600; height: 400
            color: "#202020"
            Button {
                x: 20; y: 20; width: 160; height: 40
                text: qsTr("領用")
                onClicked: Store.issue()
            }
        }
    ''')
    _write(root, "main.py", '''
        def boot(engine, b):
            engine.rootContext().setContextProperty("bridge", b)
    ''')
    _write(root, "server/assets.py", '''
        class Bridge:
            def saveAsset(self, value):
                return write_row(value)


        def write_row(value):
            return value
    ''')
    _write(root, ".work/copy/content/Main.qml", "import QtQuick\nItem { Text { text: Store.title } }\n")
    _write(root, "release/_internal/PySide6/qml/Thing.qml", "import QtQuick\nItem { Text { text: Backend.x } }\n")
    return root


def test_bundled_copies_and_hidden_work_folders_are_not_the_project():
    assert featuremap.bundled("release/_internal/PySide6/qml/Thing.qml")
    assert featuremap.bundled(".work/copy/content/Main.qml")
    assert featuremap.bundled("backup_20261101/Main.qml")
    assert not featuremap.bundled("content/Main.qml")


def test_button_reaches_python_through_the_qml_logic_layer(store_app):
    graph = featuremap.build(store_app, _files(store_app), {}, [], [], [])
    assert [graph["nodes"][s]["path"] for s in graph["screens"]] == ["content/Main.qml"]   # 複本與打包的不算
    button = featuremap.screen_actions(graph, "screen:content/Main.qml")[0]
    assert button["label"] == "領用"
    out = {a: {b for b, kind in edges if kind == "calls"} for a, edges in graph["out"].items()}
    assert "qml:Store.issue" in out[button["id"]]
    assert "qml:Store.save" in out["qml:Store.issue"]
    assert "server.assets.Bridge.saveAsset" in out["qml:Store.save"]                   # 名稱一樣的 Python 方法
    assert "server.assets.write_row" in out["server.assets.Bridge.saveAsset"]
    ids = {n["id"] for n in featuremap.neighbourhood(graph, button["id"], 4)["nodes"]}
    assert {"qml:Store.issue", "qml:Store.save", "server.assets.Bridge.saveAsset", "server.assets.write_row"} <= ids


def test_graph_is_built_in_another_process_and_cached(store_app, tmp_path):
    files = _files(store_app)
    key = featurejob.signature(store_app, files, 7)
    assert key == featurejob.signature(store_app, files, 7)
    cache = tmp_path / "maps" / f"{key}.pickle"
    graph = featurejob.build(store_app, files, {}, [], [], [], cache)                    # 另一個行程
    assert cache.is_file() and "qml:Store.issue" in graph["nodes"]
    again = featurejob.build(store_app, files, {}, [], [], [], cache)                    # 直接讀存檔
    assert again["nodes"].keys() == graph["nodes"].keys()
    (store_app / "content" / "Store.qml").write_text("pragma Singleton\nimport QtQuick\nQtObject {}\n", encoding="utf-8")
    assert featurejob.signature(store_app, files, 7) != key                                # 程式改了:鍵就不同,會重算
    assert featurejob.signature(store_app, files, 8) != key                                # 換了檢測結果也是


def test_browse_lists_modules_by_folder_and_tables(qt_app, store, sample_project):
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    run_scan(sample_project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(sample_project))
    backend.setPage("features")
    end = time.monotonic() + 60
    while not backend.featureMap["ready"] and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert backend.featureMap["ready"], backend.featureMap
    modules = backend.featureBrowse("modules", "", "")
    assert modules and all(r["kind"] == "module" and r["depth"] == 1 and "folder" in r for r in modules)
    first = modules[0]["id"]
    opened = backend.featureBrowse("modules", "", first)
    functions = [r for r in opened if r["depth"] == 2]
    assert functions and len(opened) == len(modules) + len(functions)                 # 展開的模組底下列出函式
    name = functions[0]["label"].split("(")[0]
    filtered = backend.featureBrowse("modules", name, "")
    assert any(r["depth"] == 2 and r["label"].startswith(name) for r in filtered)     # 篩選到函式時,模組自動展開
    for kind in ("tables", "data"):
        assert all(r["kind"] == ("table" if kind == "tables" else "data") for r in backend.featureBrowse(kind, "", ""))
    backend.selectFeature(first)
    assert backend.featureGraph["centre"] == first
    # 看程式碼:函式看整個函式(只讀),第一行是 def,標出它所在的行
    code = backend.featureCode(functions[0]["id"])
    assert code["ok"] and code["focus"] > 0
    texts = [row["t"] for row in code["lines"]]
    assert any(t.lstrip().startswith(("def ", "async def ")) for t in texts)
    assert any(row["n"] == code["focus"] for row in code["lines"])
    tables = backend.featureBrowse("tables", "", "")
    if tables:
        assert backend.featureCode(tables[0]["id"])["ok"] is False                 # 資料表不是程式碼


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_live_ui_runs_on_a_copy_and_reports_clicked_buttons(store_app):
    graph = featuremap.build(store_app, _files(store_app), {}, [], [], [])
    actions: dict[str, list[int]] = {}
    for node in graph["nodes"].values():
        if node["kind"] == "action":
            actions.setdefault(node["path"], []).append(node["line"])
    before = sorted(p.relative_to(store_app).as_posix() for p in store_app.rglob("*"))
    work, job = uilive.prepare(store_app, "", actions, ["bridge"])
    try:
        assert Path(job["file"]).name == "Main.qml"                                    # .qmlproject 的主畫面
        marked = Path(job["file"]).read_text(encoding="utf-8")
        line = actions["content/Main.qml"][0]
        assert f'property string argusId: "content/Main.qml:{line}";' in marked.split("\n")[line - 1]
        assert not (work / "ui" / ".work").exists() and not (work / "ui" / "release").exists()
        proc = subprocess.Popen(uilive.command(work), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, encoding="utf-8", env=uilive.environment())
        lines: list[str] = []
        reader = threading.Thread(target=lambda: [lines.append(x.strip()) for x in proc.stdout], daemon=True)
        reader.start()

        def wait(prefix: str, timeout: float = 30) -> str:
            end = time.monotonic() + timeout
            while time.monotonic() < end:
                for item in list(lines):
                    if item.startswith(prefix):
                        lines.remove(item)
                        return item
                time.sleep(0.05)
            return ""

        def send(text: str) -> None:
            proc.stdin.write(text + "\n")
            proc.stdin.flush()

        try:
            ready = wait("ARGUS-LIVE READY")
            assert ready, lines
            send("size 600 400")
            time.sleep(0.5)
            ident = f"content/Main.qml:{line}"
            send(f"find {ident}")
            at = wait("ARGUS-LIVE AT")
            x, y = at.split()[2:4]
            assert abs(float(x) - 100) < 3 and abs(float(y) - 40) < 3                   # 按鈕的中心(600×400 的介面沒有縮放)
            send(f"probe {x} {y}")
            assert wait("ARGUS-LIVE HIT").endswith(ident)
            send("probe 500 300")
            assert wait("ARGUS-LIVE HIT").endswith(" -")
        finally:
            try:
                send("quit")
                proc.wait(10)
            except (OSError, subprocess.TimeoutExpired):
                proc.kill()
                proc.wait(10)                                   # 收掉被結束的行程
            reader.join(5)                                      # 讀取的執行緒讀到檔尾才關管線,不會在它讀到一半時關掉
            for pipe in (proc.stdin, proc.stdout):
                if pipe:
                    try:
                        pipe.close()
                    except OSError:                         # 行程已經當掉:緩衝裡的 quit 送不出去,不能蓋掉原本的錯誤
                        pass
    finally:
        import shutil

        shutil.rmtree(work, ignore_errors=True)
    assert sorted(p.relative_to(store_app).as_posix() for p in store_app.rglob("*")) == before   # 專案沒有被動到


def test_live_ui_runs_the_projects_own_application_window(tmp_path):
    """主畫面是 ApplicationWindow:直接用專案自己的視窗(不拆開),側邊滑入的抽屜照常開關,按鈕照樣回報。"""
    root = tmp_path / "app"
    _write(root, "app.qmlproject", 'Project {\n    mainFile: "content/App.qml"\n}\n')
    _write(root, "content/App.qml", '''
        import QtQuick
        import QtQuick.Controls
        ApplicationWindow {
            width: 800; height: 500
            visible: true
            Drawer {
                id: side
                width: 200; height: parent.height
            }
            Button {
                x: 300; y: 200; width: 160; height: 40
                text: qsTr("儲存")
                onClicked: { side.open(); bridge.save() }
            }
        }
    ''')
    _write(root, "main.py", 'def boot(engine, b):\n    engine.rootContext().setContextProperty("bridge", b)\n')
    graph = featuremap.build(root, _files(root), {}, [], [], [])
    line = featuremap.screen_actions(graph, "screen:content/App.qml")[0]["line"]
    work, job = uilive.prepare(root, "", {"content/App.qml": [line]}, featuremap.context_defaults(root, ["main.py"]))
    proc = subprocess.Popen(uilive.command(work), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            text=True, encoding="utf-8", env=uilive.environment())
    lines: list[str] = []
    reader = threading.Thread(target=lambda: [lines.append(x.strip()) for x in proc.stdout], daemon=True)
    reader.start()

    def wait(prefix: str, timeout: float = 30) -> str:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            for item in list(lines):
                if item.startswith(prefix):
                    lines.remove(item)
                    return item
            time.sleep(0.05)
        return ""

    def send(text: str) -> None:
        proc.stdin.write(text + "\n")
        proc.stdin.flush()

    try:
        ready = wait("ARGUS-LIVE READY")
        assert ready and abs(int(ready.split()[3]) - 800) < 40 and abs(int(ready.split()[4]) - 500) < 60   # 專案自己的視窗(設計尺寸)
        send(f"find content/App.qml:{line}")
        x, y = wait("ARGUS-LIVE AT").split()[2:4]
        assert abs(float(x) - 380) < 3 and abs(float(y) - 220) < 3
        send(f"probe {x} {y}")
        assert wait("ARGUS-LIVE HIT").endswith(f"content/App.qml:{line}")
    finally:
        try:
            send("quit")
            proc.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            proc.kill()
            proc.wait(10)                                       # 收掉被結束的行程
        reader.join(5)                                          # 讀取的執行緒讀到檔尾才關管線
        for pipe in (proc.stdin, proc.stdout):
            if pipe:
                try:
                    pipe.close()
                except OSError:                             # 行程已經當掉:不能蓋掉原本的錯誤,也不能跳過下面的清理
                    pass
        import shutil

        shutil.rmtree(work, ignore_errors=True)
