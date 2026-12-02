"""第 61 輪(BL-33):門檻規則的說明、沒有 AI 時的主管摘要也跟著介面語言。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAN = re.compile(r"[一-鿿]")


def test_every_gate_policy_comes_out_in_english():
    """門檻規則的說明是分段組出來的:每一種設定都組一次,英文裡不能留中文。"""
    from codereview.desktop.sentences import by_sentence
    from codereview.findings import gate

    for fail_on in gate.FAIL_ON_LABELS:
        for min_score in (0, 65.5):
            for tiers in ("all", "solid"):
                text = gate.describe({"fail_on": fail_on, "min_score": min_score, "tiers": tiers})
                english = by_sentence(text, "en", "POLICY", "POLICY_PARTS")
                assert not HAN.search(english), (text, english)
    extra = gate.describe({}) + "另有 3 個「需要人看」的問題沒有計入分數與門檻。"
    assert by_sentence(extra, "en", "POLICY", "POLICY_PARTS").endswith(
        "Another 3 finding(s) that need a human look were not counted in the score or the gate.")


def test_fallback_summary_sentences_and_priorities(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))       # 測試結束自動還原
    import notice_templates

    from codereview.ai.extras import fallback_summary
    from codereview.desktop.paragraphs_en import PARAGRAPHS
    from codereview.desktop.sentences import by_sentence, priority_line

    source = notice_templates.source_templates()
    assert not [t for t in PARAGRAPHS if t not in source]
    facts = {"health": 71.0, "total": 12, "counts": {"critical": 1, "high": 2, "medium": 3, "low": 6},
             "gate": {"reasons": [{"text": "有 1 個嚴重問題。"}]}, "cycles": 2, "tainted": 1,
             "top": [{"file": "shop/api.py", "title": "外部輸入未經處理就當成系統指令執行", "severity": "嚴重"}],
             "diff": {"new": 1, "fixed": 2, "reappeared": 0, "persisting": 9}}
    summary = fallback_summary(facts)
    english = by_sentence(summary["summary"], "en")
    assert not HAN.search(english) and english.startswith("Health score 71, with 12 open finding(s)")
    assert by_sentence(summary["diff_note"], "en") == "Since last time: 1 new, 2 fixed, 0 reappeared, 9 still open."
    assert priority_line(summary["priorities"][0], "en") == \
        "shop/api.py: External input runs as a system command without checks (critical)"
    assert by_sentence(summary["summary"], "zh_CN").startswith("健康分数")
    assert by_sentence(summary["summary"], "zh_TW") == summary["summary"]


def test_overview_and_policy_follow_the_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                    encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    original = backend.property("summary")["summary"]
    assert original.startswith("健康分數") and not backend.property("summary")["by_ai"]
    backend.setLanguage("en")
    assert backend.property("summary")["summary"].startswith("Health score ")
    assert backend.property("gatePolicy")["text"].startswith("Fails when: ")
    assert backend.property("gate")["policyText"].startswith("Fails when: ")
    backend.setLanguage("zh_TW")
    assert backend.property("summary")["summary"] == original
    assert backend.property("gatePolicy")["text"].startswith("失敗條件:")
