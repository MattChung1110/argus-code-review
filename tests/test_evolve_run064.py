"""第 64 輪(BL-34):PDF 摘要跟著介面語言;繁體中文和原本一字不差。"""
from __future__ import annotations

import re

import pytest

HAN = re.compile(r"[一-鿿]")


@pytest.fixture
def scanned(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    project = tmp_path / "proj"
    project.mkdir()
    body = "import subprocess\n\n\ndef run(cmd, a):\n    subprocess.call(cmd, shell=True)\n"
    body += "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25)) + "    return 0\n"
    (project / "app.py").write_text(body, encoding="utf-8")
    return run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False)).scan_id


def test_pdf_summary_in_three_languages(store, scanned):
    from codereview.reports.exports import summary_html

    original = summary_html(store, scanned)
    assert original == summary_html(store, scanned, "zh_TW") and original.startswith("<h1>程式碼檢測摘要</h1>")
    english = summary_html(store, scanned, "en")
    assert english.startswith("<h1>Code review summary</h1>")
    assert "<tr><th>Severity</th><th>Finding</th><th>Location</th></tr>" in english
    assert "Function run is too complex (" in english
    structural = re.sub(r"<p>[^<]*<br>", "", english)            # 專案路徑是資料,不算
    assert not HAN.search(structural.replace(store.scan_info(scanned)["root_path"], "")), HAN.findall(structural)[:5]
    simplified = summary_html(store, scanned, "zh_CN")
    assert simplified.startswith("<h1>代码检测摘要</h1>") and "檢測" not in simplified


def test_pdf_writer_takes_the_language(store, scanned, tmp_path):
    import os

    from PySide6.QtGui import QGuiApplication

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    QGuiApplication.instance() or QGuiApplication([])
    from codereview.reports.exports import write_pdf

    target = tmp_path / "summary.pdf"
    write_pdf(store, scanned, target, language="en")
    assert target.read_bytes().startswith(b"%PDF") and target.stat().st_size > 1000


def test_grade_titles_have_english():
    from codereview.findings.scoring import GRADES
    from codereview.reports.export_labels import EN

    assert all(g["title"] in EN and not HAN.search(EN[g["title"]]) for g in GRADES)
