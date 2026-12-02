"""只讀得回「資料」的 pickle:Argus 自己的行程之間交換、以及存在使用者資料夾的快取,都只有字典、清單、字串、數字。

一般的 pickle.loads 遇到被改過的檔案,可以叫出任何函式(例如 os.system)而執行任意程式。
這裡的讀取器只允許內建的容器與基本型別,其他任何類別或函式都拒絕(Python 官方文件建議的做法)。
"""
from __future__ import annotations

import io
import pickle

# 純資料會用到的內建型別;沒有任何函式或可以執行程式的類別
_ALLOWED = {("builtins", name) for name in ("set", "frozenset", "complex", "bytearray", "slice", "range")}


class _DataOnly(pickle.Unpickler):
    def find_class(self, module: str, name: str):
        if (module, name) in _ALLOWED:
            return super().find_class(module, name)
        raise pickle.UnpicklingError(f"拒絕讀取 {module}.{name}:這份資料應該只有基本型別,可能被改過")


def loads(data: bytes):
    """和 pickle.loads 一樣,但只接受基本型別;遇到其他類別或函式就丟出 pickle.UnpicklingError。"""
    return _DataOnly(io.BytesIO(data)).load()  # 受限的讀取器:find_class 只允許內建的基本型別


def dumps(value) -> bytes:
    return pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)
