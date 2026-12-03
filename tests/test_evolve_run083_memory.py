"""第 83 輪(覆蓋率):記憶體保護在各種情況下的判斷。沒有 psutil、子行程讀不到、指定保留值、總量查不到、
不是 Windows、記憶體偏低時降級但不停、真的不夠才停(而且說明原因)。"""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from codereview import memory

GB = memory.GB
REAL_STATUS = memory.status          # conftest 預設把 status 換成「記憶體充足」;這兩個測試要測真正的函式


def _status(monkeypatch, total, available, used=0, reserve=None):
    reserve = memory.reserve_bytes(total) if reserve is None else reserve
    monkeypatch.setattr(memory, "status", lambda: {"total": total, "available": available, "used": used, "reserve": reserve})
    memory._last.update(at=0.0, low=False)


def test_without_psutil_every_protection_is_off(monkeypatch):
    monkeypatch.setattr(memory, "status", REAL_STATUS)
    monkeypatch.setattr(memory, "_psutil", lambda: None)
    assert memory.status() == {"total": 0, "available": 0, "used": 0, "reserve": 0}
    assert memory.scan_budget() == 0 and memory.safe_workers(4, GB) == 4
    assert "查不到" in memory.describe()
    memory._last.update(at=0.0, low=False)
    memory.check()                                           # 查不到就不擋


def test_children_that_vanish_are_skipped(monkeypatch):
    class Gone(Exception):
        pass

    class _Child:
        def memory_info(self):
            raise Gone()

    class _Me:
        def memory_info(self):
            return SimpleNamespace(rss=100)

        def children(self, recursive=True):
            return [_Child(), SimpleNamespace(memory_info=lambda: SimpleNamespace(rss=50))]

    fake = SimpleNamespace(virtual_memory=lambda: SimpleNamespace(total=16 * GB, available=8 * GB),
                           Process=_Me, NoSuchProcess=Gone, AccessDenied=PermissionError)
    monkeypatch.setattr(memory, "status", REAL_STATUS)
    monkeypatch.setattr(memory, "_psutil", lambda: fake)
    assert memory.status()["used"] == 150

    def no_access():
        raise PermissionError()

    monkeypatch.setattr(fake, "Process", no_access)
    assert memory.status()["used"] == 0


def test_reserve_can_be_set_and_small_totals_reserve_nothing(monkeypatch):
    monkeypatch.setenv("CODEREVIEW_MEMORY_RESERVE_MB", "256")
    assert memory.reserve_bytes(16 * GB) == 256 * memory.MB
    monkeypatch.delenv("CODEREVIEW_MEMORY_RESERVE_MB")
    assert memory.reserve_bytes(0) == 0 and memory.reserve_bytes(16 * GB) <= 8 * GB


def test_job_objects_are_windows_only(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(memory, "_resource", lambda: None)  # Linux 改用 rlimit(R8-1);這裡不能真的限制測試行程
    assert memory.end_children_with_me() is False and memory.limit_process_tree(GB) is False
    monkeypatch.setattr(sys, "platform", "darwin")           # macOS 不執行記憶體的 rlimit
    assert memory.limit_process_tree(GB) is False
    monkeypatch.setattr(sys, "platform", "win32")
    assert memory.limit_process_tree(0) is False


def test_workers_fit_in_the_room_left(monkeypatch):
    _status(monkeypatch, 16 * GB, 6 * GB, reserve=4 * GB)
    assert memory.safe_workers(6, GB) == 2 and memory.safe_workers(6, 10 * GB) == 1
    assert memory.scan_budget() >= memory.BUDGET_MIN


def test_low_memory_from_other_programs_slows_down_but_does_not_stop(monkeypatch):
    _status(monkeypatch, 16 * GB, 3 * GB, used=200 * memory.MB, reserve=4 * GB)
    assert memory.low()
    memory.check()                                           # 偏低但不是我們吃掉的:照樣繼續
    _status(monkeypatch, 16 * GB, 10 * GB, reserve=4 * GB)
    assert not memory.low() and memory.low(max_age=60) is False     # 半秒內重複問用上一次的答案


def test_stops_when_we_used_it_or_the_system_is_nearly_out(monkeypatch):
    _status(monkeypatch, 16 * GB, 1.5 * GB, used=2 * GB, reserve=4 * GB)
    with pytest.raises(memory.MemoryLow) as ours:
        memory.check()
    assert "記憶體不足" in memory.explain(ours.value) and "1.5 GB" in memory.explain(ours.value)
    _status(monkeypatch, 16 * GB, 300 * memory.MB, used=0, reserve=4 * GB)
    with pytest.raises(memory.MemoryLow):
        memory.check()
    assert "上限" in memory.explain(MemoryError()) and "保留" in memory.explain(MemoryError())
    assert "總共 16.0 GB" in memory.describe()
