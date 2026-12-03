"""Ruff:常見錯誤與陷阱。使用 --no-cache,避免在被檢測專案寫入快取。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from codereview.analyzers.base import Runner, relative, run_tool
from codereview.models import Finding, Severity

# F、E9:一定是錯的;B、PLE、PLW:容易出錯的寫法;BLE、E722:例外處理;
# SIM115:開檔沒有關;DTZ:沒有時區的時間;ASYNC:async 函式裡會卡住的呼叫;RUF006:沒有留著的背景工作;
# E711、E712、E721:和 None、True、型別的比較方式錯了。
SELECT = "F,E9,E722,B,BLE,PLE,PLW,SIM115,DTZ,ASYNC,RUF006,E711,E712,E721"
HIGH_CODES = {"F811", "F632", "F701", "F702", "F706", "F707"}      # F821 到 F823 在 CRASH_CODES,先被判成嚴重


CRASH_CODES = ("E9", "F821", "F822", "F823")       # 語法錯誤、用到沒有定義的名稱:程式一執行到那裡就會當掉


def ruff_severity(code: str) -> Severity:
    if code.startswith(CRASH_CODES):
        return Severity.CRITICAL
    if code.startswith("PLE") or code in HIGH_CODES:
        return Severity.HIGH
    if code.startswith(("B", "BLE", "PLW", "E722", "SIM115", "ASYNC", "RUF006", "DTZ")):
        return Severity.MEDIUM
    return Severity.LOW


def _category(code: str) -> str:
    if code.startswith(("E722", "BLE")):
        return "error-handling"
    if code.startswith(("F", "E9", "PLE", "B", "SIM115", "ASYNC", "RUF006", "DTZ", "E711", "E712", "E721")):
        return "bug"
    return "maintainability"


def parse_ruff(output: str | None, root: Path) -> list[Finding]:
    if not output or not output.strip():
        return []
    findings = []
    for item in json.loads(output):
        code = item.get("code") or "E999"
        start = item["location"]["row"]
        end = (item.get("end_location") or {}).get("row", start)
        findings.append(Finding(
            rule_id=code, source="ruff", category=_category(code), severity=ruff_severity(code),
            title=f"{code}:{item['message']}", message=item["message"],
            file_path=relative(root, item["filename"]), line_start=start, line_end=max(start, end),
        ))
    return findings


def run_ruff(root: Path, runner: Runner = run_tool) -> list[Finding]:
    from codereview.discovery import DEFAULT_EXCLUDED

    # 第 38 代:Ruff 自己就不看 site-packages 這類資料夾;代理的工作資料夾(.claude/worktrees 是整個專案的複本)、
    # 草稿與 plotdeps 也不看,和 Argus 的預設範圍一樣(結果本來就會被濾掉,只是白白多花時間)
    cmd = [sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache", "--exit-zero",
           "--output-format", "json", "--select", SELECT, "--extend-exclude", ",".join(sorted(DEFAULT_EXCLUDED)), "."]
    return parse_ruff(runner(cmd, root), root)


def suggest_fix(root: Path, path: str, rule: str, runner: Runner = run_tool) -> str:
    """Ruff 對這個檔案、這條規則能自動修的地方:回傳 unified diff(沒有可以自動修的就是空字串)。

    用 --fix --diff:Ruff 只把會怎麼改印出來,不寫回檔案(本工具不修改被檢測的專案)。只用安全的修補,不加 --unsafe-fixes。
    """
    if not rule or not path or Path(path).is_absolute() or ".." in Path(path).parts:
        return ""
    cmd = [sys.executable, "-m", "ruff", "check", "--isolated", "--no-cache", "--select", rule, "--fix", "--diff", path]
    output = runner(cmd, root) or ""
    if not output.lstrip().startswith(("---", "diff")):
        return ""
    kept = [line for line in output.splitlines() if not line.startswith(("Would fix", "Found "))]
    return "\n".join(kept).strip("\n") + "\n"     # 只去頭尾的空行;「 」是原檔空白行的上下文,不能吃掉
