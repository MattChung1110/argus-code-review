"""第 38 代第 10 輪:測試頁的函式清單在另一個行程找,不和畫面搶 Python 的鎖。

結束量測時設定頁「系統架構」切換停 0.94 秒:之前看過測試頁,背景執行緒還在 ast.parse 大專案的四千多個檔案,
compile 不會中途放鎖,畫面每次呼叫 Python 都要等。改到子行程之後同一個流程是 0.0x 秒。
"""
from __future__ import annotations

import inspect
from pathlib import Path

from codereview.desktop import backend
from codereview.trial import cases


def _project(tmp_path: Path) -> list[dict]:
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "orders.py").write_text(
        "def total(items: list[int]) -> int:\n    return sum(items)\n\n\ndef _hidden():\n    pass\n", encoding="utf-8")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_orders.py").write_text("def test_total():\n    pass\n", encoding="utf-8")
    return [{"path": "pkg/__init__.py", "language": "python"}, {"path": "pkg/orders.py", "language": "python", "loc": 5},
            {"path": "tests/test_orders.py", "language": "python"}, {"path": "README.md", "language": "markdown"}]


def test_the_child_process_finds_the_same_functions(tmp_path):
    files = _project(tmp_path)
    assert backend.discover_isolated(str(tmp_path), files) == cases.discover_functions(tmp_path, files)
    assert [f["symbol"] for f in backend.discover_isolated(str(tmp_path), files)] == ["pkg.orders.total"]


def test_falls_back_to_this_thread_when_the_child_cannot_start(tmp_path, monkeypatch):
    import concurrent.futures

    class Broken:
        def __init__(self, *args, **kwargs):
            raise OSError("no processes")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", Broken)
    files = _project(tmp_path)
    assert [f["symbol"] for f in backend.discover_isolated(str(tmp_path), files)] == ["pkg.orders.total"]


def test_the_trial_page_worker_uses_the_child_process():
    source = inspect.getsource(backend.TrialPoolWorker.run)
    assert "discover_isolated(" in source and "trial_cases.discover_functions(" not in source
