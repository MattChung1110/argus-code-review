"""資安覆蓋對照表:對照 OWASP Top 10(2021),這套工具每一類檢查到什麼程度。

只准填三種:有檢查(covered)、部分(partial)、沒有(none)。「部分」與「沒有」要寫清楚缺什麼。
這張表的用途是讓人知道「沒有報問題」的範圍到哪裡為止,不是宣傳。
"""
from __future__ import annotations

LEVEL_LABELS = {"covered": "有檢查", "partial": "部分", "none": "沒有"}

OWASP = [
    {"id": "A01", "name": "權限控管失效", "level": "partial",
     "how": "路徑穿越(Python 的資料流分析、測試頁可以重現);會改資料的路由找不到身分檢查時提醒(推測,列為需要人看)。",
     "gap": "誰可以呼叫哪個功能、能不能看到別人的資料,這類權限邏輯沒有規則可以判斷,只有 AI 審查有機會指出。"
            "請不要把「沒有報問題」當成權限沒問題。"},
    {"id": "A02", "name": "加密機制失效", "level": "partial",
     "how": "弱雜湊與弱加密、關閉憑證驗證、用一般亂數產生安全用途的值、寫死的密碼與金鑰。",
     "gap": "金鑰怎麼保管與輪替、資料有沒有加密存放、傳輸有沒有全程加密,從程式碼看不出來。"},
    {"id": "A03", "name": "注入", "level": "covered",
     "how": "SQL、系統指令、程式碼執行、XSS、反序列化。Python 追蹤資料從外部輸入流到危險操作;"
            "其他語言用逐行比對的寫法規則;測試頁可以實際重現。",
     "gap": "Python 的資料流只追單一函式,跨函式的流動會漏。其他語言的規則不知道變數的來源,會有誤報與漏報。"},
    {"id": "A04", "name": "不安全的設計", "level": "none",
     "how": "沒有對應的規則。",
     "gap": "設計層面的問題(缺少速率限制、流程可以被跳過)不是掃描程式碼找得到的,需要人做威脅分析。"},
    {"id": "A05", "name": "安全設定錯誤", "level": "partial",
     "how": "Dockerfile、docker-compose、Kubernetes、GitHub Actions、Terraform、.env 檔;除錯模式;CORS 全開;Cookie 沒有保護。",
     "gap": "只看專案裡的設定檔。伺服器、雲端主控台、資料庫本身的設定看不到。"},
    {"id": "A06", "name": "有漏洞與過時的元件", "level": "partial",
     "how": "有安裝 pip-audit、npm audit 或 OSV-Scanner 時,會比對套件的已知漏洞;另外檢查沒有鎖定版本的套件、"
            "匯入了沒有宣告的套件、宣告了沒有用到的套件;可以匯出 SBOM(CycloneDX)。",
     "gap": "這三個工具都沒安裝、或在離線模式時,這一類完全沒有檢查。請看「檢查項目」頁確認這次有沒有執行。"},
    {"id": "A07", "name": "身分驗證失效", "level": "partial",
     "how": "JWT 不驗簽章、寫死的密碼、把權杖存在 localStorage。",
     "gap": "登入流程本身(密碼強度、鎖定機制、工作階段管理)沒有規則,只有 AI 審查有機會指出。"},
    {"id": "A08", "name": "軟體與資料完整性失效", "level": "partial",
     "how": "不安全的反序列化;GitHub Actions 的 action 沒有用 commit SHA 固定、流程沒有宣告權限;沒有鎖定版本的套件。",
     "gap": "建置與部署流程的完整性(簽章、來源驗證)沒有檢查。"},
    {"id": "A09", "name": "安全紀錄與監控失效", "level": "partial",
     "how": "例外被吞掉、裸 except、檢查函式在出錯時放行、把錯誤細節回給使用者;AI 審查會指出缺少錯誤處理的地方。",
     "gap": "有沒有記錄登入失敗、有沒有告警,沒有規則可以判斷。"},
    {"id": "A10", "name": "伺服器端請求偽造(SSRF)", "level": "partial",
     "how": "Python 追蹤外部輸入有沒有直接當成連線的網址;測試頁可以重現。",
     "gap": "只有 Python,而且只追單一函式。"},
]


# CWE Top 25(2025 年版,MITRE 於 2025-12 公布)。順序就是排名。level 的意思和上面一樣。
CWE_TOP25 = [
    ("CWE-79", "跨站腳本(XSS)", "partial", "Python 追蹤外部輸入進到 HTML 樣板;JS 檢查 innerHTML 與 document.write。", "前端框架裡的樣板、存進資料庫再顯示的,追不到。"),
    ("CWE-89", "SQL 注入", "covered", "Python 追蹤資料流(含跨函式、跨檔案);其他語言比對寫法;測試頁可以重現。", "ORM 的原生查詢片段、執行時才組出來的資料表名稱可能漏。"),
    ("CWE-352", "跨站請求偽造(CSRF)", "partial", "檢查關閉 CSRF 保護的寫法。", "有沒有在每個表單與請求帶上權杖,看不出來。"),
    ("CWE-862", "缺少授權", "partial", "會改資料的路由找不到身分檢查,而專案裡別的路由有(推測);完整檢測時 AI 逐一檢查對外的函式。", "「這筆資料是不是他的」這種權限邏輯,只有 AI 與人看得出來。只有 Python。"),
    ("CWE-787", "越界寫入", "partial", "C/C++ 比對不檢查長度的記憶體操作;有安裝 cppcheck 時更完整。", "沒有 cppcheck 時只有寫法比對。"),
    ("CWE-22", "路徑穿越", "covered", "Python 追蹤外部輸入當成檔案路徑(含字典分派、getattr、模組層的佇列);上傳的檔名直接存。", "只有 Python。"),
    ("CWE-416", "釋放後使用", "none", "沒有對應的檢查。", "要追蹤記憶體的生命週期,需要 cppcheck 或專門的工具。"),
    ("CWE-125", "越界讀取", "partial", "Python:索引多一格(LGC001);C/C++ 靠 cppcheck。", "一般的越界要執行才知道。"),
    ("CWE-78", "作業系統指令注入", "covered", "Python 追蹤資料流;其他語言比對寫法;測試頁可以重現。", "其他語言不知道變數的來源。"),
    ("CWE-94", "程式碼注入", "covered", "eval、exec、動態載入;Python 追蹤資料流。", "樣板引擎的注入只查得到直接組字串的。"),
    ("CWE-120", "不檢查大小的緩衝區複製", "partial", "C/C++ 比對 strcpy、sprintf、gets 這類函式。", "自己寫的複製迴圈查不到。"),
    ("CWE-434", "不受限制的檔案上傳", "partial", "上傳的檔案用原本的檔名直接存、沒有檢查副檔名(UPL001)。", "只認得 .save() 這種寫法;檔案內容有沒有檢查看不出來。只有 Python。"),
    ("CWE-476", "空指標解參考", "partial", "有安裝 mypy 時會查可能是 None 的值;C/C++ 靠 cppcheck。", "沒有型別標註的 Python 查不到。"),
    ("CWE-121", "堆疊緩衝區溢位", "partial", "同 CWE-120。", "同 CWE-120。"),
    ("CWE-502", "不可信資料的反序列化", "covered", "pickle、yaml.load、marshal 等;Python 追蹤資料流。", "自訂的序列化格式查不到。"),
    ("CWE-122", "堆積緩衝區溢位", "partial", "同 CWE-120。", "同 CWE-120。"),
    ("CWE-863", "授權不正確", "none", "沒有固定的檢查。", "授權的邏輯對不對要知道需求;只有 AI 審查與人看得出來。"),
    ("CWE-20", "輸入驗證不足", "partial", "資料流分析會標出「沒有驗證就到危險操作」的輸入;行為比對用邊界值實際執行。", "「該驗證什麼」取決於需求,沒有通用的規則。"),
    ("CWE-284", "存取控制不當", "partial", "同 CWE-862;另外檢查設定檔裡全開的權限。", "同 CWE-862。"),
    ("CWE-200", "敏感資訊洩漏", "partial", "把錯誤細節回給使用者(EXC002)、敏感資料寫進日誌、寫死的密碼與金鑰。", "回應裡多給了哪些欄位,看不出來。"),
    ("CWE-306", "關鍵功能缺少身分驗證", "partial", "整個專案的路由都找不到身分檢查時提醒(AUTH002,推測)。", "身分檢查做在閘道或中介層時會誤報,所以列為需要人看。"),
    ("CWE-918", "伺服器端請求偽造(SSRF)", "partial", "Python 追蹤外部輸入當成連線網址(含跨函式、物件屬性)。", "只有 Python。"),
    ("CWE-77", "指令注入", "covered", "同 CWE-78。", "同 CWE-78。"),
    ("CWE-639", "用使用者可控的鍵繞過授權", "none", "沒有固定的檢查。", "要知道哪個 id 屬於誰;完整檢測時 AI 會檢查。"),
    ("CWE-770", "沒有上限的資源配置", "partial", "會卡死的正規表示式(REDOS001)、迴圈裡查資料庫、沒有逾時的網路連線(Bandit)。", "速率限制、上傳大小上限這類設計層面的看不出來。"),
]


def cwe_matrix(findings: list[dict] | None = None, language: str = "zh_TW") -> list[dict]:
    """CWE Top 25 對照表,加上這次檢測各有幾個問題掛在這個 CWE 上。language 是 en 時用英文。"""
    counts: dict[str, int] = {}
    for d in findings or []:
        if d.get("cwe") and d.get("verified", True) and not d.get("mark"):
            counts[d["cwe"]] = counts.get(d["cwe"], 0) + 1
    rows = [{"rank": rank, "id": cwe, "name": name, "level": level, "levelLabel": LEVEL_LABELS[level], "how": how, "gap": gap,
             "found": counts.get(cwe, 0), "note": f"這次找到 {counts[cwe]} 個。" if counts.get(cwe) else ""}
            for rank, (cwe, name, level, how, gap) in enumerate(CWE_TOP25, 1)]
    if language != "en":
        return rows
    from codereview.trust.coverage_en import CWE_EN

    return [{**r, "name": CWE_EN[r["id"]][0], "how": CWE_EN[r["id"]][1], "gap": CWE_EN[r["id"]][2],
             "levelLabel": LEVEL_LABELS_EN[r["level"]], "note": f"Found {r['found']} this time." if r["found"] else ""}
            for r in rows]


def matrix(tools: dict[str, str] | None = None, mode: str = "", language: str = "zh_TW") -> list[dict]:
    """加上顯示用的文字。tools:這次檢測各工具的狀態,用來提醒供應鏈這次到底有沒有檢查。
    language 是 en 時整張表換成英文(简体中文由畫面或報告整份轉換)。"""
    if language == "en":
        return [_english_row(row, tools, mode) for row in matrix(tools, mode)]
    rows = []
    for row in OWASP:
        item = {**row, "levelLabel": LEVEL_LABELS[row["level"]], "note": ""}
        if row["id"] == "A06" and tools is not None:
            ran = [name for name in ("pip-audit", "npm-audit", "osv-scanner") if tools.get(name) == "ran"]
            if ran:
                item["note"] = "這次有執行:" + "、".join(ran) + "。"
            else:
                item["note"] = "這次沒有執行任何套件漏洞比對工具:已知漏洞這一塊這次沒有檢查,只做了套件宣告與版本鎖定的檢查。"
        if row["id"] == "A01" and tools is not None and tools.get("ai") == "ran" and mode == "full":
            item.update(level="partial", levelLabel=LEVEL_LABELS["partial"],
                        note="這次是完整檢測:AI 逐一檢查了處理外部請求的函式有沒有確認身分與權限。這是 AI 的判斷,列為「很可能」或「需要人看」。")
        rows.append(item)
    return rows


MODE_ORDER = ("quick", "dynamic", "standard", "deep", "full")
RULE_SOURCES = {"bandit", "patterns", "jsbasic", "config", "semgrep", "eslint", "cppcheck", "gosec", "brakeman",
                "hygiene", "deps", "pip-audit", "npm-audit", "osv-scanner", "deep", "supply", "quality"}
CRASH_RULES = ("F82", "E9", "PARSE", "MYPY-")

# (能抓到什麼, 從哪一種檢測方式開始有, 靠哪個檢查(None 表示規則類,一定有做), 怎麼算這次抓到幾個, 即使做了也抓不到的)
CAPABILITIES = [
    ("危險的寫法、弱加密、部署設定、有漏洞的套件", "quick", None,
     lambda d: d["source"] in RULE_SOURCES, "只認得出已知的寫法;換一種寫法就可能認不出來。"),
    ("外部輸入流到危險操作(含經過別的函式、物件屬性)", "quick", "taint",
     lambda d: d["source"] == "taint", "執行時才決定呼叫誰、經過佇列或資料庫的,追不到。只有 Python。"),
    ("寫死的密碼與金鑰", "quick", "secrets",
     lambda d: d["source"] in ("secrets", "gitleaks"), "沒有固定格式的密碼認不出來。"),
    ("一執行就當掉的錯誤:語法、未定義的名稱、型別不合", "quick", "ruff",
     lambda d: d["rule_id"].startswith(CRASH_RULES), "型別不合要有安裝 mypy;動態產生的名稱看不出來。"),
    ("架構與資料庫:循環依賴、太複雜的函式、沒有主鍵的資料表", "quick", None,
     lambda d: d["source"] in ("architecture", "dbschema", "radon", "size") or (d["source"] == "ruff" and not d["rule_id"].startswith(CRASH_RULES)),
     "服務之間的呼叫不在圖上;資料庫結構是從程式推出來的。"),
    ("看得出來會出錯的邏輯:索引超出範圍、互相矛盾的條件、沒檢查就除以長度", "quick", "logic",
     lambda d: d["source"] == "logic", "只認得固定的幾種寫法;大多數邏輯錯誤要靠實測和 AI。只有 Python。"),
    ("邏輯改壞了:同樣的輸入,結果和以前不同", "dynamic", "behaviour",
     lambda d: d["source"] == "behaviour", "模擬資料沒有走到的那幾行抓不到(會列出是哪幾行)。只有 Python。"),
    ("壓力測試:資料一多就變慢得很快、逾時或當掉", "dynamic", "stress",
     lambda d: d["source"] == "stress", "放大的是模擬資料;資料量來自資料庫或檔案的函式測不到。每次最多 40 個函式。只有 Python。"),
    ("專案自己的測試失敗", "dynamic", "tests",
     lambda d: d["source"] == "tests", "要在專案設定打開;測試沒有涵蓋的地方抓不到。"),
    ("AI 讀程式找到的問題:邏輯、錯誤處理、並行、資源、資料一致性", "standard", "ai",
     lambda d: d.get("source") == "ai" and d.get("verified", True), "AI 會漏、也會誤報;同一段程式問兩次,答案不一定相同。"),
    ("這次改過的行,AI 逐行確認", "standard", "ai", None, "只對這次有改的檔案做。"),
    ("跨檔案的問題;第二個 AI 反方審查,推翻站不住腳的問題", "deep", "ai",
     lambda d: d["source"] == "ai" and "反方審查" in d.get("message", ""), "這裡的數字是被反方審查質疑的問題數。"),
    ("固定的模擬資料走不到的分支(AI 替函式設計資料)", "full", "ai", None, "每次最多 40 個函式;AI 設計的資料不一定走得到每個分支。"),
    ("處理外部請求的函式有沒有確認身分與權限", "full", "ai", None, "這是 AI 的判斷,不是規則;找到的問題算在上面的 AI 問題裡。"),
]


# 這次的檢測方式包含、但沒有執行的原因(依工具)
SKIPPED_TEXT = {
    "tests": "沒有執行(到專案設定打開)",
    "behaviour": "沒有執行(已在專案設定關閉,或專案裡沒有 Python)",
    "ai": "沒有執行(AI 沒有設定好)",
    None: "沒有執行(這個專案不適用,或工具沒有安裝)",
}


def _done_text(name: str, caught: int, behaviour: dict, extra: dict) -> str:
    """有做的那一項,這次的結果怎麼寫。caught < 0 表示不是用個數算的。"""
    if name.startswith("固定的模擬資料"):
        return f"{behaviour.get('aiFunctions', 0)} 個函式有 AI 設計的資料"
    if name.startswith("這次改過的行"):
        lines = (extra.get("changes") or {}).get("lines") or {}
        return f"這次改了 {lines.get('changed', 0)} 行,都交給 AI 看過" if lines.get("known") else "有做"
    if caught < 0:
        return "有做"
    return f"抓到 {caught} 個" if caught else "有做,沒有發現問題"


def by_mode(mode: str, tools: dict[str, str], findings: list[dict], extra: dict | None = None,
            language: str = "zh_TW") -> dict:
    """每種檢測方式抓得到什麼,以及這次(mode)實際做了哪些、各抓到幾個。

    回傳 {mode, rows: [{name, since(從第幾種開始,0 起算), did(這次有沒有做), caught(抓到幾個,-1 表示不是用個數算的),
                        text(這次的結果,給人看的), miss(做了也抓不到的)}]}。
    """
    extra = extra or {}
    level = MODE_ORDER.index(mode) if mode in MODE_ORDER else 0
    counted = [d for d in findings if not d.get("mark")]
    behaviour = extra.get("behaviour") or {}
    rows = []
    for name, since, tool, match, miss in CAPABILITIES:
        index = MODE_ORDER.index(since)
        did = level >= index and (tool is None or tools.get(tool) == "ran")
        caught = sum(1 for d in counted if match(d)) if match else -1
        if not did:
            text = "這次的檢測方式不包含這一項" if level < index else SKIPPED_TEXT.get(tool, SKIPPED_TEXT[None])
        else:
            text = _done_text(name, caught, behaviour, extra)
        rows.append({"name": name, "since": index, "did": did, "caught": caught if did else 0, "text": text, "miss": miss})
    if language == "en":
        rows = _english_modes(rows, level, tools, behaviour, extra)
    return {"mode": mode, "level": level, "rows": rows}


def _english_modes(rows: list[dict], level: int, tools: dict[str, str], behaviour: dict, extra: dict) -> list[dict]:
    """「每種檢測方式抓得到什麼」換成英文(順序和 CAPABILITIES 一樣)。"""
    from codereview.trust import coverage_en

    out = []
    for row, (name, _since, tool, _match, _miss), (name_en, miss_en) in zip(rows, CAPABILITIES,
                                                                             coverage_en.CAPABILITIES_EN, strict=True):
        if row["did"]:
            text = coverage_en.done_text(name, row["caught"], behaviour, extra)
        else:
            text = coverage_en.NOT_IN_MODE_EN if level < row["since"] else coverage_en.SKIPPED_EN.get(tool, coverage_en.SKIPPED_EN[None])
        out.append({**row, "name": name_en, "miss": miss_en, "text": text})
    return out


# ---- English(介面切成 English 時,可信度頁與 HTML 報告的 OWASP 對照表用)----
LEVEL_LABELS_EN = {"covered": "Checked", "partial": "Partly", "none": "Not checked"}
OWASP_EN = {
    "A01": ("Broken access control",
            "Path traversal (Python data flow; reproducible on the Test page); a reminder when a route that changes data "
            "has no identity check (a guess, listed as needs a human look).",
            "Who may call which feature, and whether people can see others' data, cannot be judged by rules; only AI "
            "review may point it out. Do not read “no findings” as “access control is fine”."),
    "A02": ("Cryptographic failures",
            "Weak hashes and ciphers, disabled certificate checks, ordinary random numbers used for security, "
            "hard-coded passwords and keys.",
            "How keys are stored and rotated, whether data is encrypted at rest and in transit, cannot be seen in code."),
    "A03": ("Injection",
            "SQL, OS commands, code execution, XSS, deserialisation. Python data flow from external input to dangerous "
            "operations; line-by-line pattern rules for other languages; reproducible on the Test page.",
            "Python data flow follows a single function, so flows across functions can be missed. Rules for other "
            "languages do not know where values come from, so expect false positives and misses."),
    "A04": ("Insecure design", "No matching rules.",
            "Design problems (no rate limiting, steps that can be skipped) are not found by scanning code; they need a "
            "human threat analysis."),
    "A05": ("Security misconfiguration",
            "Dockerfile, docker-compose, Kubernetes, GitHub Actions, Terraform, .env files; debug mode; CORS open to "
            "all; unprotected cookies.",
            "Only config files in the project. Servers, cloud consoles and database settings are not visible."),
    "A06": ("Vulnerable and outdated components",
            "When pip-audit, npm audit or OSV-Scanner is installed, packages are matched against known vulnerabilities; "
            "also unpinned packages, undeclared imports and unused declared packages; SBOM export (CycloneDX).",
            "If none of those tools is installed, or in offline mode, this category is not checked at all. See the Checks "
            "page for whether they ran."),
    "A07": ("Identification and authentication failures",
            "JWTs without signature checks, hard-coded passwords, tokens kept in localStorage.",
            "The login flow itself (password strength, lockout, session handling) has no rules; only AI review may "
            "point it out."),
    "A08": ("Software and data integrity failures",
            "Unsafe deserialisation; GitHub Actions not pinned to a commit SHA or without declared permissions; "
            "unpinned packages.",
            "Build and deploy integrity (signing, source verification) is not checked."),
    "A09": ("Security logging and monitoring failures",
            "Swallowed exceptions, bare except, checks that pass on error, error details returned to users; AI review "
            "points out missing error handling.",
            "Whether failed logins are logged, or alerts exist, cannot be judged by rules."),
    "A10": ("Server-side request forgery (SSRF)",
            "Python data flow checks whether external input is used directly as a URL to connect to; reproducible on "
            "the Test page.",
            "Python only, and only within a single function."),
}


def _english_row(item: dict, tools: dict | None, mode: str) -> dict:
    """一列 OWASP 換成英文(含這次檢測的說明)。"""
    name, how, gap = OWASP_EN[item["id"]]
    note = ""
    if item["id"] == "A06" and tools is not None:
        ran = [n for n in ("pip-audit", "npm-audit", "osv-scanner") if tools.get(n) == "ran"]
        note = ("Ran this time: " + ", ".join(ran) + ".") if ran else (
            "No package vulnerability tool ran this time: known vulnerabilities were not checked; only package "
            "declarations and version pinning were.")
    if item["id"] == "A01" and tools is not None and tools.get("ai") == "ran" and mode == "full":
        note = ("This was a full scan: AI checked each function that handles external requests for identity and "
                "permission checks. This is AI judgement, listed as likely or needs a human look.")
    return {**item, "name": name, "how": how, "gap": gap, "levelLabel": LEVEL_LABELS_EN[item["level"]], "note": note}
