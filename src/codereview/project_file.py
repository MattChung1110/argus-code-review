"""專案資料夾裡的 .argus.toml(第 24 代):團隊共用、跟著程式碼進版本控制的檢測設定。

畫面上的「專案設定」只存在這台電腦;.argus.toml 放在專案裡,CI、命令列、每個人的 Argus 都讀同一份。
兩邊都有時合併(排除的資料夾、停用的規則取聯集;嚴重度以 .argus.toml 為準)。

    [scan]
    exclude = ["generated", "legacy/old_api"]       # 不檢查的資料夾(名稱或相對路徑)
    ai_exclude = ["config/secrets"]                  # 不送給 AI 的路徑
    include = [".work", "lib/site-packages"]         # 第 38 代:把預設不檢測的資料夾加回來(.claude、.work、site-packages、
                                                     # plotdeps、備份、巢狀的 git worktree…);名稱或相對路徑

    [rules.disable]
    B101 = "測試裡的 assert 是預期的寫法"            # 停用的規則:一定要寫理由,沒寫理由的不生效

    [rules.severity]
    "PX-DEBUG-JS" = "low"                            # 調整嚴重度:critical / high / medium / low

只讀,不會寫入專案。檔案寫錯時不中斷檢測,在檢測紀錄寫明哪裡錯。
"""
from __future__ import annotations

import re
import tomllib
from pathlib import Path

FILE_NAME = ".argus.toml"
LEVELS = ("critical", "high", "medium", "low")
MAX_BYTES = 200_000
_RULE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,60}$")


def load(root: Path | str) -> dict:
    """回傳 {exclude, ai_exclude, disable: [{rule, reason}], severity: {rule: level}, problems: [...]};沒有檔案時都是空的。"""
    empty = {"exclude": [], "include": [], "ai_exclude": [], "disable": [], "severity": {}, "problems": [], "found": False}
    path = Path(root) / FILE_NAME
    if not path.is_file() or path.is_symlink():
        return empty
    try:
        raw = path.read_bytes()[:MAX_BYTES].decode("utf-8", errors="replace")
        data = tomllib.loads(raw)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        return {**empty, "found": True, "problems": [f"{FILE_NAME} 讀不懂({exc}),這次沒有套用。"]}
    result = {**empty, "found": True}
    scan = data.get("scan") if isinstance(data.get("scan"), dict) else {}
    result["exclude"] = _paths(scan.get("exclude"), "scan.exclude", result["problems"])
    result["include"] = _paths(scan.get("include"), "scan.include", result["problems"])
    result["ai_exclude"] = _paths(scan.get("ai_exclude"), "scan.ai_exclude", result["problems"])
    rules = data.get("rules") if isinstance(data.get("rules"), dict) else {}
    result["disable"] = _disabled(rules.get("disable"), result["problems"])
    result["severity"] = _severity(rules.get("severity"), result["problems"])
    return result


def _paths(value, name: str, problems: list[str]) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        problems.append(f"{FILE_NAME} 的 {name} 要是字串的清單,這一項沒有套用。")
        return []
    clean = []
    for item in value:
        item = item.strip().replace("\\", "/").strip("/")
        if not item or item.startswith("..") or ":" in item:
            problems.append(f"{FILE_NAME} 的 {name} 裡「{item}」不是專案裡的路徑,略過。")
            continue
        clean.append(item)
    return clean


def _disabled(value, problems: list[str]) -> list[dict]:
    if value is None:
        return []
    if not isinstance(value, dict):
        problems.append(f"{FILE_NAME} 的 [rules.disable] 要寫成「規則 = \"理由\"」,這一項沒有套用。")
        return []
    out = []
    for rule, reason in value.items():
        if not _RULE.match(str(rule)):
            problems.append(f"{FILE_NAME} 的 [rules.disable] 裡「{rule}」不是規則代號,略過。")
        elif not isinstance(reason, str) or len(reason.strip()) < 4:
            problems.append(f"{FILE_NAME} 停用 {rule} 沒有寫理由(至少 4 個字),沒有生效。")
        else:
            out.append({"rule": str(rule), "reason": reason.strip()[:300], "from": FILE_NAME})
    return out


def _severity(value, problems: list[str]) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        problems.append(f"{FILE_NAME} 的 [rules.severity] 要寫成「規則 = \"low\"」,這一項沒有套用。")
        return {}
    out = {}
    for rule, level in value.items():
        if not _RULE.match(str(rule)) or str(level).lower() not in LEVELS:
            problems.append(f"{FILE_NAME} 的 [rules.severity] 裡「{rule} = {level}」看不懂(嚴重度要是 {'、'.join(LEVELS)}),略過。")
            continue
        out[str(rule)] = str(level).lower()
    return out


def rule_level(rule_id: str, severity: dict[str, str]) -> str:
    """這條規則被調整成什麼嚴重度;寫的是前綴(PX-DEBUG-)時,以最長的前綴為準。沒有調整回傳空字串。"""
    if rule_id in severity:
        return severity[rule_id]
    matches = [prefix for prefix in severity if prefix.endswith(("-", "_")) and rule_id.startswith(prefix)]
    return severity[max(matches, key=len)] if matches else ""


# 第 24 代第 9 輪:被檢測的專案可以用 .argus.toml 把資安規則關掉或調低。這是正常的需求(誤報很多的規則),
# 但也可能被拿來藏問題:關掉或調低資安規則時,在檔案上報一個「低」的提醒,審查的人看得到是誰、為什麼關的
SECURITY_PREFIXES = ("B", "SEC", "TAINT", "PX-SQL", "PX-CMD", "PX-EVAL", "PX-DESER", "PX-TLS", "PX-CRYPTO", "CFG-", "NB0",
                     "TPL0", "PKG", "AUTH", "UPL", "REDOS")


def audit_findings(root: Path | str) -> list:
    """ARG001:.argus.toml 停用或調低了資安相關的規則(一條一個,列出理由)。"""
    from codereview.models import Finding, Severity

    loaded = load(root)
    if not loaded["found"]:
        return []
    text = (Path(root) / FILE_NAME).read_text(encoding="utf-8", errors="replace").splitlines()
    risky = [(d["rule"], f"停用,理由:{d['reason']}") for d in loaded["disable"]]
    risky += [(rule, f"嚴重度改成 {level}") for rule, level in loaded["severity"].items() if level in ("low", "medium")]
    out = []
    for rule, what in risky:
        if not rule.startswith(SECURITY_PREFIXES):
            continue
        line = next((i for i, row in enumerate(text, 1) if row.strip().strip('"').startswith(rule)), 1)
        out.append(Finding(rule_id="ARG001", source="config", category="security", severity=Severity.LOW,
                           title=f".argus.toml 關掉或調低了資安規則 {rule}", message=f"{FILE_NAME} 第 {line} 行:{rule} {what}。",
                           risk="資安規則被關掉後,這一類的問題不會再出現在清單裡;如果理由不成立,真的問題就被藏起來了。",
                           suggestion="確認理由是否成立;能用單行的 argus: ignore[規則] 理由 略過個別的地方,就不要整條規則關掉。",
                           file_path=FILE_NAME, line_start=line, line_end=line, snippet=text[line - 1].strip()[:200] if text else ""))
    return out
