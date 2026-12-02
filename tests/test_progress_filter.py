"""進程圖自己的篩選:第幾輪、那一輪的結果、分類。"""
from __future__ import annotations

from codereview.reports import fixloop

NUMBERS = [1, 2, 3]


def test_round_filter_keeps_only_issues_sent_in_that_round():
    assert fixloop.progress_match(["back", "solved", "done"], NUMBERS, 2)
    assert not fixloop.progress_match(["back", "solved", "done"], NUMBERS, 3)        # 第 3 輪只是「之前已解決」,沒有派
    assert not fixloop.progress_match(["", "", "sent"], NUMBERS, 1)
    assert not fixloop.progress_match(["sent"], NUMBERS, 9)                          # 沒有這一輪


def test_result_filter_looks_at_the_chosen_round_or_the_latest_one():
    cells = ["back", "back", "waiting"]
    assert fixloop.progress_match(cells, NUMBERS, 2, "back") and not fixloop.progress_match(cells, NUMBERS, 3, "back")
    assert fixloop.progress_match(cells, NUMBERS, 0, "waiting") and not fixloop.progress_match(cells, NUMBERS, 0, "back")
    assert fixloop.progress_match(["solved", "done", "done"], NUMBERS, 0, "solved")   # 最近一次有紀錄的是第 1 輪
    assert fixloop.progress_match(["", "answered", ""], NUMBERS, 0, "sent")          # 已回報還沒套用,算在修改中
    assert fixloop.progress_match(cells, NUMBERS) and not fixloop.progress_match([], NUMBERS, 0, "solved")


def test_backend_progress_filter_narrows_the_chart(monkeypatch):
    from codereview.desktop.backend import Backend

    full = {"rounds": [{"round": 1}, {"round": 2}], "issues": 3, "solved": 1, "groups": [
        {"category": "security", "label": "資安", "solved": 1, "issues": [
            {"fingerprint": "a", "cells": ["back", "solved"], "phase": "act"},
            {"fingerprint": "b", "cells": ["back", "back"], "phase": "plan"}]},
        {"category": "bug", "label": "程式錯誤", "solved": 0, "issues": [
            {"fingerprint": "c", "cells": ["", "sent"], "phase": "do"}]}]}

    class Fake:
        _progress_filter = {"round": 0, "result": "", "category": ""}
        _findings = type("Rows", (), {"rows": staticmethod(lambda: [{"fingerprint": f} for f in "abc"])})()
        emitted = 0
        filterChanged = type("Signal", (), {"emit": lambda self: None})()

        def _progress(self):
            return full

    fake = Fake()
    shown = lambda: [i["fingerprint"] for g in Backend._filter_progress(fake, full)["groups"] for i in g["issues"]]  # noqa: E731
    assert shown() == ["a", "b", "c"]
    Backend.setProgressFilter(fake, 2, "back", "")          # 真的呼叫這個 Slot(@Slot 傳回的就是原本的函式)
    assert shown() == ["b"]
    fake._progress_filter = {"round": 1, "result": "", "category": ""}
    assert shown() == ["a", "b"]                                                      # c 在第 1 輪沒有派
    fake._progress_filter = {"round": 0, "result": "", "category": "bug"}
    assert shown() == ["c"]
    options = Backend._progress_options(fake)
    assert [r["value"] for r in options["rounds"]] == [0, 1, 2] and options["active"]
    assert [c["text"] for c in options["categories"]] == ["所有分類", "資安(2)", "程式錯誤(1)"]
