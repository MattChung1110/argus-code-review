"""選用的外部工具:Semgrep、gitleaks、pip-audit。有安裝就執行,沒安裝就跳過並記錄。

每個函式回傳 (問題清單, 狀態);狀態是 "ran"、"skipped"(沒安裝或不適用)或 "failed"。
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path

from codereview.analyzers.base import Runner, relative, run_tool
from codereview.models import Finding, Severity

def _offline() -> bool:
    """設定環境變數 CODEREVIEW_OFFLINE=1 時,跳過需要連網的檢測(Semgrep 規則下載、pip-audit 漏洞資料庫)。"""
    return os.environ.get("CODEREVIEW_OFFLINE") == "1"


_SEMGREP_SEVERITY = {"ERROR": Severity.HIGH, "WARNING": Severity.MEDIUM, "INFO": Severity.LOW}


def _load(output: str | None):
    if not output or not output.strip():
        return None
    try:
        return json.loads(output)
    except ValueError:
        return None


def parse_semgrep(output: str | None, root: Path) -> list[Finding]:
    data = _load(output)
    findings = []
    for item in (data.get("results") or [] if isinstance(data, dict) else []):
        if not isinstance(item, dict) or not item.get("path") or not all(isinstance(item.get(k), dict) for k in ("start", "end")):
            continue                                       # 形狀不對的一筆略過,不要整個工具的結果都丟掉
        extra = item.get("extra", {})
        metadata = extra.get("metadata", {})
        cwe = metadata.get("cwe") or ""
        cwe = cwe[0] if isinstance(cwe, list) and cwe else cwe
        rule = item.get("check_id", "semgrep").rsplit(".", 1)[-1]
        findings.append(Finding(
            rule_id=f"SG-{rule}"[:64], source="semgrep",
            category="security" if metadata.get("category") == "security" or cwe else "bug",
            severity=_SEMGREP_SEVERITY.get(extra.get("severity", "INFO"), Severity.LOW),
            title=extra.get("message", rule).split(".")[0][:120], message=extra.get("message", ""),
            cwe=str(cwe).split(":")[0] if cwe else "",
            file_path=relative(root, item["path"]),
            line_start=item["start"]["line"], line_end=max(item["start"]["line"], item["end"]["line"]),
        ))
    return findings


SEMGREP_COMMAND = ["semgrep", "scan", "--config", "p/default", "--json", "--quiet", "--metrics", "off", "."]


def run_semgrep(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if _offline() or shutil.which("semgrep") is None:
        return [], "skipped"
    # 不能用 --config auto:它要開著 metrics 才能決定規則,和 --metrics off 一起用 Semgrep 會直接報錯結束。
    # 指定規則集就可以關掉 metrics
    output = runner(SEMGREP_COMMAND, root)
    data = _load(output)
    if data is None:
        return [], "failed"
    # 規則集下載失敗、設定錯誤時 --json 仍輸出 {"errors": [...], "results": []}:那是沒檢查成,不是「沒有問題」
    # 個別檔案解析不了、逾時是 level 為 warn 的錯誤:其他檔案照樣檢查過,不能把整次當成失敗
    if isinstance(data, dict) and data.get("errors") and not data.get("results") and any(
            not isinstance(e, dict) or str(e.get("level", "error")).lower() not in ("warn", "warning", "info")
            for e in data["errors"]):
        return [], "failed"
    return parse_semgrep(output, root), "ran"


def parse_gitleaks(output: str | None, root: Path) -> list[Finding]:
    findings = []
    data = _load(output)
    for item in data if isinstance(data, list) else []:
        if not isinstance(item, dict) or not item.get("File"):
            continue
        findings.append(Finding(
            rule_id=f"GL-{item.get('RuleID', 'secret')}"[:64], source="gitleaks", category="security",
            severity=Severity.HIGH, title=item.get("Description") or "偵測到金鑰或密碼",
            message="gitleaks 偵測到疑似金鑰或密碼(內容已遮罩)。",
            risk="寫在程式碼裡的密碼等於公開,任何拿到程式碼的人都能使用。",
            suggestion="把值移到環境變數或密碼管理服務,並更換這組密碼或金鑰。", cwe="CWE-798",
            file_path=relative(root, item["File"]), line_start=item.get("StartLine", 1),
            line_end=item.get("EndLine", item.get("StartLine", 1)), snippet="<REDACTED>",
        ))
    return findings


def run_gitleaks(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if shutil.which("gitleaks") is None:
        return [], "skipped"
    output = runner(["gitleaks", "detect", "--no-git", "--no-banner", "--redact", "--exit-code", "0",
                     "--report-format", "json", "--report-path", "-", "--source", "."], root)
    data = _load(output)
    return (parse_gitleaks(output, root), "ran") if data is not None else ([], "failed")


def parse_pip_audit(output: str | None, requirements: str) -> list[Finding]:
    findings = []
    data = _load(output)
    # 新版輸出 {"dependencies": [...]};舊版直接是那個清單
    packages = data if isinstance(data, list) else (data.get("dependencies") or [] if isinstance(data, dict) else [])
    for package in packages:
        if not isinstance(package, dict) or not package.get("name"):
            continue
        for vuln in package.get("vulns") or []:
            fixed = "、".join(vuln.get("fix_versions", [])) or "尚無修正版"
            findings.append(Finding(
                rule_id=f"DEP-{vuln.get('id', 'vuln')}"[:64], source="pip-audit", category="security",
                severity=Severity.HIGH, title=f"套件 {package['name']} {package.get('version', '')} 有已知漏洞",
                message=(vuln.get("description") or "")[:600] or f"{vuln.get('id')}:已知漏洞。",
                risk="已公開的漏洞通常已有現成的攻擊方式,繼續使用這個版本等於把弱點留在系統裡。",
                suggestion=f"升級 {package['name']} 到已修正的版本:{fixed}。",
                file_path=requirements, line_start=1, line_end=1,
                snippet=f"{package['name']}=={package.get('version', '')}",
            ))
    return findings


_PINNED = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(\[[A-Za-z0-9,._ -]*\])?\s*==\s*([A-Za-z0-9.+!_-]+)\s*(?:;.*)?$")


def pinned_requirements(text: str) -> list[str]:
    """requirements 檔裡固定了版本的套件(名稱==版本),其他一律不要(第 15 代)。

    pip-audit 直接讀專案的 requirements 時會建一個虛擬環境、用 pip 把它們裝起來:原始碼套件的 setup.py、
    -e git+…、本機路徑、--index-url 指到的地方都可能執行或下載別人的程式(AI 深度檢測找到的)。
    這裡只留「名稱==版本」交給 pip-audit 查漏洞資料庫,不安裝任何東西。"""
    out = []
    text = re.sub(r"\\\s*\n", " ", text)              # pip-compile 的行尾續行(\)接回同一行
    for raw in text.splitlines():
        line = re.split(r"\s#", raw, maxsplit=1)[0]                   # 空白或 Tab 後面的 # 是註解
        line = re.sub(r"\s--hash[=\s]\S+", "", line).strip()      # --generate-hashes 的雜湊不影響名稱與版本
        match = _PINNED.match(line)
        if match and not line.startswith(("-", "git+")) and "://" not in line:
            out.append(f"{match.group(1)}=={match.group(3)}")
    return sorted(set(out))


def run_pip_audit(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    import tempfile

    requirements = next((name for name in ("requirements.txt", "requirements-dev.txt")
                         if (root / name).is_file()), None)
    if requirements is None or _offline():
        return [], "skipped"
    try:
        import pip_audit  # noqa: F401
    except ImportError:
        return [], "skipped"
    pinned = pinned_requirements((root / requirements).read_text(encoding="utf-8", errors="replace"))
    if not pinned:
        return [], "skipped"                                   # 沒有固定版本的:不裝就查不了,也不要裝
    with tempfile.TemporaryDirectory(prefix="argus-audit-") as folder:
        safe = Path(folder) / "requirements.txt"
        safe.write_text("\n".join(pinned) + "\n", encoding="utf-8")
        # --no-deps --disable-pip:不建虛擬環境、不用 pip 安裝,只拿名稱與版本去查漏洞資料庫
        output = runner([sys.executable, "-m", "pip_audit", "-r", str(safe), "--no-deps", "--disable-pip", "-f", "json",
                         "--progress-spinner", "off"], root)
    data = _load(output)
    return (parse_pip_audit(output, requirements), "ran") if data is not None else ([], "failed")


TOOL_LABELS = {"ruff": "Ruff", "bandit": "Bandit", "radon": "複雜度分析", "secrets": "密碼外洩掃描",
               "taint": "資料流污點分析", "dbschema": "資料庫結構檢查", "semgrep": "Semgrep",
               "gitleaks": "gitleaks", "pip-audit": "pip-audit(套件漏洞)", "git": "git 變更紀錄",
               "tests": "專案自己的測試", "behaviour": "行為基準比對", "logic": "邏輯檢查", "deep": "結構檢查", "supply": "套件宣告比對"}
