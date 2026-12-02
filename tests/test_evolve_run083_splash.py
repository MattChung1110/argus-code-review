"""第 83 輪(覆蓋率):啟動畫面在同一個行程裡實際畫出來檢查。原本只在另一個行程裡跑,覆蓋率量不到。
進度只會往前、播放速度跟著進度變快、充滿時放出一圈光、讀不到動畫時用靜態圖,遙控器把進度寫進管線。"""
from __future__ import annotations

import io
import time

import pytest


@pytest.fixture()
def splash_module(monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop import splash

    return splash


@pytest.fixture()
def make_splash(splash_module):
    """建一個啟動畫面,等背景把動畫解碼完;測完停掉計時器並真的刪掉視窗(留著的話,之後的測試處理事件時會出事)。"""
    from PySide6.QtWidgets import QApplication

    made = []

    def make(version=""):
        screen = splash_module.Splash(version)
        deadline = time.monotonic() + 10
        while len(screen._frames) < len(screen._frame_paths) and time.monotonic() < deadline:
            time.sleep(0.02)
        made.append(screen)
        return screen

    yield make
    for screen in made:
        screen._timer.stop()
        screen.close()
        screen.deleteLater()
    from PySide6.QtCore import QEvent

    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    QApplication.processEvents()


def _render(widget):
    image = widget.grab().toImage()
    ratio = image.devicePixelRatio()                       # 螢幕有縮放時,圖的像素是視窗大小乘上縮放比例
    assert round(image.width() / ratio) == widget.width() and round(image.height() / ratio) == widget.height()
    return image


def test_charge_speed_rises_with_progress_and_is_clamped(splash_module):
    speeds = [splash_module.charge_speed(p) for p in (-1, 0, 0.25, 0.5, 0.75, 1, 2)]
    assert speeds[0] == speeds[1] == splash_module.SLOWEST and speeds[-1] == speeds[-2] == splash_module.FASTEST
    assert speeds[1] < speeds[2] < speeds[3] < speeds[4] < speeds[5]


def test_splash_draws_every_stage_and_progress_only_moves_forward(make_splash, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    monkeypatch.setenv("ARGUS_SPLASH_LOG", str(tmp_path / "paint.log"))
    screen = make_splash("0.2.0")
    first = _render(screen)
    for fraction, text in ((0.2, "載入檢測引擎"), (0.1, "不會倒退"), (0.6, "開啟資料庫"), (1.0, "建立介面")):
        screen.step(fraction, text, pump=False)
        for _ in range(8):
            screen._tick()
        _render(screen)
    assert screen._fraction == 1.0 and screen._text == "建立介面"     # 0.1 沒有讓進度倒退
    for _ in range(80):                                   # 畫面上的進度慢慢追上;到 100% 記下放光的時間
        screen._tick()
    assert screen._shown > 0.99 and screen._full_at > 0
    assert screen._position > 0 and screen._energy > 0
    last = _render(screen)
    assert first != last                                  # 動畫與進度真的有畫出不同的樣子
    screen.step(1.0, "完成")                               # 同一個行程:馬上重畫並處理事件
    QApplication.processEvents()
    assert (tmp_path / "paint.log").read_text(encoding="utf-8").strip()


def test_splash_falls_back_to_the_still_image_without_frames(make_splash):
    screen = make_splash()
    screen._frame_paths = []
    screen._frames = {}
    assert screen._frame() is screen._art and screen._next_frame() == (None, 0.0)
    screen._backdrop_cache = None
    _render(screen)
    assert screen._backdrop() is screen._backdrop() is not None        # 背景畫一次就存起來


def test_run_in_background_keeps_the_window_alive_and_reraises(make_splash):
    screen = make_splash()
    done = []
    screen.run_in_background(lambda: done.append(1))
    assert done == [1]
    with pytest.raises(ValueError):
        screen.run_in_background(lambda: (_ for _ in ()).throw(ValueError("壞掉")))


class _Process:
    def __init__(self, broken: bool = False):
        self.stdin = io.StringIO()
        self.broken = broken
        if broken:
            self.stdin.close()


def test_remote_splash_writes_steps_and_quit_into_the_pipe(splash_module):
    process = _Process()
    remote = splash_module.RemoteSplash(process)
    remote.show()
    remote.step(0.5, "整理舊紀錄\n第二行")
    ran = []
    remote.run_in_background(lambda: ran.append(1))
    text = process.stdin.getvalue()
    remote.close()
    assert ran == [1]
    assert text.splitlines() == ["step|0.500|整理舊紀錄 第二行"]        # 換行換成空白,一行一則
    broken = splash_module.RemoteSplash(_Process(broken=True))
    broken.step(0.3, "畫面自己先關了")                                   # 不影響主程式
    broken.close()
