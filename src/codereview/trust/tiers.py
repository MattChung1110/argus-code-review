"""可信度分級:每個問題有多大把握,以及憑什麼。

分級看的是「證據的種類」,不是 AI 自己報的信心數字:

  已確認(confirmed)  有兩個以上互相獨立的來源指到同一處;或它是結構上的事實(循環依賴、語法錯誤、
                      合併衝突標記、套件漏洞資料庫的紀錄);或用模擬資料實際重現過。
  很可能(likely)     單一來源,但那個來源是看語法結構或資料流的分析器(不是逐行比對);
                      或 AI 找到、引用的程式碼核對無誤、而且信心高。
  需要人看(review)   逐行比對的寫法規則、啟發式的檢查、AI 信心不高、或被反方審查質疑過。

「已確認」的意思是「這個寫法確實存在,而且不只一個來源這樣判斷」,不代表它一定可以被攻擊。
"""
from __future__ import annotations

from collections import defaultdict

from codereview.findings.merge import sources_of

TIER_LABELS = {"confirmed": "已確認", "likely": "很可能", "review": "需要人看"}
TIER_ORDER = {"confirmed": 0, "likely": 1, "review": 2}

# 結構上的事實:不是推測,是直接觀察到的
FACT_RULES = ("ARCH001", "PARSE", "HYG001", "SEC00", "GL-", "PA-", "NPM-", "OSV-", "REQ001", "DB001", "DB002", "CI002", "CI003", "BEH002")
# 看語法結構或資料流的分析器
PRECISE_SOURCES = {"taint", "dataflow", "bandit", "ruff", "mypy", "radon", "dbschema", "architecture", "semgrep",
                   "eslint", "cppcheck", "gosec", "brakeman", "parser", "size", "secrets", "gitleaks", "pip-audit",
                   "npm-audit", "osv-scanner", "deps", "tests", "behaviour", "logic", "deep", "supply",
                   "notebook"}    # 第 18 代:notebook 的程式格用語法樹檢查
# 從結構推測的:沒有執行、沒有追資料,只是「看起來像」。一律要人確認
HEURISTIC_PREFIXES = ("DEAD001", "AUTH", "RACE", "DEP002", "TST001", "ARCH003", "LIC", "CUSTOM-")
# 逐行比對或啟發式
PATTERN_PREFIXES = ("PX-", "JS00", "TPL0", "CFG-", "HYG", "DB006", "DB007", "DB008", "ARCH002", "LEN00", "CI001")
AI_HIGH = 0.8


def _family(category: str) -> str:
    """互相可以佐證的類型:資安類算一家,其餘各自一家。"""
    return "security" if category == "security" else category


def _corroborates(other: dict, d: dict) -> bool:
    """other 能不能佐證 d:不同的來源、確認過、同一家類型、行範圍有重疊(前後差一行也算)。"""
    return (other is not d and other["source"] != d["source"] and other.get("verified", True)
            and _family(other["category"]) == _family(d["category"])
            and other["line_start"] <= d.get("line_end", d["line_start"]) + 1
            and d["line_start"] <= other.get("line_end", other["line_start"]) + 1)


def grade(findings: list[dict], reproduced: set[str] | None = None) -> dict[str, dict]:
    """findings:問題(dict,含 fingerprint)。reproduced:用模擬資料重現過的問題指紋。

    回傳 {指紋: {"tier", "label", "basis": [依據], "sources": [佐證的來源]}}。
    """
    reproduced = reproduced or set()
    # 同一個檔案、行範圍有重疊、同一家類型、來源不同 → 互相佐證
    by_file: dict[str, list[dict]] = defaultdict(list)
    for d in findings:
        by_file[d["file_path"]].append(d)
    result = {}
    for d in findings:
        rule, source = d["rule_id"], d["source"]
        # 同一行另一個工具也回報、已經合進這個問題的(findings/merge.py),一樣是獨立的佐證
        merged = set(sources_of(d.get("also_reported"))) if d.get("verified", True) else set()
        others = sorted(({o["source"] for o in by_file[d["file_path"]] if _corroborates(o, d)} | merged) - {source})
        basis: list[str] = []
        if d["fingerprint"] in reproduced:
            tier = "confirmed"
            basis.append("在測試頁用模擬資料實際重現過:注入的資料原封不動進到了危險操作。")
        elif not d.get("verified", True):
            tier = "review"
            basis.append("AI 對這個問題的信心不足,或反方審查認為它可能不是問題。" if source == "ai"
                         else "這個結果還沒有被確認。")
        elif others:
            tier = "confirmed"
            basis.append(f"有 {len(others) + 1} 個互相獨立的來源指到同一處:{'、'.join([source, *others])}。")
        elif rule.startswith(FACT_RULES):
            tier = "confirmed"
            basis.append("這是直接觀察到的事實(例如循環依賴、語法錯誤、寫在檔案裡的金鑰、漏洞資料庫的紀錄),不是推測。")
        elif source == "ai":
            confidence = float(d.get("confidence", 0))
            if confidence >= AI_HIGH:
                tier = "likely"
                basis.append(f"只有 AI 找到。AI 引用的程式碼已經核對確實存在,它自己的信心是 {confidence:.0%}。")
            else:
                tier = "review"
                basis.append(f"只有 AI 找到,而且它自己的信心只有 {confidence:.0%}。")
            basis.append("AI 可能誤解程式的用意;沒有其他工具佐證。")
        elif rule.startswith(HEURISTIC_PREFIXES):
            tier = "review"
            basis.append("這是從程式的結構推測的:沒有執行,也不知道程式之外的情況(例如身分檢查做在閘道、函式被別的專案呼叫)。"
                         "它指出的是「值得確認的地方」,不是確定的問題。")
        elif rule.startswith(PATTERN_PREFIXES):
            tier = "review"
            basis.append("這是逐行比對寫法的規則:只看這一行長什麼樣子,不知道變數的值從哪裡來。寫法存在,但不一定有風險。")
        elif source == "taint-lite":                     # 第 19 代:Python 以外的資料流
            tier = "review"
            basis.append("這是逐行追到的資料流:追得到外部輸入經過變數、傳給函式(部分語言包含其他檔案的函式)之後流到這裡,"
                         "但不認得自己寫的檢查函式。中間如果有檢查,這個問題可能不成立。")
        elif source in PRECISE_SOURCES:
            tier = "likely"
            basis.append(f"由 {source} 判定。它分析的是語法結構或資料的流向,不是單純比對文字;沒有第二個來源佐證。")
        else:
            tier = "review"
            basis.append(f"由 {source} 判定,這個來源的準確度還沒有評估過。")
        if tier != "confirmed" and d.get("mark"):
            basis.append("已經有人標記過這個問題。")
        result[d["fingerprint"]] = {"tier": tier, "label": TIER_LABELS[tier], "basis": basis,
                                    "sources": [source] + others}
    return result


def summarize(grades: dict[str, dict], findings: list[dict]) -> dict:
    """各級的數量(只算還沒處理、沒被標記的)。"""
    counts = {"confirmed": 0, "likely": 0, "review": 0}
    for d in findings:
        if d.get("mark"):
            continue
        tier = grades.get(d["fingerprint"], {}).get("tier")
        if tier:
            counts[tier] += 1
    return counts
