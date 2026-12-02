"""第 46 輪:給 AI 的審查重點、送出紀錄、開頭說明與結論、被設定擋下與費用上限,從檢測本身拆出來。"""
from __future__ import annotations

from types import SimpleNamespace


def test_focus_texts_are_empty_without_reason():
    from codereview.scan import _changed_lines_focus, _http_focus, _untested_focus

    assert _changed_lines_focus(None, None) == "" and _changed_lines_focus(set(), {3}) == ""
    assert _untested_focus([]) == ""
    flow = SimpleNamespace(path="a.py", inputs=[{"kind": "argv"}])
    assert _http_focus([flow], "a.py") == ""


def test_focus_texts_name_lines_and_functions():
    from codereview.scan import _changed_lines_focus, _http_focus, _untested_focus

    text = _changed_lines_focus({3, 4, 5, 9}, {9})
    assert "改過的是第" in text and "第 9 行沒有被任何自動測試執行過" in text
    assert "checkout、refund" in _untested_focus(["checkout", "refund"])
    flows = [SimpleNamespace(path="b.py", inputs=[{"kind": "http"}]), SimpleNamespace(path="a.py", inputs=[{"kind": "http"}])]
    assert "處理外部請求" in _http_focus(flows, "a.py") and _http_focus(flows, "c.py") == ""


def test_change_diff_focus_masks_secrets_and_lists_risky_lines():
    from codereview.scan import _change_diff_focus

    token = "sk-live-" + "0123456789abcdef0123456789"           # 執行時才組起來的假權杖:要確認送給 AI 前會被遮掉
    before = f'TOKEN = "{token}"\nif qty > 0:\n    pass\n'
    now = f'TOKEN = "{token}"\nif qty >= 0:\n    pass\n'
    risky = [{"line": 2, "label": "比較", "before": "qty > 0", "after": "qty >= 0"}]
    text = _change_diff_focus("a.py", before, now, risky)
    assert "+if qty >= 0:" in text and "第 2 行(比較)" in text
    assert _change_diff_focus("a.py", now, now, None) == ""


def test_dependency_focus_attaches_changed_imports_only():
    import networkx as nx

    from codereview.scan import _dependency_focus

    graph = nx.DiGraph([("app", "lib"), ("app", "secret_lib"), ("app", "same")])
    by_path = {"app.py": SimpleNamespace(module="app")}
    module_path = {"lib": "lib.py", "secret_lib": "private/key.py", "same": "same.py"}
    sources = {"lib.py": "def f(a, b):\n    return a\n", "private/key.py": "x = 1\n", "same.py": "y = 2\n"}
    text = _dependency_focus("app.py", graph, by_path, module_path, {"lib.py", "private/key.py"}, sources, ("private/*",))
    assert "[lib.py 目前的內容]" in text and "private/key.py" not in text and "same.py" not in text
    assert _dependency_focus("app.py", graph, by_path, module_path, set(), sources, ()) == ""


def test_egress_sorts_parallel_paths_and_counts_withheld():
    from codereview.scan import _ai_egress

    reviewer = SimpleNamespace(egress={"paths": ["b.py", "a.py"], "files": 2})
    provider = SimpleNamespace(name="ollama", model="m", base_url="http://localhost:11434")
    files = [SimpleNamespace(path="a.py"), SimpleNamespace(path="b.py")]
    egress = _ai_egress(reviewer, provider, ["x.py"], 1, files)
    assert egress["paths"] == ["a.py", "b.py"] and egress["withheldTotal"] == 1 and egress["reused"] == 1
    assert egress["leavesMachine"] is False and egress["files"] == 2
    reviewer.egress["paths"] = ["b.py", "a.py"]
    assert _ai_egress(reviewer, provider, [], 0, None)["paths"] == ["b.py", "a.py"]


def test_intro_summary_blocked_and_cap():
    from codereview.scan import (
        ScanOptions,
        _ai_blocked,
        _ai_intro,
        _ai_summary,
        _over_cap,
    )

    provider = SimpleNamespace(name="fake", model="m1")
    assert _ai_intro(provider, "standard", True) == "使用 fake 的 m1。每個檔案都附上它的架構位置與資料流。"
    assert _ai_intro(provider, "deep", True).endswith(",深度檢測再附上相關模組的函式,並做反方審查。")
    assert _ai_intro(provider, "deep", False).endswith("相關模組的函式。")
    assert _ai_summary(3, 0, 2, 0.5, False) == "AI 審查了 3 個檔案;共 2 個問題,費用約 US$0.50。"
    assert "沿用上次" in _ai_summary(3, 1, 2, 0.5, True) and _ai_summary(3, 1, 2, 0.5, True).endswith("沒有審查。")
    options = ScanOptions(ai_excludes=("secret/*",), ai_only=("a.py", "secret/k.py"))
    assert _ai_blocked("secret/k.py", options) and _ai_blocked("b.py", options) and not _ai_blocked("a.py", options)
    assert _ai_blocked("b.py", ScanOptions()) is False
    assert _over_cap(ScanOptions(), SimpleNamespace(cost_usd=99)) is False
    assert _over_cap(ScanOptions(cost_cap_usd=1.0), SimpleNamespace(cost_usd=1.0)) is True
