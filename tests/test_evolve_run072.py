"""第 72 輪(BL-37):命令列也套用專案設定(排除的路徑、停用的規則、自訂規則、門檻),CI 的結果和畫面一樣。"""
from __future__ import annotations

from pathlib import Path


def _project(root: Path) -> None:
    root.mkdir(parents=True)
    (root / "app.py").write_text("def f(a):\n    print(a)\n    return eval(a)\n", encoding="utf-8")
    (root / "legacy").mkdir()
    (root / "legacy" / "lib.py").write_text("def g(b):\n    return eval(b)\n", encoding="utf-8")


def _rules(store, scan_id) -> set[tuple[str, str]]:
    return {(d["rule_id"], d["file_path"]) for d in store.findings_of(scan_id)}


def test_project_fields_read_the_saved_settings(store, tmp_path):
    from codereview.project_options import behaviour_on, project_fields, wants_tests

    root = tmp_path / "proj"
    _project(root)
    assert project_fields(store, root)["excludes"] == () and behaviour_on(store, root, "standard")
    store.set_project_settings(root, excludes=["legacy"], behaviour=False, run_tests=True,
                               disabled_rules=[{"rule": "B307", "reason": "測試"}])
    fields = project_fields(store, root)
    assert fields["excludes"] == ("legacy",) and fields["disabled_rules"][0]["rule"] == "B307"
    assert not behaviour_on(store, root, "standard") and not behaviour_on(store, root, "quick") and wants_tests(store, root)


def test_cli_applies_project_settings_unless_told_not_to(tmp_path, monkeypatch):
    from codereview import cli
    from codereview.storage.db import Store

    root = tmp_path / "proj"
    _project(root)
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    db = str(tmp_path / "db.sqlite")
    store = Store(f"sqlite:///{Path(db).as_posix()}")
    rule = {"id": "NOPRINT", "pattern": r"print\(", "severity": "low", "message": "不要用 print"}
    store.set_project_settings(root, excludes=["legacy"], custom_rules=[rule],
                               disabled_rules=[{"rule": "B307", "reason": "這個專案允許 eval"}])
    assert cli.main(["scan", str(root), "--mode", "quick", "--db", db]) == 0
    with_settings = _rules(store, store.latest_scan_id(root))
    assert not any(path.startswith("legacy/") for _rule, path in with_settings)        # 排除的路徑
    assert ("B307", "app.py") not in with_settings                                      # 停用的規則
    assert ("CUSTOM-NOPRINT", "app.py") in with_settings                                 # 自訂規則

    # 不套用專案設定:另一個資料庫(同一個資料庫的話,上一次的自訂規則問題會被當成「這次沒做這項檢查」而沿用)
    other_db = str(tmp_path / "other.sqlite")
    other = Store(f"sqlite:///{Path(other_db).as_posix()}")
    other.set_project_settings(root, excludes=["legacy"], custom_rules=[rule],
                               disabled_rules=[{"rule": "B307", "reason": "這個專案允許 eval"}])
    assert cli.main(["scan", str(root), "--mode", "quick", "--db", other_db, "--no-project-settings"]) == 0
    without = _rules(other, other.latest_scan_id(root))
    assert ("B307", "app.py") in without and ("CUSTOM-NOPRINT", "app.py") not in without
    assert any(path.startswith("legacy/") for _rule, path in without)
    store.engine.dispose()
    other.engine.dispose()


def test_cli_never_runs_project_tests_without_the_flag(store, tmp_path):
    from argparse import Namespace

    from codereview import cli

    root = tmp_path / "proj"
    _project(root)
    store.set_project_settings(root, run_tests=True, test_command="pytest -q")
    args = Namespace(no_project_settings=False, test_command="", test_python="", behaviour=False, mode="quick",
                     cost_cap=0.0, ai_parallel=1, run_tests=False, lang="zh_TW")
    options = cli._scan_options(args, root, store)
    assert options.run_tests is False and options.test_command == "pytest -q"


def test_app_and_cli_build_the_same_project_fields(store, tmp_path):
    from argparse import Namespace

    from PySide6.QtWidgets import QApplication

    from codereview import cli
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    _project(root)
    store.set_project_settings(root, excludes=["legacy"], ai_excludes=["secret/*"], gate_policy={"fail_on": "any_critical"})
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(root))
    app_options = backend._scan_options({"paths": [], "skipClean": False, "keepRelated": True, "kind": "full"})
    args = Namespace(no_project_settings=False, test_command="", test_python="", behaviour=False, mode="quick",
                     cost_cap=0.0, ai_parallel=1, run_tests=False, lang="zh_TW")
    cli_options = cli._scan_options(args, Path(backend._project_path), store)
    for name in ("excludes", "ai_excludes", "disabled_rules", "custom_rules", "gate_policy"):
        assert getattr(app_options, name) == getattr(cli_options, name), name
