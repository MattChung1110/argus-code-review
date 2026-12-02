"""取消檢測:在規則引擎(步驟 4)當中按取消也要馬上停下來。"""
from __future__ import annotations

import sys
import time

import pytest
from PySide6.QtWidgets import QApplication

from codereview import cancel
from codereview.analyzers.base import run_tool
from codereview.scan import run_scan


@pytest.fixture(autouse=True)
def _no_cancel_left_behind():
    yield
    cancel.install(None)


def test_cancel_is_not_swallowed_by_broad_exception_handlers():
    assert not issubclass(cancel.ScanCancelled, Exception)          # 檢測裡「接住所有 Exception」的地方不會把它吞掉
    try:
        cancel.install(lambda: True)
        with pytest.raises(cancel.ScanCancelled):
            try:
                cancel.check()
            except Exception:  # noqa: BLE001 - 這正是要證明接不住
                pytest.fail("取消被當成一般的錯誤接住了")
    finally:
        cancel.install(None)
    cancel.check()                                                   # 沒有裝檢查方式:什麼都不做


def test_a_long_external_tool_is_stopped_when_the_scan_is_cancelled(tmp_path):
    flag = [False]
    cancel.install(lambda: flag[0])
    started = time.monotonic()
    import threading

    threading.Timer(0.3, lambda: flag.__setitem__(0, True)).start()
    with pytest.raises(cancel.ScanCancelled):
        run_tool([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path)
    assert time.monotonic() - started < 3                            # 不用等那個工具跑完 30 秒


def test_run_tool_still_returns_output_and_handles_missing_tools(tmp_path):
    assert run_tool([sys.executable, "-c", "print('hello')"], tmp_path).strip() == "hello"
    assert run_tool(["no-such-tool-anywhere-xyz"], tmp_path) is None
    assert run_tool([sys.executable, "-c", "import time; time.sleep(5)"], tmp_path, timeout=1) is None


def test_cancel_during_the_rule_engine_stops_before_the_next_step(store, sample_project):
    stages = []
    flag = [False]
    cancel.install(lambda: flag[0])

    def progress(stage):
        stages.append(stage)
        if stage == "規則引擎檢測":
            flag[0] = True                                           # 一進步驟 4 就按取消

    with pytest.raises(cancel.ScanCancelled):
        run_scan(sample_project, store, mode="quick", progress=progress)
    assert stages[-1] == "規則引擎檢測"                               # 沒有等到下一步才停
    assert store.list_projects() == [] or all(not p["last_scan_id"] for p in store.list_projects())   # 沒有存任何結果


def test_worker_force_stops_a_scan_that_does_not_react():
    from codereview.desktop.backend import ScanWorker

    class Process:
        alive = True

        def is_alive(self):
            return self.alive

    worker = ScanWorker.__new__(ScanWorker)
    worker.cancel_requested, worker._cancel_at, worker._last_stage = False, 0.0, "規則引擎檢測"
    process = Process()
    assert not worker._should_force_stop(process)                    # 沒有按取消
    worker.cancel_requested, worker._cancel_at = True, time.monotonic()
    assert not worker._should_force_stop(process)                    # 剛按下去:先等它自己停
    worker._cancel_at = time.monotonic() - ScanWorker.FORCE_STOP_AFTER - 1
    assert worker._should_force_stop(process)                        # 等太久了:直接結束
    worker._last_stage = "儲存結果"
    assert not worker._should_force_stop(process)                    # 正在存結果:讓它存完
    worker._last_stage, process.alive = "規則引擎檢測", False
    assert not worker._should_force_stop(process)


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_cancel_button_answers_at_once(qt_app, store):
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    asked = []
    backend._worker = type("Worker", (), {"request_cancel": lambda self: asked.append(1)})()
    backend.cancelScan()
    backend.cancelScan()                                             # 再按一次不會重複要求
    assert backend.cancelling and asked == [1] and backend.stage == "正在取消"
    backend._worker = None
    backend._on_cancelled()
    assert not backend.cancelling
