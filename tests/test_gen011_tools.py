"""第 11 代第 7 輪:補測試(外部檢查工具的執行與結果解讀,用假的工具輸出;問題清單的各種檢視與標記)。"""
from __future__ import annotations

import json
from pathlib import Path


def test_tool_runners_with_fake_output(tmp_path, monkeypatch):
    from codereview.analyzers import more_tools

    monkeypatch.setattr(more_tools.shutil, "which", lambda name: name)
    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)
    osv = {"results": [{"source": {"path": str(tmp_path / "requirements.txt")}, "packages": [{
        "package": {"name": "requests", "version": "2.0", "ecosystem": "PyPI"},
        "groups": [{"ids": ["GHSA-1"], "max_severity": "9.8"}],
        "vulnerabilities": [{"id": "GHSA-1", "summary": "壞掉"}, {"id": "GHSA-2"}]}]}]}
    found, state = more_tools.run_osv(tmp_path, runner=lambda cmd, cwd: json.dumps(osv))
    assert state == "ran" and [f.severity.value for f in found] == ["critical", "high"] and found[0].file_path == "requirements.txt"
    assert more_tools.run_osv(tmp_path, runner=lambda c, w: "不是 JSON")[1] == "failed"
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    assert more_tools.run_osv(tmp_path, runner=lambda c, w: "{}")[1] == "skipped"

    def cppcheck(cmd, cwd):
        report = next(part.split("=", 1)[1] for part in cmd if part.startswith("--output-file="))
        Path(report).write_text(f"{tmp_path / 'a.c'}|3|error|nullPointer|空指標\n亂七八糟\n", encoding="utf-8")

    (tmp_path / "a.c").write_text("int main(){}\n", encoding="utf-8")
    found, state = more_tools.run_cppcheck(tmp_path, runner=cppcheck)
    assert state == "ran" and found[0].rule_id == "CPPCHECK-nullPointer" and found[0].severity.value == "high"
    assert more_tools.run_cppcheck(tmp_path, runner=lambda c, w: None)[1] == "failed"

    gosec = {"Issues": [{"severity": "HIGH", "line": "4-6", "cwe": {"id": "89"}, "file": str(tmp_path / "m.go"),
                         "rule_id": "G201", "details": "SQL 拼接"}, {"file": "/elsewhere/x.go"}]}
    found, state = more_tools.run_gosec(tmp_path, runner=lambda c, w: json.dumps(gosec))
    assert state == "ran" and found[0].line_start == 4 and found[0].cwe == "CWE-89" and len(found) == 1
    assert more_tools.run_brakeman(tmp_path, runner=lambda c, w: "{}")[1] == "skipped"     # 不是 Rails 專案
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "routes.rb").write_text("", encoding="utf-8")
    brakeman = {"warnings": [{"confidence": "High", "warning_type": "SQL", "message": "注入", "file": "app\\x.rb",
                              "line": 7, "cwe_id": [89]}]}
    found, state = more_tools.run_brakeman(tmp_path, runner=lambda c, w: json.dumps(brakeman))
    assert state == "ran" and found[0].file_path == "app/x.rb"


def test_mypy_output_is_read(tmp_path):
    from codereview.analyzers import more_tools

    out = ("a.py:3: error: Incompatible types  [assignment]\n"            # mypy 在專案資料夾裡跑:印的是相對路徑
           "a.py:1: error: Cannot find module  [import-not-found]\nnoise\n")
    found = more_tools.parse_mypy(out, tmp_path)
    assert [f.rule_id for f in found] == ["MYPY-assignment"] and found[0].line_start == 3


def test_findings_views_and_marks():
    from codereview.desktop.findings_model import FindingsModel, build_rows

    base = {"rule_id": "R", "title": "t", "message": "m", "file_path": "a.py", "line_start": 1, "source": "ruff",
            "mark": "", "verified": True, "category": "bug", "severity": "high"}
    states = {"2": {"phase": "act", "resolution": "fixed"}, "3": {"phase": "plan", "followup": True, "parked": True}}
    model = FindingsModel()
    model.set_rows(build_rows([{**base, "fingerprint": str(i)} for i in range(1, 5)] +
                              [{**base, "fingerprint": "5", "verified": False}], states=states))
    seen = {}
    for view in ("open", "reference", "parked", "fresh", "resolved", "followup"):
        model.set_view(view, "")
        seen[view] = sorted(r["fingerprint"] for r in model.rows())
    assert seen["resolved"] == ["2"] and seen["parked"] == ["3"] and seen["followup"] == ["3"]
    assert "2" not in seen["open"] and "3" not in seen["fresh"]
    model.set_view("open", "")
    model.apply_mark("1", "false_positive")
    assert "1" not in [r["fingerprint"] for r in model.rows()]
    model.apply_mark("1", "")
    assert "1" in [r["fingerprint"] for r in model.rows()]


def test_mypy_absolute_windows_paths(tmp_path):
    from codereview.analyzers import more_tools

    out = f"{tmp_path / 'pkg' / 'a.py'}:7:5: error: Name x is not defined  [name-defined]\n"
    found = more_tools.parse_mypy(out, tmp_path)
    assert [(f.file_path, f.line_start, f.rule_id) for f in found] == [("pkg/a.py", 7, "MYPY-name-defined")]
