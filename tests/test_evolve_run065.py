"""第 65 輪(BL-34 收尾):OWASP 對照表與工具名稱的英文(HTML 報告、可信度頁)。"""
from __future__ import annotations

import re

HAN = re.compile(r"[一-鿿]")


def test_owasp_matrix_in_english_matches_the_chinese_one():
    from codereview.trust import coverage

    for tools, mode in ((None, ""), ({"pip-audit": "ran", "ai": "ran"}, "full"), ({"ai": "skipped"}, "quick")):
        chinese = coverage.matrix(tools, mode)
        english = coverage.matrix(tools, mode, "en")
        assert [r["id"] for r in english] == [r["id"] for r in chinese]
        assert [r["level"] for r in english] == [r["level"] for r in chinese]
        assert [bool(r["note"]) for r in english] == [bool(r["note"]) for r in chinese]
        for row in english:
            assert not HAN.search(" ".join((row["name"], row["how"], row["gap"], row["note"], row["levelLabel"]))), row["id"]
    assert set(coverage.OWASP_EN) == {row["id"] for row in coverage.OWASP}


def test_every_tool_label_has_english():
    import codereview.scan  # noqa: F401 - 匯入時不會補上檢測時的名稱,這裡用表核對
    from codereview.analyzers.external import TOOL_LABELS
    from codereview.reports.export_labels import TOOL_EN

    chinese = [label for label in TOOL_LABELS.values() if HAN.search(label)]
    assert chinese and all(label in TOOL_EN for label in chinese), [x for x in chinese if x not in TOOL_EN]
    assert not any(HAN.search(v) for v in TOOL_EN.values())


def test_report_owasp_table_and_tools_in_english(store, tmp_path):
    from codereview.reports.html import build_report_context, render_report
    from codereview.scan import ScanOptions, run_scan

    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    scan_id = run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False)).scan_id
    html = render_report(build_report_context(store, scan_id, "en"), language="en")
    table = html[html.index("<th>OWASP Top 10</th>"):]
    table = table[:table.index("</table>")]
    assert "Broken access control" in table and not HAN.search(table)
    skipped = re.search(r"<h2>Checks that did not run</h2>\s*<p>(.*?)<small>", html, re.DOTALL)
    assert skipped and not HAN.search(skipped.group(1)), skipped and skipped.group(1)


def test_trust_page_owasp_follows_the_language(store, tmp_path):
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
    assert backend.property("owaspCoverage")[0]["name"] == "權限控管失效"
    backend.setLanguage("en")
    assert backend.property("owaspCoverage")[0]["name"] == "Broken access control"
