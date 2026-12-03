"""第 29 代:現有檢測更深、更準(不加新語言)。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_benchmark_has_cross_file_cases_and_grades_them():
    from codereview.trust import benchmark
    from codereview.trust.corpus import CASES

    crossing = [c for c in CASES if c["extra"]]
    assert len(crossing) >= 8 and any(not c["line"] for c in crossing) and any(c["line"] for c in crossing)
    result = benchmark.run(cases=crossing)
    outcomes = {row["name"]: row["outcome"] for row in result["cases"]}
    assert all(o in ("caught", "clean") for o in outcomes.values()), outcomes


def test_installed_packages_are_not_scanned(tmp_path):
    """第 29 代第 2 輪:真實專案的 .work/…/Lib/site-packages、pip --target 的資料夾貢獻了上萬個問題。"""
    from codereview.discovery import INSTALLED_REASON, SCRATCH_REASON, VENDORED_REASON, discover_report

    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "pkg.egg-info").mkdir()                                        # pip install -e . 產生的:專案照樣檢測
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "core.py").write_text("y = 2\n", encoding="utf-8")
    venv = tmp_path / ".work" / "tools"
    (venv / "Lib" / "site-packages" / "requests").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = C:/Python312\n", encoding="utf-8")
    (venv / "Lib" / "site-packages" / "requests" / "api.py").write_text("import os\n", encoding="utf-8")
    target = tmp_path / ".work" / "plotdeps"
    (target / "matplotlib-3.9.0.dist-info").mkdir(parents=True)
    (target / "matplotlib").mkdir()
    (target / "matplotlib" / "pyplot.py").write_text("import os\n", encoding="utf-8")
    (tmp_path / "lib" / "python3.12" / "site-packages" / "x").mkdir(parents=True)
    (tmp_path / "lib" / "python3.12" / "site-packages" / "x" / "m.py").write_text("z = 3\n", encoding="utf-8")
    found, skipped = discover_report(tmp_path)
    assert sorted(f.path for f in found) == ["app.py", "src/core.py"]
    reasons = {s["path"]: s["reason"] for s in skipped}
    assert reasons[".work"] == SCRATCH_REASON                     # 第 38 代:.work 整個預設不檢測
    # 把 .work 加回來(.argus.toml 的 include):裡面安裝好的套件照樣不檢測
    found, skipped = discover_report(tmp_path, ("!.work",))
    assert sorted(f.path for f in found) == ["app.py", "src/core.py"]
    reasons = {s["path"]: s["reason"] for s in skipped}
    assert reasons[".work/tools"] == INSTALLED_REASON and reasons[".work/plotdeps"] == VENDORED_REASON
    found, skipped = discover_report(tmp_path, ("!.work", "!plotdeps"))
    assert ".work/plotdeps/matplotlib/pyplot.py" in {f.path for f in found}     # 明寫加回來的:照使用者的意思檢測
    assert ".work/tools" in {s["path"] for s in skipped}


ACCOUNTS = '''import sqlite3


class Accounts:
    def __init__(self, db):
        self.db = db
        self.db.execute('CREATE TABLE IF NOT EXISTS login_accounts(id TEXT PRIMARY KEY, name TEXT NOT NULL)')
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS audit (
                id INTEGER PRIMARY KEY,
                account_id TEXT REFERENCES login_accounts(id)
            );
        """)

    def find(self, ident):
        return self.db.execute('SELECT name FROM login_accounts WHERE id=?', (ident,)).fetchone()

    def log(self):
        return self.db.execute('SELECT * FROM audit').fetchall()

    def ghost(self):
        return self.db.execute('SELECT * FROM ghosts').fetchall()
'''


def test_tables_created_in_python_strings_count_as_definitions(store, tmp_path):
    from codereview.dbschema.extract import analyze_python
    from codereview.scan import ScanOptions, run_scan

    tables, _usages, _findings = analyze_python("accounts.py", ACCOUNTS, "accounts")
    assert {t.name: t.line for t in tables} == {"login_accounts": 7, "audit": 9}
    root = tmp_path / "app"
    root.mkdir()
    (root / "accounts.py").write_text(ACCOUNTS, encoding="utf-8")
    (root / "schema.sql").write_text("CREATE TABLE other (id INTEGER PRIMARY KEY);\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    unknown = sorted(f.snippet for f in result.findings if f.rule_id == "DB003")
    assert unknown == ["ghosts"]                                      # 只有真的沒有定義的


DELEGATING = '''import unittest
from base_tests import NetworkTests


def _same(a, b):
    assert a == b


class RouteTests(NetworkTests):
    def test_route_roundtrip(self):
        self.floor["x"] = 1
        self.test_roundtrip()

    def test_uses_helper(self):
        _same(1, 1)

    def test_really_empty(self):
        build_everything()

    def test_recursive_name(self):
        self.test_recursive_name_helper = 1
'''


def test_tests_that_delegate_their_checks_are_not_empty():
    from codereview.analyzers.deep_checks import python_findings

    findings, _routes = python_findings("tests/test_route.py", DELEGATING, "tests.test_route")
    empty = sorted(f.title for f in findings if f.rule_id == "TST001")
    assert empty == ["測試 test_really_empty 沒有任何檢查", "測試 test_recursive_name 沒有任何檢查"]


def test_system_tables_are_not_unknown_tables():
    from codereview.dbschema.extract import Table, build_schema

    usages = [{"table": t, "mode": "read", "symbol": "m.f", "path": "m.py", "line": 3}
              for t in ("sqlite_master", "information_schema.tables", "pg_catalog.pg_tables", "ghosts")]
    _schema, findings = build_schema([Table("users", "sql", "s.sql", 1)], usages)
    assert [f.snippet for f in findings if f.rule_id == "DB003"] == ["ghosts"]


def test_argument_lists_only_check_the_program_and_inline_code():
    from codereview.dataflow.taint import analyze_python

    code = """import subprocess, sys

def relaunch():
    subprocess.Popen([sys.executable, '-B', 'main.py', *sys.argv[1:]])

def run_code():
    subprocess.run([sys.executable, '-c', sys.argv[1]])

def run_program():
    subprocess.run([sys.argv[1], '--version'])

def shell_string():
    subprocess.run('ls ' + sys.argv[1], shell=True)

def list_with_shell():
    subprocess.run(['ls', sys.argv[1]], shell=True)
"""
    _flows, findings = analyze_python("tool.py", code, "tool")
    lines = sorted(f.line_start for f in findings if f.rule_id == "TAINT-CMD")
    assert lines == [7, 10, 13, 16]


def test_generic_password_in_tests_is_low_but_real_formats_stay():
    from codereview.analyzers.secrets import secret_findings

    fake = "api.call('login', {'username': 'matt', 'password': 'hunter2pass'})\n"
    assert [f.severity.value for f in secret_findings("tests/test_login.py", fake)] == ["low"]
    assert [f.severity.value for f in secret_findings("app/login.py", fake)] == ["high"]
    key = "KEY = '" + "AKIA" + "QWERTYUIOPASDFGH'\n"
    assert [f.severity.value for f in secret_findings("tests/test_aws.py", key)] == ["critical"]


def _rules(path, code, language):
    from codereview.dataflow import taint_lite

    return sorted((f.line_start, f.rule_id) for f in taint_lite.findings(path, code, language))


def test_object_fields_carry_taint():
    js = """function f(req) {
  const filter = {};
  filter.name = req.query.name;
  db.query("SELECT * FROM u WHERE n = '" + filter.name + "'");
}
function g(req) {
  const opts = {};
  opts.limit = 10;
  db.query("SELECT * FROM u LIMIT " + opts.limit);
}
"""
    assert _rules("a.js", js, "javascript") == [(4, "TAINT-SQL")]


def test_class_members_carry_taint_across_methods():
    js = """class Search {
  constructor(req) {
    this.term = req.query.q;
  }
  run() {
    return db.query("SELECT * FROM t WHERE x = '" + this.term + "'");
  }
  safe() {
    return db.query("SELECT * FROM t WHERE x = ?", [this.term]);
  }
}
"""
    assert _rules("s.js", js, "javascript") == [(6, "TAINT-SQL")]
    php = """<?php
class Page {
    public function __construct() {
        $this->name = $_GET['name'];
    }
    public function show() {
        mysqli_query($c, "SELECT * FROM u WHERE n = '" . $this->name . "'");
    }
}
"""
    assert _rules("p.php", php, "php") == [(7, "TAINT-SQL")]


def test_sanitized_members_are_clean():
    js = """class Search {
  constructor(req) {
    this.id = parseInt(req.query.id);
  }
  run() {
    return db.query("SELECT * FROM t WHERE id = " + this.id);
  }
}
"""
    assert _rules("s.js", js, "javascript") == []


def test_benchmark_member_and_argument_list_cases():
    from codereview.trust import benchmark
    from codereview.trust.corpus import CASES

    picked = [c for c in CASES if c["path"].startswith(("members/", "py/relaunch", "py/inline"))]
    assert len(picked) == 6
    result = benchmark.run(cases=picked)
    assert {row["name"]: row["outcome"] for row in result["cases"]} == {
        c["name"]: ("caught" if c["line"] else "clean") for c in picked}


def test_installed_packages_are_left_out_of_a_full_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "proj"
    (root / ".work" / "deps" / "lib-1.0.dist-info").mkdir(parents=True)
    (root / ".work" / "deps" / "lib").mkdir()
    (root / ".work" / "deps" / "lib" / "bad.py").write_text("import os\nos.system('ls ' + input())\n", encoding="utf-8")
    (root / "app.py").write_text("x = 1\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert not [f for f in result.findings if f.file_path.startswith(".work/")]


def test_shell_strings_and_cmd_c_are_still_commands():
    from codereview.dataflow.taint import analyze_python

    code = """import os, subprocess, sys

def a():
    os.system('ping ' + sys.argv[1])

def b():
    subprocess.run(['cmd', '/c', sys.argv[1]])

def c():
    args = ['ls', sys.argv[1]]
    subprocess.run(args)
"""
    _flows, findings = analyze_python("t.py", code, "t")
    assert sorted(f.line_start for f in findings if f.rule_id == "TAINT-CMD") == [4, 7, 11]
