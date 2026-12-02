"""第 8 代第 3 輪:補測試(可以操作的專案介面:另一個行程送回來的訊息、結束、收拾)。

不真的開專案的介面:用假的行程送訊息,看後端怎麼處理。
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QProcess


class Signal:
    def disconnect(self, *_):
        raise TypeError("沒有連上")


class FakeProcess:
    def __init__(self, out=b"", err=b"", code=0, normal=True, running=False):
        self.out, self.err, self.code, self.normal, self.running = out, err, code, normal, running
        self.written, self.finished, self.readyReadStandardOutput = [], Signal(), Signal()
        self.killed = self.deleted = False

    def readAllStandardOutput(self):
        out, self.out = self.out, b""
        return out

    def readAllStandardError(self):
        return self.err

    def exitStatus(self):
        return QProcess.ExitStatus.NormalExit if self.normal else QProcess.ExitStatus.CrashExit

    def exitCode(self):
        return self.code

    def state(self):
        return QProcess.ProcessState.Running if self.running else QProcess.ProcessState.NotRunning

    def write(self, data):
        self.written.append(data)

    def waitForFinished(self, _ms):
        self.running = False
        return False

    def kill(self):
        self.killed = True

    def deleteLater(self):
        self.deleted = True


@pytest.fixture
def backend(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    return Backend(store)


def test_live_output_lines(backend, monkeypatch):
    picked = []
    monkeypatch.setattr(type(backend), "_feature_graph_data", lambda self: {"nodes": {"action:a.qml:3": {}}})
    monkeypatch.setattr(type(backend), "selectFeature", lambda self, node: picked.append(node))
    backend._live_process = FakeProcess(b"other output\nARGUS-LIVE CLICK a.qml:3\nARGUS-LIVE CLICK nope:1\n"
                                        b"ARGUS-LIVE FAIL qml error here\nARGUS-LIVE CLI")
    backend._on_live_output()
    assert picked == ["action:a.qml:3"]
    assert backend.liveUi["state"] == "failed" and "qml error here" in backend.liveUi["reason"]
    assert backend._live_buffer == b"ARGUS-LIVE CLI"                     # 還沒收完的一行留著
    backend._live_process = None
    backend._on_live_output()                                            # 行程已經收掉:什麼都不做


def test_live_finished_clean_and_crashed(backend, tmp_path, monkeypatch):
    from codereview import incidents

    recorded = []
    monkeypatch.setattr(incidents, "record", lambda *a, **k: recorded.append(a))
    work = tmp_path / "work"
    work.mkdir()
    backend._live_work = work
    backend._liveui["state"] = "ready"
    backend._live_process = FakeProcess(code=0)
    backend._on_live_finished()
    assert "自己結束了" in backend.liveUi["reason"] and not recorded and not work.exists()
    assert backend._live_process is None
    backend._liveui["state"] = "starting"
    backend._live_process = FakeProcess(code=3, normal=False, err=b"Traceback ...")
    backend._on_live_finished()
    assert "行程結束了" in backend.liveUi["reason"] and recorded and "結束代碼 3" in recorded[0][2]


def test_drop_live_stops_a_running_process(backend):
    process = FakeProcess(running=True)
    backend._live_process = process
    backend._live_send("select x")
    assert process.written == [b"select x\n"]
    backend.stopLiveUi()
    assert process.written[-1] == b"quit\n" and process.killed and process.deleted
    assert backend.liveUi["state"] == "off"
    backend._live_send("ignored")                                        # 沒有行程:不送


def test_start_live_ui_without_a_qml_project(backend, monkeypatch):
    monkeypatch.setattr(type(backend), "_needs_trust", lambda self, *a: False)
    monkeypatch.setattr(type(backend), "_feature_graph_data", lambda self: {"hasUi": False})
    backend.startLiveUi("")
    assert backend.liveUi["state"] == "failed" and "沒有 QML 介面" in backend.liveUi["reason"]


def test_live_prepared_after_leaving_the_page_cleans_up(backend, tmp_path):
    from types import SimpleNamespace

    work = tmp_path / "prepared"
    work.mkdir()
    backend._live_worker = SimpleNamespace(key=("p", ""))
    backend._liveui["state"] = "starting"
    backend._page = "overview"                                           # 已經離開功能地圖
    backend._on_live_prepared("live", ("p", ""), (work, {}))
    assert not work.exists()
    backend._page = "features"
    backend._on_live_prepared("live", ("p", ""), {"error": "找不到主畫面"})
    assert backend.liveUi["state"] == "failed" and "找不到主畫面" in backend.liveUi["reason"]
