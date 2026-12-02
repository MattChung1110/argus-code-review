"""第 7 代第 7 輪:補測試(真的啟動整個程式:啟動畫面、資料庫升級、介面載入、出現、關掉)。

在另一個行程裡跑(不顯示在螢幕上),資料夾指到暫存的地方;啟動之後幾秒自動關掉。
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

CHILD = r"""
import sys
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

app = QApplication(sys.argv)
QTimer.singleShot(6000, app.quit)
from codereview.desktop import app as desktop_app

code = desktop_app.run()
print("EXIT", code, flush=True)
"""


@pytest.mark.skipif(sys.platform != "win32", reason="只在 Windows 量啟動")
def test_whole_app_starts_and_closes(tmp_path):
    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "QT_QPA_PLATFORM": "offscreen",
           "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", CHILD], env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180, check=False)
    assert "EXIT 0" in done.stdout, done.stderr[-3000:]
    assert (tmp_path / "home").is_dir()                                     # 只寫在指定的資料夾
    assert "Traceback" not in done.stderr, done.stderr[-3000:]
