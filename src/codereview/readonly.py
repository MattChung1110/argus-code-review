"""唯讀保證:掃描前後比對檔案雜湊。"""
from __future__ import annotations

import hashlib
from pathlib import Path

from codereview.models import SourceFile


def snapshot(files: list[SourceFile]) -> dict[str, str]:
    return {f.path: f.sha256 for f in files}


def verify_unchanged(root: Path | str, before: dict[str, str]) -> list[str]:
    changed = []
    for relative_path, digest in before.items():
        path = Path(root) / relative_path
        try:
            current = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError:                                 # 不見了、變成資料夾、讀不到:都算變了
            current = ""
        if current != digest:
            changed.append(relative_path)
    return changed
