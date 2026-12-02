"""第 11 輪修改包(批次 ARGUS-R11-202611271633-ca2abb)改掉的問題。"""
from __future__ import annotations

import ast
import json
import subprocess
import sys
import time
from pathlib import Path

import pytest

from codereview.analyzers import change_checks, config_checks, hygiene, prod_checks, scale_checks
from codereview.dataflow import taint
from codereview.dbschema import extract
from codereview.trust import suppress

SRC = str(Path(__file__).resolve().parents[1] / "src")


def _rules(findings) -> list[str]:
    return [f.rule_id for f in findings]


def test_t006_deleting_a_project_removes_its_scan_runs(store, tmp_path):
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from codereview.storage.db import ScanRun

    root = tmp_path / "p"
    root.mkdir()
    store.add_project(str(root))
    run = store.start_run(str(root), mode="quick", scope="full")
    assert run
    store.delete_project(str(root))
    with Session(store.engine) as session:
        assert list(session.scalars(select(ScanRun))) == []


def test_t007_a_refusal_is_not_reported_as_no_findings():
    from codereview.ai import providers
    from codereview.ai.reviewer import AIReviewer

    class Refusing:
        model = "fake"

        def complete_json(self, system, user, schema):
            raise providers.AIRefused("拒絕", providers.Usage(10, 0, 0.5))

    reviewer = AIReviewer(Refusing())
    with pytest.raises(providers.AIRefused) as caught:
        reviewer.review_file("a.py", "def f():\n    return 1\n", [], {}, [])
    assert caught.value.usage is not None and caught.value.usage.cost_usd == 0.5      # 拒絕也花了錢,照算


def test_t008_unequal_replace_blocks_still_classify_boundary_changes():
    old = "def f(x):\n    if x < 10:\n        return 1\n    return 0\n"
    new = "def f(x):\n    if x <= 10:\n        log(x)\n        return 1\n    return 0\n"
    kinds = {item["kind"] for item in change_checks.risky_changes(old, new)}
    assert "boundary" in kinds


def test_t009_a_bare_from_line_does_not_crash_the_dockerfile_checks():
    found = config_checks.config_findings("Dockerfile", "FROM\nRUN echo hi\n", "dockerfile")
    assert all(f.rule_id != "CFG-DOCKER-ROOT" or f.line_start == 1 for f in found)


def test_t077_stage_aliases_and_arg_variables_are_not_unpinned_images():
    text = "ARG BASE=python:3.12\nFROM python:3.12 AS build\nRUN make\nFROM build AS final\nFROM ${BASE}\nFROM ubuntu\nUSER app\n"
    latest = [f.line_start for f in config_checks.config_findings("Dockerfile", text, "dockerfile") if f.rule_id == "CFG-DOCKER-LATEST"]
    assert latest == [6]


def test_t012_semicolons_and_dashes_inside_strings_do_not_split_statements():
    text = "UPDATE t SET note='a;b' WHERE id=1;\nUPDATE t SET url='http://x--y' WHERE id=2;\nDELETE FROM t; -- 清空\n"
    found = [(f.rule_id, f.line_start) for f in hygiene.sql_file_findings("x.sql", text)]
    assert found == [("DB006", 3)]


def test_t013_alter_table_prefixes_still_find_not_null_columns():
    for sql in ("ALTER TABLE IF EXISTS t ADD COLUMN c INT NOT NULL;",
                "ALTER TABLE ONLY public.t ADD COLUMN c INT NOT NULL;",
                'ALTER TABLE "my table" ADD c DECIMAL(10,2) NOT NULL;'):
        assert "DB009" in _rules(hygiene.sql_file_findings("m.sql", sql)), sql


def test_t018_count_star_is_not_an_unbounded_query():
    code = "def n(cur):\n    cur.execute('SELECT COUNT(*) FROM t')\n    return cur.fetchall()\n"
    assert "PRD005" not in _rules(prod_checks.python_findings("app/x.py", code, "app.x"))
    code = "def n(cur):\n    cur.execute('SELECT * FROM t')\n    return cur.fetchall()\n"
    assert "PRD005" in _rules(prod_checks.python_findings("app/x.py", code, "app.x"))


def test_t082_the_nearest_execute_before_fetchall_is_used():
    # 照走訪順序的話,if 裡面(行號比較前面)的那一句會最後被看到、蓋掉緊接在前面的那一句
    code = ("def n(cur, ok):\n    if ok:\n        cur.execute('SELECT * FROM b')\n"
            "    cur.execute('SELECT * FROM a WHERE id = 1')\n    return cur.fetchall()\n")
    assert "PRD005" not in _rules(prod_checks.python_findings("app/x.py", code, "app.x"))


def test_t079_codecs_open_with_a_positional_encoding_is_fine():
    code = "import codecs\n\ndef r(p):\n    return codecs.open(p, 'r', 'utf-8').read()\n"
    assert "PRD002" not in _rules(prod_checks.python_findings("app/x.py", code, "app.x"))


def test_t083_windows_test_paths_are_skipped_for_log_rotation():
    sources = {"tests\\test_log.py": "import logging\nlogging.FileHandler('x.log')\n"}
    assert prod_checks.log_rotation_findings(sources) == []


def test_t020_the_iterable_of_a_for_loop_runs_once():
    tree = ast.parse("def f(findings):\n    for f in by_file(findings):\n        pass\n    return [y for y in load(rows)]\n")
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    fn = tree.body[0]
    assert all(scale_checks._inside_loop(parents, call, fn) is None for call in calls)


def test_t024_assigning_one_item_does_not_clean_the_whole_container():
    code = ("from flask import request\n\n\ndef q(cur):\n    params = request.args.to_dict()\n    params['page'] = 1\n"
            "    cur.execute(f\"SELECT * FROM t WHERE x = {params['q']}\")\n")
    _flows, findings = taint.analyze_python("a.py", code, "a")
    assert any(f.rule_id.startswith("TAINT-SQL") for f in findings)


def test_t025_import_aliases_still_reach_dangerous_modules():
    code = ("import subprocess as sp\nfrom os import system\nfrom flask import request\n\n\n"
            "def a():\n    sp.run(request.args['c'], shell=True)\n\n\ndef b():\n    system(request.args['c'])\n")
    _flows, findings = taint.analyze_python("a.py", code, "a")
    assert {f.line_start for f in findings if f.rule_id.startswith("TAINT-CMD")} == {7, 11}


def test_t026_loop_and_unpacking_rebinding_is_not_numeric():
    code = ("def a(cur, request):\n    n = 0\n    for n in request.args.getlist('ids'):\n"
            "        cur.execute('SELECT * FROM t WHERE id = %s' % n)\n\n\n"
            "def b(cur, x):\n    n = int(x)\n    cur.execute('SELECT * FROM t WHERE id = %s' % n)\n")
    assert taint.numeric_sql_lines(code) == {9}


def test_t087_a_constructor_that_sends_its_argument_to_a_sink_is_reported():
    code = ("import os\nfrom flask import request\n\n\nclass Job:\n    def __init__(self, cmd):\n        os.system(cmd)\n\n\n"
            "def start():\n    return Job(request.args['c'])\n")
    _flows, findings = taint.analyze_python("a.py", code, "a")
    assert any(f.rule_id.startswith("TAINT-CMD") and f.line_start == 11 for f in findings)


def test_t027_upsert_and_row_locks_are_not_table_writes():
    assert [u for u in extract.sql_tables("INSERT INTO a (x) VALUES (1) ON DUPLICATE KEY UPDATE b = VALUES(b)")
            if u[1] == "write"] == [("a", "write")]
    assert [u for u in extract.sql_tables("SELECT * FROM a FOR UPDATE SKIP LOCKED") if u[1] == "write"] == []


def test_t028_constraints_added_by_alter_table_or_before_the_columns():
    text = ("CREATE TABLE users (PRIMARY KEY (id), id INT, name TEXT);\n"
            "CREATE TABLE orders (id INT, user_id INT);\n"
            "ALTER TABLE ONLY public.orders ADD CONSTRAINT orders_pkey PRIMARY KEY (id);\n"
            "ALTER TABLE ONLY public.orders ADD CONSTRAINT fk FOREIGN KEY (user_id) REFERENCES public.users(id);\n")
    tables = {t.name: t for t in extract.parse_sql("s.sql", text)}
    assert [c.name for c in tables["users"].columns if c.pk] == ["id"]
    orders = {c.name: c for c in tables["orders"].columns}
    assert orders["id"].pk and orders["user_id"].fk == "users.id"


def test_t089_sqlalchemy_foreign_keys_with_a_schema_point_at_the_table():
    tree = ast.parse("Column(Integer, ForeignKey('public.users.id'))")
    column = extract._sqlalchemy_column("user_id", tree.body[0].value)
    assert column.fk == "users.id"


def test_t053_multi_segment_go_standard_library_imports_are_not_project_folders():
    from codereview.parsing.generic_parser import parse_generic_files

    files = [("cmd/main.go", "go", 'package main\nimport (\n  "net/http"\n  "encoding/json"\n)\n'),
             ("http/server.go", "go", "package http\n"), ("json/codec.go", "go", "package json\n")]
    main = next(p for p in parse_generic_files(files) if p.path == "cmd/main.go")
    assert main.imports == []


def test_t058_one_noisy_kind_does_not_hide_the_others():
    from codereview.trial import harness

    harness.OPS.clear()
    harness._OP_COUNTS.clear()
    for _ in range(200):
        harness.record("sql", "SELECT 1")
    harness.record("command", "rm -rf /")
    kept_command = any(op["kind"] == "command" for op in harness.OPS)
    sql_count = sum(op["kind"] == "sql" for op in harness.OPS)
    harness.OPS.clear()                              # 先清掉再斷言:斷言失敗也不會把紀錄留給後面的測試
    harness._OP_COUNTS.clear()
    assert kept_command and sql_count == 120


def test_t060_negative_flags_are_false_for_the_normal_rows():
    from codereview.trial.testdb import _value

    column = {"name": "is_deleted", "type": "BOOLEAN"}
    assert [_value("t", column, row) for row in range(3)] == [0, 0, 1]
    column = {"name": "is_active", "type": "BOOLEAN"}
    assert [_value("t", column, row) for row in range(3)] == [1, 1, 0]


def test_t065_another_comment_before_the_directive_still_targets_the_next_line():
    text = "x = 1\n# noqa  # argus: ignore[B307] 範例\neval(y)\n"
    assert suppress.directives(text, "a.py")[0]["target"] == 3
    js = "// eslint-disable-line // argus: ignore[X1] 原因\nfoo();\n"
    assert suppress.directives(js, "a.js")[0]["target"] == 2


def test_t174_directives_inside_strings_are_not_comments():
    qml = 'Text { text: qsTr("在那一行後面寫註解略過:# argus: ignore[規則代號] 理由。") }\n'
    assert suppress.directives(qml, "Page.qml") == []


def test_t133_changing_a_method_title_changes_the_knowledge_version(tmp_path, monkeypatch):
    from codereview import knowledge

    methods = [{"id": "KB-X", "title": "一", "what": "a", "how": "b", "skip": "", "status": "adopted"}]
    monkeypatch.setattr(knowledge, "adopted_methods", lambda user_path=None: methods)
    before = knowledge.version()
    methods[0]["title"] = "二"
    assert knowledge.version() != before


def test_t050_the_last_crash_trace_is_read_before_fault_log_is_reset(tmp_path):
    from codereview import incidents

    incidents.clear()
    incidents._check_last_run({"start": time.time() - 60}, "Windows fatal exception: boom\n".encode("utf-8"))
    crash = [r for r in incidents.read() if r["kind"] == "crash"]
    assert crash and "boom" in crash[0]["detail"]
    incidents.clear()


def test_t044_a_screen_inside_a_skipped_folder_returns_a_reason(tmp_path):
    from codereview.desktop import uishot

    ui = tmp_path / "ui"
    (ui / "tests").mkdir(parents=True)
    (ui / "App.qmlproject").write_text("Project {}\n", encoding="utf-8")
    (ui / "tests" / "Main.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    result = uishot.render(tmp_path, "ui/tests/Main.qml", [], [], tmp_path / "out.png")
    assert result["ok"] is False and result["reason"]


def test_t057_worker_pools_are_closed_when_a_scan_stops_early(monkeypatch):
    from codereview import scan
    from codereview.analyzers import pool

    class Pool:
        closed = False

        def close(self):
            Pool.closed = True
            pool._OPEN.remove(self)

    def stop(*args, **kwargs):
        pool._OPEN.append(Pool())
        raise KeyboardInterrupt

    monkeypatch.setattr(scan, "_run_scan", stop)
    with pytest.raises(KeyboardInterrupt):
        scan.run_scan(".", None)
    assert Pool.closed and pool._OPEN == []


def test_t059_mysql_connector_is_replaced_for_the_usual_import(tmp_path):
    probe = (
        "import sys, json\n"
        "from codereview.trial import harness\n"
        "harness.install({'request': {}})\n"
        "import mysql.connector\n"
        "import mysql.connector as mc\n"
        "print(json.dumps([mysql.connector.connect is mc.connect, callable(mc.connect)]))\n")
    out = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60, cwd=str(tmp_path),
                         env={**__import__("os").environ, "PYTHONPATH": SRC}, check=False)
    assert out.stdout.strip(), out.stderr[-800:]                     # 子行程失敗時先看得到錯誤輸出
    assert json.loads(out.stdout.strip().splitlines()[-1]) == [True, True], out.stderr[-800:]


def test_t115_live_ui_temp_folder_is_removed_when_preparing_fails(tmp_path, monkeypatch):
    import tempfile

    from codereview.desktop import uilive

    made = []
    real = tempfile.mkdtemp
    monkeypatch.setattr(uilive.tempfile, "mkdtemp", lambda **kw: made.append(real(**kw)) or made[-1])
    (tmp_path / "ui").mkdir()
    (tmp_path / "ui" / "A.qmlproject").write_text("Project {}\n", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        uilive.prepare(tmp_path, "", {}, [])
    assert made and not Path(made[0]).exists()
