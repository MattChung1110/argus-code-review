"""第 13 代第 2 輪:補測試(程式進入點依參數分到不同的工作:打包後當成 python、啟動畫面、截圖、可以操作的介面、冒煙測試)。

每一條路都換成記下「走到這裡」的假函式,不真的開視窗或行程。
"""
from __future__ import annotations

import sys
import types

import pytest


@pytest.fixture
def entry(monkeypatch):
    from codereview.desktop import app, frozen_python, smoke, splash, uilive, uishot

    calls = []
    monkeypatch.setattr(splash, "serve", lambda arg: calls.append(("splash", arg)) or 11)
    monkeypatch.setattr(uishot, "_child", lambda arg: calls.append(("uishot", arg)) or 12)
    monkeypatch.setattr(uilive, "_child", lambda arg: calls.append(("uilive", arg)) or 13)
    monkeypatch.setattr(smoke, "run", lambda arg: calls.append(("smoke", arg)) or 14)
    monkeypatch.setattr(frozen_python, "run", lambda argv: calls.append(("python", argv[1:])) or 15)
    monkeypatch.setattr(app, "run", lambda: calls.append(("gui", None)) or 0)
    return app, calls


@pytest.mark.parametrize(("argv", "code", "call"), [
    (["argus", "--argus-splash", "1.2"], 11, ("splash", "1.2")),
    (["argus", "--argus-splash"], 11, ("splash", "")),
    (["argus", "--argus-uishot", "job.json"], 12, ("uishot", "job.json")),
    (["argus", "--argus-uilive", "job.json"], 13, ("uilive", "job.json")),
    (["argus", "--argus-smoke", "C:/p"], 14, ("smoke", "C:/p")),
    (["argus"], 0, ("gui", None)),
])
def test_main_dispatch(entry, monkeypatch, argv, code, call):
    app, calls = entry
    monkeypatch.setattr(sys, "argv", argv)
    with pytest.raises(SystemExit) as stop:
        app.main()
    assert stop.value.code == code and calls == [call]


def test_frozen_executable_acts_as_python(entry, monkeypatch):
    app, calls = entry
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", ["Argus.exe", "-m", "ruff", "check"])
    with pytest.raises(SystemExit) as stop:
        app.main()
    assert stop.value.code == 15 and calls == [("python", ["-m", "ruff", "check"])]
    calls.clear()
    monkeypatch.setattr(sys, "argv", ["Argus.exe", "--multiprocessing-fork", "x"])
    import multiprocessing

    monkeypatch.setattr(multiprocessing, "freeze_support", lambda: None)
    with pytest.raises(SystemExit):
        app.main()
    assert calls == [("gui", None)]                                        # 多行程的子行程不當成 python


def test_title_bar_helpers_without_a_real_window():
    from codereview.desktop import app

    fake = types.SimpleNamespace(winId=lambda: 0)
    assert app._dwm_set(fake, 13, 1) in (True, False)
    assert app.blend_title_bar(fake) in (True, False)
    broken = types.SimpleNamespace(winId=lambda: (_ for _ in ()).throw(ValueError("沒有視窗")))
    assert app._dwm_set(broken, 13, 1) is False and app.blend_title_bar(broken) is False
