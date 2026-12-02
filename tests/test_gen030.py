"""第 30 代:剩下的誤報、修改建議的品質、速度與記憶體(不加新語言)。"""
from __future__ import annotations

import json
from pathlib import Path

ROOT_P = Path(Path.cwd().anchor) / "p"      # 絕對路徑:Windows 是 C:\p,macOS、Linux 是 /p

ROOT = Path(__file__).resolve().parents[1]


def _bandit(values):
    results = [{"test_id": rule, "issue_text": f"Possible hardcoded password: '{value}'", "issue_severity": "LOW",
                "issue_confidence": "MEDIUM", "filename": "C:/p/app.py", "line_number": i + 1, "issue_cwe": {"id": 259}}
               for i, (rule, value) in enumerate(values)]
    return json.dumps({"results": results})


def test_bandit_password_findings_that_are_not_passwords_are_dropped():
    from codereview.analyzers.bandit_adapter import parse_bandit

    values = [("B105", ""), ("B106", "密碼雜湊 不可查回"), ("B107", "bearer"), ("B105", "${DB_PASS}"), ("B105", "abc"),
              ("B105", "changeme"), ("B105", "S3cr3t-Prod-Pass"), ("B106", "hunter2hunter2")]
    found = parse_bandit(_bandit(values), Path("C:/p"))
    assert [(f.rule_id, f.line_start) for f in found] == [("B105", 7), ("B106", 8)]
    other = json.dumps({"results": [{"test_id": "B602", "issue_text": "subprocess call with shell=True", "issue_severity": "HIGH",
                                     "issue_confidence": "HIGH", "filename": "C:/p/a.py", "line_number": 3}]})
    assert [f.rule_id for f in parse_bandit(other, Path("C:/p"))] == ["B602"]


def test_cross_file_findings_say_where_to_fix():
    from codereview.dataflow import taint_cross

    route = 'import { show } from "./service";\nshow(req.query.id);\nimport { find } from "./repo";\nfind(req.query.n);\n'
    service = 'import { find } from "./repo";\nexport function show(id) { return find(id); }\n'
    repo = 'export function find(id) {\n  return db.query("SELECT * FROM t WHERE id = " + id);\n}\n'
    found = {f.line_start: f for f in taint_cross.findings([("route.js", route, "javascript"), ("service.js", service, "javascript"),
                                                             ("repo.js", repo, "javascript")])}
    assert found[2].suggestion.startswith("出事的地方在 repo.js 第 2 行:")          # 經過 service.js,改的地方是最裡面那一層
    assert found[4].suggestion.startswith("出事的地方在 repo.js 第 2 行:") and "參數化查詢" in found[4].suggestion


def test_python_cross_function_findings_say_where_to_fix():
    from codereview.dataflow.taint import analyze_python

    code = """import os
import sys


def run(cmd):
    os.system(cmd)


def main():
    run(sys.argv[1])
"""
    _flows, findings = analyze_python("tool.py", code, "tool")
    cmd = [f for f in findings if f.rule_id == "TAINT-CMD"]
    assert cmd and cmd[0].line_start == 10 and cmd[0].suggestion.startswith("出事的地方在第 6 行的 os.system():")


def test_fix_location_reads_the_other_file(tmp_path):
    from codereview.desktop.backend import fix_location

    (tmp_path / "repo.js").write_text("// a\nexport function find(id) {\n  return db.query('SELECT ' + id);\n}\n", encoding="utf-8")
    row = {"file_path": "route.js", "suggestion": "出事的地方在 repo.js 第 3 行:改用參數化查詢。"}
    found = fix_location(str(tmp_path), row)
    assert found["path"] == "repo.js" and found["line"] == 3 and "    3    return db.query" in found["code"]
    same = fix_location(str(tmp_path), {"file_path": "repo.js", "suggestion": "出事的地方在第 2 行的 os.system():…"})
    assert same["path"] == "repo.js" and same["line"] == 2
    assert fix_location(str(tmp_path), {"file_path": "a.js", "suggestion": "出事的地方在 ../secret.txt 第 1 行:"}) == {}
    assert fix_location(str(tmp_path), {"file_path": "a.js", "suggestion": "改用參數化查詢。"}) == {}


def test_fix_prompt_shows_where_it_breaks():
    from codereview.reports.fixprompt import fix_prompt

    finding = {"rule_id": "TAINT-SQL", "title": "外部輸入未經處理就組進 SQL", "severity": "high", "file_path": "route.js",
               "line_start": 2, "line_end": 2, "message": "m", "suggestion": "出事的地方在 repo.js 第 3 行:改用參數化查詢。",
               "snippet": "find(req.query.n);", "source": "taint-lite", "category": "security"}
    text = fix_prompt(finding, {"fixAt": {"path": "repo.js", "line": 3, "code": "    3    return db.query('SELECT ' + id);"}})
    assert "出事的地方:" in text and "repo.js" in text and "return db.query('SELECT ' + id);" in text


def test_relative_is_fast_and_still_correct(tmp_path):
    import time

    from codereview.analyzers.base import relative

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    assert relative(tmp_path, str(tmp_path / "src" / "a.py")) == "src/a.py"
    assert relative(tmp_path, "src/a.py") == "src/a.py"
    assert relative(tmp_path, str(tmp_path / "src" / ".." / "src" / "a.py")) == "src/a.py"
    names = [str(tmp_path / "src" / "a.py")] * 20000
    started = time.perf_counter()
    for name in names:
        relative(tmp_path, name)
    assert time.perf_counter() - started < 2.0                     # 原本 2 萬個要 5 秒左右


def test_numeric_sql_check_only_parses_flagged_files(monkeypatch):
    from codereview import scan
    from codereview.dataflow import taint
    from codereview.models import Finding, Severity, SourceFile

    parsed = []
    real = taint.numeric_sql_lines
    monkeypatch.setattr(taint, "numeric_sql_lines", lambda text: parsed.append(text) or real(text))
    code = "def f(i):\n    n = int(i)\n    cur.execute('SELECT * FROM t WHERE id = %d' % n)\n"
    sources = {"a.py": code, "b.py": "x = 1\n", "c.py": "y = 2\n"}
    files = [SourceFile(path=p, language="python", sha256="", loc=1) for p in sources]
    finding = Finding(rule_id="B608", source="bandit", category="security", severity=Severity.MEDIUM, title="B608",
                      message="", file_path="a.py", line_start=3, line_end=3)

    class _Report:
        notes = []

        def note(self, text):
            self.notes.append(text)

    findings = [finding]
    scan._drop_numeric_sql(findings, files, sources, _Report())
    assert parsed == [code] and findings == []


def test_import_aliases_still_find_nested_imports():
    import ast

    from codereview.dataflow.taint import _import_aliases

    code = """import subprocess as sp
from os import path as p


def f():
    import shlex as sh
    if True:
        from pickle import loads as ld
    try:
        import yaml
    except ImportError:
        from json import loads as jl
    else:
        import marshal as m2
    finally:
        import base64 as b6
    match x:
        case 1:
            import zlib as z
    lam = lambda: __import__("os")
"""
    aliases = _import_aliases(ast.parse(code))
    assert aliases == {"sp": "subprocess", "p": "os.path", "sh": "shlex", "ld": "pickle.loads", "yaml": "yaml",
                       "jl": "json.loads", "m2": "marshal", "b6": "base64", "z": "zlib"}


def test_fix_pack_carries_the_other_file_end_to_end(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "web"
    root.mkdir()
    (root / "route.js").write_text('import { find } from "./repo";\napp.get("/", (req) => find(req.query.id));\n',
                                   encoding="utf-8")
    (root / "repo.js").write_text('export function find(id) {\n  return db.query("SELECT * FROM t WHERE id = " + id);\n}\n',
                                  encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    rows = [d for d in backend._exportable(backend._plan_rows()) if d["file_path"] == "route.js" and d["rule_id"] == "TAINT-SQL"]
    assert rows, [d["rule_id"] for d in backend._rows]
    text = backend.fix_plan_text(1, rows, "ARGUS-R1-x-abc")
    assert "出事的地方:" in text and "repo.js" in text and 'return db.query("SELECT * FROM t WHERE id = " + id);' in text


def test_fix_location_masks_secrets_and_clamps_lines(tmp_path):
    from codereview.desktop.backend import fix_location

    key = "AKIA" + "QWERTYUIOPASDFGH"
    (tmp_path / "cfg.py").write_text(f"KEY = '{key}'\nrun(x)\n", encoding="utf-8")
    found = fix_location(str(tmp_path), {"file_path": "a.py", "suggestion": "出事的地方在 cfg.py 第 2 行:…"})
    assert found["line"] == 2 and key not in found["code"] and "    1  " in found["code"]
    far = fix_location(str(tmp_path), {"file_path": "a.py", "suggestion": "出事的地方在 cfg.py 第 99 行:…"})
    assert far == {} or "99" not in far.get("code", "")


def test_bandit_passwords_in_tests_are_test_data():
    from codereview.analyzers.bandit_adapter import parse_bandit

    results = [{"test_id": "B106", "issue_text": "Possible hardcoded password: 'wrong'", "issue_severity": "LOW",
                "issue_confidence": "MEDIUM", "filename": name, "line_number": 3}
               for name in (str(ROOT_P / "tests" / "test_login.py"), str(ROOT_P / "app" / "login.py"))]
    found = parse_bandit(json.dumps({"results": [dict(r, issue_text="Possible hardcoded password: 'S3cret-Pass-99'")
                                                 for r in results]}), ROOT_P)
    assert [f.file_path for f in found] == ["app/login.py"]
