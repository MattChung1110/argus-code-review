"""修改包第 6 輪(ARGUS-R6-202611250228-59911e)。測試名稱裡的編號是第 6 輪的任務編號。"""
from __future__ import annotations

from codereview.analyzers.ruff_adapter import ruff_severity
from codereview.findings import diff
from codereview.models import Severity
from codereview.parsing.generic_parser import parse_generic_files
from codereview.trial import cases
from codereview.trust import provenance


def _imports(files):
    return {p.path: p.imports for p in parse_generic_files(files)}


def test_t066_old_findings_without_a_snippet_are_not_fixed_just_because_the_file_changed():
    old = {"file_path": "a.py", "snippet": "", "source": "architecture"}
    assert diff.still_there(old, {"a.py": "changed"}, set()) is True
    assert diff.still_there(old, {}, set()) is False                       # 檔案不見了才算不在
    with_code = {"file_path": "a.py", "snippet": "x = 1", "source": "ruff"}
    assert diff.still_there(with_code, {"a.py": "y = 2"}, set()) is False


def test_t070_same_stem_files_do_not_depend_on_themselves():
    found = _imports([("src/foo.c", "c", '#include "foo.h"\n'), ("src/foo.h", "c", "int f(void);\n")])
    assert found["src/foo.c"] == []


def test_t072_go_standard_library_is_not_a_project_folder():
    files = [("cmd/main.go", "go", 'package main\nimport (\n    "log"\n    "example.com/app/pkg/log"\n)\n'),
             ("pkg/log/log.go", "go", "package log\n")]
    assert _imports(files)["cmd/main.go"] == ["pkg.log.log"]
    only_std = [("cmd/main.go", "go", 'package main\nimport "log"\n'), ("pkg/log/log.go", "go", "package log\n")]
    assert _imports(only_std)["cmd/main.go"] == []


def test_t073_ruby_require_is_stable_and_ignores_gems():
    files = [("app.rb", "ruby", "require 'json'\nrequire 'store'\n"), ("vendor/x/json.rb", "ruby", ""), ("lib/store.rb", "ruby", ""),
             ("spec/store.rb", "ruby", "")]
    assert _imports(files)["app.rb"] == ["lib.store"]


def test_t163_java_static_and_nested_imports_resolve_to_the_class():
    files = [("src/a/b/C.java", "java", "package a.b;\npublic class C { public static void go() {} }\n"),
             ("src/x/Use.java", "java", "package x;\nimport static a.b.C.go;\nclass Use {}\n"),
             ("src/x/Star.java", "java", "package x;\nimport static a.b.C.*;\nclass Star {}\n")]
    found = _imports(files)
    assert found["src/x/Use.java"] == found["src/x/Star.java"] and len(found["src/x/Use.java"]) == 1


def test_t096_type_annotations_win_over_parameter_names():
    assert isinstance(cases._normal("user_id", "str"), str)
    assert isinstance(cases._normal("flag", "str"), str)
    assert isinstance(cases._normal("data", "str"), str)
    assert cases._normal("index", "dict[str, int]") == {"id": 1, "name": "模擬資料"}
    assert cases._normal("user_id", "") == 1 and cases._normal("user_id", "int") == 1        # 沒有註記時照名稱
    assert cases._normal("is_admin", "") is True and isinstance(cases._normal("items", ""), list)


def test_t105_ai_usage_and_prompt_version_changes_are_reported():
    base = {"tools": {}, "settings": {}}
    notes = provenance.differences({**base, "aiModel": "m1"}, {**base, "aiModel": ""})
    assert any("這次有用 AI" in n for n in notes)
    notes = provenance.differences({**base, "aiModel": ""}, {**base, "aiModel": "m1"})
    assert any("這次沒有" in n for n in notes)
    notes = provenance.differences({**base, "aiModel": "m1", "promptVersion": "p2"}, {**base, "aiModel": "m1", "promptVersion": "p1"})
    assert any("提示版本" in n for n in notes)
    assert provenance.differences({**base, "aiModel": "m1", "promptVersion": "p1"}, {**base, "aiModel": "m1", "promptVersion": "p1"}) == []


def test_t136_ruff_severity_table_has_no_dead_entries():
    assert ruff_severity("F821") == Severity.CRITICAL and ruff_severity("E902") == Severity.CRITICAL
    assert ruff_severity("PLE0101") == Severity.HIGH and ruff_severity("F811") == Severity.HIGH
    assert ruff_severity("B006") == Severity.MEDIUM and ruff_severity("E711") == Severity.LOW


def test_no_change_conclusion_closes_low_impact_findings_but_not_severe_ones(tmp_path):
    from codereview.reports import fixreport

    assert fixreport._status_of("不值得修改") == "no_change" and fixreport._status_of("不修改(只是太長)") == "no_change"
    assert fixreport._status_of("接受風險") == "accepted_risk" and fixreport._status_of("wontfix") == "no_change"
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")

    def finding(fp, severity):
        return {"fingerprint": fp, "file_path": "a.py", "line_start": 1, "line_end": 1, "severity": severity, "title": "t",
                "snippet": "x = 1", "rule_id": "CPLX002", "verified": True, "mark": ""}
    low, high = finding("a" * 32, "medium"), finding("b" * 32, "high")
    reason = "只是函式比較長,不影響任何功能;拆開要動到十幾個呼叫端,沒有測試可以證明行為不變。"
    parsed = {"items": [{"task": "T001", "fingerprint": low["fingerprint"], "status": "no_change", "reason": reason},
                        {"task": "T002", "fingerprint": high["fingerprint"], "status": "no_change", "reason": reason},
                        {"task": "T003", "fingerprint": low["fingerprint"], "status": "no_change", "reason": "太長"}]}
    first, second, third = fixreport.verify(parsed, [low, high], tmp_path)
    assert first["verdict"] == "confirmed" and first["action"] == "mark_no_change"
    assert second["verdict"] == "rejected" and "嚴重或高風險" in second["note"]
    assert third["verdict"] == "rejected"
    assert fixreport.summarize([first, second, third])["noChange"] == 1
    sheet = fixreport.report_template([low], "proj", 1, 1, "B1")
    assert "不值得修改" in sheet
