"""第 31 輪:AI 問答的回答可以評「有用」或「答錯了」,記進稽核紀錄、累積成準確度。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_rating_answers_is_audited_and_counted(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._project_path = str(tmp_path)
    backend._answers = [{"question": "哪裡有 SQL 注入?", "answer": "app.py 第 3 行", "references": [], "error": "", "pending": False},
                        {"question": "還在回答", "answer": "", "references": [], "error": "", "pending": True}]
    backend.rateAnswer(0, "useful")
    assert backend._answers[0]["rating"] == "useful"
    backend.rateAnswer(1, "wrong")                         # 還沒有回答的不能評
    assert "rating" not in backend._answers[1]
    assert backend.property("answerFeedback") == {"useful": 1, "wrong": 0, "rated": 1}
    backend.rateAnswer(0, "wrong")                         # 改評:以最後一次為準
    assert backend.property("answerFeedback") == {"useful": 0, "wrong": 1, "rated": 1}
    backend.rateAnswer(0, "wrong")                         # 再按一次取消
    assert backend._answers[0]["rating"] == "" and backend.property("answerFeedback")["rated"] == 0
    rows = [r for r in store.audit_rows(limit=10) if r["action"] == "ai_answer_feedback"]
    assert len(rows) == 3 and rows[0]["actionLabel"] == "評價 AI 的回答"


def test_ask_page_offers_rating_buttons():
    page = (ROOT / "ui" / "CodeReviewContent" / "AskPage.qml").read_text(encoding="utf-8")
    assert "Backend.rateAnswer(entry.index, modelData.key)" in page and "Backend.answerFeedback.rated" in page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function rateAnswer(index, verdict)" in mock and "property var answerFeedback" in mock


def test_trust_page_shows_the_answer_ratings():
    page = (ROOT / "ui" / "CodeReviewContent" / "TrustPage.qml").read_text(encoding="utf-8")
    assert "Backend.answerFeedback.rated" in page and "答對 %4%" in page
