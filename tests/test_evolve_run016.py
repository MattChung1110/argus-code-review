"""第 16 輪:AI 問答寫進稽核紀錄;檢查項目、歷史、專案設定、三種狀態等 P1 驗收。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def test_ai_questions_are_audited(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._answers = [{"question": "哪裡有 SQL 注入?" + "很長" * 100, "answer": "", "references": [], "error": "",
                         "pending": True}]
    backend._question_bytes = 1234
    backend._on_answer("哪裡有 SQL 注入?" + "很長" * 100, {"answer": "list_orders", "references": [{"file": "a.py"}]})
    row = next(r for r in store.audit_rows() if r["action"] == "ai_question")
    assert row["actionLabel"] == "AI 問答" and row["detail"]["bytes"] == 1234 and row["detail"]["references"] == 1
    assert len(row["detail"]["question"]) == 120                              # 問題只記前 120 個字
    assert backend.answers[0]["answer"] == "list_orders"


def test_history_language_and_ask_pages_have_no_mouse_only_controls():
    for name in ("HistoryPage.qml", "LanguageBoard.qml", "AskPage.qml", "ScanRuns.qml", "FixHistory.qml"):
        text = (UI / name).read_text(encoding="utf-8")
        assert "MouseArea" not in text and "TapHandler" not in text, name
        for match in re.finditer(r"AbstractButton \{\s*id: (\w+)", text):
            assert f"{match.group(1)}.visualFocus" in text, (name, match.group(1))
