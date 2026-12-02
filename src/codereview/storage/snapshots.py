"""上一次檢測時每個檔案的內容,存在這台電腦上這套工具自己的資料夾裡。

用途只有一個:下一次檢測時,能把「改之前」和「改之後」放在一起比。只知道哪幾行改了不夠:
`if total >= n` 單獨看沒有問題,要知道它原本是 `if total > n` 才看得出邊界被改了。

不會寫進被檢測的專案;每個專案只留最近一次;刪除專案時一起刪掉。內容不會離開這台電腦
(送給 AI 的是另一回事,受專案設定「不送給 AI 的路徑」管)。
"""
from __future__ import annotations

import hashlib
import os
import json
import zlib
from pathlib import Path

from codereview.storage.db import data_dir

MAX_FILE = 400_000            # 單一檔案超過這個大小不存(通常是產生的檔案)
MAX_TOTAL = 60_000_000        # 一個專案最多存這麼多字元


def _path(root: Path | str) -> Path:
    # 雜湊只是把路徑變成檔名,不是用來保護任何東西
    # 只有 Windows 的路徑不分大小寫;Linux、macOS 上 Proj 與 proj 是兩個專案,不能共用快照
    text = str(Path(root).resolve())
    key = hashlib.sha1((text.lower() if os.name == "nt" else text).encode("utf-8"), usedforsecurity=False).hexdigest()[:16]
    return data_dir() / "snapshots" / f"{key}.bin"


def save(root: Path | str, sources: dict[str, str]) -> None:
    kept: dict[str, str] = {}
    total = 0
    for path in sorted(sources):
        text = sources[path]
        if len(text) > MAX_FILE or total + len(text) > MAX_TOTAL:
            continue
        kept[path] = text
        total += len(text)
    target = _path(root)
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(zlib.compress(json.dumps(kept, ensure_ascii=False).encode("utf-8"), 6))
    except OSError:
        pass                   # 存不了只是下次沒有前後對照,不影響檢測


def load(root: Path | str) -> dict[str, str]:
    target = _path(root)
    try:
        return json.loads(zlib.decompress(target.read_bytes()).decode("utf-8"))
    except (OSError, ValueError, zlib.error):
        return {}


def forget(root: Path | str) -> None:
    try:
        _path(root).unlink()
    except OSError:
        pass
