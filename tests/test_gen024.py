"""第 24 代:檢測方式(專案自己的設定檔、只看新的問題、差異審查)。"""
from __future__ import annotations

from pathlib import Path


# ---- 第 1 輪:專案資料夾裡的 .argus.toml ----
def test_project_file_is_read_and_validated(tmp_path):
    from codereview import project_file

    (tmp_path / ".argus.toml").write_text("""[scan]
exclude = ["generated", "../outside", "legacy/old"]
ai_exclude = ["config/secrets"]

[rules.disable]
B101 = "測試裡的 assert 是預期的寫法"
B105 = ""

[rules.severity]
"PX-DEBUG-" = "low"
B602 = "critical"
B603 = "urgent"
""", encoding="utf-8")
    loaded = project_file.load(tmp_path)
    assert loaded["exclude"] == ["generated", "legacy/old"] and loaded["ai_exclude"] == ["config/secrets"]
    assert [d["rule"] for d in loaded["disable"]] == ["B101"]
    assert loaded["severity"] == {"PX-DEBUG-": "low", "B602": "critical"}
    assert len(loaded["problems"]) == 3                                       # ../outside、B105 沒有理由、urgent
    assert project_file.rule_level("PX-DEBUG-JS", loaded["severity"]) == "low"
    assert project_file.rule_level("B999", loaded["severity"]) == ""


def test_broken_project_file_does_not_stop_the_scan(tmp_path):
    from codereview import project_file

    (tmp_path / ".argus.toml").write_text("[scan\nexclude = 1", encoding="utf-8")
    loaded = project_file.load(tmp_path)
    assert loaded["exclude"] == [] and "讀不懂" in loaded["problems"][0]
    assert project_file.load(tmp_path / "nope")["found"] is False


def test_scan_applies_the_project_file(store, tmp_path):
    from codereview import project_options
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "p"
    (root / "generated").mkdir(parents=True)
    (root / "app.js").write_text("function f() {\n  debugger;\n  eval(x)\n}\n", encoding="utf-8")
    (root / "generated" / "out.js").write_text("eval(y)\n", encoding="utf-8")
    (root / ".argus.toml").write_text('[scan]\nexclude = ["generated"]\n\n[rules.disable]\nJS001 = "eval 只在內部工具裡用"\n\n'
                                      '[rules.severity]\n"PX-DEBUG-JS" = "high"\n', encoding="utf-8")
    options = ScanOptions(behaviour=False, run_tests=False, **project_options.project_fields(store, root))
    result = run_scan(root, store, "quick", options=options)
    rules = {(f.rule_id, f.file_path, f.severity.value) for f in result.findings}
    assert not any(path.startswith("generated/") for _rule, path, _sev in rules)
    assert not any(rule == "JS001" for rule, _path, _sev in rules)
    assert ("PX-DEBUG-JS", "app.js", "high") in rules



# ---- 第 2 輪:基準檔 ----
def test_baseline_round_trip(tmp_path):
    import pytest

    from codereview import baseline

    rows = [{"fingerprint": "a", "severity": "high"}, {"fingerprint": "b", "severity": "low", "mark": "false_positive"},
            {"fingerprint": "c", "severity": "critical", "verified": False}]
    path = tmp_path / "base.json"
    assert baseline.write(path, rows) == 1
    known = baseline.load(path)
    assert known == {"a"}
    later = rows + [{"fingerprint": "d", "severity": "critical"}, {"fingerprint": "e", "severity": "medium"}]
    new = baseline.new_findings(later, known)
    assert [f["fingerprint"] for f in new] == ["d", "e"] and [f["fingerprint"] for f in baseline.blocking(new)] == ["d"]
    (tmp_path / "bad.json").write_text("{\"format\": \"other\"}", encoding="utf-8")
    with pytest.raises(ValueError, match="不是 Argus 的基準檔"):
        baseline.load(tmp_path / "bad.json")


def test_cli_baseline_gate(tmp_path, monkeypatch, capsys):
    from codereview import cli

    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.js").write_text("function f(x) {\n  eval(x)\n}\n", encoding="utf-8")
    base = tmp_path / "base.json"
    assert cli.main(["scan", str(root), "--mode", "quick", "--write-baseline", str(base)]) == 0
    assert "記下" in capsys.readouterr().out and base.is_file()
    assert cli.main(["scan", str(root), "--mode", "quick", "--baseline", str(base), "--gate"]) == 0   # 沒有新的問題
    (root / "b.js").write_text("const q = 'SELECT * FROM t WHERE id = ' + id\nexec(q + cmd)\n", encoding="utf-8")
    code = cli.main(["scan", str(root), "--mode", "quick", "--baseline", str(base), "--gate"])
    out = capsys.readouterr().out
    assert "基準之外新出現" in out and code == cli.GATE_FAILED



# ---- 第 3 輪:只看這次改到的行 ----
def _git(cwd, *args):
    import subprocess

    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


def test_changed_lines_and_cli(tmp_path, capsys):
    import shutil

    import pytest

    if shutil.which("git") is None:
        pytest.skip("沒有安裝 git")
    from codereview import cli, gitinfo

    root = tmp_path / "repo"
    root.mkdir()
    (root / "a.js").write_text("function f(x) {\n  eval(x)\n}\n", encoding="utf-8")        # 原本就有的問題
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", ".")
    _git(root, "commit", "-q", "-m", "init")
    _git(root, "switch", "-q", "-c", "feature")
    (root / "a.js").write_text("function f(x) {\n  eval(x)\n}\nfunction g(y) {\n  eval(y)\n}\n", encoding="utf-8")
    (root / "b.js").write_text("exec('ls ' + dir)\n", encoding="utf-8")                      # 還沒加進 git 的新檔案
    changed = gitinfo.changed_lines(root, "main")
    assert changed["lines"] == {"a.js": {4, 5, 6}} and changed["new"] == {"b.js"}
    rows = [{"file_path": "a.js", "line_start": 2}, {"file_path": "a.js", "line_start": 5}, {"file_path": "b.js", "line_start": 1}]
    assert gitinfo.on_changed_lines(rows, changed) == rows[1:]
    code = cli.main(["scan", str(root), "--mode", "quick", "--since", "main", "--only-changed-lines"])
    out = capsys.readouterr().out
    assert "落在改到的行上的問題" in out and code == 0



# ---- 第 4 輪:整個檔案略過 ----
def test_ignore_file_directive():
    from codereview.models import Finding, Severity
    from codereview.trust import suppress

    text = "// argus: ignore-file[JS001, JS002] 這是產生出來的檔案,會在建置時重新產生\nlet a = 1\n" + "x\n" * 50 + "eval(y)\n"
    other = "// argus: ignore-file[JS001]\neval(z)\n"                       # 沒有理由:不生效,而且被報出來

    def finding(path, rule, line):
        return Finding(rule_id=rule, source="jsbasic", category="security", severity=Severity.MEDIUM, title="t", message="m",
                       file_path=path, line_start=line, line_end=line, snippet="eval")

    kept, suppressed = suppress.apply([finding("gen.js", "JS001", 53), finding("gen.js", "PX-EVAL-JS", 53),
                                       finding("other.js", "JS001", 2)], {"gen.js": text, "other.js": other})
    assert [s["rule"] for s in suppressed] == ["JS001"]
    assert sorted(f.rule_id for f in kept) == ["JS001", "PX-EVAL-JS", "SUP001"]



# ---- 第 5 輪:畫面上看得到 .argus.toml ----
def test_backend_shows_the_project_file(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    backend = Backend(store)
    backend.openProject(str(root))
    assert backend.projectFile["found"] is False
    (root / ".argus.toml").write_text('[scan]\nexclude = ["gen"]\n\n[rules.disable]\nB101 = "測試裡的 assert"\n\n[rules.severity]\nB999 = "urgent"\n',
                                      encoding="utf-8")
    import os
    import time

    later = time.time() + 5
    os.utime(root / ".argus.toml", (later, later))                           # 修改時間變了才重讀
    view = backend.projectFile
    assert view["found"] and view["exclude"] == ["gen"] and view["disable"] == ["B101:測試裡的 assert"]
    assert len(view["problems"]) == 1


# ---- 第 6 輪:CI 範本 ----
def test_ci_templates_mention_the_legacy_options_and_stay_valid_yaml():
    import yaml

    from codereview import ci_template

    for kind in ci_template.KINDS:
        for lang in ("zh_TW", "zh_CN", "en"):
            text = ci_template.template(kind, lang)
            yaml.safe_load(text)
            assert "--only-changed-lines" in text and "--baseline" in text
    assert "fetch-depth: 0" in ci_template.template("github")



# ---- 第 7 輪:補測試 ----
def test_project_file_merges_with_desktop_settings(store, tmp_path):
    from codereview import project_options

    root = tmp_path / "p"
    root.mkdir()
    store.add_project(root)
    store.set_project_settings(root, excludes=["vendor2"], disabled_rules=[{"rule": "B101", "reason": "畫面上停用的"}])
    (root / ".argus.toml").write_text('[scan]\nexclude = ["gen", "vendor2"]\n\n[rules.disable]\nB101 = "檔案裡也停用"\nB102 = "另一條規則"\n',
                                      encoding="utf-8")
    fields = project_options.project_fields(store, root)
    assert fields["excludes"] == ("vendor2", "gen")
    assert [d["rule"] for d in fields["disabled_rules"]] == ["B101", "B102"]
    assert fields["disabled_rules"][0]["reason"] == "畫面上停用的"                 # 畫面上的設定在前,不重複


def test_ignore_file_in_a_python_string_is_not_a_directive():
    from codereview.trust import suppress

    text = 'HELP = "寫 # argus: ignore-file[B307] 理由 就會整個檔案略過"\nvalue = eval(x)\n'
    assert suppress.directives(text, "a.py") == []


def test_changed_lines_outside_git(tmp_path):
    from codereview import gitinfo

    changed = gitinfo.changed_lines(tmp_path)
    assert changed["error"] and changed["lines"] == {} and gitinfo.on_changed_lines([{"file_path": "a", "line_start": 1}], changed) == []


# ---- 第 9 輪:補強 ----
def test_disabling_security_rules_is_reported(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "p"
    root.mkdir()
    (root / "a.py").write_text("x = 1\n", encoding="utf-8")
    (root / ".argus.toml").write_text('[rules.disable]\nB602 = "我們的指令都是寫死的"\nLEN001 = "長函式先不管"\n\n'
                                      '[rules.severity]\n"PX-SQL-" = "low"\n', encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    audit = sorted(f.title for f in result.findings if f.rule_id == "ARG001")
    assert audit == [".argus.toml 關掉或調低了資安規則 B602", ".argus.toml 關掉或調低了資安規則 PX-SQL-"]   # LEN001 不是資安規則
