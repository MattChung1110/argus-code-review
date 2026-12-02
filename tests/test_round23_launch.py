"""檢測台:全專案、指定範圍、只檢查異動(和上一次比改過、新增的檔案,加上匯入了它們的檔案)。"""
from __future__ import annotations

import textwrap
import time
from pathlib import Path

import pytest

from codereview.scan import ScanOptions, run_scan

FAST = dict(behaviour=False, run_tests=False)


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    _write(root, "core/__init__.py", "")
    _write(root, "core/util.py", "def run(x):\n    return x\n")
    _write(root, "api/__init__.py", "")
    _write(root, "api/views.py", "from core.util import run\n\n\ndef handle(t):\n    return run(t)\n")
    _write(root, "tools/__init__.py", "")
    _write(root, "tools/clean.py", "def add(a, b):\n    return a + b\n")
    return root


def _settle(backend) -> None:
    from PySide6.QtCore import QCoreApplication

    end = time.monotonic() + 30
    while time.monotonic() < end:
        QCoreApplication.processEvents()
        if not backend.previewBusy:
            break
        time.sleep(0.02)
    for _ in range(20):
        QCoreApplication.processEvents()
        time.sleep(0.01)


def test_changed_scope_checks_only_changed_files_and_their_importers(qt_app, store, project):
    from codereview.desktop.backend import Backend

    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "core/util.py", "def run(x):\n    return x * 2\n")          # 改過
    _write(project, "core/extra.py", "def more():\n    return 1\n")             # 新增
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    backend.setScanScopeKind("changed")
    scope = backend.scanScope
    assert scope["kind"] == "changed" and scope["ready"], scope
    assert scope["changed"] == 1 and scope["added"] == 1
    states = {row["path"]: row["state"] for row in backend.scopeChanges}
    assert states["core/util.py"] == "changed" and states["core/extra.py"] == "added"
    assert states.get("api/views.py") == "related"                              # 匯入了改過的檔案
    run = backend._scope_for_run()
    assert run["kind"] == "changed" and set(run["paths"]) == {"core/util.py", "core/extra.py", "api/views.py"}
    backend.setScanRelated(False)
    assert set(backend._scope_for_run()["paths"]) == {"core/util.py", "core/extra.py"}


def test_changed_scope_is_not_ready_without_changes(qt_app, store, project):
    from codereview.desktop.backend import Backend

    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    backend.setScanScopeKind("changed")
    scope = backend.scanScope
    assert scope["ready"] is False and "沒有改過" in scope["summary"]


def test_changed_scope_scan_runs_only_on_those_files(store, project):
    """真的照異動的檔案檢測:其他檔案沿用上一次的結果,紀錄寫的是「只檢查異動」。"""
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "core/util.py", "def run(x):\n    return eval(x)\n")
    result = run_scan(project, store, "quick",
                      options=ScanOptions(scope_paths=("core/util.py", "api/views.py"), scope_label="只檢查異動", **FAST))
    notes = " ".join(result.extra.get("scope", {}).get("notes", []))
    assert "只檢查異動" in notes
    assert any(f.file_path == "core/util.py" for f in result.findings)


def test_launch_advice_and_checks(qt_app, store, project):
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    assert backend.launchAdvice["kind"] == "full"                          # 沒檢測過:全專案
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "tools/clean.py", "def add(a, b):\n    return a - b\n")
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    advice = backend.launchAdvice
    assert advice["kind"] in ("changed", "full") and "檔案" in advice["text"]
    checks = backend.launchChecks("quick")
    assert checks and all(c["level"] in ("ok", "warn", "error") and c["text"] for c in checks)
    assert any("不用 AI" in c["text"] for c in checks)
    backend.setProjectDefaultMode("deep")
    assert backend.projectDefaultMode == "deep"


def test_module_links_keep_their_direction():
    from codereview import modules

    overview = modules.build([{"path": "a/x.py", "loc": 1}, {"path": "b/y.py", "loc": 1}],
                             [("a/x.py", "b/y.py")], [], set(), set())
    shape = modules.layout(overview)
    keys = [n["key"] for n in shape["nodes"]]
    assert [[keys[i], keys[j]] for i, j in shape["edges"]] == [["a", "b"]]   # 用到的 → 被用到的


def test_file_layers_put_foundations_left_and_entry_points_right(qt_app, store, project):
    from codereview.desktop.backend import Backend

    _write(project, "app/__init__.py", "")
    _write(project, "app/main.py", "from api.views import handle\n\n\ndef go():\n    return handle(1)\n")
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    layers = backend.scopeLayers
    by_path = {n["path"]: n for n in layers["nodes"]}
    assert by_path["core/util.py"]["layer"] < by_path["api/views.py"]["layer"] < by_path["app/main.py"]["layer"]
    index = {n["path"]: i for i, n in enumerate(layers["nodes"])}
    assert [index["api/views.py"], index["core/util.py"]] in layers["edges"]       # 匯入的 → 被匯入的
    assert by_path["core/__init__.py"]["name"] == "core/__init__.py"               # 同名檔案前面加資料夾
    _write(project, "core/util.py", "def run(x):\n    return x * 3\n")
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    backend.setScanScopeKind("changed")
    states = {n["path"]: n["state"] for n in backend.scopeLayers["nodes"]}
    assert states["core/util.py"] == "changed" and states["api/views.py"] == "related"


def test_leaving_the_feature_map_stops_the_live_ui(qt_app, store, project):
    """還沒準備好就離開功能地圖:不能在背景繼續開介面(開了會蓋在別的頁面上)。"""
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend.openProject(str(project))
    backend._liveui["state"] = "starting"
    backend._live_worker = type("W", (), {"key": ("x", "")})()
    backend.setPage("overview")
    assert backend.liveUi["state"] == "off" and backend._live_worker is None
    backend._liveui["state"] = "starting"
    backend._live_worker = type("W", (), {"key": ("k", "")})()
    import tempfile

    work = Path(tempfile.mkdtemp())
    backend._on_live_prepared("live", ("k", ""), (work, {}))                      # 不在功能地圖:不開行程,暫存資料夾刪掉
    assert backend._live_process is None and not work.exists()


def test_layers_keep_import_cycles_on_one_layer():
    """互相匯入的一群放在同一層,層數不會被循環一直往上加(以前會跑到 40 層)。"""
    from codereview import modules

    imports = {"a": {"b"}, "b": {"c"}, "c": {"b"}, "d": {"a"}}
    layer, row = modules.layered(["a", "b", "c", "d"], imports)
    assert layer["b"] == layer["c"] == 0 and layer["a"] == 1 and layer["d"] == 2
    assert sorted(row.values()) == [0, 0, 0, 1]


def test_module_map_is_layered_with_equal_sized_nodes():
    from codereview import modules

    overview = modules.build([{"path": f"m{i}/a.py", "loc": 1} for i in range(4)],
                             [("m0/a.py", "m1/a.py"), ("m1/a.py", "m2/a.py"), ("m2/a.py", "m1/a.py")], [], set(), set())
    shape = modules.layout(overview)
    by_key = {n["key"]: n for n in shape["nodes"]}
    assert by_key["m1"]["layer"] == by_key["m2"]["layer"] < by_key["m0"]["layer"]
    assert shape["layers"] == 2
    assert all(-1 <= n["px"] <= 1 and -1 <= n["py"] <= 1 and -1 <= n["pz"] <= 1 for n in shape["nodes"])


def test_picking_files_in_the_module_scope(qt_app, store, project):
    """指定範圍:還沒選時檔案分層畫整個專案;點檔案就加入檢查,也能連同用到它的一起加入。"""
    from codereview.desktop.backend import Backend

    _write(project, "app/__init__.py", "")
    _write(project, "app/main.py", "from api.views import handle\n\n\ndef go():\n    return handle(1)\n")
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    backend.setScanScopeKind("modules")
    assert backend.scanScope["ready"] is False
    paths = {n["path"] for n in backend.scopeLayers["nodes"]}
    assert {"core/util.py", "api/views.py", "app/main.py"} <= paths                      # 什麼都沒選:整個專案
    backend.toggleScanFile("tools/clean.py")
    scope = backend.scanScope
    assert scope["ready"] and scope["pickedFiles"] == 1 and scope["picked"] == ["tools/clean.py"]
    assert backend._scope_for_run()["paths"] == ["tools/clean.py"]
    assert next(n for n in backend.scopeLayers["nodes"] if n["path"] == "tools/clean.py")["picked"]
    backend.clearScanSelection()
    backend.addScanFileNeighbours("core/util.py", "users")
    assert set(backend.scanScope["picked"]) == {"core/util.py", "api/views.py"}
    backend.setScanRelated(False)
    assert set(backend._scope_for_run()["paths"]) == {"core/util.py", "api/views.py"}
    backend.setScanRelated(True)                                                         # 連同匯入了它們的(app/main.py)
    assert "app/main.py" in backend._scope_for_run()["paths"]
    hits = backend.searchScopeFiles("view")
    assert hits[0]["path"] == "api/views.py" and hits[0]["picked"] is True and hits[0]["usedBy"] == 1
    assert backend.searchScopeFiles("") == []


def test_quick_picks_and_module_scope_starts_dark(qt_app, store, project):
    """指定範圍:一開始全部是暗的(改過、新加的也是);快選一次勾一群檔案,取消就拿掉。"""
    from codereview.desktop.backend import Backend

    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "core/util.py", "def run(x):\n    return x * 2\n")
    _write(project, "core/extra.py", "def more():\n    return 1\n")
    backend = Backend(store)
    backend.openProject(str(project))
    _settle(backend)
    backend.setScanScopeKind("modules")
    assert {n["state"] for n in backend.scopeLayers["nodes"]} == {"context"}
    picks = {p["key"]: p for p in backend.quickPicks}
    assert picks["added"]["count"] == 1 and picks["changed"]["count"] == 1 and not picks["added"]["on"]
    backend.setQuickPick("added", True)
    backend.setQuickPick("changed", True)
    assert set(backend.scanScope["picked"]) == {"core/util.py", "core/extra.py"}
    assert {p["key"]: p["on"] for p in backend.quickPicks}["changed"] is True
    backend.setQuickPick("added", False)
    assert backend.scanScope["picked"] == ["core/util.py"]
    backend.addScanFiles(["tools/clean.py", "api/views.py"])
    assert len(backend.scanScope["picked"]) == 3
