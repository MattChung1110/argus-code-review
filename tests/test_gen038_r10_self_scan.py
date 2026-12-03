"""第 38 代第 10 輪:結束量測時自我檢測多了 3 個高、1 個中,都是誤報或故意的樣本。

- 英文顯示名稱表 {"secrets": "Secrets"}:值就是鍵的名字,不是密碼(SEC001)
- 連線字串的密碼位置是佔位字(protocol://user:password@host):知識庫寫的是佔位字不算,規則要照做(SEC005)
- 冒煙測試樣本專案故意放的假密碼、知識庫說明的文字:用 argus: ignore 標明原因
"""
from __future__ import annotations

from pathlib import Path

from codereview.analyzers.secrets import secret_findings
from codereview.trust import suppress

ROOT = Path(__file__).resolve().parents[1]


def _rules(text: str) -> list[str]:
    return [f.rule_id for f in secret_findings("app/settings.py", text)]


def test_a_value_that_is_the_key_name_is_not_a_password():
    assert _rules('SOURCE_NAMES = {"bandit": "Bandit", "secrets": "Secrets"}\n') == []
    assert _rules('LABELS = {"token": "Token"}\n') == []


def test_real_passwords_next_to_display_names_are_still_reported():
    assert _rules('DB = {"password": "s3cr3t-Pa55word"}\n') == ["SEC001"]
    assert _rules('secret = "secrets2024!"\n') == ["SEC001"]


def test_placeholder_password_in_a_connection_string_is_not_reported():
    assert _rules('url = "protocol://user:password@host"\n') == []
    assert _rules('url = "postgres://admin:changeme@db.local/app"\n') == []


def test_real_password_in_a_connection_string_is_still_reported():
    assert _rules('url = "postgres://admin:Tr0ub4dor3@db.local/app"\n') == ["SEC005"]


def test_this_project_has_no_high_secret_findings_in_its_own_source():
    findings, sources = [], {}
    for path in (ROOT / "src" / "codereview").rglob("*.py"):
        rel = path.relative_to(ROOT).as_posix()
        sources[rel] = path.read_text(encoding="utf-8")
        findings += secret_findings(rel, sources[rel])
    kept, _ = suppress.apply(findings, sources)
    assert [(f.file_path, f.line_start, f.rule_id) for f in kept if f.severity.value in ("critical", "high")] == []
