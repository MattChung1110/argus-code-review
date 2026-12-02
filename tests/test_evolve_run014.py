"""第 14 輪:自己新增的檢測方法檔案壞掉時說明原因;程式碼檢查 0 個。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_broken_user_knowledge_file_is_explained(tmp_path):
    from codereview import knowledge

    path = tmp_path / "knowledge.json"
    assert knowledge.user_file_problem(path) == ""                       # 沒有檔案:正常
    path.write_text('{"methods": []}', encoding="utf-8")
    assert knowledge.user_file_problem(path) == ""
    path.write_text("{ 壞掉的", encoding="utf-8")
    assert "格式不對" in knowledge.user_file_problem(path)
    path.write_text("[]", encoding="utf-8")
    assert "最外層" in knowledge.user_file_problem(path)


def test_knowledge_page_shows_the_problem(store, monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview import knowledge
    from codereview.desktop.backend import Backend

    broken = tmp_path / "knowledge.json"
    broken.write_text("{ 壞掉的", encoding="utf-8")
    monkeypatch.setattr(knowledge, "user_path", lambda: broken)
    base = Backend(store).property("knowledgeBase")
    assert "格式不對" in base["problem"] and "刪掉這個檔案" in base["problem"] and base["entries"]   # 內建的照常顯示
    qml = (ROOT / "ui" / "CodeReviewContent" / "KnowledgePage.qml").read_text(encoding="utf-8")
    assert 'objectName: "knowledgeProblem"' in qml and "page.base.problem" in qml


def test_no_lint_findings_left():
    import static_metrics

    assert static_metrics.maintain_metrics()["lint"] == 0
