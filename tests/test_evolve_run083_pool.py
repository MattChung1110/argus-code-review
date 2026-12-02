"""第 83 輪(覆蓋率):逐檔檢查的子行程池。內容與共用資料的記號換成真的值、出錯與記憶體不足帶回原本的行程、
真的開兩個子行程算出和原本一樣的結果、開不了或壞掉時退回原本的行程、取消時關掉。"""
from __future__ import annotations

import pytest

from codereview.analyzers import pool

HERE = "test_evolve_run083_pool"


def count_lines(path, text, context=None):
    return [(path, len(text.splitlines()), context)]


def out_of_memory(path, text):
    raise MemoryError("太大")


def broken(path, text):
    raise ValueError(f"{path} 壞掉")


def test_run_file_substitutes_text_and_context_and_carries_errors_back():
    pool._set_context({"shared": 1})
    try:
        out = pool._run_file(("a.py", "x\ny\n", [(f"{HERE}:count_lines", ("a.py", pool.TEXT, pool.CONTEXT)),
                                               (f"{HERE}:out_of_memory", ("a.py", pool.TEXT)),
                                               (f"{HERE}:broken", ("a.py", pool.TEXT))]))
    finally:
        pool._set_context(None)
    assert out[0] == ((HERE, "count_lines", "a.py"), "ok", [("a.py", 2, {"shared": 1})])
    assert out[1][1:] == ("memory", "太大")
    state, (type_name, message, trace) = out[2][1:]
    assert state == "error" and type_name == "ValueError" and "a.py 壞掉" in message and "Traceback" in trace


def test_workers_follow_the_setting_the_project_size_and_memory(monkeypatch):
    monkeypatch.setenv("CODEREVIEW_FILE_WORKERS", "3")
    assert pool.workers_for(10) == 3
    monkeypatch.setenv("CODEREVIEW_FILE_WORKERS", "0")
    assert pool.workers_for(10) == 1
    monkeypatch.delenv("CODEREVIEW_FILE_WORKERS")
    assert pool.workers_for(pool.MIN_FILES - 1) == 1
    from codereview import memory

    monkeypatch.setattr(memory, "safe_workers", lambda wanted, per: min(wanted, 2))
    assert 1 <= pool.workers_for(5000) <= 2


def test_take_returns_results_and_reraises_remote_errors():
    pre = pool.Precomputed()
    pre._done = {pool.key_of(count_lines, "a.py"): ("ok", [1]),
                 pool.key_of(out_of_memory, "a.py"): ("memory", "太大"),
                 pool.key_of(broken, "a.py"): ("error", ("ValueError", "壞掉", "trace"))}
    assert pre.take(count_lines, "a.py") == ("ok", [1])
    assert pre.take(count_lines, "a.py") is None                    # 拿過就沒了:之後照原本的方式算
    with pytest.raises(MemoryError):
        pre.take(out_of_memory, "a.py")
    with pytest.raises(pool.RemoteCheckError) as caught:
        pre.take(broken, "a.py")
    assert caught.value.type_name == "ValueError" and caught.value.trace == "trace"


def test_one_worker_or_no_jobs_does_nothing():
    pre = pool.Precomputed()
    pre.start([("a.py", "x", [])], workers=1)
    pre.start([], workers=4)
    assert pre._pool is None and pool.opened() == []


def test_real_worker_processes_compute_the_same_results():
    jobs = [(f"f{i}.py", "line\n" * i, [(f"{HERE}:count_lines", (f"f{i}.py", pool.TEXT, pool.CONTEXT))])
            for i in range(12)]
    before = pool.opened()
    pre = pool.Precomputed()
    pre.start(jobs, workers=2, context="ctx")
    try:
        assert len(pool.opened()) == len(before) + 1
        for i in range(12):
            assert pre.take(count_lines, f"f{i}.py") == ("ok", [(f"f{i}.py", i, "ctx")])
    finally:
        pool.close_opened(before)
    assert pool.opened() == before and pre._pool is None


def test_failing_pool_falls_back_to_this_process(monkeypatch):
    import concurrent.futures

    class _Exploding:
        def __init__(self, *args, **kwargs):
            raise OSError("不能開子行程")

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", _Exploding)
    pre = pool.Precomputed()
    pre.start([("a.py", "x", [])], workers=2)
    assert pre._pool is None and pre.take(count_lines, "a.py") is None


def test_broken_worker_result_closes_the_pool():
    class _Future:
        def result(self, timeout=None):
            raise RuntimeError("子行程被結束")

    pre = pool.Precomputed()
    pre._futures = [_Future()]
    assert pre.take(count_lines, "a.py") is None and pre._futures == []
