"""補充的內建檢查:過長的函式與檔案、沒有鎖定版本的套件、JavaScript/TypeScript 的基本資安寫法,
以及選用的 ESLint 與 npm audit。"""
from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

from codereview.analyzers.base import Runner, relative, run_tool
from codereview.models import Finding, Severity
from codereview.parsing.python_parser import ParsedFile

LONG_FUNCTION = 80
LARGE_FILE = 800


def size_findings(parsed: ParsedFile, line_count: int) -> list[Finding]:
    findings = []
    for symbol in parsed.symbols:
        length = symbol.line_end - symbol.line_start + 1
        if symbol.kind == "function" and length > LONG_FUNCTION:
            name = symbol.qualname.rsplit(".", 1)[-1]
            findings.append(Finding(
                rule_id="LEN001", source="size", category="maintainability", severity=Severity.LOW,
                title=f"函式 {name} 太長({length} 行)", message=f"{name} 有 {length} 行,超過 {LONG_FUNCTION} 行。",
                risk="太長的函式通常同時做好幾件事,很難看懂也很難測試,修改時容易顧此失彼。",
                suggestion="依步驟拆成幾個小函式,每個只做一件事。",
                file_path=parsed.path, line_start=symbol.line_start, line_end=symbol.line_start,
                symbol=symbol.qualname, snippet=f"def {name}(...):  # {length} 行"))
    if line_count > LARGE_FILE:
        findings.append(Finding(
            rule_id="LEN002", source="size", category="maintainability", severity=Severity.LOW,
            title=f"檔案太大({line_count} 行)", message=f"這個檔案有 {line_count} 行,超過 {LARGE_FILE} 行。",
            risk="過大的檔案通常責任過多,多人同時修改時容易衝突。", suggestion="依功能拆成幾個模組。",
            file_path=parsed.path, line_start=1, line_end=1, symbol=parsed.module,
            snippet=f"{parsed.path}  # {line_count} 行"))
    return findings


_REQUIREMENT = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-\[\],]*")


def unpinned_requirements(root: Path) -> list[Finding]:
    """requirements.txt 裡沒有用 == 鎖定版本的套件。"""
    findings = []
    for name in ("requirements.txt", "requirements-dev.txt"):
        path = root / name
        if not path.is_file():
            continue
        for number, raw in enumerate(path.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            # 只略過真正的網址;httpx、httplib2 這些名稱以 http 開頭的套件要照常檢查
            if not line or line.startswith("-") or re.match(r"[a-z+]+://|git\+", line) or "@" in line \
                    or "==" in line.split(";", 1)[0]:          # 分號後面是環境標記(sys_platform == "win32"),不是版本
                continue
            package = _REQUIREMENT.match(line)
            if package:
                findings.append(Finding(
                    rule_id="REQ001", source="deps", category="maintainability", severity=Severity.LOW,
                    title=f"套件 {package.group(0)} 沒有鎖定版本", message=f"{name} 第 {number} 行沒有用 == 指定版本。",
                    risk="每次安裝可能拿到不同版本,今天能跑的程式明天可能因為套件更新而壞掉,也無法重現問題。",
                    suggestion=f"改成明確的版本,例如 {package.group(0)}==x.y.z,並定期更新。",
                    file_path=name, line_start=number, line_end=number, snippet=line))
    return findings


_JS_RULES = [
    ("JS001", "使用 eval 或 new Function 執行字串", Severity.MEDIUM, "CWE-95",
     re.compile(r"\beval\s*\(|\bnew\s+Function\s*\("),
     "字串內容如果來自使用者或網路,等於讓對方在頁面或伺服器上執行任意程式。",
     "改用 JSON.parse 解析資料,或用物件對照表取代動態程式碼。"),
    ("JS002", "直接把內容寫進 innerHTML", Severity.MEDIUM, "CWE-79",
     re.compile(r"\.(?:innerHTML|outerHTML)\s*=|dangerouslySetInnerHTML|\.insertAdjacentHTML\s*\("),
     "內容如果包含使用者輸入,對方可以注入腳本,竊取登入狀態或竄改畫面(XSS)。",
     "改用 textContent,或在放進 HTML 前先做跳脫與過濾。"),
    ("JS003", "使用 document.write", Severity.LOW, "CWE-79",
     re.compile(r"\bdocument\.write(?:ln)?\s*\("),
     "document.write 會直接把字串當成 HTML,容易造成 XSS,也會拖慢頁面載入。",
     "改用 DOM API 建立元素。"),
]


def javascript_findings(path: str, text: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if len(line) > 500 or stripped.startswith(("//", "*", "/*")):
            continue
        for rule_id, title, severity, cwe, pattern, risk, suggestion in _JS_RULES:
            if pattern.search(line):
                findings.append(Finding(
                    rule_id=rule_id, source="jsbasic", category="security", severity=severity, title=title,
                    message=f"第 {number} 行{title}。", risk=risk, suggestion=suggestion, cwe=cwe,
                    file_path=path, line_start=number, line_end=number, snippet=stripped))
    return findings


def _json(output: str | None):
    if not output or not output.strip():
        return None
    try:
        return json.loads(output)
    except ValueError:
        return None


def parse_eslint(output: str | None, root: Path) -> list[Finding]:
    findings = []
    data = _json(output)
    for file in data if isinstance(data, list) else []:
        if not isinstance(file, dict) or not file.get("filePath"):    # 形狀不對的項目略過,不要整個掃描當掉
            continue
        for message in file.get("messages") or []:
            if not isinstance(message, dict):
                continue
            rule = message.get("ruleId") or "syntax"
            line = message.get("line") or 1
            findings.append(Finding(
                rule_id=f"ES-{rule}"[:64], source="eslint", category="bug",
                severity=Severity.MEDIUM if message.get("severity") == 2 else Severity.LOW,
                title=f"{rule}:{message.get('message', '')}"[:160], message=message.get("message", ""),
                file_path=relative(root, file["filePath"]), line_start=line,
                line_end=max(line, message.get("endLine") or line)))
    return findings


def run_eslint(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if shutil.which("eslint") is None:
        return [], "skipped"
    output = runner(["eslint", "-f", "json", "--no-error-on-unmatched-pattern", "."], root)
    # ESLint 的 JSON 一定是「每個檔案一個物件」的清單;不是的話(錯誤物件、0、false)就是沒檢查成
    return (parse_eslint(output, root), "ran") if isinstance(_json(output), list) else ([], "failed")


_NPM_SEVERITY = {"critical": Severity.CRITICAL, "high": Severity.HIGH, "moderate": Severity.MEDIUM}


def parse_npm_audit(output: str | None) -> list[Finding]:
    findings = []
    for name, info in ((_json(output) or {}).get("vulnerabilities") or {}).items():
        fix = info.get("fixAvailable")
        findings.append(Finding(
            rule_id=f"NPM-{name}"[:64], source="npm-audit", category="security",
            severity=_NPM_SEVERITY.get(info.get("severity", ""), Severity.LOW),
            title=f"npm 套件 {name} 有已知漏洞", message=f"{name}({info.get('range', '')})有已公開的漏洞。",
            risk="已公開的漏洞通常已有現成的攻擊方式,繼續使用這個版本等於把弱點留在系統裡。",
            suggestion="執行 npm audit fix 或升級到已修正的版本。" if fix else "目前沒有修正版,評估是否換掉這個套件。",
            file_path="package-lock.json", line_start=1, line_end=1, snippet=f"{name} {info.get('range', '')}"))
    return findings


def run_npm_audit(root: Path, runner: Runner = run_tool) -> tuple[list[Finding], str]:
    if not (root / "package-lock.json").is_file() or os.environ.get("CODEREVIEW_OFFLINE") == "1" \
            or shutil.which("npm") is None:
        return [], "skipped"
    output = runner(["npm", "audit", "--json"], root)
    data = _json(output)
    # npm 連不上 registry 或 lockfile 有問題時也會印 JSON,但內容是 {"error": ...};那不是「檢查過、沒有漏洞」
    if not isinstance(data, dict) or "error" in data or "vulnerabilities" not in data:
        return [], "failed"
    return parse_npm_audit(output), "ran"
