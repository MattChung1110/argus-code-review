"""第 70 輪:命令列的「只檢查異動」(codereview scan --changed),和畫面的檢測台用同一套比對。"""
from __future__ import annotations

from pathlib import Path


def _project(root: Path) -> None:
    (root / "core").mkdir(parents=True)
    (root / "core" / "__init__.py").write_text("", encoding="utf-8")
    (root / "core" / "util.py").write_text("def run(x):\n    return x\n", encoding="utf-8")
    (root / "api.py").write_text("from core.util import run\n\n\ndef handle(t):\n    return run(t)\n", encoding="utf-8")
    (root / "tools.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")


def test_compare_lists_changed_added_deleted_and_importers():
    from codereview.changes import compare

    previous = {"a.py": "1", "b.py": "2", "gone.py": "3"}
    current = {"a.py": "1", "b.py": "9", "new.py": "4"}
    graph = {"nodes": [{"data": {"id": "a", "path": "a.py"}}, {"data": {"id": "b", "path": "b.py"}}],
             "edges": [{"data": {"source": "a", "target": "b"}}]}             # 存下來的 cytoscape 格式:a 匯入 b
    info = compare(current, previous, graph)
    assert info["changed"] == ["b.py"] and info["added"] == ["new.py"] and info["deleted"] == ["gone.py"]
    assert info["related"] == ["a.py"]
    assert compare(current, previous, None)["related"] == []


def test_changed_scope_and_cli(store, tmp_path, monkeypatch, capsys):
    from codereview import cli
    from codereview.changes import changed_scope

    root = tmp_path / "proj"
    _project(root)
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    db = str(tmp_path / "db.sqlite")
    assert cli.main(["scan", str(root), "--mode", "quick", "--db", db, "--changed"]) == 0      # 第一次:整個專案
    assert "還沒檢測過" in capsys.readouterr().out

    assert cli.main(["scan", str(root), "--mode", "quick", "--db", db, "--changed"]) == 0      # 沒改:不檢測
    assert "不用檢測" in capsys.readouterr().out

    (root / "core" / "util.py").write_text("def run(x):\n    return x * 2\n", encoding="utf-8")
    from codereview.storage.db import Store

    other = Store(f"sqlite:///{Path(db).as_posix()}")
    scope = changed_scope(root, other)
    assert scope["changed"] == ["core/util.py"] and "api.py" in scope["related"] and "tools.py" not in scope["paths"]
    before = len(other.scans_of(str(root.resolve())))
    assert cli.main(["scan", str(root), "--mode", "quick", "--db", db, "--changed"]) == 0
    out = capsys.readouterr().out
    assert "只檢查異動" in out and f"共檢查 {len(scope['paths'])} 個檔案" in out
    latest = other.scan_info(other.latest_scan_id(root))
    assert len(other.scans_of(str(root.resolve()))) == before + 1
    assert latest["extra"]["scope"]["limited"] is True and latest["extra"]["scope"]["targets"] == len(scope["paths"])
    other.engine.dispose()


def test_app_and_cli_agree_on_what_changed(store, tmp_path):
    """畫面的 _changes 和命令列的 changed_scope 用同一套比對:同一個專案算出一樣的清單。"""
    import time

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from codereview.changes import changed_scope
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    _project(root)
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    (root / "core" / "util.py").write_text("def run(x):\n    return x * 3\n", encoding="utf-8")
    (root / "extra.py").write_text("X = 1\n", encoding="utf-8")
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(root))
    end = time.monotonic() + 30
    while time.monotonic() < end and not backend._changes()["known"]:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    app_view = backend._changes()
    cli_view = changed_scope(root, store)
    for key in ("changed", "added", "deleted", "related"):
        assert app_view[key] == cli_view[key], key
