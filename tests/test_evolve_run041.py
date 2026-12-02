"""第 41 輪:規則引擎前段拆出來(自我檢查、外部工具、逐檔檢查的計畫、程式碼衛生、全專案的結構檢查)。"""
from __future__ import annotations

from pathlib import Path


class _File:
    def __init__(self, path: str, language: str):
        self.path, self.language = path, language


class _Parsed:
    def __init__(self, module: str):
        self.module = module


def test_plan_file_checks_lists_every_check_per_file():
    from codereview.scan import _plan_file_checks

    files = [_File("a.py", "python"), _File("b.js", "javascript"), _File("c.qml", "qml")]
    plans = _plan_file_checks([files[0]], files, {"Dockerfile": "docker"}, {"a.py": _Parsed("a")})
    assert set(plans) == {"a.py", "b.js", "c.qml", "Dockerfile"}
    assert len(plans["a.py"]) == 7 + 4                    # 七項 Python 檢查,加上金鑰、注入、危險寫法、不安全的預設值(第 3 代)
    assert len(plans["b.js"]) == 5 + 1 and len(plans["c.qml"]) == 3 and len(plans["Dockerfile"]) == 1   # 第 19 代加了 JS 的資料流


def test_hygiene_per_file_finds_conflict_markers_and_sql():
    from codereview.scan import _hygiene_per_file

    sources = {"a.py": "x = 1\n<<<<<<< HEAD\ny = 2\n=======\ny = 3\n>>>>>>> branch\n", "b.sql": "DROP TABLE users;\n"}
    rules = {f.rule_id for f in _hygiene_per_file([_File("a.py", "python"), _File("b.sql", "sql")], sources)}
    assert "HYG001" in rules


def test_other_text_reads_non_python_and_build_files(tmp_path: Path):
    from codereview.scan import _other_text

    (tmp_path / "Makefile").write_text("run:\n\tpython -m app.main\n", encoding="utf-8")
    text = _other_text(tmp_path, {"a.py": "def main(): pass\n", "ui.qml": "Backend.main()\n"})
    assert "Backend.main()" in text and "python -m app.main" in text and "def main" not in text


def test_self_check_reports_through_the_reporter():
    from codereview.scan import _Reporter, _self_check

    events = []
    result = _self_check(_Reporter(events.append, {}))
    assert result["total"] > 0 and events and events[-1]["type"] == "note"
