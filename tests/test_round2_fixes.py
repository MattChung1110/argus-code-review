"""修改包第 2 輪(ARGUS-R2-202611242359-0b2fed)修掉的問題。測試名稱裡的編號是第 2 輪的任務編號。"""
from __future__ import annotations

import textwrap

from codereview.ai.redact import mask_sensitive
from codereview.analyzers import config_checks, extra_checks, hygiene
from codereview.findings import scoring


def test_t013_card_numbers_without_separators_are_masked():
    masked, counts = mask_sensitive("card = 4111111111111111\namex = 3782 822463 10005\nold = 4111-1111-1111-1111\n")
    assert "4111111111111111" not in masked and "822463" not in masked and counts["card"] == 3
    plain = "order_id = 1234567890123456\nstamp = 20261124235959123\n"          # 不是卡號的長數字不遮
    assert mask_sensitive(plain)[0] == plain


def _root_findings(text):
    return [f for f in config_checks.config_findings("Dockerfile", text, "dockerfile") if f.rule_id == "CFG-DOCKER-ROOT"]


def test_t024_last_stage_user_decides_root():
    assert _root_findings("FROM a AS build\nUSER app\nFROM b\nCMD x\n")              # 最後一個階段沒有 USER
    assert _root_findings("FROM a\nUSER app\nUSER root\n")
    assert not _root_findings("FROM a\nUSER root\nFROM b\nUSER app\n")
    assert not _root_findings("FROM a\nUSER 1000:1000\n")


def test_t040_http_prefixed_packages_are_checked(tmp_path):
    (tmp_path / "requirements.txt").write_text("httpx>=0.27\nhttps://example.com/a.whl\nrequests==2.0\n", encoding="utf-8")
    found = extra_checks.unpinned_requirements(tmp_path)
    assert any("httpx" in f.snippet for f in found) and not any("example.com" in f.snippet for f in found)


def test_t041_sql_line_numbers_are_unchanged_by_the_faster_count():
    text = "SELECT 1;\n\nDELETE FROM a;\n-- note\n\n  UPDATE b SET x = 1;\nDROP TABLE c;"
    # 第 11 輪起句子的行號是第一個「不是註解」的字所在的行:UPDATE 在第 6 行(以前報在它前面的註解那一行,第 4 行)
    assert sorted(f.line_start for f in hygiene.sql_file_findings("x.sql", text)) == [3, 6, 7]


def test_t047_lowercase_sql_is_detected():
    from codereview.analyzers import patterns

    upper = patterns.pattern_findings("a.js", 'db.query("SELECT * FROM users WHERE id=" + id)\n', "javascript")
    lower = patterns.pattern_findings("a.js", 'db.query("select * from users where id=" + id)\n', "javascript")
    assert upper and [f.rule_id for f in lower] == [f.rule_id for f in upper]


def test_t049_skip_tools_can_turn_ai_off(monkeypatch):
    from codereview.checks import catalog

    monkeypatch.setenv("CODEREVIEW_SKIP_TOOLS", "ai,ruff")
    result = catalog.tool_availability()
    assert result["ai"] != "" and result["ruff"] != ""


def test_t068_columns_named_like_keywords_are_kept():
    from codereview.dbschema.extract import parse_sql

    (table,) = parse_sql("s.sql", "CREATE TABLE t (id INT PRIMARY KEY, key_id INT, checksum TEXT, index_no INT, UNIQUE (id));")
    assert [c.name for c in table.columns] == ["id", "key_id", "checksum", "index_no"]


def test_t083_empty_path_parts_are_not_feature_names():
    from codereview.desktop.flowlabels import feature_of

    assert feature_of("/main.py")[0] == "main" and feature_of("./views.py")[0] not in ("", ".")
    assert feature_of(".env")[0] == ".env" and feature_of("shop//views.py")[0] == "shop"


def test_t094_review_tier_findings_get_no_architecture_discount():
    def row(fp, rule):
        return {"fingerprint": fp, "rule_id": rule, "source": "arch", "category": "architecture", "severity": "medium", "confidence": 0.9,
                "title": "t", "message": "", "file_path": "a.py", "line_start": 1, "line_end": 1, "verified": True, "mark": "", "status": "new"}
    rows = [row("a" * 32, "ARCH001"), row("b" * 32, "CPLX002")]
    assert scoring.live(rows, 1000, {"a" * 32, "b" * 32})["score"] == 100.0
    assert scoring.live(rows, 1000)["score"] < 100.0


def test_t103_unparsable_python_gives_an_error_not_an_exception():
    from codereview.parsing.python_parser import parse_python

    deep = "x = " + "(" * 3000 + "1" + ")" * 3000 + "\n"
    assert parse_python("deep.py", deep).error
    assert parse_python("nul.py", "a = 1\x00\n").error


def test_t108_plan_list_escapes_titles_and_paths():
    from codereview.reports import fixprompt

    finding = {"file_path": "a`b.py", "line_start": 3, "line_end": 3, "severity": "high", "rule_id": "X1", "title": "用 *星號* 與 [連結](x)",
               "message": "m", "verified": True, "mark": "", "fingerprint": "f" * 32, "symbol": "", "risk": "", "suggestion": "", "cwe": "", "category": "bug", "source": "ai"}
    plan = fixprompt.fix_plan([finding], {}, "proj")
    line = next(part for part in plan.splitlines() if part.startswith("1. [高]"))
    assert chr(92) + "*星號" in line and chr(92) + "[連結" in line and "``a`b.py:3``" in line


def test_t130_positional_only_parameters_are_passed_by_position(tmp_path):
    from codereview.trial import runner

    project = tmp_path / "proj"
    project.mkdir()
    (project / "pos.py").write_text("def add(a, b, /, c=1):\n    return a + b + c\n", encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    try:
        result = runner.run_case(sandbox, "pos", "add", {"args": {"a": 1, "b": 2, "c": 3}})
    finally:
        runner.remove_sandbox(sandbox)
    assert result["status"] == "pass" and result["returned"] == "6", result["exception"]


def test_t140_mutations_cut_at_characters_not_bytes():
    from codereview.trust.seeded import _mutations

    text = textwrap.dedent('''
        def pick(flag):
            label = "中文字"; items = [n for n in range(len(label))]
            for 項目 in range(len(label)):
                pass
            if flag: return "有中文" if check(flag) else ""
            return ""
    ''')
    for operator, _line, new_line, _watch, _scope in _mutations(text):
        if operator == "off_by_one":
            assert "range(len(label) + 1):" in new_line, new_line


def test_t032_race_check_understands_f_expressions_and_whole_word_lock():
    from codereview.analyzers import deep_checks

    def flagged(body):
        source = "\n".join(["def buy(item, request):"] + body) + "\n"
        return [f for f in deep_checks.python_findings("shop.py", source, "shop")[0] if f.rule_id == "RACE002"]

    class Lines(list):
        def replace(self, old, new):
            return Lines(line.replace(old, new) for line in self)
    racy = Lines(["    if item.stock > 0:", "        item.stock = item.stock - 1", "        item.save()"])
    assert flagged(racy), "RACE002 應該抓得到最單純的寫法;抓不到的話下面兩個比較沒有意義"
    assert flagged(racy.replace("item.save()", "item.save()  # block clock"))
    assert not flagged(racy.replace("item.stock - 1", "F('stock') - 1"))


def test_t088_final_message_is_sent_even_when_pending_cannot_be_flushed():
    from codereview.desktop import scan_process

    pending = [("detail", object())]

    def broken():
        raise TypeError("cannot pickle")
    scan_process._flush_or_drop(broken, pending)
    assert pending == []


def test_t138_test_files_of_other_languages_are_recognised():
    from codereview.trust.reach import is_test

    for path in ("pkg/foo_test.go", "web/app.test.ts", "web/app.spec.js", "src/__tests__/a.js", "src/FooTest.java", "Core/FooTests.cs",
                 "tests/a.py", "test_a.py"):
        assert is_test(path), path
    for path in ("src/contest.py", "src/latest.go", "web/attest.ts", "src/Protest.py"):
        assert not is_test(path), path


def test_complexity_reminder_starts_above_fifteen():
    from codereview.analyzers import complexity

    def function(branches):
        body = "".join(f"    if a == {i}:\n        return {i}\n" for i in range(branches))
        return f"def pick(a):\n{body}    return -1\n"
    assert complexity.complexity_findings("a.py", function(12)) == []            # 複雜度 13:不再提醒
    (low,) = complexity.complexity_findings("a.py", function(16))
    (medium,) = complexity.complexity_findings("a.py", function(22))
    assert low.rule_id == "CPLX001" and medium.rule_id == "CPLX002"              # 中風險的門檻沒有變
