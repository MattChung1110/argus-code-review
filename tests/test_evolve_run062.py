"""第 62 輪(BL-34 前半):Excel 與 CSV 匯出跟著介面語言;繁體中文時和原本一模一樣。"""
from __future__ import annotations

import csv
import io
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
    result = run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    return result.scan_id


def _sheets(path):
    from openpyxl import load_workbook

    book = load_workbook(str(path))
    return {sheet.title: [[c.value for c in row] for row in sheet.iter_rows()] for sheet in book.worksheets}


def test_traditional_chinese_excel_is_unchanged(store, scanned, tmp_path):
    from codereview.reports import exports

    exports.write_xlsx(store, scanned, tmp_path / "a.xlsx")
    exports.write_xlsx(store, scanned, tmp_path / "b.xlsx", language="zh_TW")
    a, b = _sheets(tmp_path / "a.xlsx"), _sheets(tmp_path / "b.xlsx")
    assert a == b and list(a) == ["摘要", "問題清單"]
    assert a["問題清單"][0][:3] == ["嚴重度", "規則", "問題"]


def test_english_excel(store, scanned, tmp_path):
    from codereview.reports import exports

    exports.write_xlsx(store, scanned, tmp_path / "en.xlsx", language="en")
    sheets = _sheets(tmp_path / "en.xlsx")
    assert list(sheets) == ["Summary", "Findings"]
    summary = {row[0]: row[1] for row in sheets["Summary"]}
    assert "Health score" in summary and summary["Source left unchanged"] == "Yes"
    assert not HAN.search(str(summary["Quality gate"]))
    header, *rows = sheets["Findings"]
    assert header[:3] == ["Severity", "Rule", "Finding"] and header[-6:] == ["Suggestion", "CWE", "Review label", "Owner", "Days open", "Fix pack batch"]   # 第 3 代加上審查意見、第 9 代加上負責人
    by_rule = {row[1]: row for row in rows}
    assert by_rule["CPLX002"][0] in ("Critical", "High", "Medium", "Low")
    assert by_rule["CPLX002"][2].startswith("Function run is too complex (")
    assert not HAN.search("".join(cell or "" for cell in by_rule["CPLX002"][10:13]))      # 空白儲存格讀回是 None


def test_simplified_excel_and_csv(store, scanned, tmp_path):
    from codereview.desktop import insights
    from codereview.reports import exports

    exports.write_xlsx(store, scanned, tmp_path / "cn.xlsx", language="zh_CN")
    assert list(_sheets(tmp_path / "cn.xlsx")) == ["摘要", "问题清单"]
    rows = store.current_findings(scanned)
    original = list(csv.reader(io.StringIO(insights.findings_csv(rows))))
    assert original == list(csv.reader(io.StringIO(insights.findings_csv(rows, "zh_TW"))))
    english = list(csv.reader(io.StringIO(insights.findings_csv(rows, "en"))))
    assert english[0][:3] == ["Severity", "Rule", "Finding"] and len(english) == len(original)
    cplx = next(r for r in english if r[1] == "CPLX002")
    assert cplx[2].startswith("Function run is too complex (") and not HAN.search(cplx[10])
