"""第 22 輪:拆開過度複雜的函式。守住拆開後的行為,以及複雜度沒有長回去。"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPLIT = {   # 這一輪拆開的函式(檔案, 名稱):複雜度要 ≤ 20
    ("dataflow/taint.py", "numeric_sql_lines"), ("dataflow/taint.py", "_visit"), ("dataflow/taint.py", "_call"),
    ("analyzers/change_checks.py", "_classify"), ("analyzers/deep_checks.py", "dependency_findings"),
    ("trial/cases.py", "discover_functions"), ("trial/cases.py", "_normal"), ("scan.py", "plan_scope"),
    ("desktop/control.py", "table"), ("desktop/featuremap.py", "read_ui"), ("reports/fixloop.py", "batch_report"),
    ("reports/fixloop.py", "progress"), ("desktop/backend.py", "_changes_view"), ("graph/units.py", "detect"),
    ("analyzers/ci_checks.py", "run_project_tests"), ("cli.py", "main"), ("analyzers/scale_checks.py", "python_findings"),
}


def test_split_functions_stay_below_the_complexity_limit():
    pytest.importorskip("radon")
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", *sorted({str(ROOT / "src" / "codereview" / f)
                                                                              for f, _ in SPLIT})],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    seen = {}
    for path, items in json.loads(done.stdout).items():
        relative = Path(path).resolve().relative_to(ROOT / "src" / "codereview").as_posix()
        for item in items:
            if isinstance(item, dict):
                seen[(relative, item["name"])] = max(seen.get((relative, item["name"]), 0), item["complexity"])
    for key in SPLIT:
        assert key in seen, key
        assert seen[key] <= 20, (key, seen[key])


def test_change_classification_is_unchanged():
    from codereview.analyzers.change_checks import _classify

    assert _classify("if a < b:", "if a <= b:") == "boundary"
    assert _classify("for i in range(n):", "for i in range(n + 1):") == "arithmetic"
    assert _classify("if x:", "if not x:") == "inverted"
    assert _classify("if (x):", "if not (x):") == "inverted"
    assert _classify("raise ValueError()", "pass") == "swallowed"
    assert _classify("return 0", "return 1") == "returned"
    assert _classify("x = 1", "x = 1  # 註解") is None


def test_numeric_sql_lines_only_trust_numbers():
    from codereview.dataflow.taint import numeric_sql_lines

    text = ("def f(cur, name):\n    n = 5\n    cur.execute('select %d' % n)\n    cur.execute(f'select {name}')\n"
            "    m = 3\n    for m in name:\n        pass\n    cur.execute('select {}'.format(m))\n")
    assert numeric_sql_lines(text) == {3}


def test_simulated_values_follow_names_and_annotations():
    from codereview.trial.cases import _normal

    assert _normal("db", "") == "@db" and _normal("request", "") == "@request"
    assert _normal("root", "Path") == "@dir" and _normal("target", "Path | None") == "@file"
    assert _normal("user_id", "str") == "1" and _normal("user_id", "") == 1
    assert _normal("price", "") == 100 and _normal("is_active", "") is True
    assert _normal("names", "list[str]") == ["測試資料", "第二筆"] and _normal("config", "Config") == "@auto"
    assert _normal("email", "") == "test@example.com" and _normal("anything", "") == "測試資料"


def test_discovered_functions_keep_modules_and_parameters(tmp_path):
    from codereview.trial.cases import discover_functions

    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pkg" / "mod.py").write_text(
        "def add(a: int, b: int = 1, *, c=2):\n    return a + b\n\ndef _hidden():\n    pass\n\n"
        "class Box:\n    def put(self, item):\n        pass\n    @property\n    def size(self):\n        return 1\n",
        encoding="utf-8")
    files = [{"path": "pkg/mod.py", "language": "python"}]
    plain = discover_functions(tmp_path, files)
    assert [f["symbol"] for f in plain] == ["pkg.mod.add"] and plain[0]["root"] == ""
    assert [(p["name"], p["optional"]) for p in plain[0]["params"]] == [("a", False), ("b", True), ("c", True)]
    every = {f["name"] for f in discover_functions(tmp_path, files, everything=True)}
    assert every == {"add", "_hidden", "Box.put"}


def test_scale_findings_are_reported_once_per_rule_and_line():
    from codereview.analyzers.scale_checks import python_findings

    text = ("def scan(rows):\n    for r in rows:\n        pass\n\n"
            "def f(items, all_rows):\n    seen = []\n    out = []\n    for x in items:\n        if x in seen:\n            pass\n"
            "        scan(all_rows)\n        out = out + [x]\n")
    rules = sorted(f.rule_id for f in python_findings("a.py", text, "a"))
    assert rules.count("SCL003") == 1 and rules.count("SCL002") == 1


def test_cli_still_dispatches_every_command():
    source = (ROOT / "src" / "codereview" / "cli.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    assert {"_parser", "_benchmark", "_seedtest", "_audit", "_ask", "_scan", "_write_outputs", "_print_result"} <= names
    from codereview.cli import _parser

    parser = _parser()
    for argv in (["scan", "x"], ["seedtest", "x"], ["audit"], ["gui"], ["benchmark"], ["ask", "x", "q"]):
        assert parser.parse_args(argv).command == argv[0]
