"""第 51 輪:規則引擎整段(從自我檢查到選用工具)從檢測本身搬到 _rule_engine。"""
from __future__ import annotations

import ast
import inspect
import shutil
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "demo_shop"


def test_rule_engine_is_keyword_only_and_out_of_run_scan():
    from codereview import scan

    params = inspect.signature(scan._rule_engine).parameters.values()
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params)
    tree = ast.parse(inspect.getsource(scan._run_scan))
    inner = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)} - {"_run_scan"}
    assert not {"begin", "only_for"} & inner
    source = inspect.getsource(scan._run_scan)
    assert "CODEREVIEW_SKIP_TOOLS" not in source and "purposes" not in source


def test_skip_tools_read_when_rules_run(tmp_path, monkeypatch):
    from codereview.scan import run_scan
    from codereview.storage.db import Store

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    monkeypatch.setenv("CODEREVIEW_SKIP_TOOLS", "mypy, semgrep ,")
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURE, project)
    store = Store(f"sqlite:///{(tmp_path / 'data.db').as_posix()}")
    runner = lambda cmd, cwd: "[]" if "ruff" in cmd else ('{"results": []}' if "bandit" in cmd else None)
    events = []
    result = run_scan(project, store, mode="quick", runner=runner, detail=events.append)
    tools = result.extra["tools"]
    assert tools["semgrep"] == "skipped" and tools["mypy"] == "skipped" and tools["secrets"] == "ran"
    assert result.extra["selfCheck"]["ok"] is True
    assert any(e.get("type") == "result" and e["text"].startswith("規則引擎共找到") for e in events)
    assert result.extra["metrics"]["routes"] >= 1                # demo_shop 有 Flask 路由,深入檢查收集得到
    store.engine.dispose()
