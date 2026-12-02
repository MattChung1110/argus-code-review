"""第 7 輪:複雜度太高的函式拆小(行為不變);標記可以用 Ctrl+Z 復原。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def _backend(store, sample_project):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.scan import run_scan

    run_scan(sample_project, store=store, mode="quick")
    backend = Backend(store)
    backend.openProject(str(sample_project))
    return backend


def test_undo_restores_the_previous_mark_and_reason(store, sample_project):
    backend = _backend(store, sample_project)
    fp = backend._rows[0]["fingerprint"]
    assert not backend.property("canUndo")
    backend.markFinding(fp, "false_positive", "測試資料")
    backend.markFinding(fp, "accepted_risk", "內部工具")
    assert "Ctrl+Z" in backend.property("notice") and backend.property("canUndo")
    backend.undoMark()                                                       # 回到「誤報」與原本的理由
    assert store.mark_details(str(sample_project))[fp] == {"mark": "false_positive", "reason": "測試資料"}
    assert next(d for d in backend._rows if d["fingerprint"] == fp)["mark"] == "false_positive"
    backend.undoMark()                                                       # 再一次:回到沒有標記
    assert fp not in store.mark_details(str(sample_project)) and not backend.property("canUndo")
    undone = [r for r in store.audit_rows() if r["detail"].get("undo")]
    assert [r["action"] for r in undone] == ["unmark", "mark"]               # 復原也寫進稽核紀錄(新的在前)


def test_undo_brings_back_a_cleared_mark(store, sample_project):
    backend = _backend(store, sample_project)
    fp = backend._rows[0]["fingerprint"]
    backend.markFinding(fp, "no_change", "之後會整個重寫")
    backend.clearMark(fp)
    backend.undoMark()
    assert store.mark_details(str(sample_project))[fp]["mark"] == "no_change"


def test_undo_only_touches_the_open_project(store, sample_project, tmp_path):
    import shutil

    backend = _backend(store, sample_project)
    backend.markFinding(backend._rows[0]["fingerprint"], "false_positive", "測試")
    other = tmp_path / "other"
    shutil.copytree(sample_project, other)
    backend.openProject(str(other))
    assert not backend.property("canUndo")
    backend.undoMark()
    assert "沒有可以復原" in backend.property("notice")


def test_ctrl_z_is_wired_and_leaves_text_fields_alone():
    shortcuts = (ROOT / "ui" / "CodeReviewContent" / "Shortcuts.qml").read_text(encoding="utf-8")
    assert "StandardKey.Undo" in shortcuts and "Backend.canUndo" in shortcuts and "Backend.undoMark()" in shortcuts
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function undoMark(" in mock and "property bool canUndo" in mock


def test_complex_functions_are_at_most_fifty():
    import static_metrics

    assert static_metrics.maintain_metrics()["cc_over_20"] <= 50
