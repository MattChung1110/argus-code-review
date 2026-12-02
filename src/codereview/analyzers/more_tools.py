"""更多選用的外部工具:OSV-Scanner(各語言的相依套件)、cppcheck、gosec、Brakeman、mypy。

有安裝才執行。每個函式回傳 (問題清單, 狀態);狀態是 "ran"、"skipped" 或 "failed"。
工具需要寫暫存檔或快取時,一律寫到系統的暫存資料夾,不寫進被檢測的專案。
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

from codereview.analyzers.base import Runner, relative, run_tool
from codereview.models import Finding, Severity


def _json(output: str | None):
    if not output or not output.strip():
        return None
    try:
        return json.loads(output)
    except ValueError:
        return None


def _offline() -> bool:
    return os.environ.get("CODEREVIEW_OFFLINE") == "1"


# ---------------- OSV-Scanner ----------------
def parse_osv(output: str | None, root: Path) -> list[Finding]:
    findings = []
    for result in (_json(output) or {}).get("results", []):
        source = (result.get("source") or {}).get("path", "")
        try:
            manifest = relative(root, source) if source else ""
        except ValueError:
            manifest = Path(source).name
        for package in result.get("packages", []):
            info = package.get("package", {})
            for vuln in package.get("vulnerabilities", []):
                score = max((float(g.get("max_severity") or 0) for g in package.get("groups", [])
                             if vuln.get("id") in g.get("ids", [])), default=0.0)
                severity = Severity.CRITICAL if score >= 9 else Severity.HIGH if score >= 7 or not score \
                    else Severity.MEDIUM if score >= 4 else Severity.LOW
                findings.append(Finding(
                    rule_id=f"OSV-{vuln.get('id', 'vuln')}"[:64], source="osv-scanner", category="security",
                    severity=severity,
                    title=f"套件 {info.get('name', '')} {info.get('version', '')} 有已知漏洞",
                    message=(vuln.get("summary") or vuln.get("details") or f"{vuln.get('id')}:已知漏洞。")[:600],
                    risk="已公開的漏洞通常已有現成的攻擊方式,繼續使用這個版本等於把弱點留在系統裡。",
                    suggestion=f"升級 {info.get('name', '這個套件')} 到已修正的版本(詳見 {vuln.get('id')})。",
                    file_path=manifest, line_start=1, line_end=1,
                    snippet=f"{info.get('name', '')} {info.get('version', '')}({info.get('ecosystem', '')})"))
    return findings


def run_osv(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if _offline() or shutil.which("osv-scanner") is None:
        return [], "skipped"
    output = runner(["osv-scanner", "--format", "json", "-r", "."], root)
    return (parse_osv(output, root), "ran") if _json(output) is not None else ([], "failed")


# ---------------- cppcheck ----------------
_CPPCHECK_SEVERITY = {"error": Severity.HIGH, "warning": Severity.MEDIUM}


def parse_cppcheck(output: str | None, root: Path) -> list[Finding]:
    findings = []
    for line in (output or "").splitlines():
        parts = line.split("|", 4)
        if len(parts) != 5 or not parts[1].isdigit():
            continue
        file, number, severity, rule, message = parts
        if rule in ("missingInclude", "missingIncludeSystem", "unmatchedSuppression", "checkersReport"):
            continue
        try:
            path = relative(root, file)
        except ValueError:
            continue
        findings.append(Finding(
            rule_id=f"CPPCHECK-{rule}"[:64], source="cppcheck", category="bug",
            severity=_CPPCHECK_SEVERITY.get(severity, Severity.LOW), title=f"{rule}:{message}"[:160],
            message=message, file_path=path, line_start=int(number), line_end=int(number)))
    return findings


def run_cppcheck(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if shutil.which("cppcheck") is None:
        return [], "skipped"
    with tempfile.TemporaryDirectory() as temp:
        report = Path(temp) / "cppcheck.txt"
        runner(["cppcheck", "--enable=warning,performance,portability", "--quiet", "--inline-suppr",
                "--template={file}|{line}|{severity}|{id}|{message}", f"--output-file={report}",
                f"--cppcheck-build-dir={temp}", "."], root)
        if not report.exists():
            return [], "failed"
        return parse_cppcheck(report.read_text(encoding="utf-8", errors="replace"), root), "ran"


# ---------------- gosec ----------------
def parse_gosec(output: str | None, root: Path) -> list[Finding]:
    findings = []
    for issue in (_json(output) or {}).get("Issues", []):
        severity = {"HIGH": Severity.HIGH, "MEDIUM": Severity.MEDIUM}.get(issue.get("severity", ""), Severity.LOW)
        line = int(str(issue.get("line", "1")).split("-")[0] or 1)
        cwe = (issue.get("cwe") or {}).get("id") or (issue.get("cwe") or {}).get("ID")
        try:
            path = relative(root, issue.get("file", ""))
        except ValueError:
            continue
        findings.append(Finding(
            rule_id=f"GOSEC-{issue.get('rule_id', 'G000')}", source="gosec", category="security", severity=severity,
            title=f"{issue.get('rule_id', '')}:{issue.get('details', '')}"[:160], message=issue.get("details", ""),
            cwe=f"CWE-{cwe}" if cwe else "", file_path=path, line_start=line, line_end=line))
    return findings


def run_gosec(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if shutil.which("gosec") is None:
        return [], "skipped"
    output = runner(["gosec", "-fmt=json", "-quiet", "-no-fail", "./..."], root)
    return (parse_gosec(output, root), "ran") if _json(output) is not None else ([], "failed")


# ---------------- Brakeman ----------------
def parse_brakeman(output: str | None) -> list[Finding]:
    findings = []
    for warning in (_json(output) or {}).get("warnings", []):
        severity = {"High": Severity.HIGH, "Medium": Severity.MEDIUM}.get(warning.get("confidence", ""), Severity.LOW)
        line = warning.get("line") or 1
        cwe = (warning.get("cwe_id") or [None])[0]
        findings.append(Finding(
            rule_id=f"BRAKEMAN-{warning.get('check_name', warning.get('warning_type', 'warning'))}"[:64].replace(" ", ""),
            source="brakeman", category="security", severity=severity,
            title=f"{warning.get('warning_type', '')}:{warning.get('message', '')}"[:160],
            message=warning.get("message", ""), cwe=f"CWE-{cwe}" if cwe else "",
            file_path=str(warning.get("file", "")).replace("\\", "/"), line_start=line, line_end=line))
    return findings


def run_brakeman(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if shutil.which("brakeman") is None or not (root / "config" / "routes.rb").is_file():
        return [], "skipped"
    output = runner(["brakeman", "-f", "json", "-q", "--no-exit-on-warn", "--no-exit-on-error", "--no-pager", "."], root)
    return (parse_brakeman(output), "ran") if _json(output) is not None else ([], "failed")


# ---------------- mypy ----------------
# 第 11 代:Windows 的絕對路徑開頭有磁碟代號(C:),那個冒號不是檔名的結尾
_MYPY_BLOCKING = re.compile(r"^(?:(?:[A-Za-z]:)?[^:\n]+: )?error: ", re.MULTILINE)
_MYPY_LINE = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\n]+\.pyi?):(?P<line>\d+):(?:\d+:)? error: (?P<message>.*?)(?:\s+\[(?P<code>[\w-]+)\])?$")


def parse_mypy(output: str | None, root: Path) -> list[Finding]:
    findings = []
    for line in (output or "").splitlines():
        match = _MYPY_LINE.match(line.strip())
        if not match:
            continue
        code = match.group("code") or "error"
        if code in ("import-untyped", "import-not-found", "import"):
            continue                       # 缺少型別資訊不是程式的問題
        try:
            path = relative(root, match.group("file"))
        except ValueError:
            continue
        number = int(match.group("line"))
        findings.append(Finding(
            rule_id=f"MYPY-{code}", source="mypy", category="bug", severity=Severity.MEDIUM,
            title=f"型別錯誤:{match.group('message')}"[:160], message=match.group("message"),
            risk="型別對不上時,執行到這裡可能拋出 TypeError 或 AttributeError。",
            suggestion="修正型別,或補上處理 None 與其他型別的分支。",
            file_path=path, line_start=number, line_end=number))
    return findings


def run_mypy(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if importlib.util.find_spec("mypy") is None:
        return [], "skipped"
    with tempfile.TemporaryDirectory() as cache:      # 快取寫在暫存資料夾,不寫進專案
        # 設定檔指到一個空的檔案:不然 mypy 會讀專案的 mypy.ini、setup.cfg、pyproject.toml,
        # 裡面的 plugins = ... 會讓 mypy 用這個程式自己的 Python 匯入專案指定的檔案
        config = Path(cache) / "mypy.ini"
        config.write_text("[mypy]\n", encoding="utf-8")
        output = runner([sys.executable, "-m", "mypy", f"--config-file={config}", "--no-error-summary",
                         "--hide-error-context", "--no-color-output", "--ignore-missing-imports", "--no-incremental",
                         f"--cache-dir={Path(cache) / 'cache'}", "."], root)
    if output is None:
        return [], "failed"
    findings = parse_mypy(output, root)
    # 阻擋性錯誤(同名模組、讀不到檔案)讓 mypy 整個停下來,輸出的 error 行沒有行號:那是沒檢查成,不是「沒有型別錯誤」
    if not findings and _MYPY_BLOCKING.search(output):
        return [], "failed"
    return findings, "ran"
