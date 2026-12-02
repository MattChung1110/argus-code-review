"""異常紀錄與背景執行緒的安全:當機、Qt 嚴重錯誤、沒接住的例外都要記下來;被換掉的背景執行緒不能讓程式當掉。"""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import time

import pytest

from codereview import incidents


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_record_read_and_clear():
    incidents.clear()
    incidents.record("error", "出錯了", "第一行\n第二行", "測試")
    incidents.record("error", "出錯了", "第一行\n第二行", "測試")          # 一分鐘內一樣的只記一次
    incidents.record("warning", "小問題")
    rows = incidents.read()
    assert [r["title"] for r in rows] == ["小問題", "出錯了"]                 # 新的在前面
    assert rows[1]["kindLabel"] == "錯誤" and rows[1]["detail"] == "第一行\n第二行" and rows[1]["version"]
    incidents.clear()
    assert incidents.read() == []


def test_unclean_exit_is_recorded_on_next_start(tmp_path):
    """上次沒有正常結束(標記還在):下次啟動記一筆當機,附上 faulthandler 寫的內容。"""
    incidents.clear()
    logs = incidents.folder()
    (logs / "fault.log").write_text("舊的內容\n", encoding="utf-8")
    size = (logs / "fault.log").stat().st_size                 # 實際的位元組數(中文與換行在不同系統的長度不同)
    (logs / "running.json").write_text(json.dumps({"pid": 1, "start": time.time() - 60, "faultSize": size}), encoding="utf-8")
    with (logs / "fault.log").open("a", encoding="utf-8") as handle:
        handle.write("Windows fatal exception: access violation\n  File \"x.py\", line 3 in boom\n")
    incidents._check_last_run(json.loads((logs / "running.json").read_text(encoding="utf-8")), logs / "fault.log")
    crash = [r for r in incidents.read() if r["kind"] == "crash"]
    assert crash and "access violation" in crash[0]["detail"] and "舊的內容" not in crash[0]["detail"]
    assert "\ufffd" not in crash[0]["detail"]                   # 從正確的位置開始讀:沒有切在字的中間


def test_qt_fatal_message_is_recorded_before_the_program_ends(tmp_path):
    """qFatal 會讓程式直接結束:結束前的那句話要先寫進紀錄。"""
    script = tmp_path / "fatal.py"
    script.write_text(textwrap.dedent('''
        from PySide6.QtCore import QCoreApplication, qFatal
        from codereview import incidents
        app = QCoreApplication([])
        incidents.install(app)
        qFatal("測試用的嚴重錯誤")
    '''), encoding="utf-8")
    incidents.clear()
    done = subprocess.run([sys.executable, str(script)], capture_output=True, timeout=60, check=False)
    assert done.returncode != 0
    fatal = [r for r in incidents.read() if r["kind"] == "fatal"]
    assert fatal and "qFatal" in fatal[0]["title"] + fatal[0]["detail"]     # PySide 會把 Python 呼叫的 qFatal 換成固定的說明


def test_replacing_a_running_background_worker_does_not_crash(qt_app):
    """背景計算還在跑的時候換成新的(例如快速點好幾個畫面):舊的執行緒要留著跑完,不能被刪掉(那會讓整個程式結束)。"""
    from PySide6.QtCore import QCoreApplication

    from codereview.desktop import backend as backend_module

    done = []
    for i in range(5):
        worker = backend_module.CallWorker("x", i, lambda i=i: (time.sleep(0.2), i)[1])
        worker.done.connect(lambda _n, _k, value: done.append(value))
        worker.start()
        del worker                                         # Python 這邊不再參照
    end = time.monotonic() + 10
    while len(done) < 5 and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert sorted(done) == [0, 1, 2, 3, 4]
    assert not backend_module._RUNNING_THREADS or all(t.isFinished() for t in backend_module._RUNNING_THREADS)


def test_backend_lists_incidents(qt_app, store):
    from codereview.desktop.backend import Backend

    incidents.clear()
    incidents.record("crash", "上次異常結束", "Qt6Core.dll")
    backend = Backend(store)
    rows = backend.incidentList
    assert rows[0]["kindLabel"] == "當機" and rows[0]["detail"] == "Qt6Core.dll"
    backend.clearIncidents()
    assert backend.incidentList == []
