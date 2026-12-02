"""第 66 輪(BL-35):可信度頁的 CWE Top 25 對照表與「每種檢測方式抓得到什麼」的英文。"""
from __future__ import annotations

import re

HAN = re.compile(r"[一-鿿]")


def test_english_tables_line_up_with_the_chinese_ones():
    from codereview.trust import coverage, coverage_en

    assert set(coverage_en.CWE_EN) == {row[0] for row in coverage.CWE_TOP25}
    assert len(coverage_en.CAPABILITIES_EN) == len(coverage.CAPABILITIES)
    for name, how, gap in coverage_en.CWE_EN.values():
        assert not HAN.search(name + how + gap)
    for name, miss in coverage_en.CAPABILITIES_EN:
        assert not HAN.search(name + miss)
    assert set(coverage_en.SKIPPED_EN) == set(coverage.SKIPPED_TEXT)


def test_cwe_matrix_in_english():
    from codereview.trust.coverage import cwe_matrix

    findings = [{"cwe": "CWE-89", "verified": True, "mark": ""}, {"cwe": "CWE-89", "verified": True, "mark": ""},
                {"cwe": "CWE-22", "verified": True, "mark": "false_positive"}]
    chinese, english = cwe_matrix(findings), cwe_matrix(findings, "en")
    assert [r["id"] for r in english] == [r["id"] for r in chinese]
    sql = next(r for r in english if r["id"] == "CWE-89")
    assert sql["name"] == "SQL injection" and sql["found"] == 2 and sql["note"] == "Found 2 this time."
    assert next(r for r in english if r["id"] == "CWE-22")["note"] == ""
    assert not any(HAN.search(r["name"] + r["how"] + r["gap"] + r["levelLabel"] + r["note"]) for r in english)


def test_by_mode_in_english_keeps_the_same_facts():
    from codereview.trust.coverage import by_mode

    tools = {"taint": "ran", "secrets": "ran", "ruff": "ran", "logic": "ran", "ai": "skipped", "tests": "skipped"}
    findings = [{"source": "taint", "rule_id": "TAINT-CMD", "verified": True, "mark": "", "message": ""},
                {"source": "bandit", "rule_id": "B105", "verified": True, "mark": "", "message": ""}]
    for mode in ("quick", "standard", "full"):
        chinese, english = by_mode(mode, tools, findings), by_mode(mode, tools, findings, language="en")
        assert [(r["did"], r["caught"], r["since"]) for r in english["rows"]] == \
               [(r["did"], r["caught"], r["since"]) for r in chinese["rows"]]
        for row in english["rows"]:
            assert not HAN.search(row["name"] + row["miss"] + row["text"]), row
    quick = by_mode("quick", tools, findings, language="en")["rows"]
    assert quick[1]["text"] == "Found 1" and quick[9]["text"] == "This scan mode does not include this"


def test_trust_page_tables_follow_the_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("x = 1\n", encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    assert HAN.search(backend.property("cweCoverage")[0]["name"])
    backend.setLanguage("en")
    assert backend.property("cweCoverage")[0]["name"] == "Cross-site scripting (XSS)"
    assert not HAN.search(backend.property("modeCoverage")["rows"][0]["name"])
