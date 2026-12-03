"""第 38 代第 10 輪:介面探測的停頓只算「真的卡住」。

R5-1 之後閒著的頁不再一直重畫;以前探測量「兩格之間隔多久」,閒了 0.3–1.4 秒才因為拿掉別的頁重畫一格,
就被算成停頓(結束量測的 settings/system 0.94 秒,同時間主執行緒的心跳從沒停超過 0.15 秒)。
現在量兩種真的卡住:主執行緒的心跳停多久、一格從開始畫到交換花多久(立體圖第一次編譯著色器仍然量得到)。
"""
from __future__ import annotations

from pathlib import Path

PROBE = Path(__file__).resolve().parents[1] / "scripts" / "evolve" / "ui_probe.py"


def test_frame_time_is_measured_from_the_frame_start_not_from_the_previous_frame():
    source = PROBE.read_text(encoding="utf-8")
    assert "window.afterAnimating.connect(on_asked)" in source
    assert 'now - frames["asked"]' in source
    assert 'now - frames["last"]' not in source            # 兩格之間的間隔不再算進停頓
    assert "gap < 1.5" not in source                         # 也不需要「閒太久就不算」的例外


def test_the_main_thread_heartbeat_still_counts():
    source = PROBE.read_text(encoding="utf-8")
    assert "heart.setInterval(5)" in source and 'frames["gap"] = max(frames["gap"], now - beat["last"])' in source


def test_reset_does_not_carry_the_time_of_a_frame_that_started_before_it():
    source = PROBE.read_text(encoding="utf-8")
    assert 'asked=time.monotonic() if frames["asked"] else 0.0' in source
