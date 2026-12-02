"""第 63 輪(BL-34 後半):HTML 報告跟著介面語言。English 用英文樣板,简体中文整份轉換,繁體中文不變。"""
from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = ROOT / "src" / "codereview" / "reports" / "templates"
HAN = re.compile(r"[一-鿿]")


def _tags(text: str) -> Counter:
    """樣板裡的 Jinja 結構:每個 {{ }} 用到的變數與 {% %} 的種類(不管順序與裡面的字串)。"""
    expressions = re.findall(r"{{(.*?)}}", text, re.DOTALL) + re.findall(r"{%(.*?)%}", text, re.DOTALL)
    names = Counter()
    for expression in expressions:
        expression = re.sub(r"'[^']*'|\"[^\"]*\"", "''", expression)
        names.update(re.findall(r"[A-Za-z_][A-Za-z_0-9.]*", expression))
    return names


def test_english_template_has_the_same_structure():
    chinese = (TEMPLATES / "report.html.jinja").read_text(encoding="utf-8")
    english = (TEMPLATES / "report.en.html.jinja").read_text(encoding="utf-8")
    assert _tags(chinese) == _tags(english)
    static = re.sub(r"{{.*?}}|{%.*?%}", "", english, flags=re.DOTALL)
    assert not HAN.search(static), HAN.findall(static)[:10]


@pytest.fixture
def scanned(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    project = tmp_path / "proj"
    project.mkdir()
    body = "import subprocess\n\n\ndef run(cmd, a):\n    subprocess.call(cmd, shell=True)\n"
    body += "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25)) + "    return 0\n"
    (project / "app.py").write_text(body, encoding="utf-8")
    return run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False)).scan_id


def test_reports_in_three_languages(store, scanned):
    from codereview.reports.html import build_report_context, render_report

    original = render_report(build_report_context(store, scanned))
    assert original == render_report(build_report_context(store, scanned, "zh_TW"), language="zh_TW")
    assert "<h1>程式碼檢測報告</h1>" in original

    english = render_report(build_report_context(store, scanned, "en"), language="en")
    assert '<html lang="en">' in english and "<h1>Code review report</h1>" in english
    headings = re.findall(r"<h2>(.*?)</h2>|<th>(.*?)</th>", english)
    assert not [h for pair in headings for h in pair if HAN.search(h)]
    assert "Function run is too complex (" in english and "函式 run 複雜度過高" not in english

    simplified = render_report(build_report_context(store, scanned, "zh_CN"), language="zh_CN")
    assert 'lang="zh-Hans"' in simplified and "代码检测报告" in simplified and "檢測" not in simplified


def test_cli_report_follows_lang(tmp_path, monkeypatch):
    from codereview import cli

    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    out = tmp_path / "out" / "report.html"
    assert cli.main(["scan", str(project), "--mode", "quick", "--db", str(tmp_path / "db.sqlite"),
                     "--out", str(out), "--lang", "en"]) == 0
    assert "<h1>Code review report</h1>" in out.read_text(encoding="utf-8")
