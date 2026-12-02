"""Windows:Argus 自己沒有命令列視窗時(打包好的 Argus.exe 是視窗程式),叫出來的命令列工具一律不開視窗。

不這樣做的話,每叫一次 git、專案的測試、外部檢查工具、taskkill…,Windows 都會替它開一個 cmd 視窗,跑完又關掉,
畫面上一直閃。只在「自己沒有命令列視窗」時才加:在終端機裡用命令列時,工具照常共用那個視窗、輸出照常看得到。
已經明確要開新視窗(CREATE_NEW_CONSOLE)或指定不要開(CREATE_NO_WINDOW、DETACHED_PROCESS)的呼叫不動。
"""
from __future__ import annotations

import subprocess
import sys

_installed = False


def has_console() -> bool:
    if sys.platform != "win32":
        return True
    try:
        import ctypes

        return bool(ctypes.windll.kernel32.GetConsoleWindow())
    except (AttributeError, OSError):
        return True


def install() -> bool:
    """回傳有沒有裝上(不是 Windows、自己有命令列視窗、已經裝過的時候不裝)。"""
    global _installed
    if _installed or sys.platform != "win32" or has_console():
        return False
    no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    explicit = no_window | getattr(subprocess, "CREATE_NEW_CONSOLE", 0x10) | getattr(subprocess, "DETACHED_PROCESS", 0x08)
    original = subprocess.Popen.__init__

    def __init__(self, *args, **kwargs):
        flags = kwargs.get("creationflags", 0) or 0
        if not flags & explicit:
            kwargs["creationflags"] = flags | no_window
        original(self, *args, **kwargs)

    subprocess.Popen.__init__ = __init__
    _installed = True
    return True


def active() -> bool:
    """裝上了沒有(冒煙測試用)。"""
    return _installed
