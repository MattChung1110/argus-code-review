"""第 77 輪:浮在圖上的圖例與說明墊一層不透明的底,不會和節點名稱疊在一起;兩項人工檢查的依據寫清楚。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def _block(text: str, marker: str, size: int = 700) -> str:
    start = text.index(marker)
    return text[max(0, start - size):start + size]


def test_architecture_legend_sits_on_an_opaque_plate():
    text = (UI / "ArchitecturePage.qml").read_text(encoding="utf-8")
    around = _block(text, "id: legendRow")
    assert "color: Constants.card" in around and "width: legendRow.width + 12" in around      # R7-1:圖例換行時跟著變寬變高


def test_hidden_files_note_sits_on_an_opaque_plate():
    text = (UI / "FileLayers.qml").read_text(encoding="utf-8")
    around = _block(text, "id: hiddenNote")
    assert "anchors.fill: hiddenNote" in around and "color: Constants.card" in around


def test_manual_reviews_say_who_checked_and_why():
    manual = json.loads((ROOT / "docs" / "evolution" / "manual.json").read_text(encoding="utf-8"))
    for key, basis in (("ui_review_ok", "ui_review_basis"), ("security_review_ok", "security_review_basis")):
        if manual.get(key):                         # 判定通過就要有依據,而且寫明是誰檢查的
            assert manual.get(basis), basis
            assert "Claude" in manual.get("delegated", "") or "使用者" in manual[basis]
