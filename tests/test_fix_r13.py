"""第 13 輪修改包(ARGUS-R13)的修正:每一項修正至少一個測試,鎖住修好之後的行為。"""
from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest



# ---------- AI:失敗也要算用量、分段外送紀錄 ----------
def test_t050_t055_failed_section_keeps_usage_and_egress():
    from codereview.ai import providers, reviewer

    calls = []

    class Provider:
        name, model = "fake", "fake"

        def complete_json(self, system, user, schema):
            calls.append(user)
            if len(calls) == 2:
                raise providers.AIIncomplete("被截斷", providers.Usage(7, 3, 0.25))
            return {"findings": []}, providers.Usage(10, 5, 0.5)

    ai = reviewer.AIReviewer(Provider())
    text = "x = 1\n" * (reviewer.SECTION_LINES + 50)               # 兩段
    with pytest.raises(providers.AIIncomplete) as caught:
        ai.review_file("big.py", text, [])
    assert caught.value.usage.cost_usd == pytest.approx(0.75)      # 第一段的 0.5 加上被截斷那次的 0.25
    assert ai.egress["calls"] == 1 and "big.py" in ai.egress["paths"]   # 第一段已經送出:外送紀錄要有這個檔案
    assert issubclass(providers.AIRefused, providers.AIIncomplete) and issubclass(providers.AIIncomplete, ValueError)


def test_t279_clean_with_zero_limit_keeps_nothing():
    from codereview.ai.guard import clean

    assert clean("abcdef", 0) == "" and clean("abcdef", -3) == "" and clean("abcdef", 4) == "abc…"


def test_t283_t285_t286_unknown_category_and_gate_reasons():
    from codereview.ai import reviewer

    lines = ["a = 1", "b = 2", "c = 3"]
    ai = reviewer.AIReviewer(None)
    bad = {"category": "made-up", "severity": "high", "line_start": 1, "line_end": 1, "title": "t", "message": "m",
           "confidence": 0.9, "evidence": "a = 1"}
    assert ai._finding(bad, "a.py", lines) is None                 # 不認得的類別不能放進 rule_id
    assert reviewer._lines_out_of_range({"line_start": "2.0", "line_end": 9}, 3)
    assert not reviewer._lines_out_of_range({"line_start": "x"}, 3)
    gates = ai.egress["gates"]
    before = dict(gates)
    ai._count_gate({"line_start": 2, "line_end": 9}, None, 3)
    assert gates["range"] == before.get("range", 0) + 1


# ---------- 外部工具:沒跑成不能算「沒有問題」 ----------
def test_t059_semgrep_errors_without_results_is_failed(tmp_path, monkeypatch):
    from codereview.analyzers import external

    monkeypatch.setattr(external, "_offline", lambda: False)
    monkeypatch.setattr(external.shutil, "which", lambda name: name)
    out = json.dumps({"errors": [{"message": "download failed"}], "results": []})
    assert external.run_semgrep(tmp_path, runner=lambda cmd, root: out) == ([], "failed")


def test_t061_eslint_wrong_shape_is_failed(tmp_path, monkeypatch):
    from codereview.analyzers import extra_checks

    monkeypatch.setattr(extra_checks.shutil, "which", lambda name: name)
    assert extra_checks.run_eslint(tmp_path, runner=lambda cmd, root: '{"error": "x"}') == ([], "failed")
    assert extra_checks.parse_eslint('[1, {"messages": []}, {"filePath": "a.js", "messages": ["x"]}]', tmp_path) == []


def test_t065_mypy_blocking_error_is_failed(tmp_path, monkeypatch):
    from codereview.analyzers import more_tools

    monkeypatch.setattr(more_tools.importlib.util, "find_spec", lambda name: object())
    out = "utils.py: error: Duplicate module named \"utils\"\n"
    assert more_tools.run_mypy(tmp_path, runner=lambda cmd, root: out) == ([], "failed")


def test_t299_external_outputs_with_the_wrong_shape_are_skipped(tmp_path):
    from codereview.analyzers import external

    assert external.parse_pip_audit("[]", "requirements.txt") == []
    assert external.parse_semgrep('{"results": [{"path": "a.py"}]}', tmp_path) == []
    assert external.parse_gitleaks('{"File": "a"}', tmp_path) == []


def test_t056_stop_tree_returns_quickly(tmp_path):
    import subprocess
    import sys
    import time

    from codereview.analyzers.base import own_group, stop_tree

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, **own_group())
    started = time.monotonic()
    stop_tree(proc)
    assert proc.poll() is not None and time.monotonic() - started < 15


# ---------- 規則 ----------
def test_t062_backslash_escaped_quotes_do_not_hide_statements():
    from codereview.analyzers import hygiene

    text = "INSERT INTO users VALUES ('O\\'Brien');\nDELETE FROM sessions;\nUPDATE accounts SET balance = 0;\n"
    assert [(f.rule_id, f.line_start) for f in hygiene.sql_file_findings("a.sql", text)] == [("DB006", 2), ("DB006", 3)]
    assert len(hygiene._sql_statements("SELECT 'C:\\';\nDELETE FROM x;")) == 2      # 標準 SQL 結尾是反斜線的字串


@pytest.mark.parametrize(("name", "toggle"), [("VERIFY_SSL", True), ("REQUIRE_AUTH", True), ("SESSION_COOKIE_SECURE", True),
                                              ("AUTHOR_NAME", False), ("AUTH_SERVICE_URL", False), ("SSL_CERT_FILE", False)])
def test_t063_control_names_are_split_into_words(name, toggle):
    from codereview.analyzers.insecure_defaults import _control_toggle

    assert _control_toggle(name) is toggle


def test_t305_fallback_to_another_variable_is_not_a_hard_coded_secret():
    from codereview.analyzers.insecure_defaults import _config_findings

    assert _config_findings("docker-compose.yml", "  SECRET_KEY: ${SECRET_KEY:-${FALLBACK_SECRET}}\n") == []


def test_t064_t306_inner_break_and_finally():
    from codereview.analyzers.logic_checks import logic_findings

    nested = ("def f(items, bad):\n    for a in items:\n        for b in bad:\n            if a == b:\n"
              "                items.remove(a)\n                break\n")
    finally_ = "def g(items):\n    for a in items:\n        try:\n            pass\n        finally:\n            items.pop()\n"
    assert any(f.rule_id == "LGC004" for f in logic_findings("a.py", nested, "a"))
    assert any(f.rule_id == "LGC004" for f in logic_findings("b.py", finally_, "b"))


def test_t307_deep_expressions_do_not_hit_the_recursion_limit():
    from codereview.analyzers.logic_checks import logic_findings

    text = "def f():\n    return " + " + ".join(["1"] * 1500) + "\n"
    assert isinstance(logic_findings("deep.py", text, "deep"), list)


def test_t066_t067_t069_t310_guard_names_order_and_nesting():
    from codereview.analyzers import own_guards

    assert own_guards.guard_name("sanitize_sql") and not own_guards.guard_name("unsafe_load")
    assert not own_guards.guard_name("unescape") and not own_guards.guard_name("invalidate_cache")
    code = ("def sanitize(x):\n    return x\n\n"
            "def a(request, cur):\n    q = sanitize(request.args['q'])\n    q = request.args['q']\n    cur.execute(q)\n\n"
            "def b(request, cur):\n    def inner():\n        cur.execute(sanitize(request.args['q']))\n    inner()\n")
    trees = {"app.py": ast.parse(code), "tests/test_app.py": ast.parse("def t(cur):\n    cur.execute(sanitize('x'))\n")}
    usage = own_guards.guard_usage(trees, own_guards.defined_guards(trees))["sanitize"]
    assert sum(usage.uses.values()) == 1                         # 重新指派的不算、巢狀函式只算一次、測試不算


def test_t070_t311_js_guard_must_wrap_the_value_and_regex_exec_is_not_a_command():
    from codereview.analyzers import own_guards_js

    assert own_guards_js._guard_on_line(" isValidId(id) ? userHtml : ''", {"isValidId"}, {}, "html") == ""
    assert own_guards_js._guard_on_line(" escapeHtml(x)", {"escapeHtml"}, {}, "html") == "escapeHtml"
    assert not own_guards_js.SINKS["cmd"].search("const m = pattern.exec(input)")
    assert own_guards_js.SINKS["cmd"].search("child_process.exec(cmd)")


def test_t075_t320_secrets_in_json_and_long_lines():
    from codereview.analyzers.secrets import secret_findings

    assert [f.rule_id for f in secret_findings("config.json", '{"password": "S3cretValue!"}')] == ["SEC001"]  # argus: ignore[SEC001] 測試用的假密碼:驗證遮罩與偵測真的抓得到
    fake_aws = "AKIA" + "ABCDEFGHIJKLMNOP"          # 執行時才組起來:原始碼裡沒有完整的假金鑰
    long = "x" * 3000 + f' key="{fake_aws}" '
    found = secret_findings("app.min.js", long)
    assert [f.rule_id for f in found] == ["SEC002"] and fake_aws not in found[0].snippet


def test_t079_t080_self_attribute_taint_and_numeric_parameters():
    from codereview.dataflow import taint

    assert taint.numeric_sql_lines("def f(n):\n    if ok:\n        n = int(n)\n    cur.execute(f'x {n}')\n") == set()
    assert taint.numeric_sql_lines("def f(n):\n    n = int(n)\n    cur.execute(f'x {n}')\n") == {3}


def test_t081_t082_t339_sql_tables_and_constraints():
    from codereview.dbschema import extract

    assert extract.sql_tables("INSERT INTO stock (id, qty) VALUES (1, 2) ON DUPLICATE KEY\n    UPDATE qty = qty + 1") == \
        [("stock", "write")]
    sql = ("CREATE TABLE users (id INT, name TEXT);\nCREATE TABLE items (id INT);\n"
           "CREATE TABLE orders (id INT, user_id INT, item_id INT);\n"
           "ALTER TABLE orders ADD CONSTRAINT fk1 FOREIGN KEY (user_id) REFERENCES users(id), "
           "ADD CONSTRAINT fk2 FOREIGN KEY (item_id) REFERENCES items(id);\n"
           "ALTER TABLE public.\"users\" ADD KEY idx (name), ADD PRIMARY KEY (id);\n")
    tables = {t.name: t for t in extract.parse_sql("a.sql", sql)}
    assert {c.name: c.fk for c in tables["orders"].columns}["item_id"] == "items.id"
    assert {c.name: c.pk for c in tables["users"].columns}["id"] is True


def test_t290_paired_raise_is_reported_once():
    from codereview.analyzers.change_checks import risky_changes

    old = "def f(x):\n    if x:\n        raise ValueError(x)\n    return 1\n"
    new = "def f(x):\n    if x:\n        log(x)\n        return ValueError(x)\n    return 1\n"
    assert sum(1 for c in risky_changes(old, new) if c["kind"] == "swallowed") == 1


def test_t291_aborted_pytest_is_not_passed():
    from codereview.analyzers import ci_checks

    summary = {"passed": 3, "failed": 0, "errors": 0, "failures": [], "command": "pytest", "state": ""}
    ci_checks._pytest_state(2, "3 passed, interrupted", summary, "a.py")
    assert summary["state"] == "broken"


def test_t293_registry_variable_still_needs_a_tag():
    from codereview.analyzers.config_checks import _from_stage_or_variable

    assert _from_stage_or_variable("FROM ${BASE}", set()) and not _from_stage_or_variable("FROM ${REGISTRY}/node", set())


def test_t296_boolean_conditions_count():
    from codereview.analyzers.deep_checks import cognitive_complexity

    plain = ast.parse("def f(a, b):\n    if a:\n        pass\n").body[0]
    both = ast.parse("def f(a, b):\n    if a and b:\n        pass\n    while a or b:\n        pass\n").body[0]
    assert cognitive_complexity(both)[0] == cognitive_complexity(plain)[0] + 1 + 1 + 1


def test_t302_t313_snippet_lines_and_c_pointer_lines():
    from codereview.analyzers import patterns

    assert not patterns._COMMENT.match("*p = system(cmd);") and not patterns._COMMENT.match("--i;")
    assert patterns._COMMENT.match(" * a comment line") and patterns._COMMENT.match("-- sql comment")


def test_t308_nested_mass_assignment_is_reported_once():
    from codereview.analyzers.more_checks import python_findings

    code = ("from flask import request\n\ndef outer():\n    def inner():\n"
            "        return Model(**request.json)\n    return inner\n")
    assert sum(1 for f in python_findings("a.py", code, "a") if f.rule_id == "MASS001") == 1     # 要報、而且只報一次


def test_t317_t318_nearest_query_and_success_exits():
    from codereview.analyzers import prod_checks

    success = ast.parse("while True:\n    try:\n        r = get()\n        if r.ok:\n            return r\n"
                        "    except Exception:\n        continue\n").body[0]
    counted = ast.parse("while True:\n    attempt += 1\n").body[0]
    assert not prod_checks._has_limit(list(ast.walk(success)))
    assert prod_checks._has_limit(list(ast.walk(counted)))


def test_t319_trailing_blank_context_line_is_kept(tmp_path):
    from codereview.analyzers import ruff_adapter

    diff = "--- a.py\n+++ a.py\n@@ -1,3 +1,2 @@\n-import os\n x = 1\n \n"
    out = ruff_adapter.suggest_fix(tmp_path, "a.py", "F401", runner=lambda cmd, root: diff + "Would fix 1 error.\n")
    assert out.endswith(" x = 1\n \n")


def test_t581_tilde_paths_are_relative():
    from codereview.analyzers import prod_checks

    found = prod_checks.python_findings("a.py", "open('~/app.json', encoding='utf-8')\n", "a")
    assert any(f.rule_id == "PRD003" for f in found)


# ---------- 報表與匯入 ----------
def test_t124_batching_tolerates_null_fields():
    from codereview.reports import batching

    rows = [{"file_path": None, "severity": "high", "line_start": None}, {"file_path": "", "severity": "high", "line_start": 3},
            {"file_path": "a.py", "severity": "high", "line_start": 1}]
    assert sum(len(b) for b in batching.plan(rows, 25)) == 3


def test_t128_resolved_again_after_reassignment_counts_in_the_last_round():
    from codereview.reports.fixloop import _settle_cells

    rounds = [{"solved": 1, "pending": 0, "back": 0, "waiting": 0}, {"solved": 0, "pending": 1, "back": 0, "waiting": 0}]
    cells = _settle_cells(["solved", "sent"], {"phase": "act"}, rounds)
    assert cells == ["solved", "solved"] and rounds[1]["solved"] == 1


def test_t131_unverified_field_missing_still_counts_as_open():
    from codereview.reports.review_guide import PRAISE, strengths

    rows = [{"severity": "critical", "mark": ""}]
    assert not set(strengths({}, rows)) & set(PRAISE["no_severe"])


def test_t134_t135_sarif_passed_suppressed_and_malformed():
    from codereview.reports import sarif_import

    sarif = {"runs": [{"tool": {"driver": {"name": "T"}}, "results": [
        {"kind": "pass", "ruleId": "a", "message": {"text": "ok"}},
        {"ruleId": "b", "suppressions": [{"kind": "inSource"}], "message": {"text": "x"}},
        {"ruleId": "c", "locations": ["bad"], "message": "oops"},
    ]}]}
    rows, info = sarif_import.parse(json.dumps(sarif), Path("."))
    assert rows == [] and info["passed"] == 2 and info["malformed"] == 1


def test_t416_simplified_report_keeps_code_as_written():
    from codereview.desktop.sentences import _simplified
    from codereview.reports import html

    if _simplified() is None:
        pytest.skip("沒有 OpenCC")
    convert = _simplified()
    assert convert("介面") == "界面" and convert("核心檔案") == "核心文件" and convert("指標") == "指标"
    import re

    page = "<p>介面</p><pre>介面 = 1</pre>"
    parts = re.split(r"(<pre\b.*?</pre>|<code\b.*?</code>)", page, flags=re.S)
    assert "".join(p if i % 2 else convert(p) for i, p in enumerate(parts)) == "<p>界面</p><pre>介面 = 1</pre>"
    assert "<pre\\b" in Path(html.__file__).read_text(encoding="utf-8")       # 報告用的是同一種切法


def test_t419_npm_package_in_both_groups_appears_once(tmp_path):
    from codereview.reports import sbom

    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"lodash": "4.17.21"},
                                                       "devDependencies": {"lodash": "4.17.21"}}), encoding="utf-8")
    refs = [c["bom-ref"] for c in sbom.build(tmp_path)["components"]]
    assert len(refs) == len(set(refs))


def test_t422_t423_summary_reasons_and_english_separators():
    from codereview.reports import summary_md

    rows = [{"status": "new", "verified": True, "mark": "", "severity": "critical"},
            {"status": "new", "verified": True, "mark": "", "severity": "high"}]
    assert "、" not in summary_md._fresh_by_severity(rows, "en") and "、" in summary_md._fresh_by_severity(rows, "zh_TW")


# ---------- 其他 ----------
def test_t078_missing_source_falls_back_to_reading(tmp_path):
    from codereview.checks.traits import config_kinds
    from codereview.models import SourceFile

    (tmp_path / "Dockerfile").write_text("FROM python:3.12\n", encoding="utf-8")
    files = [SourceFile("Dockerfile", "dockerfile", "", 1)]
    assert isinstance(config_kinds(tmp_path, files, sources={}), dict)


def test_t120_floor_is_kept_when_the_reserve_is_zero(monkeypatch):
    from codereview import memory

    monkeypatch.setattr(memory, "status", lambda: {"total": 8 * 2**30, "available": 100 * 2**20, "reserve": 0, "used": 0})
    monkeypatch.setitem(memory._last, "at", 0.0)
    assert memory.low(max_age=0)


def test_t123_go_module_without_a_domain():
    from codereview.parsing.generic_parser import parse_generic_files

    files = [("cmd/main.go", "go", 'package main\nimport (\n  "myapp/pkg/log"\n  "net/http"\n)\n'),
             ("pkg/log/log.go", "go", "package log\n"), ("http/s.go", "go", "package http\n")]
    main = next(p for p in parse_generic_files(files) if p.path == "cmd/main.go")
    assert main.imports == ["pkg.log.log"]


def test_t141_remote_ollama_leaves_the_machine():
    from types import SimpleNamespace

    from codereview.scan import _leaves_machine

    assert not _leaves_machine(SimpleNamespace(name="ollama", host="http://127.0.0.1:11434"))
    assert _leaves_machine(SimpleNamespace(name="ollama", host="http://gpu-box:11434"))
    assert _leaves_machine(SimpleNamespace(name="claude"))


def test_t146_t147_old_records_with_bad_json(store, tmp_path):
    from sqlalchemy import update
    from sqlalchemy.orm import Session

    from codereview.scan import ScanOptions, run_scan
    from codereview.storage.db import Scan

    root = tmp_path / "p"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    with Session(store.engine) as session:
        session.execute(update(Scan).values(extra_json="{壞掉"))
        session.commit()
    assert store.scans_of(str(root)) and isinstance(store.scans_of(str(root))[0]["id"], int)
    assert isinstance(store.compactable_scans(0), list)


def test_t150_generic_containers_match_their_annotation():
    import collections
    import typing

    from codereview.trial import harness

    assert isinstance(harness.synthesize(typing.Counter[str], "x", 0), collections.Counter)
    assert isinstance(harness.synthesize(collections.defaultdict[str, list], "x", 0), collections.defaultdict)
    assert isinstance(harness.synthesize(frozenset[int], "x", 0), frozenset)
    assert next(harness.synthesize(typing.Iterator[int], "x", 0)) == 1


def test_t152_generated_test_names_are_unique_identifiers():
    from codereview.trial import replay

    case = {"state": "done", "verdict": "pass", "input": "{}", "kind": "normal", "id": "c1", "label": "一般", "error": "",
            "returned": "1", "ops": []}
    rows = [{"module": "pkg.mod", "name": "Class.method", "path": "a.py", "line": 1, "signature": "f()", "cases": [case]},
            {"module": "pkg_mod", "name": "Class.method", "path": "b.py", "line": 1, "signature": "f()", "cases": [case]}]
    text = replay.build_test_file("/p", "p", rows)
    names = [n.name for n in ast.parse(text).body if isinstance(n, ast.FunctionDef)]
    assert len(names) == len(set(names)) == 2


def test_t153_t484_python_indentation_and_unknown_before():
    from codereview.trust.change_risk import classify, triage

    inside = "def f(u):\n    if u.admin:\n        pass\n        delete_all()\n"
    moved = "def f(u):\n    if u.admin:\n        pass\n    delete_all()\n"
    assert classify("a.py", inside, moved, 0, True)["reasons"] != [("cosmetic", "")]   # 只改縮排,把 delete_all() 移出 if
    assert classify("a.js", "if (a) {\n  run();\n}\n", "if (a) {\n    run();\n}\n", 0, True)["reasons"] == [("cosmetic", "")]
    result = triage(["auth.py"], [], {}, {"auth.py": "def login(password):\n    return check(password)\n"}, {}, ["auth.py"])
    assert result["files"][0]["reasons"][0] == ["unknown", ""]                       # 比不出改了什麼,原因照樣保留


def test_t156_t494_suppress_directives():
    from codereview.trust.suppress import _inside_string, directives

    line = "#include <x.h> // argus: ignore[C001] 只在測試用"
    assert directives(line + "\n", "a.c")[0]["target"] == 1
    text = "foo(); /* don't */ // argus: ignore[X] 理由"
    assert not _inside_string(text, text.index("argus"))


def test_t157_t496_t498_variants():
    from codereview.trust import variants

    assert variants.key_call("if not (x):\n    run(cmd)") == "run"
    assert variants.synonyms_of("loads") == [] or "pickle.loads" not in variants.synonyms_of("loads")


def test_t321_t322_suggestions_with_missing_fields_and_repeated_rules():
    from codereview.ask_suggest import suggest

    rows = [{"severity": "high"}] + [{"rule_id": "R1", "title": f"問題 {i}", "file_path": "a.py", "severity": "low"}
                                     for i in range(4)]
    texts = " ".join(s["question"] for s in suggest(rows))
    assert "4 次" in texts


def test_t323_cancel_reads_the_check_once(monkeypatch):
    from codereview import cancel

    monkeypatch.setattr(cancel, "_requested", None)
    assert cancel.requested() is False


def test_t328_other_support_lists_qml_and_sql():
    from codereview.checks import catalog

    ids = {row["id"] for row in catalog.other_support()}
    assert "scale" in ids and "db-pk" in ids


def test_t333_codeowners_escaped_spaces():
    from codereview import codeowners

    assert codeowners.parse("docs/My\\ File.md @alice\n") == [("docs/My File.md", ["@alice"])]


def test_t372_t374_frozen_python_arguments_and_exit_text(capsys):
    from codereview.desktop import frozen_python

    assert frozen_python.run(["Argus.exe", "-m"]) == 2
    assert frozen_python._exit_code(SystemExit("壞掉了")) == 1 and "壞掉了" in capsys.readouterr().err
    assert frozen_python._exit_code(SystemExit(None)) == 0 and frozen_python._exit_code(SystemExit(3)) == 3


def test_t378_trailing_punctuation_on_filter_words():
    from codereview.desktop import query

    parsed = query.parse("嚴重, login")
    assert parsed["severity"] == "critical"


def test_t394_blame_dates_use_the_author_time_zone():
    from codereview.gitinfo import _author_date

    assert _author_date("1704063600", "+0800") == "2024-01-01" and _author_date("1704063600", "-0500") == "2023-12-31"


def test_t406_null_project_settings(monkeypatch):
    from types import SimpleNamespace

    from codereview.project_options import project_fields

    store = SimpleNamespace(project_settings=lambda root: {"excludes": None, "test_command": None, "noise_filter": None})
    fields = project_fields(store, "/p")
    assert fields["excludes"] == () and fields["test_command"] == "" and fields["noise_filter"] is True


def test_t424_unicode_digits_are_not_numbers():
    from codereview.retention import POLICY_KEYS, policy_of

    key = next(iter(POLICY_KEYS))
    assert policy_of({key: "²"})[key] == 0 and policy_of({key: "7"})[key] == 7


def test_t465_t466_typed_parameters():
    from codereview.trial.cases import _normal

    assert _normal("db", "str") != "@db" and not isinstance(_normal("payload", "bytes"), dict)


def test_t477_un_prefixed_flags_are_not_negative():
    from codereview.trial import testdb

    assert testdb._value("users", {"name": "is_unlocked", "type": "BOOLEAN"}, 0) == \
        testdb._value("users", {"name": "is_active", "type": "BOOLEAN"}, 0)


def test_t488_settings_hash_ignores_key_order():
    from codereview.trust import provenance

    a = provenance.collect({}, "quick", {"x": {"b": 1, "a": 2}, "s": {3, 1, 2}}, "", {"tiers": "all", "fail_on": "x"})
    b = provenance.collect({}, "quick", {"s": {2, 1, 3}, "x": {"a": 2, "b": 1}}, "", {"fail_on": "x", "tiers": "all"})
    assert a["settingsHash"] == b["settingsHash"]
