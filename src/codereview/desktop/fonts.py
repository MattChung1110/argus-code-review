"""各系統的字型名稱(和 ui/CodeReview/Constants.qml 的 textFamily、numberFamily、codeFamily 一致)。

Windows 用微軟正黑體、Bahnschrift、Cascadia Mono;macOS 與 Linux 沒有這些字型,換成系統內建、同樣用途的字型。

Linux 不一定裝了 Noto Sans CJK TC(要另外裝 fonts-noto-cjk)。沒裝時 Qt 會自己找替代的字型,但找到的
不一定有中文字(畫成方塊)。所以啟動時用 install_fallbacks() 登記一串替代字型(QFont 的字型替代表):
介面寫的名稱找不到時,Qt 依序試這一串裡裝了的。介面的中文字型沒有一起打包(只打包了圖示字型 Phosphor),
所以清單從常見的中文字型開始,最後是一般的無襯線字型。一個中文字型都沒有時只記一行警告(說明怎麼裝),
程式照常執行。
"""
from __future__ import annotations

import sys

_FAMILIES = {
    "win32": {"text": "Microsoft JhengHei UI", "number": "Bahnschrift", "code": "Cascadia Mono"},
    "darwin": {"text": "PingFang TC", "number": "Helvetica Neue", "code": "Menlo"},
}
_OTHER = {"text": "Noto Sans CJK TC", "number": "DejaVu Sans", "code": "DejaVu Sans Mono"}

# 介面寫的字型找不到時,依序試的替代字型(不含第一個名稱本身)
_FALLBACKS = {
    "darwin": {
        "text": ["Heiti TC", "Hiragino Sans", "Hiragino Sans GB", "Apple LiGothic", "Arial Unicode MS", "Helvetica Neue"],
        "number": ["Helvetica", "Arial"],
        "code": ["SF Mono", "Monaco", "Courier New"],
    },
    "other": {
        "text": ["Noto Sans CJK TW", "Noto Sans TC", "Source Han Sans TC", "Source Han Sans TW", "Noto Sans CJK SC",
                 "Noto Sans SC", "Source Han Sans SC", "Noto Sans CJK JP", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
                 "AR PL UMing TW", "AR PL UKai TW", "Droid Sans Fallback", "Noto Sans", "DejaVu Sans", "Liberation Sans"],
        "number": ["Liberation Sans", "Noto Sans", "Cantarell", "Ubuntu", "FreeSans"],
        "code": ["Liberation Mono", "Noto Sans Mono", "Ubuntu Mono", "Source Code Pro", "FreeMono"],
    },
}
# 有中文字的字型(text 的替代清單裡,這些之後的只是一般字型,中文會畫成方塊)
_CJK = ("CJK", "TC", "TW", "SC", "Han", "WenQuanYi", "AR PL", "Droid Sans Fallback", "Hiragino", "Heiti", "PingFang",
        "LiGothic", "Arial Unicode")


def family(kind: str, platform: str | None = None) -> str:
    """kind 是 text、number 或 code。"""
    return _FAMILIES.get(platform or sys.platform, _OTHER)[kind]


def chain(kind: str, platform: str | None = None) -> list[str]:
    """介面寫的字型與它的替代字型,依序。Windows 只有一個(系統一定有)。"""
    platform = platform or sys.platform
    if platform == "win32":
        return [family(kind, platform)]
    extra = _FALLBACKS["darwin" if platform == "darwin" else "other"][kind]
    return [family(kind, platform), *extra]


def has_cjk(name: str) -> bool:
    return any(mark in name for mark in _CJK)


def best(kind: str, installed, platform: str | None = None) -> str:
    """這台電腦上裝了的第一個;一個都沒有時回傳介面寫的名稱(讓 Qt 自己找)。"""
    have = set(installed)
    return next((name for name in chain(kind, platform) if name in have), family(kind, platform))


def install_fallbacks(platform: str | None = None, installed=None) -> dict:
    """登記替代字型(QFont.insertSubstitutions)。回傳 {kind: 實際會用到的字型};Windows 不做任何事,回傳 {}。
    installed:這台電腦有的字型(測試用;沒給時問 QFontDatabase)。要在 QApplication 建好之後呼叫。"""
    platform = platform or sys.platform
    if platform == "win32":
        return {}
    try:
        from PySide6.QtGui import QFont, QFontDatabase

        if installed is None:
            installed = QFontDatabase.families()
        used = {}
        for kind in ("text", "number", "code"):
            names = chain(kind, platform)
            have = [name for name in names[1:] if name in set(installed)]
            if have:
                QFont.insertSubstitutions(names[0], have)
            used[kind] = best(kind, installed, platform)
    except Exception:  # noqa: BLE001 - 字型的事做不到也不能讓程式開不起來
        return {}
    if not has_cjk(used.get("text", "")) and not any(has_cjk(name) for name in installed):
        print("Argus:這台電腦沒有中文字型,介面的中文會顯示成方塊。"
              "請安裝中文字型,例如 Debian / Ubuntu:sudo apt install fonts-noto-cjk;"
              "Fedora:sudo dnf install google-noto-sans-cjk-fonts。", file=sys.stderr)
    return used
