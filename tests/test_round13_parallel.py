"""外部檢查工具同時執行:結果必須和一個一個跑完全一樣。"""
from __future__ import annotations

import threading
import time

import pytest

from codereview.analyzers.base import Ahead, tool_workers
from codereview.scan import run_scan


def test_ahead_runs_jobs_together_and_hands_results_back_in_the_asked_order():
    running, peak, lock = [0], [0], threading.Lock()

    def job(name):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.15)
        with lock:
            running[0] -= 1
        return name.upper()

    ahead = Ahead(3)
    started = time.monotonic()
    for name in ("a", "b", "c"):
        ahead.start(name, lambda name=name: job(name))
    got = [ahead.result(name, lambda: "not started") for name in ("c", "a", "b", "d")]
    assert got == ["C", "A", "B", "not started"] and peak[0] == 3          # 三件同時在跑;沒有提前啟動的現在才做
    assert time.monotonic() - started < 0.4                                # 一個一個跑要 0.45 秒以上


def test_ahead_with_one_worker_is_the_old_sequential_behaviour():
    calls = []
    ahead = Ahead(1)
    ahead.start("a", lambda: calls.append("early"))
    assert calls == []                                                     # 不提前跑
    assert ahead.result("a", lambda: "now") == "now"


def test_ahead_reraises_the_error_where_the_result_is_taken():
    ahead = Ahead(2)

    def broken():
        raise RuntimeError("tool crashed")

    ahead.start("x", broken)
    with pytest.raises(RuntimeError, match="tool crashed"):
        ahead.result("x", lambda: None)


def test_tool_workers_setting(monkeypatch):
    monkeypatch.setenv("CODEREVIEW_TOOL_WORKERS", "1")
    assert tool_workers() == 1
    monkeypatch.setenv("CODEREVIEW_TOOL_WORKERS", "4")
    assert tool_workers() == 4
    monkeypatch.setenv("CODEREVIEW_TOOL_WORKERS", "abc")
    monkeypatch.setattr("codereview.memory.safe_workers", lambda wanted, per_worker: wanted)   # 記憶體充足時
    assert 2 <= tool_workers() <= 6
    monkeypatch.setattr("codereview.memory.safe_workers", lambda wanted, per_worker: 1)        # 記憶體不夠時少跑幾個
    assert tool_workers() == 1


def test_scan_gives_the_same_findings_in_the_same_order_either_way(store, sample_project, monkeypatch):
    def scan(workers: str):
        monkeypatch.setenv("CODEREVIEW_TOOL_WORKERS", workers)
        result = run_scan(sample_project, store, mode="quick")
        return [(f.rule_id, f.file_path, f.line_start, f.fingerprint) for f in result.findings], result.health

    one_by_one = scan("1")
    together = scan("4")
    assert one_by_one == together and len(one_by_one[0]) > 0
