"""第 8 代第 2 輪:補測試(後端的 AI 流程,用假的 AI;不連網、不花錢)。"""
from __future__ import annotations

import time

import pytest


def _wait(until, timeout=30):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert until()


@pytest.fixture
def scanned(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    for folder in ("api", "core"):
        (root / folder).mkdir(parents=True)
        (root / folder / "__init__.py").write_text("", encoding="utf-8")
    (root / "api" / "views.py").write_text("from core.db import find\n\n\ndef show(x):\n    return find(x)\n", encoding="utf-8")
    (root / "core" / "db.py").write_text("def find(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    return root


def test_modules_ranked_by_a_fake_ai(store, scanned):
    from codereview.ai.providers import FakeProvider
    from codereview.desktop.backend import Backend

    fake = FakeProvider(lambda user: {"ranking": [{"module": "core", "reason": "有 eval"}, {"module": "不存在", "reason": "x"},
                                                  {"module": "core", "reason": "重複"}]})
    backend = Backend(store, provider_factory=lambda: fake)
    backend.openProject(str(scanned))
    backend._settings.values["provider"] = "none"
    backend.suggestModulesWithAi()
    assert "還沒有設定 AI" in backend._rank["error"] and not fake.calls
    backend._settings.values["provider"] = "claude"                     # 只在記憶體裡改;實際用的是假的 AI
    backend.suggestModulesWithAi()
    _wait(lambda: backend._rank_worker is None and not backend._rank["busy"])
    assert backend._rank["order"] == ["core"] and fake.calls and "eval(" not in fake.calls[0]   # 只送統計,不送程式碼


def test_module_ranking_failure_is_reported(store, scanned):
    from codereview.ai.providers import FakeProvider
    from codereview.desktop.backend import Backend

    def broken(user):
        raise RuntimeError("連不上")

    backend = Backend(store, provider_factory=lambda: FakeProvider(broken))
    backend.openProject(str(scanned))
    backend._settings.values["provider"] = "claude"
    backend.suggestModulesWithAi()
    _wait(lambda: backend._rank_worker is None and not backend._rank["busy"])
    assert backend._rank["error"] and backend._rank["order"] == []


def test_ai_connection_and_update_checks_use_the_maintenance_helpers(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import maintenance
    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    monkeypatch.setattr(maintenance, "test_ai", lambda provider, model, host: {"ok": True, "text": f"{provider} 可以用"})
    monkeypatch.setattr(maintenance, "check_update", lambda url, build: {"state": "latest", "text": "已經是最新版"})
    backend = Backend(store)
    backend._settings.values["provider"] = "ollama"
    backend.testAiConnection()
    assert backend.aiTest["state"] in ("checking", "done")
    _wait(lambda: backend.aiTest.get("state") == "done")
    assert backend.aiTest["ok"] is True and "ollama" in backend.aiTest["text"]
    backend.checkUpdate("  https://example.invalid/argus/latest.json ")
    _wait(lambda: backend.updateInfo.get("state") == "latest")
    assert backend._settings.values["update_url"] == "https://example.invalid/argus/latest.json"
    monkeypatch.setattr(maintenance, "test_ai", lambda *a: "不是字典")
    backend.testAiConnection()
    _wait(lambda: backend.aiTest.get("state") == "done" and backend.aiTest.get("ok") is False)
