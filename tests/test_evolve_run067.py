"""第 67 輪(精簡):英文標籤只寫在 export_labels.EN 一個地方;後端讀介面語言只有一處。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "codereview"


def test_english_labels_come_from_one_table():
    from codereview.models import SEVERITY_LABELS
    from codereview.reports import html
    from codereview.reports.export_labels import EN, english_of

    assert english_of(SEVERITY_LABELS) == {"critical": "Critical", "high": "High", "medium": "Medium", "low": "Low"}
    assert all(label in EN for label in html.STATUS_LABELS.values())
    assert all(label in EN for label in html.MARK_LABELS.values())
    # 不能再出現另一份寫死的嚴重度英文對照
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if path.name == "export_labels.py":
            continue
        assert not re.search(r'"critical":\s*"Critical"', text), path
        assert not re.search(r'"嚴重":\s*"[Cc]ritical"', text), path


def test_backend_reads_the_language_in_one_place():
    backend = (SRC / "desktop" / "backend.py").read_text(encoding="utf-8")
    assert backend.count('values.get("language", "auto")') == 2   # 實際的介面語言、設定本身(auto 或某個語言)
    assert backend.count("_lang()") >= 20


def test_priority_line_still_lowercases_severity():
    from codereview.desktop.sentences import priority_line

    assert priority_line("a.py:模組循環依賴(高)", "en") == "a.py: Circular module dependency (high)"
