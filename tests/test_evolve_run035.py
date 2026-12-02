"""第 35 輪:檢測台範圍選取的復原(X3)。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_scope_selection_can_be_undone_step_by_step(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._project_path = str(tmp_path)
    assert backend.property("canUndoScope") is False
    backend.toggleScanFile("a.py")
    backend.addScanFiles(["b.py", "c.py"])
    backend.toggleScanModule("pkg")
    backend.clearScanSelection()
    scope = backend._scope_state()
    assert scope["files"] == [] and scope["modules"] == [] and backend.property("canUndoScope") is True
    backend.undoScopeSelection()
    assert scope["files"] == ["a.py", "b.py", "c.py"] and scope["modules"] == ["pkg"]
    backend.undoScopeSelection()
    assert scope["modules"] == []
    backend.undoScopeSelection()
    assert scope["files"] == ["a.py"]
    backend.undoScopeSelection()
    assert scope["files"] == [] and backend.property("canUndoScope") is False


def test_undo_history_is_per_project_and_bounded(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._project_path = str(tmp_path / "one")
    for i in range(60):
        backend.toggleScanFile(f"f{i}.py")
    assert len(backend._scope_undo) == 50
    backend._project_path = str(tmp_path / "two")
    assert backend.property("canUndoScope") is False


def test_ctrl_z_undoes_scope_on_the_scan_desk():
    keys = (ROOT / "ui" / "CodeReviewContent" / "Shortcuts.qml").read_text(encoding="utf-8")
    assert 'Backend.page === "launch" && Backend.canUndoScope' in keys and "Backend.undoScopeSelection()" in keys
    assert "function undoScopeSelection()" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
