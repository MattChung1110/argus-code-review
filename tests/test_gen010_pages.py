"""第 10 代第 4 輪:補測試(依頁面:檢測台的開始前檢查、可信度頁的設定與 SBOM、修改流程的延伸指示與回報)。"""
from __future__ import annotations

import pytest


@pytest.fixture
def opened(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                 encoding="utf-8")
    (root / "requirements.txt").write_text("requests==2.31.0\nflask\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_launch_checks_per_mode(opened, monkeypatch):
    from codereview import memory
    from codereview.desktop import backend as module

    backend, _root = opened
    quick = backend.launchChecks("quick")
    assert any(r["level"] == "ok" and "不用 AI" in r["text"] for r in quick)
    backend._settings.values["provider"] = "none"
    assert any("沒有設定 AI" in r["text"] for r in backend.launchChecks("standard"))
    backend._settings.values.update(provider="claude", ai_policy="")
    monkeypatch.setattr(module, "claude_credentials_found", lambda: False)
    assert any(r["level"] == "error" and "金鑰還沒設定" in r["text"] for r in backend.launchChecks("deep"))
    backend._settings.values.update(provider="ollama", ollama_model="qwen")
    assert any("Ollama(qwen)" in r["text"] for r in backend.launchChecks("standard"))
    monkeypatch.setattr(memory, "status", lambda: {"total": 8 * memory.GB, "available": memory.GB, "used": 0, "reserve": memory.GB})
    assert any(r["level"] != "ok" and "記憶體" in r["text"] for r in backend.launchChecks("quick"))


def test_trust_settings_and_sbom(opened, tmp_path):
    import json

    backend, root = opened
    backend.saveTrustSettings("high", "70", "", r"secrets/, vendor\lib、 ")
    settings = backend._store.project_settings(str(root))
    assert settings["ai_excludes"] == ["secrets", "vendor/lib"] and "已儲存" in backend._notice
    backend.saveTrustSettings("high", "70", "", r"secrets/, vendor\lib")
    assert "設定沒有變動" in backend._notice
    assert backend.write_sbom(str(root / "sbom.json")) is False and "不能存在" in backend._notice
    out = tmp_path / "sbom.json"
    assert backend.write_sbom(str(out)) and "2 個套件" in backend._notice
    assert json.loads(out.read_text(encoding="utf-8"))["bomFormat"] == "CycloneDX"


def test_followup_and_bad_fix_report(opened, tmp_path):
    backend, _root = opened
    fingerprint = backend._rows[0]["fingerprint"]
    backend.setFollowup(fingerprint, "   ")
    backend.setFollowup(fingerprint, "這次只改參數的檢查,不要動呼叫的地方。")
    entries = backend._store.fix_entries(backend._project_path)
    assert any(e["role"] == "followup" and "參數的檢查" in e["text"] for e in entries)
    assert "已存延伸指示" in backend._notice
    report = backend.load_fix_report(str(tmp_path / "missing.md"))
    assert report["problems"] and "讀不到檔案" in report["problems"][0]
    (tmp_path / "wrong.md").write_text("<!-- argus-batch: 不是這裡的 -->\n# 回報\n", encoding="utf-8")
    report = backend.load_fix_report(str(tmp_path / "wrong.md"))
    assert report["items"] == [] and report["problems"]


def test_scan_runs_and_purpose(opened):
    backend, root = opened
    run_id = backend._store.start_run(str(root), mode="standard", scope="modules", modules=["api", "core"], skip_clean=True)
    backend._store.finish_run(run_id, "failed", error="壞掉")
    backend._runs_rev = getattr(backend, "_runs_rev", 0) + 1
    runs = backend.scanRuns
    assert runs[0]["scopeText"] == "按模組:2 個,略過沒問題的檔案" and runs[0]["moduleText"] == "api、core"
    backend._mode, backend._scan_purpose, backend._purpose_waiting = "standard", "verify", 3
    backend._scan_plan = {"reused": 900, "fresh": 120}
    view = backend._purpose_view()
    assert view["scope"] == "確認修改" and "有 3 個問題說已修正" in view["lines"][0]
    assert any("只重新審查改過的檔案,共 120 行" in line for line in view["lines"])
    backend._scan_plan = {"fresh": 50, "reason": "第一次"}
    assert any("50 行(第一次)" in line for line in backend._purpose_view()["lines"])
    backend._mode, backend._scan_purpose = "quick", "full"
    assert "這種方式不使用 AI。" in backend._purpose_view()["lines"]


def test_third_party_list_loads_in_background(opened):
    import time

    from PySide6.QtCore import QCoreApplication

    backend, _root = opened
    first = backend.thirdParty
    deadline = time.monotonic() + 30
    while backend.thirdParty.get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert "rows" in first and backend.thirdParty["rows"] and not backend.thirdParty["loading"]
