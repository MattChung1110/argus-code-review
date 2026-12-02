"""第 36 輪:建議的修補只產生 diff,不套用(D7)。"""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "p"
    project.mkdir()
    (project / "a.py").write_text("import os\nimport sys\n\n\ndef f(x):\n    if x == None:\n        return 1\n    return sys.argv\n",
                                  encoding="utf-8")
    return project


def test_suggest_fix_returns_a_diff_and_never_writes(tmp_path):
    from codereview.analyzers.ruff_adapter import suggest_fix

    project = _project(tmp_path)
    before = hashlib.sha256((project / "a.py").read_bytes()).hexdigest()
    diff = suggest_fix(project, "a.py", "F401")
    assert diff.startswith("--- a.py") and "-import os" in diff and "Would fix" not in diff
    assert suggest_fix(project, "a.py", "E711") == ""          # 只有不安全的修補:不給
    assert suggest_fix(project, "../a.py", "F401") == "" and suggest_fix(project, str(project / "a.py"), "F401") == ""
    assert hashlib.sha256((project / "a.py").read_bytes()).hexdigest() == before
    assert not (project / ".ruff_cache").exists()


def test_backend_suggests_in_the_background_for_ruff_findings(store, tmp_path):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    project = _project(tmp_path)
    backend = Backend(store)
    backend._project_path = str(project)
    backend._selected = {"fingerprint": "fp1", "source": "ruff", "filePath": "a.py", "ruleId": "F401"}
    assert backend.property("fixDiff")["asked"] is False
    backend.suggestFix()
    end = time.monotonic() + 30
    while backend.property("fixDiff").get("loading", True) and time.monotonic() < end:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    result = backend.property("fixDiff")
    assert result["asked"] and "-import os" in result["diff"] and result["note"] == ""
    backend._selected = {"fingerprint": "fp2", "source": "bandit", "filePath": "a.py", "ruleId": "B101"}
    backend.suggestFix()                                       # 不是 Ruff 的問題:不算
    assert backend.property("fixDiff")["asked"] is False


def test_detail_offers_the_suggestion_only_for_ruff():
    detail = (ROOT / "ui" / "CodeReviewContent" / "FindingDetail.qml").read_text(encoding="utf-8")
    assert 'detail.f.source === "ruff"' in detail and "Backend.suggestFix()" in detail and "Backend.copyFixDiff()" in detail
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "property var fixDiff" in mock and "function suggestFix()" in mock
