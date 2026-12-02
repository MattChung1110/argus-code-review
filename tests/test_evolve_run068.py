"""第 68 輪(BL-36):開程式時不先匯入 networkx(要零點四秒以上),第一次用到才匯入,第一個畫面之後在背景先匯入。"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_lazy_module_loads_on_first_use():
    from codereview.lazy import lazy_module

    module = lazy_module("json")
    assert "not" not in repr(module) and "loaded" not in repr(module)
    assert module.dumps([1]) == "[1]" and "loaded" in repr(module)


def test_app_and_backend_do_not_import_networkx():
    """另一個行程裡匯入畫面與後端(這個行程的測試早就匯入過 networkx 了)。"""
    code = textwrap.dedent("""
        import sys
        from codereview.desktop import app
        from codereview.desktop.backend import Backend
        from codereview import scan
        print("networkx" in sys.modules)
    """)
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120,
                          env={**__import__("os").environ, "PYTHONPATH": str(ROOT / "src")}, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    assert done.stdout.strip() == "False"


def test_graph_code_still_works_through_the_lazy_module():
    import networkx

    from codereview.desktop.insights import layout_graph
    from codereview.graph.architecture import find_cycles

    graph = networkx.DiGraph([("a", "b"), ("b", "a"), ("b", "c")])
    cycles = find_cycles(graph)
    assert len(cycles) == 1 and sorted(cycles[0]) == ["a", "b"]
    assert isinstance(layout_graph({"nodes": [], "edges": []}, [], []), dict)


def test_warm_imports_runs_in_the_background():
    import threading

    from codereview.desktop import app

    started = []
    real = threading.Thread

    class Spy(real):
        def start(self):
            started.append(self.name)
            super().start()

    threading.Thread = Spy
    try:
        app.warm_imports()
    finally:
        threading.Thread = real
    assert started == ["warm-imports"]
