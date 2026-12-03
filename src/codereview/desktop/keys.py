"""快捷鍵的寫法跟著系統。

QML 的 Shortcut 寫 "Ctrl+K";在 macOS 上 Qt 把 Ctrl 對應到 ⌘(Command),所以說明、提示與通知也要寫成 ⌘K,
不然 Mac 的使用者照著按 Control+K 不會有反應。其他系統照原本的寫法。
寫法和 Qt 的 QKeySequence.NativeText 一樣:⌃(Control,也就是 Qt 的 Meta)⌥(Option)⇧(Shift)⌘(Command),
修飾鍵之間不加「+」。
"""
from __future__ import annotations

import re
import sys

# Qt 的名稱 → macOS 的符號(Qt 在 macOS 上:Ctrl 是 ⌘,Meta 是 Control)
_MAC = {"Meta": "⌃", "Alt": "⌥", "Shift": "⇧", "Ctrl": "⌘"}
_ORDER = ("Meta", "Alt", "Shift", "Ctrl")             # macOS 的慣例順序:⌃⌥⇧⌘
_COMBO = re.compile(r"(?<![A-Za-z])((?:(?:Ctrl|Shift|Alt|Meta)\+)+)(?=\S)")   # 中文字也算 \w,所以不用 \b


def is_mac(platform: str | None = None) -> bool:
    return (platform or sys.platform) == "darwin"


def native(text: str, platform: str | None = None) -> str:
    """把句子裡的 "Ctrl+Shift+A" 這類寫法換成這個系統的寫法;不是 macOS 時原樣回傳。"""
    if not text or not is_mac(platform):
        return text

    def mac(match: re.Match) -> str:
        names = set(match.group(1).rstrip("+").split("+"))
        return "".join(_MAC[name] for name in _ORDER if name in names)

    return _COMBO.sub(mac, text)
