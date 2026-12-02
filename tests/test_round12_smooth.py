"""點進專案分段載入(先回應、再載入、最後建網狀圖),以及載入動畫相鄰兩格的混合。"""
from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from codereview.desktop.backend import Backend
from codereview.scan import run_scan


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def _pump(seconds: float, until=None) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end and not (until and until()):
        QCoreApplication.processEvents()
        time.sleep(0.005)


def test_opening_a_project_reports_progress_step_by_step(qt_app, store, sample_project):
    run_scan(sample_project, store, mode="quick")
    backend = Backend(store)
    seen = []
    backend.openingChanged.connect(lambda: seen.append((backend.opening, round(backend.openingProgress, 2), backend.openingStep)))
    reads = []
    real = store.scans_of
    store.scans_of = lambda root: (reads.append(root), real(root))[1]

    backend.openProjectSmooth(str(sample_project))
    assert backend.opening != "" and backend.state != "results" and backend.openingProgress == 0.0   # 按下去只先回應
    backend.openProjectSmooth(str(sample_project))                       # 載入中再按一次:不會重複開
    _pump(6, until=lambda: backend.state == "results" and backend.opening == "")
    assert backend.state == "results" and backend.page == "overview" and backend.opening == ""
    during = [(progress, step) for opening, progress, step in seen if opening]
    progress = [value for value, _step in during]
    assert progress == sorted(progress) and progress[-1] == 1.0 and len(set(progress)) >= 8      # 一段一段往前走,最後到 100%
    assert {"讀取檢測紀錄", "建立網狀圖", "更新各個頁面", "完成"} <= {step for _value, step in during}
    assert seen[-1] == ("", 0.0, "")                                     # 收起來
    assert len({opening for opening, _p, _s in seen if opening}) == 1
    assert len(reads) == 1                                               # 同一次載入只讀一次檢測清單
    assert backend._neuro.rowCount() > 0 and backend.projectScanCount == 1

    plain = Backend(store)                                               # 不分段的開法照舊,一次做完,結果相同
    plain.openProject(str(sample_project))
    assert plain.state == "results" and plain._neuro.rowCount() == backend._neuro.rowCount()
    assert plain.opening == "" and [r["fingerprint"] for r in plain._rows] == [r["fingerprint"] for r in backend._rows]


def test_a_failing_step_closes_the_loading_screen(qt_app, store, sample_project):
    run_scan(sample_project, store, mode="quick")
    backend = Backend(store)
    messages = []
    backend._say = messages.append

    def broken(*args, **kwargs):
        raise RuntimeError("database is locked")

    store.files_of = broken
    backend.openProjectSmooth(str(sample_project))
    _pump(4, until=lambda: backend.opening == "" and messages)
    assert backend.opening == "" and backend.openingProgress == 0.0 and "database is locked" in messages[-1]


def test_preview_arriving_mid_load_does_not_trigger_an_extra_full_refresh(qt_app, store, sample_project):
    run_scan(sample_project, store, mode="quick")
    backend = Backend(store)
    refreshes = []
    backend.changed.connect(lambda: refreshes.append(backend.openingStep))
    backend._opening = "x"
    backend._preview["root"] = "r"
    backend._on_preview("r", {"files": 3})
    assert refreshes == [] and backend._preview_pending                  # 開啟途中:先放著
    backend._end_opening()
    assert len(refreshes) == 1 and not backend._preview_pending          # 收尾時補一次


def test_known_project_does_not_reload_the_project_list(qt_app, store, sample_project):
    run_scan(sample_project, store, mode="quick")
    backend = Backend(store)
    assert [row["rootPath"] for row in backend.projects]                 # 清單讀過一次
    calls = []
    real = backend._read_projects
    backend._read_projects = lambda: (calls.append(1), real())[1]
    backend.openProject(str(sample_project))
    _ = backend.projects
    assert calls == []                                                   # 點進清單上已有的專案:不重讀
    backend.loadScan(backend._scan["id"])
    _ = backend.projects
    assert calls == [1]                                                  # 重新載入檢測(例如剛檢測完):要重讀


def test_splash_blends_neighbouring_frames():
    from PySide6.QtGui import QImage

    from codereview.desktop import splash

    class Fake:
        _frame_paths = ["a", "b", "c"]
        _frames = {0: QImage(4, 4, QImage.Format_RGB32), 1: QImage(4, 4, QImage.Format_RGB32)}
        _position = 0.25

    fake = Fake()
    image, mix = splash.Splash._next_frame(fake)
    assert image is fake._frames[1] and abs(mix - 0.25) < 1e-9
    fake._position = 1.5                                                 # 下一格(第 2 格)還沒解碼好:不混
    assert splash.Splash._next_frame(fake) == (None, 0.0)
    fake._frame_paths = []
    assert splash.Splash._next_frame(fake) == (None, 0.0)
