"""第 73 輪:第一個畫面之後的背景匯入只做一次。frameSwapped 由繪圖執行緒發出,拿掉連線之前可能又進來一次:
原本第二次會再拿掉一次連線(PySide 印出「Failed to disconnect」警告),背景匯入也會跑兩次。"""
from __future__ import annotations


class _Signal:
    """像 PySide 的訊號:記住連上的函式;已經拿掉的再拿一次會失敗。"""

    def __init__(self):
        self.handlers = []

    def connect(self, handler):
        self.handlers.append(handler)

    def disconnect(self, handler):
        if handler not in self.handlers:
            raise RuntimeError("Failed to disconnect")
        self.handlers.remove(handler)


class _Window:
    def __init__(self):
        self.frameSwapped = _Signal()


class _Engine:
    def __init__(self, roots):
        self.roots = roots

    def rootObjects(self):
        return self.roots


def test_warm_up_runs_once_even_if_the_first_frame_arrives_twice(monkeypatch):
    from codereview.desktop import app

    calls = []
    monkeypatch.setattr(app, "warm_imports", lambda: calls.append(1))
    window = _Window()
    app._warm_after_first_frame(_Engine([window]))
    handler = window.frameSwapped.handlers[0]
    handler()                       # 第一個畫面
    handler()                       # 拿掉連線之前已經排進來的第二次
    assert calls == [1] and window.frameSwapped.handlers == []


def test_warm_up_without_a_window_runs_right_away(monkeypatch):
    from codereview.desktop import app

    calls = []
    monkeypatch.setattr(app, "warm_imports", lambda: calls.append(1))
    app._warm_after_first_frame(_Engine([]))
    assert calls == [1]
