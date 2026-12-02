"""第 25 代:實驗功能逐項轉正或移除。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
FULL = {"paths": [], "skipClean": False, "keepRelated": True, "kind": "full"}


def _backend(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    backend = Backend(store)
    backend.openProject(str(root))
    return backend


def test_history_secrets_is_a_project_setting_on_by_default(store, tmp_path):
    backend = _backend(store, tmp_path)
    assert backend.property("historySecrets") is True
    assert backend._scan_options(FULL).history_secrets is True
    backend.setHistorySecrets(False)
    assert backend.property("historySecrets") is False
    assert backend._store.project_settings(backend._project_path)["history_secrets"] is False
    assert backend._scan_options(FULL).history_secrets is False
    backend.setHistorySecrets(True)
    assert backend._history_secrets_on() is True


def test_history_secrets_without_a_project(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.setHistorySecrets(False)                     # 沒有打開專案:不做事、不出錯
    assert backend._history_secrets_on() is True


def test_project_settings_page_has_the_history_switch():
    page = (UI / "ProjectSettingsPage.qml").read_text(encoding="utf-8")
    start = page.index('objectName: "historySecrets"')
    assert "Backend.setHistorySecrets(checked)" in page[start:start + 400]
    mock = (ROOT / "ui/mock/CodeReviewBackend/Backend.qml").read_text(encoding="utf-8")
    assert "property bool historySecrets" in mock and "function setHistorySecrets" in mock


def test_promoted_features_are_no_longer_behind_the_switch():
    for name in ("OverviewPage.qml", "FindingDetail.qml", "FilterBar.qml", "WorkflowStrip.qml", "ProjectSettingsPage.qml"):
        assert "Backend.experiments" not in (UI / name).read_text(encoding="utf-8"), name
    backend = (ROOT / "src/codereview/desktop/backend.py").read_text(encoding="utf-8")
    assert "self.experiments and" not in backend and "=self.experiments" not in backend
    assert "bool(self.experiments)" not in backend


def test_catalog_no_longer_calls_history_secrets_an_experiment():
    from codereview.checks.catalog import CATALOG

    assert not any("實驗" in c.name for c in CATALOG)


def test_history_is_read_once_per_head(tmp_path, monkeypatch):
    from codereview.analyzers import history_secrets

    calls = []
    key = "AKIA" + "ABCDEFGHIJKLMNOP"                       # 假的 AWS 金鑰格式(測試用)

    def fake(cmd, cwd, timeout=0):
        calls.append(cmd[-1] if cmd[-1] != "." else "log")
        if "HEAD" in cmd:
            return "aaaa\n"
        if "--show-prefix" in cmd:
            return ""
        return f"\x1eabc1234\x1f2026-11-01\x1fA\n+++ b/app.py\n+KEY = \"{key}\"\n"

    monkeypatch.setattr(history_secrets, "run_tool", fake)
    history_secrets._CACHE.clear()
    (tmp_path / "app.py").write_text("KEY = os.environ['KEY']\n", encoding="utf-8")
    first = history_secrets.history_findings(tmp_path)
    logs = calls.count("log")
    second = history_secrets.history_findings(tmp_path)
    assert [f.rule_id for f in first] == ["SEC-HIST001"] and len(second) == 1
    assert calls.count("log") == logs == 1                         # 同一個 HEAD:git log -p 只跑一次
    (tmp_path / "app.py").write_text(f"KEY = \"{key}\"\n", encoding="utf-8")
    assert history_secrets.history_findings(tmp_path) == []         # 現在的檔案又有了:照樣重新比對,不重複報
    history_secrets._CACHE.clear()


def test_hotspots_with_tiny_scores_do_not_divide_by_zero():
    from codereview import gitinfo

    # 三個檔案各自只有一項最高:相乘之後每個分數都很小,四捨五入成 0.0
    files = [{"path": "complex.py", "loc": 100000, "complexity": 200, "churn": 1, "weighted": 1},
             {"path": "busy.py", "loc": 100000, "complexity": 1, "churn": 300, "weighted": 1},
             {"path": "dense.py", "loc": 1, "complexity": 1, "churn": 1, "weighted": 30}]
    rows = gitinfo.hotspots(files)
    assert rows and all(r["score"] == 0.0 for r in rows)                     # 舊的寫法在這裡除以 0
    assert all(r["ratio"] == 0.0 for r in rows)
