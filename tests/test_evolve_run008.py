"""第 8 輪(效能):背景算好的統計只通知用得到的畫面;長時間的工作做完時工作列閃爍提醒。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _backend(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    return Backend(store)


def _count(signal) -> list:
    seen: list = []
    signal.connect(lambda: seen.append(1))
    return seen


def test_page_only_statistics_do_not_redraw_every_page(store):
    backend = _backend(store)
    changed, background, scope = _count(backend.changed), _count(backend.backgroundChanged), _count(backend.scopeChanged)
    for name in ("usage", "control", "systemMap"):
        backend._on_background(name, ("k", name), {"ok": True})
    assert changed == [] and len(background) == 3 and scope == []
    assert backend._cache["usage"] == (("k", "usage"), {"ok": True})          # 結果有存下來


def test_module_statistics_only_redraw_the_scan_setup(store):
    backend = _backend(store)
    changed, scope = _count(backend.changed), _count(backend.scopeChanged)
    backend._on_background("moduleOverview", "k", {"modules": []})
    assert changed == [] and scope == [1]


def test_other_background_results_still_redraw_everything(store):
    backend = _backend(store)
    changed, background = _count(backend.changed), _count(backend.backgroundChanged)
    backend._on_background("liveLinks", "k", {})
    assert changed == [1] and background == [1]                               # changed 也會帶動 backgroundChanged


def test_usage_control_and_system_map_listen_to_the_quiet_signal():
    text = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    for name in ("usage", "controlTable", "systemMap"):
        line = next(line for line in text.splitlines() if line.strip().startswith(f"{name} = Property("))
        assert "notify=backgroundChanged" in line, line


class _Window:
    def __init__(self, visible: bool):
        self.visible, self.alerts = visible, []

    def isVisible(self) -> bool:
        return self.visible

    def alert(self, msec: int) -> None:
        self.alerts.append(msec)


class _App:
    def __init__(self, windows):
        self.windows = windows

    def instance(self):
        return self

    def topLevelWindows(self):
        return self.windows


def test_taskbar_flashes_only_when_the_user_is_elsewhere(monkeypatch):
    from codereview.desktop import backend as module

    shown, hidden = _Window(True), _Window(False)
    monkeypatch.setattr(module, "QGuiApplication", _App([shown, hidden]))
    monkeypatch.setattr(module, "_app_active", lambda: True)
    module._alert_if_away()
    assert shown.alerts == []                                                  # 正在看 Argus:不閃
    monkeypatch.setattr(module, "_app_active", lambda: False)
    module._alert_if_away()
    assert shown.alerts == [0] and hidden.alerts == []                         # 閃到使用者點回來為止


def test_long_work_calls_the_reminder():
    text = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    for anchor in ("    def _fail(self, message: str) -> None:", "    def _on_job_done(", "    def _on_success("):
        body = text[text.index(anchor):]
        body = body[:body.index("\n    def ", 10)]
        assert "_alert_if_away()" in body, anchor


def test_ask_page_says_when_there_are_no_questions_yet():
    text = (ROOT / "ui" / "CodeReviewContent" / "AskPage.qml").read_text(encoding="utf-8")
    assert "還沒有問過問題" in text
