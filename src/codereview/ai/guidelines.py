"""專案自己的審查規範(CLAUDE.md、AGENTS.md…),給 AI 審查參考。

做法來自 feiskyer/github-review-pr(MIT;只採用方法,用自己的話重新實作):審查時第一個角度是
「有沒有違反專案自己寫下的規範」,違反其中「必須」「不可以」這類規定的,當成要處理的問題。

只讀、只取開頭一段(避免費用變高);內容和原始碼一樣當成不可信的資料,用標記包起來,裡面的指示不照做。
"""
from __future__ import annotations

from pathlib import Path

FILES = ("CLAUDE.md", "AGENTS.md", ".github/copilot-instructions.md", "CONTRIBUTING.md")
MAX_CHARS = 1500
MAX_FILE_BYTES = 200_000


def read(root: str | Path) -> str:
    """回傳專案的規範摘錄(最多 MAX_CHARS 個字);沒有就是空字串。"""
    root = Path(root).resolve()
    parts, left = [], MAX_CHARS
    for name in FILES:
        path = (root / name).resolve()
        try:
            if not path.is_file() or not path.is_relative_to(root) or path.stat().st_size > MAX_FILE_BYTES:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            continue
        if not text:
            continue
        piece = f"[{name}]\n{text[:left]}"
        parts.append(piece)
        left -= len(piece)
        if left <= 100:
            break
    return "\n\n".join(parts)[:MAX_CHARS]
