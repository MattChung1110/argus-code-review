"""檢測方法的知識庫。

兩個來源合在一起:
  規則檢查  checks/catalog.py 的每一個檢查項目(固定的工具與規則;目錄加了項目,知識庫就多一筆)。
  AI 審查   knowledge/methods.json:AI 遵守的規則、八種問題類別怎麼判斷、以及經過專家提案與挑戰之後採用的檢測方法。
            使用者自己新增的放在資料夾的 knowledge.json(不在程式裡),預設是「候選」,按了納入才會用在檢測。

狀態是「已採用」的 AI 檢測方法會寫進給 AI 的提示(prompt_section),所以知識庫不只是說明,是真的用來檢測的方法。
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime
from pathlib import Path

from codereview.knowledge import rules_data

BUILTIN = Path(__file__).with_name("methods.json")
SEVERITY_NAMES = {"critical": "嚴重", "high": "高", "medium": "中", "low": "低"}
STATUS_NAMES = {"adopted": "已採用", "candidate": "候選", "disabled": "已停用", "rejected": "沒有採用"}
KIND_NAMES = {"rule": "規則檢查", "ai": "AI 檢測方法", "ai-rule": "AI 審查的規則", "ai-category": "AI 看的問題類別", "rejected": "提過但沒有採用",
              "practice": "審查做法"}
FIELDS = ("title", "what", "how", "skip", "bad", "good", "category", "severity")


def user_path() -> Path:
    """使用者自己新增的檢測方法存在哪裡(和檢測紀錄同一個資料夾,不在被檢測的專案裡)。"""
    from codereview.storage.db import data_dir

    return data_dir() / "knowledge.json"


def _load(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def user_file_problem(path: Path | None) -> str:
    """使用者自己新增的檢測方法的檔案有問題時的原因(讀不到、格式不對);沒有這個檔案或正常時是空字串。"""
    if path is None or not path.exists():
        return ""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        return f"讀不到 {path.name}({type(exc).__name__})"
    except ValueError:
        return f"{path.name} 的格式不對(不是正確的 JSON)"
    if not isinstance(data, dict):
        return f"{path.name} 的格式不對(最外層要是物件)"
    return "" if isinstance(data.get("methods", []), list) else f"{path.name} 的格式不對(methods 要是清單)"


def builtin() -> dict:
    return _load(BUILTIN)


def user_methods(path: Path | None) -> list[dict]:
    """使用者自己新增的檢測方法(存在資料夾裡)。"""
    if path is None:
        return []
    methods = _load(path).get("methods")
    if not isinstance(methods, list):               # {"methods": null} 這種:當成沒有,不能讓整個 AI 審查當掉
        return []
    return [m for m in methods if isinstance(m, dict) and m.get("id") and m.get("title")]


def save_user_methods(path: Path, methods: list[dict]) -> None:
    """存使用者的檢測方法。原本的檔案讀不到或格式壞了就不存(丟 ValueError 說明):讀出來是空的,
    存下去會把使用者原本的方法蓋掉。先寫暫存檔再換上,寫到一半中斷也不會留下壞檔。"""
    problem = user_file_problem(path)
    if problem:
        raise ValueError(f"{problem}:先修好或移走這個檔案,再新增方法(不然原本的方法會被蓋掉)。")
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps({"version": 1, "methods": methods}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temp, path)


def new_user_method(existing: list[dict], fields: dict) -> dict:
    """新增一筆使用者的檢測方法。預設是候選:看過、確定要用,再納入。"""
    numbers = [int(m["id"].rsplit("-", 1)[-1]) for m in existing if str(m.get("id", "")).startswith("KB-USER-")
               and m["id"].rsplit("-", 1)[-1].isdigit()]
    entry = {"id": f"KB-USER-{max(numbers, default=0) + 1:03d}", "status": "candidate", "group": "自訂",
             "added": datetime.now().astimezone().strftime("%Y-%m-%d"), "proposed_by": "使用者", "review": ""}
    for key in FIELDS:
        entry[key] = str(fields.get(key, "") or "").strip()
    entry["category"] = entry["category"] or "logic"
    entry["severity"] = entry["severity"] if entry["severity"] in SEVERITY_NAMES else "medium"
    return entry


def adopted_methods(user_path: Path | None = None) -> list[dict]:
    """要寫進 AI 提示的檢測方法:內建裡已採用的,加上使用者納入的。"""
    methods = [m for m in builtin().get("methods", []) if m.get("status") == "adopted"]
    methods += [m for m in user_methods(user_path) if m.get("status") == "adopted"]
    return methods


def prompt_section(user_path: Path | None = None) -> str:
    """加在 AI 審查提示後面的那一段:知識庫裡已採用的檢測方法,每一項含判斷方式與什麼時候不要報。"""
    methods = adopted_methods(user_path)
    if not methods:
        return ""
    lines = ["", "除了上面的原則,請依下面「知識庫」裡的檢測方法逐項檢查。每一項都寫了怎麼判斷、什麼情況不要報;",
             "符合「不要報」的情況就不要回報。依這些方法找到的問題,請在 message 的最後加上(知識庫 代號)。", ""]
    for m in methods:
        line = f"[{m['id']}] {m['title']}:{m.get('what', '')} 判斷:{m.get('how', '')}"
        if m.get("skip"):
            line += f" 不要報:{m['skip']}"
        lines.append(line)
    return "\n".join(lines)


def version(user_path: Path | None = None) -> str:
    """已採用的檢測方法的指紋。方法有增減或改了內容,這個值就會變;AI 審查的快取用它判斷要不要重新審查。"""
    text = json.dumps([[m["id"], m.get("title"), m.get("what"), m.get("how"), m.get("skip")]
                       for m in adopted_methods(user_path)], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def entries(catalog: list, user_path: Path | None = None, mode_labels: dict | None = None) -> list[dict]:
    """知識庫的每一筆(畫面用)。catalog 是 checks.catalog.CATALOG。"""
    data = builtin()
    mode_labels = mode_labels or {}
    out: list[dict] = []
    for check in catalog:
        told = rules_data.explain(check.id, check.tool)
        out.append({
            "id": f"KB-R-{check.id}", "kind": "rule", "kindLabel": KIND_NAMES["rule"], "group": check.group, "title": check.name,
            "what": check.what, "status": "adopted", "statusLabel": STATUS_NAMES["adopted"],
            "how": (told["how"] + "\n\n" if told["how"] else "") + f"由 {check.tool} 執行。" + (f"對應的規則代號:{'、'.join(check.rules)}。" if check.rules else "這一項不直接產生問題,是其他檢查的前提或說明。")
                   + (f"最低需要「{mode_labels.get(check.mode, check.mode)}」檢測。" if check.mode != "quick" else "每一種檢測方式都會執行。")
                   + (f"前提:{check.needs}。" if check.needs else ""),
            "skip": told["skip"], "bad": told["bad"], "good": told["good"], "tool": check.tool, "rules": list(check.rules),
            "languages": list(check.languages) or ["不限語言"], "severity": "", "severityLabel": "", "cwe": "",
            "proposedBy": "", "review": "", "added": "內建", "editable": False})
    for item in data.get("principles", []):
        out.append(_entry(item, "ai-rule", "adopted"))
    for item in data.get("categories", []):
        out.append(_entry({**item, "group": "AI 看的問題類別"}, "ai-category", "adopted"))
    for item in data.get("methods", []):
        out.append(_entry(item, "ai", item.get("status", "adopted")))
    # 參考公開的程式碼審查方法做進系統的做法(第 2、3 代):來源、授權、在 Argus 的哪裡、要不要用 AI
    for item in data.get("practices", []):
        out.append({**_entry(item, "practice", "adopted"), "tool": "Argus", "items": practice_items(item.get("items_from", ""))})
    for item in user_methods(user_path):
        out.append({**_entry(item, "ai", item.get("status", "candidate")), "editable": True})
    for number, item in enumerate(data.get("rejected", []), 1):
        out.append({**_entry({"id": f"KB-X-{number:03d}", "group": "提過但沒有採用", "what": item.get("why", ""),
                              "how": f"在第 {item.get('round', '?')} 輪挑戰被否決。", **item}, "rejected", "rejected")})
    return out


def practice_items(source: str) -> str:
    """審查做法的檢查項目,直接從程式裡用的那一份清單產生(改程式,知識庫跟著變)。"""
    if source == "noise":
        from codereview.trust import noise

        return "\n".join(f"・{r.label}:{r.why}" for r in noise.RULES)
    if source == "dimensions":
        from codereview.reports.review_guide import DIMENSIONS

        return "\n".join(f"・{name}:{question}" for _, name, question, _ in DIMENSIONS)
    if source == "labels":
        from codereview.reports.review_guide import LABEL_WHY, LABELS

        return "\n".join(f"・{LABELS[k]}:{LABEL_WHY[k]}" for k in LABELS)
    if source == "focus":
        from codereview.ai.language_focus import FOCUS, REACT

        names = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript", "java": "Java", "csharp": "C#",
                 "go": "Go", "php": "PHP", "ruby": "Ruby", "c": "C", "cpp": "C++", "kotlin": "Kotlin", "swift": "Swift",
                 "rust": "Rust", "scala": "Scala", "elixir": "Elixir", "groovy": "Groovy", "perl": "Perl", "lua": "Lua", "dart": "Dart"}
        blocks = [names.get(lang, lang) + "\n" + "\n".join(f"・{x}" for x in rows) for lang, rows in FOCUS.items()]
        blocks.append("React(.jsx、.tsx 另外附上)\n" + "\n".join(f"・{x}" for x in REACT))
        return "\n\n".join(blocks)
    if source == "defaults":
        return ("・DEF001 沒有設定時用寫死的機密(金鑰、密碼、token)\n・DEF002 沒有設定時預設成不安全(除錯開、驗證或 CSRF 關、來源 *)\n"
                "・DEF003 安全參數預設 False(verify、check_signature…)\n・DEF004 驗證函式收到空的金鑰或簽章就回傳 True")
    if source == "risk":
        from codereview.trust.change_risk import TOPICS

        return ("高風險:" + "、".join(name for name, _ in TOPICS) + ",或拿掉了檢查(raise、assert、if not、validate…)\n"
                "中風險:改到判斷或計算、新增的檔案、上一版沒有留下內容\n低風險:只改註解或空白、測試、文件、畫面或設定\n"
                "另外標出:沒有對應的測試")
    if source == "exploit":
        return ("・資安問題要寫出具體的攻擊情境(誰、怎麼送、會發生什麼),寫不出來或只寫「無」「N/A」不計入\n"
                "・信心 0.9 以上:確定可以被利用\n・0.8 到 0.9:有明確的利用方式,但要特定條件\n・0.7 到 0.8:可疑,要人確認\n"
                "・低於 0.7:不回報\n\n要看的資安類別\n"
                "・輸入驗證:SQL、系統指令、XXE、樣板、NoSQL 注入,路徑穿越\n"
                "・驗證與授權:繞過登入、權限提升、session 管理、JWT、授權檢查被繞過\n"
                "・加密與機密:寫死的金鑰或密碼、弱演算法、金鑰保存不當、弱亂數、略過憑證檢查\n"
                "・注入與執行程式:不安全的反序列化(pickle、YAML)、eval、XSS\n"
                "・資料外洩:敏感資料或個資寫進紀錄、API 回傳多餘的資料、除錯資訊外洩\n\n不要回報\n"
                "・阻斷服務、資源耗盡、記憶體或 CPU 用量、缺少速率限制\n・機密存在本機磁碟上\n"
                "・不是安全相關的欄位缺少輸入驗證\n・linter、型別檢查或編譯器就會抓到的問題\n"
                "・一般性的程式品質意見(測試、文件),除非專案自己的規範要求\n・具體、可以被利用的漏洞一定要回報,不受上面限制")
    if source == "guidelines":
        from codereview.ai.guidelines import FILES, MAX_CHARS

        return "\n".join(f"・{name}" for name in FILES) + f"\n(依序讀,合計最多 {MAX_CHARS:,} 字)"
    if source == "gates":
        from codereview.trust.scope_report import GATES

        return "\n".join(f"・{text}" for text in GATES.values())
    if source == "challenge":
        return "・推翻一個問題時,要寫出行號與那一行的原文\n・沒有引用的推翻不算數,問題照原樣保留\n・反方審查本身失敗時,AI 的問題改列僅供參考,不會整個不見"
    return ""


def _entry(item: dict, kind: str, status: str) -> dict:
    severity = item.get("severity", "")
    return {"id": item.get("id", ""), "kind": kind, "kindLabel": KIND_NAMES[kind], "group": item.get("group", ""),
            "title": item.get("title", ""), "what": item.get("what", ""), "how": item.get("how", ""), "skip": item.get("skip", ""),
            "bad": item.get("bad", ""), "good": item.get("good", ""), "tool": "AI", "rules": [], "languages": ["不限語言"],
            "status": status, "statusLabel": STATUS_NAMES.get(status, status), "severity": severity,
            "severityLabel": SEVERITY_NAMES.get(severity, ""), "cwe": item.get("cwe", ""), "proposedBy": item.get("proposed_by", ""),
            "review": item.get("review", ""), "added": item.get("added", ""), "editable": False}


def summary(items: list[dict]) -> dict:
    return {"total": len(items), "rules": sum(1 for e in items if e["kind"] == "rule"),
            "ai": sum(1 for e in items if e["kind"] == "ai" and e["status"] == "adopted"),
            "aiRules": sum(1 for e in items if e["kind"] in ("ai-rule", "ai-category")),
            "candidates": sum(1 for e in items if e["status"] == "candidate"),
            "rejected": sum(1 for e in items if e["kind"] == "rejected"),
            "practices": sum(1 for e in items if e["kind"] == "practice")}
