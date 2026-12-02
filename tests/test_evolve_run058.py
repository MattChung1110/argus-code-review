"""第 58 輪(BL-22):規則產生的問題說明、風險、建議跟著介面語言(最常出現的規則)。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HAN = re.compile(r"[一-鿿]")


def test_every_paragraph_template_really_exists_in_the_code(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))      # 測試結束後還原,不影響其他測試
    import notice_templates

    from codereview.desktop.paragraphs_en import PARAGRAPHS

    source = notice_templates.source_templates()
    assert not [t for t in PARAGRAPHS if t not in source]
    for template, english in PARAGRAPHS.items():
        assert {int(i) for i in re.findall(r"\{(\d)\}", english)} == set(range(template.count("{}"))), template
        assert not HAN.search(english), template


def test_paragraphs_are_translated_one_by_one():
    from codereview.desktop.sentences import finding_text

    assert finding_text("parse 的循環複雜度為 14。", "en") == "parse has a cyclomatic complexity of 14."
    extra = "parse 的循環複雜度為 14。\n反方審查認為這可能不是問題:都是平鋪的檢查。"
    english = finding_text(extra, "en").split("\n")
    assert english[0] == "parse has a cyclomatic complexity of 14." and english[1].startswith("反方審查")   # 意見照原文
    assert finding_text("加上對回傳值或狀態的檢查。", "zh_CN") == "加上对回传值或状态的检查。"
    assert finding_text("加上對回傳值或狀態的檢查。", "zh_TW") == "加上對回傳值或狀態的檢查。"


def test_real_scan_paragraphs_come_out_in_english(tmp_path, store):
    from codereview.desktop.sentences import finding_text
    from codereview.scan import ScanOptions, run_scan

    body = "import time\n\n\ndef f(a, b, c, d, e, f2, g, h):\n    t = time.time()\n"
    body += "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25))
    body += "    return time.time() - t\n\n\ndef test_nothing():\n    x = 1\n"
    (tmp_path / "test_app.py").write_text(body, encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    rules = {f.rule_id for f in result.findings}
    assert {"CPLX002", "LGC007", "TST001"} <= rules, rules
    for f in result.findings:
        if f.rule_id in ("CPLX002", "LGC007", "TST001"):
            for text in (f.message, f.risk, f.suggestion):
                assert not HAN.search(finding_text(text, "en")), (f.rule_id, text)


def test_detail_follows_the_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    body = "def f(a):\n" + "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25)) + "    return 0\n"
    (project / "a.py").write_text(body, encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    backend.setLanguage("en")
    rows = backend._findings._visible
    backend.selectFinding(next(i for i, r in enumerate(rows) if r["ruleId"] == "CPLX002"))
    detail = backend.property("selected")
    assert detail["message"].startswith("f has a cyclomatic complexity of")
    assert detail["risk"].startswith("A function with this many branches")
    assert detail["suggestion"].startswith("Split the cases")
