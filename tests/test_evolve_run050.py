"""第 50 輪:AI 審查整段(內部函式與送出迴圈)從檢測本身搬到 _ai_review。"""
from __future__ import annotations

import ast
import inspect
import shutil
from pathlib import Path

FIXTURE = Path(__file__).parent / "fixtures" / "demo_shop"


def test_run_scan_has_no_inner_ai_functions_and_ai_review_is_keyword_only():
    from codereview import scan

    tree = ast.parse(inspect.getsource(scan._run_scan))
    inner = [n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name != "_run_scan"]
    assert not {"prepare", "ask", "send_ahead", "sendable"} & set(inner)
    params = inspect.signature(scan._ai_review).parameters.values()
    assert all(p.kind is inspect.Parameter.KEYWORD_ONLY for p in params)


def test_everything_withheld_sends_nothing(tmp_path, monkeypatch):
    from codereview.ai.providers import FakeProvider
    from codereview.scan import ScanOptions, run_scan
    from codereview.storage.db import Store

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURE, project)
    store = Store(f"sqlite:///{(tmp_path / 'data.db').as_posix()}")
    provider = FakeProvider(lambda user: {"findings": []})
    runner = lambda cmd, cwd: "[]" if "ruff" in cmd else ('{"results": []}' if "bandit" in cmd else None)
    events = []
    result = run_scan(project, store, mode="standard", provider=provider, runner=runner,
                      options=ScanOptions(ai_excludes=("**",)), detail=events.append)
    egress = result.extra["aiEgress"]
    assert provider.calls == [] or all(not str(c).startswith("檔案:") for c in provider.calls)
    assert egress["files"] == 0 and egress["withheldTotal"] > 0 and result.extra["aiReviewed"] == []
    assert any(e.get("text", "").startswith("依專案設定,") and "沒有送給 AI" in e.get("text", "") for e in events)
    assert any(e.get("type") == "result" and e["text"].startswith("AI 審查了 0 個檔案") for e in events)
    store.engine.dispose()
