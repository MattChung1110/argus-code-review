"""延後匯入:很大的套件(例如 networkx,匯入要零點四秒以上)第一次真的用到時才匯入。

程式一打開就會匯入的模組(畫面、檢測)用到它們時,寫成 `nx = lazy_module("networkx")`,開程式時就不用先付這個時間;
畫面出來之後再由背景先匯入(desktop/app.warm_imports),第一次用到時多半已經好了。
"""
from __future__ import annotations

import importlib
from types import ModuleType


class _LazyModule:
    """看起來像模組:第一次取屬性時才真的匯入。"""

    def __init__(self, name: str):
        self._name = name
        self._module: ModuleType | None = None

    def _load(self) -> ModuleType:
        if self._module is None:
            self._module = importlib.import_module(self._name)
        return self._module

    def __getattr__(self, attribute: str):
        return getattr(self._load(), attribute)

    def __repr__(self) -> str:
        return f"<lazy module {self._name!r}{'' if self._module is None else ' (loaded)'}>"


def lazy_module(name: str):
    """回傳一個用到時才匯入的模組。"""
    return _LazyModule(name)
