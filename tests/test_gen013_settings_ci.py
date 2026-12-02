"""第 13 代第 10 輪(量測前補齊):設定檔讀不懂、只用本機模型的政策、Ollama 的模型清單、專案測試失敗的說明。

不連網:Ollama 的回應換成假的。
"""
from __future__ import annotations

import io
import json
from contextlib import contextmanager

import pytest


def test_settings_file_that_cannot_be_read(tmp_path):
    from codereview.desktop.settings import DEFAULTS, Settings

    path = tmp_path / "settings.json"
    path.write_text("{壞掉", encoding="utf-8")
    assert Settings(path).values == DEFAULTS
    path.write_text("[1, 2]", encoding="utf-8")
    assert Settings(path).values == DEFAULTS
    path.write_text(json.dumps({"provider": "ollama", "cost_cap": "很多", "unknown": "x", "ollama_model": 3}), encoding="utf-8")
    settings = Settings(path)
    assert settings.values["provider"] == "ollama" and "unknown" not in settings.values
    assert settings.values["ollama_model"] == DEFAULTS["ollama_model"] and settings.cost_cap == 0.0


def test_local_only_policy_blocks_remote_hosts(tmp_path):
    from codereview.desktop import settings as module

    settings = module.Settings(None)
    settings.values.update(ai_policy="local", ollama_host="http://192.0.2.10:11434", provider="claude")
    assert settings.local_only
    with pytest.raises(module.PolicyBlocked):
        settings.make_provider()
    settings.values["ollama_host"] = "http://127.0.0.1:11434"
    assert isinstance(settings.make_provider("claude"), module.OllamaProvider)      # 只准本機:不管選什麼都是 Ollama
    settings.values["ai_policy"] = ""
    assert isinstance(settings.make_provider("ollama", "qwen"), module.OllamaProvider)


def test_ollama_models_reads_the_tag_list(monkeypatch):
    from codereview.desktop import settings as module

    def fake(body):
        @contextmanager
        def opener(url, timeout=2.0):
            yield io.BytesIO(body)
        return opener

    monkeypatch.setattr(module, "open_http", fake(json.dumps({"models": [{"name": "qwen"}, {"name": 3}, "x", {"name": "a"}]}).encode()))
    assert module.ollama_models("http://127.0.0.1:11434/") == ["a", "qwen"]
    monkeypatch.setattr(module, "open_http", fake(b'{"models": "no"}'))
    assert module.ollama_models("http://127.0.0.1:11434") is None
    monkeypatch.setattr(module, "open_http", fake(b"not json"))
    assert module.ollama_models("http://127.0.0.1:11434") is None

    def refused(url, timeout=2.0):
        raise OSError("連不上")

    monkeypatch.setattr(module, "open_http", refused)
    assert module.ollama_models("http://127.0.0.1:11434") is None


def test_project_test_failures_are_explained():
    from codereview.analyzers import ci_checks

    source = "def test_login():\n    assert False\n"
    missing = ci_checks._test_finding(True, "tests/test_a.py", "test_login", "ModuleNotFoundError: No module named 'flask'",
                                      source, "ERROR tests/test_a.py")
    assert missing.rule_id == "CI003" and "flask" in missing.message
    guarded = ci_checks._test_finding(False, "tests/test_a.py", "test_login", "程式碼檢測:擋下連線", source, "FAILED x")
    assert guarded.rule_id == "CI002" and "被防護擋下" in guarded.risk and guarded.line_start == 1
    plain = ci_checks._test_finding(False, "tests/test_a.py", "", "", source, "FAILED x")
    assert plain.message == "這個測試沒有通過。"
    assert ci_checks._not_run(None, "t", "m", "r", "s", "x") == []
    assert ci_checks._not_run("tests/test_a.py", "t", "m", "r", "s", "x")[0].rule_id == "CI003"


def test_project_tests_with_a_custom_command(tmp_path):
    import sys

    from codereview.analyzers import ci_checks

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    sources = {"tests/test_a.py": "def test_a():\n    assert True\n"}
    findings, summary = ci_checks.run_project_tests(tmp_path, sources, timeout=60,
                                                     command=f'"{sys.executable}" -c "import sys; sys.exit(3)"')
    assert summary["state"] == "failed" and findings and findings[0].rule_id == "CI002"
    findings, summary = ci_checks.run_project_tests(tmp_path, sources, timeout=60,
                                                     command=f'"{sys.executable}" -c "print(1)"')
    assert summary["state"] == "passed" and not findings
