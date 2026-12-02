"""第 83 輪(覆蓋率):異常紀錄的每一條路。同樣的訊息一分鐘只記一次、檔案太大只留後半、壞掉的行跳過;
Qt 的嚴重錯誤、錯誤、警告(雜訊不記)、Python 沒接住的例外、背景執行緒的例外;上次沒有正常結束時補記一筆當機,
附上 faulthandler 與 Windows 事件記錄的內容;install 掛上所有的攔截。"""
from __future__ import annotations

import json
import sys
import threading
from types import SimpleNamespace

import pytest

from codereview import incidents


@pytest.fixture(autouse=True)
def _fresh():
    incidents.clear()
    incidents._listeners.clear()
    yield
    incidents._listeners.clear()


def test_same_message_is_kept_once_a_minute_and_unknown_kinds_become_errors():
    seen = []
    incidents.on_change(lambda: seen.append(1))
    incidents.on_change(lambda: 1 / 0)                       # 通知的人自己出錯:不影響記錄
    incidents.record("strange", "標題", "細節", "測試")
    incidents.record("strange", "標題", "細節", "測試")
    rows = incidents.read()
    assert len(rows) == 1 and rows[0]["kind"] == "error" and rows[0]["kindLabel"] == "錯誤" and seen == [1]


def test_big_log_keeps_the_newer_half_and_bad_lines_are_skipped(monkeypatch):
    monkeypatch.setattr(incidents, "MAX_BYTES", 2000)
    for i in range(40):
        incidents.record("warning", f"第 {i} 筆", "x" * 50)
    with incidents.log_path().open("a", encoding="utf-8") as handle:
        handle.write("{壞掉的一行\n")
    rows = incidents.read(limit=5)
    assert len(rows) == 5 and rows[0]["title"] == "第 39 筆"
    assert incidents.log_path().stat().st_size < 4000 and "第 0 筆" not in incidents.log_path().read_text(encoding="utf-8")


def test_remembered_messages_are_pruned_when_there_are_too_many():
    for i in range(510):
        incidents.record("warning", f"訊息 {i}")
    assert len(incidents._recent) <= 260


def test_reading_without_a_log_gives_nothing():
    assert incidents.read() == []


def test_qt_messages_are_recorded_by_level_and_noise_is_ignored(capsys):
    from PySide6.QtCore import QtMsgType

    where = SimpleNamespace(file="Page.qml", line=12)
    incidents._qt_handler(QtMsgType.QtFatalMsg, where, "整個停住\n第二行")
    incidents._qt_handler(QtMsgType.QtCriticalMsg, where, "畫不出來")
    incidents._qt_handler(QtMsgType.QtWarningMsg, SimpleNamespace(file=None, line=0), "屬性不存在")
    incidents._qt_handler(QtMsgType.QtWarningMsg, where, "Retrying to obtain clipboard")
    incidents._qt_handler(QtMsgType.QtDebugMsg, where, "只是除錯")
    kinds = {(r["kind"], r["title"]) for r in incidents.read()}
    assert kinds == {("fatal", "整個停住"), ("error", "畫不出來"), ("warning", "屬性不存在")}
    fatal = next(r for r in incidents.read() if r["kind"] == "fatal")
    assert "Page.qml:12" in fatal["detail"] and "Python 當時在做" in fatal["detail"]
    assert "畫不出來" in capsys.readouterr().err


def test_uncaught_python_and_thread_errors_are_recorded(monkeypatch):
    monkeypatch.setattr(sys, "__excepthook__", lambda *args: None)
    try:
        raise KeyError("找不到")
    except KeyError:
        incidents._python_hook(*sys.exc_info())
    incidents._thread_hook(SimpleNamespace(exc_type=SystemExit, exc_value=SystemExit(), exc_traceback=None))
    try:
        raise RuntimeError("背景壞了")
    except RuntimeError as exc:
        incidents._thread_hook(SimpleNamespace(exc_type=RuntimeError, exc_value=exc, exc_traceback=exc.__traceback__))
    titles = [r["title"] for r in incidents.read()]
    assert any(t.startswith("KeyError") for t in titles) and any("背景執行緒出錯:RuntimeError" in t for t in titles)
    assert len(titles) == 2                                     # 正常結束的執行緒不算


EVENTS = """Event[0]:
  Date: 2026-11-29T10:00:05.000
  Faulting application name: python.exe
  Faulting module name: Qt6Quick.dll
  Exception code: 0xc0000005
  Unrelated line
Event[1]:
  Date: 2026-11-29T10:00:06.000
  Faulting application name: notepad.exe
Event[2]:
  Date: not a date
  Faulting application name: python.exe
"""


def test_windows_crash_events_keep_only_pythons_recent_lines(monkeypatch):
    monkeypatch.setattr(incidents.os, "name", "nt")
    monkeypatch.setattr(incidents.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout=EVENTS))
    from datetime import datetime

    text = incidents._windows_crash_events(datetime(2026, 11, 29, 10, 0, 0).timestamp())
    assert "Qt6Quick.dll" in text and "notepad" not in text and "Unrelated" not in text
    assert text.count("Faulting application name: python.exe") == 2        # 日期讀不懂的也留著

    def broken(*_a, **_k):
        raise OSError("沒有 wevtutil")

    monkeypatch.setattr(incidents.subprocess, "run", broken)
    assert incidents._windows_crash_events(0) == ""
    monkeypatch.setattr(incidents.os, "name", "posix")
    assert incidents._windows_crash_events(0) == ""


def test_last_run_that_did_not_end_is_recorded_with_what_was_left(monkeypatch, tmp_path):
    monkeypatch.setattr(incidents, "_windows_crash_events", lambda since: "Exception code: 0xc0000005")
    incidents._check_last_run({"start": 1_700_000_000}, b"Thread 0x1 (most recent call first):\n  File x.py")
    crash = incidents.read()[0]
    assert crash["kind"] == "crash" and "Windows 的當機紀錄" in crash["detail"] and "faulthandler" in crash["detail"]
    incidents.clear()
    monkeypatch.setattr(incidents, "_windows_crash_events", lambda since: "")
    incidents._check_last_run({}, tmp_path / "missing.log")
    assert "沒有留下更多資料" in incidents.read()[0]["detail"] and "不明" in incidents.read()[0]["title"]
    log = tmp_path / "fault.log"
    log.write_bytes(b"old" + b"new trace")
    incidents.clear()
    incidents._check_last_run({"start": 0, "faultSize": 3}, log)
    assert incidents.read()[0]["detail"].endswith("new trace")


def test_install_hooks_everything_and_checks_the_previous_run(monkeypatch):
    import faulthandler

    from PySide6 import QtCore

    monkeypatch.setattr(sys, "excepthook", sys.excepthook)
    monkeypatch.setattr(threading, "excepthook", threading.excepthook)
    monkeypatch.setattr(faulthandler, "enable", lambda **_k: None)
    handlers = []
    monkeypatch.setattr(QtCore, "qInstallMessageHandler", handlers.append)
    checked = threading.Event()
    monkeypatch.setattr(incidents, "_check_last_run", lambda last, earlier: checked.set())
    folder = incidents.folder()
    (folder / "running.json").write_text(json.dumps({"pid": 1, "start": 1.0, "faultSize": 0}), encoding="utf-8")
    (folder / "fault.log").write_bytes(b"x" * (incidents.MAX_BYTES + 1))           # 太大:清空重來

    class _App:
        def __init__(self):
            self.aboutToQuit = SimpleNamespace(connect=lambda fn: setattr(self, "quit", fn))

    app = _App()
    try:
        incidents.install(app)
        assert checked.wait(5)
        assert sys.excepthook is incidents._python_hook and threading.excepthook is incidents._thread_hook
        assert handlers == [incidents._qt_handler]
        marker = json.loads((folder / "running.json").read_text(encoding="utf-8"))
        assert marker["start"] > 1.0 and (folder / "fault.log").stat().st_size < 200
        app.quit()                                                                    # 正常結束:拿掉標記
        assert not (folder / "running.json").exists()
    finally:
        if incidents._fault_file is not None:
            incidents._fault_file.close()
            incidents._fault_file = None
