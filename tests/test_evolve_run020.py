"""第 20 輪:開啟檔案打不開時說原因、方法存不進去時說怎麼做;圖表與功能地圖可以用鍵盤。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def _backend(store, tmp_path, monkeypatch, opened):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop import backend as module

    monkeypatch.setattr(module.QDesktopServices, "openUrl", staticmethod(lambda url: opened.append(url.toLocalFile()) or True))
    backend = module.Backend(store)
    backend._project_path = str(tmp_path)
    said = []
    monkeypatch.setattr(backend, "_say", said.append)
    return backend, said


def test_open_in_editor_opens_existing_files_and_explains_missing_ones(store, tmp_path, monkeypatch):
    opened = []
    backend, said = _backend(store, tmp_path, monkeypatch, opened)
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "a.py").write_text("x = 1\n", encoding="utf-8")
    backend.openInEditor("pkg/a.py")
    assert len(opened) == 1 and opened[0].endswith("pkg/a.py") and said == []

    backend.openInEditor("pkg/gone.py")
    assert len(opened) == 1 and "找不到 pkg/gone.py" in said[-1] and "重新檢測" in said[-1]

    backend._selected = {"filePath": "pkg/a.py"}
    backend.openSelectedFile()
    assert len(opened) == 2


def test_open_in_editor_explains_when_no_program_opens_the_file(store, tmp_path, monkeypatch):
    opened = []
    backend, said = _backend(store, tmp_path, monkeypatch, opened)
    from codereview.desktop import backend as module

    monkeypatch.setattr(module.QDesktopServices, "openUrl", staticmethod(lambda url: False))
    (tmp_path / "notes.xyz").write_text("?", encoding="utf-8")
    assert backend._open_file("notes.xyz") is False
    assert "沒辦法打開 notes.xyz" in said[-1] and "開啟方式" in said[-1]


def test_knowledge_save_failure_says_what_to_do(store, tmp_path, monkeypatch):
    from codereview.desktop.backend import Backend

    text = Backend._knowledge_save_failed(tmp_path / "methods.yaml", PermissionError("denied"))
    assert "methods.yaml" in text and "PermissionError" in text and "唯讀" in text and "再試一次" in text


def test_charts_and_feature_map_take_keys():
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    assert "function pointKeys(event, item, action)" in constants
    for name, item in (("RiskMatrix.qml", "dot"), ("Treemap.qml", "tile")):
        text = (UI / name).read_text(encoding="utf-8")
        assert f"Constants.pointKeys(event, {item}" in text and "activeFocusOnTab: true" in text, name
        assert "Constants.focus" in text, name
    dsm = (UI / "DepMatrix.qml").read_text(encoding="utf-8")
    assert "chart.moveCell(event)" in dsm and "grid.activeFocus" in dsm
    calls = (UI / "CallChain.qml").read_text(encoding="utf-8")
    assert "Constants.rowKeys(event, row" in calls and "row.visualFocus" in calls
    feature = (UI / "FeaturePage.qml").read_text(encoding="utf-8")
    for item in ("thumb", "wholeOwner", "chip", "row", "hit"):
        assert f"Constants.rowKeys(event, {item}" in feature and f"{item}.visualFocus" in feature, item
    assert "Constants.pointKeys(event, spot" in feature and "Keys.onDownPressed" in feature


def test_knowledge_methods_are_audited_and_failures_are_not(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview import knowledge
    from codereview.desktop.backend import Backend

    monkeypatch.setattr(knowledge, "user_path", lambda: tmp_path / "methods.yaml")
    backend = Backend(store)
    assert backend.addKnowledgeMethod("自己的檢查", "找出打開之後沒有關掉的檔案", "open() 沒有搭配 with 或 close()", "") == ""
    method_id = knowledge.user_methods(tmp_path / "methods.yaml")[0]["id"]
    backend.setKnowledgeStatus(method_id, "adopted")
    rows = store.audit_rows(limit=10)
    actions = [row["action"] for row in rows]
    assert "knowledge_add" in actions and "knowledge_status" in actions
    assert {row["actionLabel"] for row in rows} >= {"新增檢測方法", "變更檢測方法的狀態"}

    def refuse(path, methods):
        raise PermissionError("denied")

    monkeypatch.setattr(knowledge, "save_user_methods", refuse)
    message = backend.addKnowledgeMethod("另一個檢查", "找出打開之後沒有關掉的連線", "connect() 沒有搭配 close()", "")
    assert "存不進去 methods.yaml" in message and "唯讀" in message
    assert len(store.audit_rows(limit=10)) == len(rows)
