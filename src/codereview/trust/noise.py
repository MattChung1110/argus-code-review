"""常見誤報類別的預篩(第 2 代,採用 Anthropic claude-code-security-review 的做法,MIT 授權;用自己的話重新實作)。

那個工具在把問題交給 AI 確認之前,先用固定的規則篩掉「常常是誤報、或影響很小」的類別,並依檔案類型限定
(例如記憶體安全的問題只對 C/C++ 算數)。Argus 照同樣的想法做,但有三點不同:

- 不刪掉,改成「僅供參考」(verified=False):問題還在清單裡,不計入評級與門檻,並寫出是哪一類、為什麼;
- 只篩「推測出來的」問題:AI 審查、逐行比對與啟發式的規則。資料流追蹤、實際執行、結構上的事實(循環依賴、
  語法錯誤、套件漏洞資料庫)是有證據的,一律不篩;
- 使用者看得到每一類篩了幾個,也可以在專案設定整個關掉或關掉某一類。

參考:https://github.com/anthropics/claude-code-security-review(claudecode/findings_filter.py 的排除類別)
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from codereview.models import Finding


@dataclass(frozen=True)
class NoiseRule:
    key: str
    label: str
    why: str
    pattern: re.Pattern
    # 只在這些副檔名算數(空的表示全部);或除了這些副檔名以外才篩
    only_outside: tuple[str, ...] = ()
    only_inside: tuple[str, ...] = ()
    not_security: bool = False          # 只篩不是資安類的(例如一般欄位缺少輸入驗證)


def _words(*words: str) -> re.Pattern:
    return re.compile("|".join(words), re.IGNORECASE)


RULE_LABELS = {
    "dos": "阻斷服務、資源耗盡",
    "rate": "缺少速率限制",
    "leak": "資源沒有關閉",
    "redirect": "開放重新導向",
    "regex": "正規表示式注入、ReDoS",
    "memory": "記憶體安全(不是 C/C++)",
    "docs": "文件裡的內容",
    "ssrf_html": "HTML 裡的 SSRF",
    "disk_secret": "機密存在本機磁碟",
    "validation": "一般欄位缺少輸入驗證",
}

RULES = (
    NoiseRule("dos", RULE_LABELS["dos"], "這類問題在程式碼層面很難判斷是否真的會發生,多半要看部署與流量;常常是誤報",
              _words(r"denial[- ]of[- ]service", r"\bdos\b", "dos attack", "resource exhaustion",
                     r"(exhaust|overwhelm|overload)\w*.{0,30}(resource|memory|cpu)", r"(infinite|unbounded).{0,20}(loop|recursion)",
                     "memory consumption", "cpu (exhaustion|consumption)", "service (disruption|overload)",
                     "阻斷服務", "資源耗盡", "耗盡(記憶體|資源|CPU)", "無限(迴圈|遞迴)", "無上限的(迴圈|遞迴)",
                     "記憶體(用量|消耗)過", "CPU (用量|消耗)過")),
    NoiseRule("rate", RULE_LABELS["rate"], "速率限制通常在閘道或伺服器設定,不在這段程式碼",
              _words("rate limit", "rate-limit", "throttl", r"unlimited (requests|calls|api)", "速率限制", "流量限制",
                     "請求次數限制", "沒有限制請求次數")),
    NoiseRule("leak", RULE_LABELS["leak"], "檔案或連線沒有關閉屬於資源管理,不是資安漏洞;Python 的 with 與垃圾回收多半會處理",
              _words("resource leak", r"(resource|memory|file) leak", "potential memory leak",
                     r"(database|thread|socket|connection) leak", "unclosed (file|connection|resource)",
                     r"(close|cleanup|release) (the )?(resource|file|connection)", "not (closed|released)",
                     "沒有關閉", "未關閉", "資源洩漏", "沒有釋放", "記憶體洩漏", "連線洩漏")),
    NoiseRule("redirect", RULE_LABELS["redirect"], "開放重新導向的影響通常很小,而且常常是刻意的設計",
              _words("open redirect", "unvalidated redirect", r"redirect (attack|exploit|vulnerability)",
                     "malicious redirect", "開放重新導向", "未驗證的重新導向", "任意重新導向", "惡意重新導向")),
    NoiseRule("regex", RULE_LABELS["regex"], "正規表示式注入與 ReDoS 很少能真的被利用",
              _words("regex injection", "regular expression injection", "redos", "regex dos", "catastrophic backtracking",
                     r"(regex|regular expression) (denial|flooding)", "正規表示式注入", "正則表達式注入", "回溯")),
    NoiseRule("memory", RULE_LABELS["memory"], "有記憶體管理的語言不會有這類問題;只有 C/C++ 才算數",
              _words("buffer overflow", "stack overflow", "heap overflow", "out[- ]of[- ]bounds", "use[- ]after[- ]free",
                     "double free", "null (pointer )?dereference", "integer (overflow|underflow|conversion)", "segfault",
                     r"out[- ]of[- ]bounds (read|write|access)", r"memory (safety|corruption)",
                     r"(bounds|boundary|array[- ]bounds) check", "arbitrary memory (read|write)", "pointer dereference",
                     "緩衝區溢位", "記憶體越界", "釋放後使用", "空指標", "整數溢位"),
              only_outside=(".c", ".cc", ".cpp", ".cxx", ".h", ".hpp")),
    NoiseRule("docs", RULE_LABELS["docs"], "文件(Markdown、純文字)不會被執行;裡面的範例程式碼不是漏洞",
              re.compile(r".", re.DOTALL), only_inside=(".md", ".markdown", ".rst", ".txt")),
    NoiseRule("ssrf_html", RULE_LABELS["ssrf_html"], "HTML 檔在瀏覽器裡執行,沒有伺服器端請求偽造的問題",
              _words("ssrf", "server[- ]side request forgery", "伺服器端請求偽造"), only_inside=(".html", ".htm")),
    # 下面兩類來自 security-review 給 AI 的「不要回報」清單(第 3 代補齊)
    NoiseRule("disk_secret", RULE_LABELS["disk_secret"], "機密怎麼存在磁碟上通常由部署或其他程序管理,不是這段程式碼的漏洞",
              _words(r"(secret|credential|password|key|token)s? (are |is )?(stored|saved|written|kept) (on|to) (the )?disk",
                     r"(plaintext|plain text) (secret|credential|password)s? (in|on) (a )?(file|disk)",
                     "機密存(在|於)(本機)?磁碟", "密碼存(在|於)檔案")),
    NoiseRule("validation", RULE_LABELS["validation"], "一般欄位缺少輸入驗證,沒有證明會造成具體問題前不算數",
              _words(r"(missing|lack of|insufficient|no) input validation", r"input (is )?not validated",
                     "缺少輸入驗證", "沒有驗證輸入", "未驗證輸入"), not_security=True),
)

# 推測出來的來源才篩;有證據的(資料流追蹤、實際執行、結構上的事實、套件漏洞資料庫)不篩
GUESS_SOURCES = {"ai"}
GUESS_PREFIXES = ("PX-", "JS00", "CFG-", "HYG0", "AUTH", "RACE", "DEP002", "LEN00", "CUSTOM-", "AI-")
EVIDENCE_PREFIXES = ("TAINT", "BEH", "STRESS", "ARCH001", "PARSE", "OSV-", "NPM-", "PA-", "GL-", "SEC00", "REQ001")


def is_guess(finding: Finding) -> bool:
    if finding.rule_id.startswith(EVIDENCE_PREFIXES):
        return False
    return finding.source in GUESS_SOURCES or finding.rule_id.startswith(GUESS_PREFIXES)


def _suffix(path: str) -> str:
    name = path.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return "." + name.rsplit(".", 1)[-1] if "." in name else ""


def match(finding: Finding, disabled: set[str] | frozenset = frozenset()) -> NoiseRule | None:
    """這個問題落在哪一個常見誤報類別(沒有就回傳 None)。"""
    if not finding.verified or not is_guess(finding):
        return None
    return match_parts(finding.file_path, finding.title, finding.message, finding.category, disabled)


# 副檔名是 .txt、但其實是建置或相依設定的檔案:docs 規則不能把它們的問題當成「文件裡的範例」
_BUILD_TEXT = re.compile(r"(?:requirements|constraints)[\w.-]*\.txt$|cmakelists\.txt$|.*-lock\.txt$")


def match_parts(path: str, title: str, message: str, category: str,
                disabled: set[str] | frozenset = frozenset()) -> NoiseRule | None:
    """同 match,但直接給欄位(不必先建 Finding;舊檢測的預覽一次要看幾萬筆)。不檢查是不是推測出來的。"""
    suffix = _suffix(path)
    text = f"{title}\n{message}"
    for rule in RULES:
        if rule.key in disabled:
            continue
        if rule.only_inside and suffix not in rule.only_inside:
            continue
        if rule.key == "docs" and _BUILD_TEXT.match(path.replace("\\", "/").rsplit("/", 1)[-1].lower()):
            continue                               # requirements.txt、CMakeLists.txt 是設定檔,不是文件
        if rule.only_outside and suffix in rule.only_outside:
            continue
        if rule.not_security and category == "security":
            continue
        if rule.pattern.search(text):
            return rule
    return None


def preview(rows: list[dict], disabled: set[str] | frozenset = frozenset()) -> dict:
    """舊的檢測(預篩加入之前)如果預篩,會篩掉哪些:只算數字與例子,不改紀錄(第 3 代,P33)。
    rows 是資料庫裡的問題(dict);只看確認過、沒有被標記的。回傳和 apply 一樣的 {類別: {...}}。"""
    counts: dict[str, dict] = {}
    for row in rows:
        if not row.get("verified") or row.get("mark"):
            continue
        rule_id = row.get("rule_id", "")
        if rule_id.startswith(EVIDENCE_PREFIXES) or not (row.get("source") in GUESS_SOURCES
                                                         or rule_id.startswith(GUESS_PREFIXES)):
            continue                     # 先用代號篩掉:大型專案有幾萬筆,不要每一筆都建物件
        rule = match_parts(row.get("file_path", ""), row.get("title", ""), row.get("message", ""),
                           row.get("category", ""), disabled)
        if rule is None:
            continue
        entry = counts.setdefault(rule.key, {"label": rule.label, "why": rule.why, "count": 0, "examples": []})
        entry["count"] += 1
        if len(entry["examples"]) < 5:
            entry["examples"].append({"rule": rule_id, "title": row.get("title", "")[:120],
                                      "location": f"{row.get('file_path', '')}:{row.get('line_start', 0)}"})
    return counts


def apply(findings: list[Finding], enabled: bool = True, disabled: set[str] | frozenset = frozenset()) -> dict:
    """把落在常見誤報類別的問題改成「僅供參考」,說明加上原因。回傳 {類別: {label, why, count, examples}}。"""
    counts: dict[str, dict] = {}
    if not enabled:
        return counts
    for finding in findings:
        rule = match(finding, disabled)
        if rule is None:
            continue
        finding.verified = False
        finding.message += (f"\n常見的誤報類別「{rule.label}」:{rule.why}。已改列為僅供參考,不計入評級與門檻;"
                            "確定是問題的話,可以在專案設定關掉這一類。")
        entry = counts.setdefault(rule.key, {"label": rule.label, "why": rule.why, "count": 0, "examples": []})
        entry["count"] += 1
        if len(entry["examples"]) < 5:
            entry["examples"].append({"rule": finding.rule_id, "title": finding.title[:120],
                                      "location": f"{finding.file_path}:{finding.line_start}"})
    return counts
