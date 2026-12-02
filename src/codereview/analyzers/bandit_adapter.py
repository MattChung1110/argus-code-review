"""Bandit:Python 資安檢測。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from codereview.analyzers.base import Runner, relative, run_tool
import re

from codereview.discovery import IGNORED_DIRS
from codereview.models import Finding, Severity

# 第 30 代:B105–B107(寫死的密碼)報出來的值。真實專案裡大多是 password = ''(還沒設定)、
# 欄位的中文說明('密碼雜湊 不可查回')或 token 的種類(bearer)這類不是密碼的字
_PASSWORD_RULES = ("B105", "B106", "B107")
_REPORTED = re.compile(r"Possible hardcoded password: '(?P<value>.*)'\s*$")  # argus: ignore[SEC001] 比對 Bandit 訊息的樣式,不是密碼
_NOT_SECRET = re.compile(r"(?i)^(?:|\s+|\*+|x+|none|null|true|false|bearer|basic|token|password|secret|changeme|"
                         r"your[_-]?\w*|example\w*|placeholder|test\w*|dummy|fake|<[^>]*>|\$\{[^}]*\}|%\([^)]*\)s)$")


def _not_a_password(item: dict) -> bool:
    """Bandit 說「可能是寫死的密碼」,但值顯然不是:空字串、佔位字、中文說明、型別名稱。"""
    if item.get("test_id") not in _PASSWORD_RULES:
        return False
    from codereview.analyzers.hygiene import is_test_path

    if is_test_path(str(item.get("filename", "")).replace("\\", "/")):
        return True                      # 測試裡的帳密是測試資料('wrong'、'valid'、'synthetic');真的金鑰格式另外會報
    reported = _REPORTED.search(item.get("issue_text", ""))
    if reported is None:
        return False
    value = reported.group("value")
    return bool(_NOT_SECRET.match(value)) or not value.isascii() or len(value) < 4


def bandit_severity(severity: str, confidence: str) -> Severity:
    if severity == "HIGH" and confidence == "HIGH":
        return Severity.CRITICAL
    return {"HIGH": Severity.HIGH, "MEDIUM": Severity.MEDIUM}.get(severity, Severity.LOW)


def parse_bandit(output: str | None, root: Path) -> list[Finding]:
    if not output or not output.strip():
        return []
    try:
        data = json.loads(output)
    except ValueError as exc:                     # 版本不相容、崩潰、警告混進輸出:說清楚是哪個工具、輸出了什麼
        raise ValueError(f"bandit 的輸出不是合法的 JSON:{output[:200]!r}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"bandit 的輸出格式不符(最外層不是物件):{output[:200]!r}")
    findings = []
    for item in data.get("results", []):
        if _not_a_password(item):
            continue
        lines = item.get("line_range") or [item["line_number"]]
        cwe = (item.get("issue_cwe") or {}).get("id")
        findings.append(Finding(
            rule_id=item["test_id"], source="bandit", category="security",
            severity=bandit_severity(item["issue_severity"], item["issue_confidence"]),
            title=f"{item['test_id']}:{item['issue_text']}", message=item["issue_text"],
            file_path=relative(root, item["filename"]),
            line_start=min(lines), line_end=max(lines),
            cwe=f"CWE-{cwe}" if cwe else "",
        ))
    return findings


def run_bandit(root: Path, runner: Runner = run_tool) -> list[Finding]:
    excludes = ",".join(f"*/{d}/*" for d in sorted(IGNORED_DIRS))
    cmd = [sys.executable, "-m", "bandit", "-r", ".", "-f", "json", "-q", "-x", excludes]
    return parse_bandit(runner(cmd, root), root)
