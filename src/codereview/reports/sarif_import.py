"""匯入其他工具的 SARIF 結果(第 7 代的突變,第 25 代轉正)。

CodeQL、Semgrep、ESLint、Trivy 這些工具都能輸出 SARIF 2.1.0。匯入之後,它們的問題和 Argus 的放在同一個清單,
一律是「僅供參考」(不算進健康分數、不會匯出給 AI 代理,要人看過確認),來源寫工具的名稱。
只讀檔案,不執行任何工具;專案資料夾以外的路徑不收。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from urllib.parse import unquote, urlparse

MAX_BYTES = 20 * 1024 * 1024
MAX_RESULTS = 2000
LEVELS = {"error": "high", "warning": "medium", "note": "low", "none": "low"}


def severity_of(level: str, score) -> str:
    """有 security-severity 分數(CodeQL、Trivy)時照分數;沒有時照 level。"""
    try:
        value = float(score)
    except (TypeError, ValueError):
        return LEVELS.get(level or "warning", "medium")
    return "critical" if value >= 9 else "high" if value >= 7 else "medium" if value >= 4 else "low"


def _to_path(uri: str) -> Path | None:
    """file:///C:/x/a.py、file:///home/a.py、src/a.py、src%20x/a.py 都換成路徑;http 之類的回傳 None。"""
    parsed = urlparse(uri)
    if parsed.scheme == "file":
        text = unquote(parsed.path)
        return Path(text[1:] if len(text) > 2 and text[0] == "/" and text[2] == ":" else text)
    if parsed.scheme and len(parsed.scheme) > 1:
        return None
    return Path(unquote(uri))


def _relative(uri: str, root: Path, base: Path) -> str:
    """SARIF 的檔案位置換成專案裡的相對路徑;在專案外面的回傳空字串。"""
    path = _to_path(uri) if uri else None
    if path is None:
        return ""
    if not path.is_absolute():
        path = base / path
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (ValueError, OSError):
        return ""


def _base_of(artifact: dict, bases: dict, root: Path) -> Path:
    """相對路徑從哪裡算:有 uriBaseId 而且 originalUriBaseIds 寫了絕對位置就用它,不然是專案資料夾。"""
    info = bases.get(artifact.get("uriBaseId", "")) if artifact.get("uriBaseId") else None
    path = _to_path(info["uri"]) if isinstance(info, dict) and info.get("uri") else None
    return path if path is not None and path.is_absolute() else root


def _rules(run: dict) -> dict:
    driver = (run.get("tool") or {}).get("driver") or {}
    out = {}
    for rule in driver.get("rules") or []:
        if isinstance(rule, dict) and rule.get("id"):
            out[rule["id"]] = rule
    return out


def _title_and_severity(result: dict, rule: dict, rule_id: str, message: str) -> tuple[str, str]:
    title = ((rule.get("shortDescription") or {}).get("text") or message.split("\n")[0] or rule_id)[:200]
    severity = severity_of(result.get("level") or (rule.get("defaultConfiguration") or {}).get("level", ""),
                           (rule.get("properties") or {}).get("security-severity"))
    return title, severity


def _one(result: dict, tool: str, rules: dict, root: Path, base: dict) -> dict | None:
    location = ((result.get("locations") or [{}])[0] or {}).get("physicalLocation") or {}
    artifact = location.get("artifactLocation") or {}
    path = _relative(artifact.get("uri", ""), root, _base_of(artifact, base, root))
    if not path:
        return None
    region = location.get("region") or {}
    line = max(1, int(region.get("startLine") or 1))
    rule_id = str(result.get("ruleId") or (result.get("rule") or {}).get("id") or "sarif")[:120]
    rule = rules.get(rule_id, {})
    message = ((result.get("message") or {}).get("text") or "")[:2000]
    title, severity = _title_and_severity(result, rule, rule_id, message)
    fingerprint = "sarif:" + hashlib.sha256(f"{tool}|{rule_id}|{path}|{line}|{message}".encode()).hexdigest()[:24]
    return {"fingerprint": fingerprint, "severity": severity, "rule_id": f"{tool[:40]}:{rule_id}", "title": title,
            "message": message,
            "file_path": path, "line_start": line, "line_end": max(line, int(region.get("endLine") or line)),
            "source": "import", "tool": tool[:60], "category": "security" if "security" in str(rule.get("properties", {}))
            else "bug", "verified": False, "mark": "", "status": "new", "confidence": 0.5, "snippet": "",
            "symbol": "", "risk": "", "suggestion": "", "cwe": ""}


def parse(text: str, root: Path | str) -> tuple[list[dict], dict]:
    """回傳 (問題, {tools, total, kept, outside})。格式不對時丟出 ValueError(訊息給使用者看)。"""
    root = Path(root)
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ValueError("這不是 JSON 檔案,讀不出 SARIF 結果。") from exc
    if not isinstance(data, dict) or not isinstance(data.get("runs"), list):
        raise ValueError("找不到 SARIF 的 runs:可能不是 SARIF 格式的檔案。")
    findings, tools, total, outside, passed, malformed = {}, [], 0, 0, 0, 0
    for run in data["runs"]:
        if not isinstance(run, dict):
            continue
        tool = str(((run.get("tool") or {}).get("driver") or {}).get("name") or "SARIF")
        tools.append(tool)
        rules, base = _rules(run), run.get("originalUriBaseIds") or {}
        for result in run.get("results") or []:
            if not isinstance(result, dict):
                continue
            total += 1
            if _not_a_problem(result):              # 檢查通過、不適用,或已經在原始碼裡被抑制的:不是問題
                passed += 1
                continue
            try:
                row = _one(result, tool, rules, root, base)
            except (AttributeError, TypeError, ValueError, KeyError, IndexError, OverflowError):   # 這一筆的欄位形狀不對
                # (locations 是 dict、行號是 Infinity…):略過這一筆,其他照樣匯入
                malformed += 1
                continue
            if row is None:
                outside += 1
            elif len(findings) < MAX_RESULTS:
                findings.setdefault(row["fingerprint"], row)
    return list(findings.values()), {"tools": sorted(set(tools)), "total": total, "kept": len(findings),
                                      "outside": outside, "passed": passed, "malformed": malformed}


def _not_a_problem(result: dict) -> bool:
    """SARIF 2.1.0:kind 不是 fail(pass、notApplicable、informational…)的不是問題;
    suppressions 裡有沒被駁回(status 不是 rejected)的抑制,表示已經有人決定不處理。沒填 kind 的照規格當成 fail。"""
    # 明確代表沒有問題的才略過;review(要人看)、open(工具判斷不了)照樣匯入
    if str(result.get("kind") or "fail") in ("pass", "notApplicable", "informational"):
        return True
    # SARIF 2.1.0:有抑制、而且沒有任何一筆還在審查(underReview)或被駁回(rejected),才算已經抑制
    suppressions = [s for s in result.get("suppressions") or [] if isinstance(s, dict)] \
        if isinstance(result.get("suppressions"), list) else []
    return bool(suppressions) and all(s.get("status") not in ("underReview", "rejected") for s in suppressions)


def read(path: Path | str, root: Path | str) -> tuple[list[dict], dict]:
    path = Path(path)
    if path.stat().st_size > MAX_BYTES:
        raise ValueError(f"檔案太大(超過 {MAX_BYTES // 1024 // 1024} MB),不匯入。")
    return parse(path.read_text(encoding="utf-8-sig", errors="replace"), root)
