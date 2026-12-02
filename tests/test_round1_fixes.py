"""修改包第 1 輪(ARGUS-R1-202611242326-92e5da)修掉的問題。每個測試對應一個任務編號,修改前會失敗。"""
from __future__ import annotations

from codereview.ai.redact import mask_secrets
from codereview.analyzers import config_checks, external
from codereview.analyzers.secrets import secret_findings
from codereview.graph import units


def test_t035_mask_covers_json_keys_go_and_env_files():
    assert "hunter2" not in mask_secrets('{"password": "hunter2"}')  # argus: ignore[SEC001] 測試用的假密碼:驗證遮罩與偵測真的抓得到
    assert "abcd1234" not in mask_secrets("{'api_key': 'abcd1234'}")  # argus: ignore[SEC001] 測試用的假密碼:驗證遮罩與偵測真的抓得到
    assert "abcdef" not in mask_secrets('apiKey := "abcdef"')
    assert mask_secrets("PASSWORD=abc123\nexport DB_PASSWORD=p@ss.word\n") == "PASSWORD=<REDACTED>\nexport DB_PASSWORD=<REDACTED>\n"
    assert "tail" not in mask_secrets(r'password = "ab\"cd tail"')            # 跳脫過的引號算在值裡
    # 程式不能被遮:AI 要看得懂
    code = "password = get_password()\n    token=request.headers.get('x')\n"
    assert mask_secrets(code) == code
    assert mask_secrets("a\nsecret = 'value1'\nb").count("\n") == 2          # 行數不變


def test_t036_dockerfile_secret_is_fully_masked():
    for line in ("ENV TOKEN=abc123 ", "ENV PASSWORD=abc123 \\", 'ENV PASSWORD="my pass"', "ENV DB_PASSWORD=secret9 OTHER=x",
                 "ARG API_KEY topsecret"):
        (finding,) = [f for f in config_checks.config_findings("Dockerfile", "FROM a\nUSER app\n" + line + "\n", "dockerfile")
                      if f.rule_id == "CFG-DOCKER-SECRET"]
        assert finding.snippet.endswith("<REDACTED>"), line
        for secret in ("abc123", "my pass", "pass\"", "secret9", "topsecret"):
            assert secret not in finding.snippet, line


def test_t038_semgrep_does_not_combine_auto_config_with_metrics_off(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(external, "_offline", lambda: False)
    monkeypatch.setattr(external.shutil, "which", lambda name: "semgrep")
    external.run_semgrep(tmp_path, runner=lambda command, root: seen.append(command) or '{"results": []}')
    (command,) = seen
    assert "auto" not in command and command[command.index("--metrics") + 1] == "off"
    assert command[command.index("--config") + 1] == "p/default"


def test_t042_secret_is_masked_even_when_generic_mask_changed_the_line():
    key = "AKIA" + "ABCDEFGHIJKLMNOP"
    line = f'url = "postgres://admin:s3cr3tpw@db.internal/app"  # {key}\n'
    findings = secret_findings("settings.py", line)
    assert findings
    for finding in findings:
        assert "s3cr3tpw" not in finding.snippet and key not in finding.snippet


def test_t044_units_found_when_project_lives_under_a_build_folder(tmp_path):
    root = tmp_path / "build" / "repo"
    (root / "svc").mkdir(parents=True)
    (root / "svc" / "pyproject.toml").write_text("[project]\nname='svc'\n", encoding="utf-8")
    (root / "svc" / "dist").mkdir()
    (root / "svc" / "dist" / "pyproject.toml").write_text("", encoding="utf-8")
    found = units.detect(root, [], {})
    assert [u["path"] for u in found["units"]] == ["svc"]                 # 專案裡的 dist 仍然略過


# ---- 測試頁的模擬環境 ----
import json
import textwrap

import pytest

from codereview.trial import replay, runner


TABLE = {"tables": [{"name": "t", "columns": [{"name": "a", "type": "INTEGER"}, {"name": "b", "type": "TEXT"}], "rows": []}]}


@pytest.fixture()
def trial_box(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "work.py").write_text(textwrap.dedent('''
        import os

        def bulk(conn):
            cur = conn.cursor()
            cur.executemany("INSERT INTO t VALUES (%s, %s)", ((i, str(i)) for i in range(3)))
            return cur.execute("SELECT COUNT(*) FROM t").fetchone()[0]

        def move_out(target):
            with open("inside.txt", "w") as handle:
                handle.write("x")
            os.replace("inside.txt", target)
            return "moved"
    '''), encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    yield sandbox, tmp_path
    runner.remove_sandbox(sandbox)


def test_t048_executemany_accepts_a_generator(trial_box):
    sandbox, _ = trial_box
    result = runner.run_case(sandbox, "work", "bulk", {"args": {"conn": "@db"}, "db": TABLE})
    assert result["status"] == "pass", result["exception"]
    assert result["returned"] == "3"


def test_t049_rename_out_of_the_sandbox_is_blocked(trial_box):
    sandbox, outside = trial_box
    victim = outside / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    result = runner.run_case(sandbox, "work", "move_out", {"args": {"target": str(victim)}})
    assert result["status"] == "error" and result["exception"]["type"] == "PermissionError"
    assert victim.read_text(encoding="utf-8") == "keep"


def test_t050_broken_spec_is_not_reported_as_pass(trial_box):
    sandbox, _ = trial_box
    result = runner.run_case(sandbox, "work", "bulk", {"args": {"conn": "@db"}, "db": {"tables": [
        {"name": "t", "columns": [{"name": "a", "type": "INTEGER"}], "rows": [[1, 2, 3]]}]}})      # 資料的欄位數不對
    assert result["status"] != "pass"


def test_t051_t052_generated_test_file_is_valid_python_and_matches_recorded():
    case = {"id": "attack-sql", "state": "done", "verdict": "reproduced", "kind": "attack", "input": json.dumps({"args": {}}),
            "label": "注入\nimport os", "why": 'ends with quote" and """triple""" and ' + chr(92) + 'N{BAD}', "expect": ["sql"], "ops": [],
            "error": "", "returned": ""}
    normal = {**case, "id": "normal", "kind": "normal", "verdict": "pass", "label": "一般",
              "ops": [{"kind": "sql", "text": "SELECT 1 WHERE a = ?   參數:(1,)"}]}
    row = {"module": "m", "name": "f", "path": "m.py", "line": 3, "signature": "def f(\n    a,\n):", "cases": [case, normal]}
    text = replay.build_test_file("C:/p", 'na"""me\nimport sys', [row])
    compile(text, "generated.py", "exec")                                   # 語法正確
    assert "\nimport os" not in text.split("from codereview.trial import replay")[1] and "\nimport sys" not in text
    recorded = replay.recorded({"ops": [{"kind": "sql", "text": "SELECT 1 WHERE a = ?   參數:(1,)"}]})
    assert recorded == ["sql: SELECT 1 WHERE a = ?"] and repr(recorded[0]) in text


# ---- 第二批:中風險 ----
def test_t190_negated_verdicts_are_not_read_as_the_opposite():
    from codereview.reports.fixreport import _status_of

    assert _status_of("已修正(順便加了測試)") == "fixed" and _status_of("誤報") == "false_positive"
    assert _status_of("結論是誤報") == "false_positive"
    for text in ("不是誤報", "未修正", "尚未修正", "not fixed", "unresolved", "還沒修好"):
        assert _status_of(text) not in ("fixed", "false_positive"), text
    assert _status_of("不接受風險") != "accepted_risk"


def test_t195_csv_cells_cannot_start_a_formula():
    from codereview.reports.fixreports import _csv_safe

    assert _csv_safe("=HYPERLINK(1)") == "'=HYPERLINK(1)" and _csv_safe("@x") == "'@x"
    assert _csv_safe("一般標題") == "一般標題" and _csv_safe(3) == 3


def test_t163_t164_t198_wrong_shaped_json_is_tolerated(tmp_path, monkeypatch):
    from codereview.desktop import settings
    from codereview.reports import sbom

    path = tmp_path / "settings.json"
    path.write_text("[]", encoding="utf-8")
    assert settings.Settings(path).values == dict(settings.DEFAULTS)

    class Reply:
        def __enter__(self): return self
        def __exit__(self, *exc): return False
        def read(self): return b'[{"name": 1}]'
    monkeypatch.setattr(settings.urllib.request, "urlopen", lambda *a, **k: Reply())
    assert settings.ollama_models("http://localhost:1") is None

    (tmp_path / "package.json").write_text('{"dependencies": ["a"]}', encoding="utf-8")
    assert isinstance(sbom.build(tmp_path), dict)
    (tmp_path / "package.json").write_text("[]", encoding="utf-8")
    assert isinstance(sbom.build(tmp_path), dict)


def test_t181_t186_t187_missing_or_null_values_do_not_crash(tmp_path):
    from codereview import readonly
    from codereview.reports import fixprompt

    (tmp_path / "now_a_folder").mkdir()
    assert readonly.verify_unchanged(tmp_path, {"now_a_folder": "abc", "gone.py": "abc"}) == ["now_a_folder", "gone.py"]
    finding = {"file_path": "a.py", "line_start": 3, "line_end": None, "severity": "info", "rule_id": "X1", "title": "標題",
               "message": None, "risk": None, "suggestion": None, "verified": True, "mark": "", "fingerprint": "f" * 32}
    lines = fixprompt._problem(finding)
    assert any("標題" in line for line in lines)


def test_t113_npm_error_output_is_a_failure_not_a_clean_result(tmp_path, monkeypatch):
    from codereview.analyzers import extra_checks

    (tmp_path / "package-lock.json").write_text("{}", encoding="utf-8")
    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)
    monkeypatch.setattr(extra_checks.shutil, "which", lambda name: "npm")
    assert extra_checks.run_npm_audit(tmp_path, runner=lambda c, r: '{"error": {"code": "ENOTFOUND"}}') == ([], "failed")
    assert extra_checks.run_npm_audit(tmp_path, runner=lambda c, r: '{"vulnerabilities": {}, "metadata": {}}') == ([], "ran")


def test_t215_forged_result_line_is_ignored(trial_box):
    sandbox, _ = trial_box
    (sandbox / "fake.py").write_text('def shout():\n    print("@@TRIAL_RESULT@@ not json")\n    print("@@TRIAL_RESULT@@ 7")\n    return 1\n', encoding="utf-8")
    result = runner.run_case(sandbox, "fake", "shout", {"args": {}})
    assert isinstance(result, dict) and result["status"] in ("pass", "crash")
