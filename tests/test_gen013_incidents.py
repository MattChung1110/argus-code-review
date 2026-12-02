"""第 13 代第 10 輪(量測前補齊):異常紀錄的安裝與上一次沒有正常結束的偵測、Qt 訊息的分類。

安裝會換掉整個行程的例外處理與 Qt 的訊息處理:在另一個行程裡做。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from types import SimpleNamespace

CHILD = r"""
import json, sys, time
from codereview import incidents
incidents.install()
incidents.trail("換頁:總覽")
# 讓背景的「上一次」檢查跑完:第二次啟動要等到它真的寫下紀錄(最多 15 秒),第一次只等一下
deadline = time.monotonic() + (15 if sys.argv[1:] == ["crash"] else 1.5)
while time.monotonic() < deadline:
    if sys.argv[1:] == ["crash"] and "crash" in [r.get("kind") for r in incidents.read()]:
        break
    time.sleep(0.1)
print("MARKER", (incidents.folder() / "running.json").is_file())
print("ROWS", json.dumps([r.get("kind") for r in incidents.read()]))
"""


def test_install_detects_the_previous_unclean_exit(tmp_path):
    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "CODEREVIEW_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"}
    first = subprocess.run([sys.executable, "-c", CHILD], env=env, capture_output=True, text=True, encoding="utf-8",
                           timeout=60, check=False)
    assert "MARKER True" in first.stdout, first.stderr                    # 沒有正常結束:標記留著
    second = subprocess.run([sys.executable, "-c", CHILD, "crash"], env=env, capture_output=True, text=True,
                            encoding="utf-8", timeout=60, check=False)
    assert second.returncode == 0 and "ROWS" in second.stdout, second.stdout + second.stderr   # 先確認子行程有跑完
    rows = json.loads(second.stdout.split("ROWS", 1)[1].strip())
    assert "crash" in rows, second.stdout + second.stderr                 # 第二次啟動:記下上一次異常結束


def test_qt_messages_are_sorted_by_level(monkeypatch):
    from PySide6.QtCore import QtMsgType

    from codereview import incidents

    seen = []
    monkeypatch.setattr(incidents, "record", lambda kind, title, detail="", source="": seen.append((kind, title)))
    context = SimpleNamespace(file="ui/App.qml", line=12)
    incidents._qt_handler(QtMsgType.QtWarningMsg, context, "Binding loop detected")
    incidents._qt_handler(QtMsgType.QtWarningMsg, context, "Retrying to obtain clipboard")
    incidents._qt_handler(QtMsgType.QtCriticalMsg, context, "")
    incidents._qt_handler(QtMsgType.QtFatalMsg, SimpleNamespace(file=None, line=0), "壞掉了\n第二行")
    incidents._qt_handler(QtMsgType.QtInfoMsg, context, "只是資訊")
    assert seen == [("warning", "Binding loop detected"), ("error", "Qt 錯誤"), ("fatal", "壞掉了")]


def test_stress_findings_and_helpers(tmp_path):
    from codereview.trust import stress

    function = {"name": "merge", "signature": "merge(rows)", "path": "a.py", "line": 1, "endLine": 3, "symbol": "a.merge"}
    times = [{"size": 100, "status": "pass", "seconds": 0.1}, {"size": 400, "status": "pass", "seconds": 0.5},
             {"size": 1600, "status": "timeout", "seconds": 30.0}]
    slow = stress._finding(function, {"rule": "STR001", "growth": 9.5}, times[:2])
    late = stress._finding(function, {"rule": "STR002", "size": 1600}, times)
    crash = stress._finding(function, {"rule": "STR003", "size": 1600, "error": "MemoryError"},
                            [*times[:2], {"size": 1600, "status": "crash", "seconds": 0}])
    assert slow.severity.value == "medium" and "9.5 倍" in slow.message
    assert late.severity.value == "high" and "逾時" in late.message and "1,600 筆時超過" in late.message
    assert "MemoryError" in crash.message and "1,600 筆失敗" in crash.message
    assert stress._file_hash(tmp_path, "missing.py") == "" and stress._read(tmp_path / "missing.py") == ""
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert len(stress._file_hash(tmp_path, "a.py")) == 16
    assert stress.judge(times[:1]) is None
    assert stress.judge([{"size": 1, "status": "timeout", "seconds": 0}, *times[1:]]) is None
