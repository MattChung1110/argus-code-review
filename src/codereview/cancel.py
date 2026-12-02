"""取消檢測。

檢測行程收到「取消」之後,要在很多地方停下來:兩個步驟之間、每一個檔案之間、等外部的檢查工具的時候。
這裡放一個共用的檢查點,scan.py 與執行外部工具的 run_tool 都呼叫 check();沒有人裝上檢查方式時(例如測試直接呼叫
run_scan)check() 什麼都不做。

ScanCancelled 繼承 BaseException 而不是 Exception:檢測裡有幾個地方為了「單一檔案出錯不能讓整個檢測中斷」接住了
所有的 Exception(例如 AI 審查),取消如果也是 Exception 就會被當成那個檔案出錯,吞掉之後繼續跑。
"""
from __future__ import annotations

from typing import Callable


class ScanCancelled(BaseException):
    """使用者取消檢測。"""


_requested: Callable[[], bool] | None = None


def install(requested: Callable[[], bool] | None) -> None:
    """裝上(或拿掉)「有沒有人要求取消」的檢查方式。一個行程同一時間只有一個檢測在跑。"""
    global _requested
    _requested = requested


def requested() -> bool:
    check = _requested                      # 只讀一次:別的執行緒在兩次讀取之間 install(None) 時不會叫到 None
    return bool(check and check())


_guards: list[Callable[[], None]] = []


def add_guard(guard: Callable[[], None] | None) -> None:
    """另外在每個檢查點要做的檢查(例如記憶體夠不夠)。None 表示全部拿掉。"""
    if guard is None:
        _guards.clear()
    elif guard not in _guards:
        _guards.append(guard)


def check() -> None:
    """有人要求取消就丟出 ScanCancelled;另外做裝上的檢查(記憶體不夠時它們會丟出自己的例外)。"""
    if requested():
        raise ScanCancelled
    for guard in _guards:
        guard()
