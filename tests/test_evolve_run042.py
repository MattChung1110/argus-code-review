"""第 42 輪:逐檔檢查的防護改成 _Guard;逐檔檢查的迴圈、行為基準、實際執行到的函式拆出來。"""
from __future__ import annotations


class _File:
    def __init__(self, path: str, language: str = "python"):
        self.path, self.language = path, language


class _Precomputed:
    def __init__(self, ready: dict):
        self.ready = ready

    def take(self, run, path):
        return (True, self.ready[path]) if path in self.ready else None


def test_guard_uses_precomputed_results_and_records_errors():
    from codereview.scan import _Guard, _Reporter

    errors, events = [], []
    guard = _Guard(errors, _Precomputed({"a.py": ["precomputed"]}), _Reporter(events.append, {}))
    assert guard.run("檢查", "a.py", [], lambda: ["computed"]) == ["precomputed"]
    assert guard.run("檢查", "b.py", [], lambda: ["computed"]) == ["computed"]

    def broken():
        raise ValueError("壞了")

    assert guard.run("檢查", "c.py", ["default"], broken) == ["default"]
    assert errors[0]["path"] == "c.py" and "ValueError" in errors[0]["error"] and events[-1]["level"] == "warn"
    guard.precomputed = _Precomputed({"c.py": ["swapped"]})                # 資料流那一段會換一份
    assert guard.run("檢查", "c.py", [], broken) == ["swapped"]


def test_each_file_keeps_order_and_runs_the_extra_check_per_file():
    from codereview.scan import _each_file

    calls = []

    def guarded(check, path, default, run, *args):
        return run(*args)

    def first(path, text, extra=None):
        calls.append(("first", path, extra))
        return [path]

    def second(path, text):
        calls.append(("second", path, None))
        return []

    sources = {"a.py": "", "b.py": ""}
    found = _each_file(guarded, "x", [_File("a.py"), _File("b.py")], first, sources, more=lambda f: ("m",),
                       also=("y", second))
    assert found == ["a.py", "b.py"]
    assert calls == [("first", "a.py", "m"), ("second", "a.py", None), ("first", "b.py", "m"), ("second", "b.py", None)]


def test_behaviour_rerun_scope():
    from codereview.scan import _behaviour_rerun

    assert _behaviour_rerun(None, {"a.py", "b.py"}, False, {"a.py"}) is None
    assert _behaviour_rerun(None, {"a.py", "b.py"}, True, {"a.py"}) == {"a.py", "b.py"}
    assert _behaviour_rerun({"x": 1}, {"a.py"}, True, {"a.py", "c.py"}) == {"a.py"}
    assert _behaviour_rerun({"x": 1}, {"a.py"}, False, {"a.py", "c.py"}) == {"a.py", "c.py"}
