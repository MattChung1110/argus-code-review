"""各系統的字型名稱(和 ui/CodeReview/Constants.qml 的 textFamily、numberFamily、codeFamily 一致)。

Windows 用微軟正黑體、Bahnschrift、Cascadia Mono;macOS 與 Linux 沒有這些字型,換成系統內建、同樣用途的字型。
找不到指定的字型時 Qt 會自己找替代的,所以這裡只是「最好有」的名稱。"""
from __future__ import annotations

import sys

_FAMILIES = {
    "win32": {"text": "Microsoft JhengHei UI", "number": "Bahnschrift", "code": "Cascadia Mono"},
    "darwin": {"text": "PingFang TC", "number": "Helvetica Neue", "code": "Menlo"},
}
_OTHER = {"text": "Noto Sans CJK TC", "number": "DejaVu Sans", "code": "DejaVu Sans Mono"}


def family(kind: str, platform: str | None = None) -> str:
    """kind 是 text、number 或 code。"""
    return _FAMILIES.get(platform or sys.platform, _OTHER)[kind]
