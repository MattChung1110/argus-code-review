"""檢測環境紀錄:這次檢測是用什麼做出來的。

三個月後有人問「當時為什麼判定通過」,要答得出來:程式版本、每個工具的版本、規則有幾條、
AI 用哪個模型與哪一版提示、當時的設定與品質門檻規則。兩次檢測的環境不同時,結果的差異不一定是程式造成的。
"""
from __future__ import annotations

import hashlib
import json
import platform
import sys
from importlib import metadata

PYTHON_TOOLS = ("ruff", "bandit", "radon", "mypy", "pip-audit", "semgrep")


def tool_versions(tools: dict[str, str]) -> dict[str, str]:
    """這次有執行的工具的版本。內建的檢查跟著程式版本;查不到版本的寫「版本不明」。"""
    versions = {}
    for name, state in sorted(tools.items()):
        if state != "ran" or name == "ai":
            continue
        if name in PYTHON_TOOLS:
            try:
                versions[name] = metadata.version(name)
            except metadata.PackageNotFoundError:
                versions[name] = "版本不明"
        elif name in ("gitleaks", "eslint", "npm-audit", "osv-scanner", "cppcheck", "gosec", "brakeman", "git"):
            versions[name] = "外部程式(版本不明)"
        else:
            versions[name] = "內建"
    return versions


def _as_json(value):
    return json.loads(json.dumps(_string_keys(value), sort_keys=True, ensure_ascii=False, default=_stable))


def _string_keys(value):
    """每一層字典的鍵都換成字串:鍵的型別混在一起(1 與 "a")或是 tuple 時,json 的 sort_keys 才排得了。"""
    if isinstance(value, dict):
        return {str(key): _string_keys(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_string_keys(item) for item in value]
    return value


def _stable(value):
    """json 寫不出來的值:set 排好變成清單,其他用 repr。"""
    if isinstance(value, (set, frozenset)):
        return sorted(value, key=repr)
    return repr(value)


def collect(tools: dict[str, str], mode: str, options: dict, ai_model: str, gate_policy: dict) -> dict:
    from codereview import __version__
    from codereview.ai.reviewer import prompt_version
    from codereview.checks.catalog import CATALOG

    rules = "|".join(sorted(f"{c.id}:{','.join(c.rules)}" for c in CATALOG))
    settings = {"mode": mode, **options, "gate": gate_policy}
    return {
        "app": __version__,
        "python": sys.version.split()[0],
        "platform": f"{platform.system()} {platform.release()}",
        "tools": tool_versions(tools),
        "catalogSize": len(CATALOG),
        "catalogHash": hashlib.sha256(rules.encode("utf-8")).hexdigest()[:12],
        "aiModel": ai_model if tools.get("ai") == "ran" else "",
        "promptVersion": prompt_version() if tools.get("ai") == "ran" else "",
        "settings": settings,
        # json 排序所有層的鍵,set 先排好:內容相同的設定不管鍵的順序、PYTHONHASHSEED,都算出同一個雜湊
        "settingsHash": hashlib.sha256(json.dumps(_string_keys(settings), sort_keys=True, ensure_ascii=False, default=_stable)
                                       .encode("utf-8")).hexdigest()[:12],
    }


def differences(current: dict, previous: dict | None) -> list[str]:
    """和上一次檢測的環境比,有哪些不同(這些不同可能讓結果改變,和程式有沒有改無關)。"""
    if not previous:
        return []
    notes = []
    if current.get("app") != previous.get("app"):
        notes.append(f"檢測工具的版本從 {previous.get('app')} 換成 {current.get('app')}。")
    if current.get("catalogHash") != previous.get("catalogHash"):
        notes.append("檢查規則有增減。")
    before, after = previous.get("tools", {}), current.get("tools", {})
    for name in sorted(set(before) | set(after)):
        if name not in after:
            notes.append(f"上次有執行 {name},這次沒有。")
        elif name not in before:
            notes.append(f"這次多執行了 {name}。")
        elif before[name] != after[name]:
            notes.append(f"{name} 的版本從 {before[name]} 換成 {after[name]}。")
    if current.get("settings", {}).get("mode") != previous.get("settings", {}).get("mode"):
        notes.append("檢測方式不同(快速、標準、深度)。")
    labels = {"excludes": "排除的資料夾", "aiExcludes": "不送給 AI 的路徑", "disabledRules": "停用的規則",
              "gate": "品質門檻的規則", "adversarial": "反方審查的開關", "costCap": "AI 費用上限"}
    for key, label in labels.items():
        # 這次的值可能是 set、tuple,上次的是從 JSON 讀回來的 list:都換成 JSON 的樣子再比
        if _as_json(current.get("settings", {}).get(key)) != _as_json(previous.get("settings", {}).get(key)):
            notes.append(f"{label}和上次不同。")
    now_ai, before_ai = current.get("aiModel") or "", previous.get("aiModel") or ""
    if bool(now_ai) != bool(before_ai):
        notes.append("這次有用 AI 審查,上次沒有。" if now_ai else "上次有用 AI 審查,這次沒有。")
    elif now_ai != before_ai:
        notes.append(f"AI 模型從 {before_ai} 換成 {now_ai}。")
    now_prompt, before_prompt = current.get("promptVersion"), previous.get("promptVersion")
    if now_prompt and before_prompt and now_prompt != before_prompt:
        notes.append(f"給 AI 的提示版本從 {before_prompt} 換成 {now_prompt}。")
    return notes
