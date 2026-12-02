"""第 59 輪:Markdown 摘要(貼到 PR、聊天室、CI 的工作摘要)。命令列 --markdown/--lang,畫面上的「複製摘要」。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _info(**extra):
    base = {"id": 7, "root_path": "C:/work/shop", "mode": "quick", "health_score": 71.5,
            "diff": {"summary": {"new": 2, "persisting": 5, "reappeared": 1, "fixed": 3}},
            "extra": {"gate": {"result": "fail", "reasons": [{"level": "fail", "text": "有 2 個嚴重問題。"},
                                                              {"level": "info", "text": "只看這行就好"}]},
                      "tools": {"ruff": "ran", "semgrep": "failed"}, "lostChecks": ["AI 審查"]}}
    base.update(extra)
    return base


def _row(severity, title, line, status="persisting", verified=True, mark=""):
    return {"severity": severity, "title": title, "file_path": "shop/api.py", "line_start": line, "status": status,
            "verified": verified, "mark": mark}


ROWS = [_row("low", "測試 test_a 沒有任何檢查", 30), _row("critical", "外部輸入未經處理就當成系統指令執行", 12, "new"),
        _row("critical", "寫死在程式裡的密碼或金鑰", 3), _row("high", "x|y", 8, verified=False),
        _row("medium", "函式 f 太長(120 行)", 40, mark="accepted_risk")]


def test_summary_in_traditional_chinese():
    from codereview.reports.summary_md import markdown_summary

    text = markdown_summary(_info(), ROWS)
    assert text.startswith("## Argus 檢測摘要:shop")
    assert "品質門檻:**未通過**" in text and "  - 有 2 個嚴重問題。" in text and "只看這行就好" not in text
    assert "新增 2、還沒處理 5、復發 1、已修好 3" in text
    assert "| 嚴重 | 2 |" in text and "| 低 | 1 |" in text and "| 高 | 0 |" in text
    assert "另有 1 個待確認(不計入分數)、1 個已標記" in text
    lines = [line for line in text.splitlines() if line.startswith("- **")]
    assert lines[0] == "- **嚴重** (新) `shop/api.py:12` 外部輸入未經處理就當成系統指令執行"    # 新的排前面
    assert lines[1] == "- **嚴重** `shop/api.py:3` 寫死在程式裡的密碼或金鑰" and len(lines) == 3   # 再依嚴重度
    assert "semgrep" in text and "AI 審查" in text


def test_summary_in_english_and_simplified():
    from codereview.reports.summary_md import markdown_summary

    english = markdown_summary(_info(), ROWS, "en")
    assert "Quality gate: **Failed**" in english and "  - 2 critical finding(s)." in english
    assert "2 new, 5 still open, 1 reappeared, 3 fixed" in english
    assert "External input runs as a system command without checks" in english and "Mode: quick" in english
    simplified = markdown_summary(_info(), ROWS, "zh_CN")
    assert "检测摘要" in simplified and "門檻" not in simplified and "檢測" not in simplified


def test_first_scan_empty_and_table_safe_text():
    from codereview.reports.summary_md import TOP, markdown_summary

    first = markdown_summary(_info(diff={}), [])
    assert "這是第一次檢測" in first and "沒有還沒處理的問題。" in first
    many = [_row("low", f"title {i}|pipe", i) for i in range(TOP + 4)]
    text = markdown_summary(_info(), many)
    assert "另外還有 4 個" in text and "title 0\\|pipe" in text


def test_cli_appends_markdown_outside_the_project(tmp_path, monkeypatch):
    from codereview import cli

    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    summary = tmp_path / "ci" / "summary.md"
    summary.parent.mkdir()
    summary.write_text("前一個步驟寫的\n", encoding="utf-8")
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    code = cli.main(["scan", str(project), "--mode", "quick", "--db", str(tmp_path / "db.sqlite"),
                     "--markdown", str(summary), "--lang", "en"])
    text = summary.read_text(encoding="utf-8")
    assert code == 0 and text.startswith("前一個步驟寫的\n## Argus scan summary: proj")


def test_copy_summary_in_the_app(store, tmp_path):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    backend.copyMarkdownSummary()
    assert QGuiApplication.clipboard().text().startswith("## Argus 檢測摘要:proj")
    assert backend.property("notice").startswith("已複製 Markdown 摘要")
    assert [r for r in store.audit_rows() if r["action"] == "export" and "markdown" in str(r)]
    header = (ROOT / "ui" / "CodeReviewContent" / "ProjectHeader.qml").read_text(encoding="utf-8")
    palette = (ROOT / "ui" / "CodeReviewContent" / "CommandPalette.qml").read_text(encoding="utf-8")
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "Backend.copyMarkdownSummary()" in header and "Backend.copyMarkdownSummary()" in palette
    assert "function copyMarkdownSummary()" in mock


def test_no_function_anywhere_is_over_complexity_20():
    """第 52 輪起整個程式沒有複雜度超過 20 的函式;第 59 輪的新函式一度到 36 才發現,所以這裡一直擋著。"""
    import json
    import subprocess
    import sys

    import pytest

    pytest.importorskip("radon")
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", str(ROOT / "src" / "codereview")],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    over = [(path, item["name"], item["complexity"]) for path, items in json.loads(done.stdout).items()
            for item in items if isinstance(item, dict) and item.get("complexity", 0) > 20]
    assert not over, over
