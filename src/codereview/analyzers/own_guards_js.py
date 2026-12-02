"""沒有用專案自己的安全函式:JavaScript、TypeScript 版(第 3 代,規則 GUARD001)。

和 Python 版(own_guards.py)同一個做法(參考 Anthropic claude-code-security-review 的審查步驟,MIT):
先找出專案自己定義、名稱像是把關的函式,看它們在哪些危險操作之前被用過;同一類操作在別處都先用它、
這裡卻沒有,就提出來。JavaScript 沒有資料流追蹤,所以這裡逐行比對:
- 危險操作:寫進 HTML(innerHTML、dangerouslySetInnerHTML、document.write)、組 SQL、執行指令、轉址、讀寫檔案。
- 「用過」:同一行呼叫了把關函式,或前面幾行用把關函式算出來的變數在這一行用到。
- 只看有放進變數或運算結果的地方(整行都是寫死的文字不算)。
規則找到的問題(innerHTML、組 SQL…)如果那一行其實先經過了把關函式,改列為僅供參考並寫明原因。
"""
from __future__ import annotations

import re
from collections import defaultdict

from codereview.analyzers.own_guards import MIN_USES, guard_name
from codereview.models import Finding, Severity

JS_SUFFIXES = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")
DEFINE = re.compile(r"(?:\bfunction\s+([A-Za-z_$][\w$]*)\s*\(|\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*"
                    r"(?:async\s+)?(?:function\b|\([^)]*\)\s*=>|[A-Za-z_$][\w$]*\s*=>)|"
                    r"^\s*(?:export\s+)?(?:async\s+)?([A-Za-z_$][\w$]*)\s*\([^)]*\)\s*\{)")
SINKS = {
    "html": re.compile(r"\.(?:innerHTML|outerHTML)\s*=|dangerouslySetInnerHTML|\.insertAdjacentHTML\s*\(|document\.write\s*\("),
    "sql": re.compile(r"\.(?:query|execute|raw)\s*\(\s*(?:`[^`]*\$\{|['\"][^'\"]*['\"]\s*\+)", re.IGNORECASE),
    # exec 只認單獨呼叫或 child_process 的;regex.exec(str) 是正規表示式,不是執行指令
    "cmd": re.compile(r"(?<![\w$.])exec\s*\(|\b(?:child_?process|cp|childProcess)\.exec\s*\("
                      r"|\b(?:execSync|spawn|spawnSync|execFile)\s*\("),
    "redirect": re.compile(r"\bres\.redirect\s*\(|\b(?:window\.)?location(?:\.href)?\s*=(?!=)"),
    "path": re.compile(r"\bfs\.\w+\s*\(|\bres\.sendFile\s*\(|\bcreateReadStream\s*\("),
}
KIND_TEXT = {"html": "寫進 HTML", "sql": "組 SQL 查詢", "cmd": "執行系統指令", "redirect": "轉址", "path": "讀寫檔案"}
# 規則找到的問題對應哪一類危險操作(用來把「其實有先經過把關函式」的改列僅供參考)
RULE_KIND = {"JS002": "html", "PX-SQL-": "sql", "PX-CMD-": "cmd"}
ASSIGN = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:await\s+)?([A-Za-z_$][\w$.]*)\s*\(")
STRINGS = re.compile(r"""'(?:[^'\\]|\\.)*'|"(?:[^"\\]|\\.)*"|`[^`$]*`""")


def _dynamic(rest: str) -> bool:
    """危險操作後面放的是變數或運算結果(不是整段寫死的文字):樣板字串裡有 ${},或拿掉字串之後還有名稱。"""
    return "${" in rest or bool(re.search(r"[A-Za-z_$]", STRINGS.sub("", rest)))
LOOKBACK = 12
LONG_LINE = 2000          # 比這個長的多半是壓縮過或產生出來的程式


def _is_test_file(path: str) -> bool:
    lower = path.replace("\\", "/").lower()
    return bool(re.search(r"(^|/)(tests?|__tests__|spec)/|\.(test|spec)\.\w+$", lower))


def defined_guards(sources: dict[str, str]) -> dict[str, str]:
    found: dict[str, str] = {}
    for path, text in sources.items():
        if _is_test_file(path):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if len(line) > LONG_LINE:
                continue
            for match in DEFINE.finditer(line):
                name = next((g for g in match.groups() if g), "")
                if name and guard_name(name) and not name.lower().startswith("test") \
                        and name not in ("if", "for", "while", "switch", "catch", "function"):
                    found.setdefault(name, f"{path}:{number}")
    return found


# 每一類危險操作,名稱要有哪些字的把關函式才算數:checkAuth、isValidId 對 innerHTML 沒有作用
KIND_GUARD = {
    "html": re.compile(r"sanitiz|escape|clean|purif|bleach|safe", re.IGNORECASE),
    "sql": re.compile(r"escape|quote|sanitiz|clean|safe", re.IGNORECASE),
    "cmd": re.compile(r"quote|escape|sanitiz|safe|allow|whitelist|valid", re.IGNORECASE),
    "redirect": re.compile(r"safe|valid|allow|whitelist", re.IGNORECASE),
    "path": re.compile(r"normaliz|check_?path|safe|valid|allow", re.IGNORECASE),
}


def _handed_value(sink: str, rest: str) -> str:
    """危險操作真正交出去的值從哪裡開始:dangerouslySetInnerHTML={{ __html: 值 }};insertAdjacentHTML(位置, 值);
    spawn(指令, [值…])、execFile(指令, [值…]) 先跳過指令名稱。其他的就是緊接在後面的值。"""
    if "dangerouslySetInnerHTML" in sink:
        return re.sub(r"^\s*=\s*\{\{\s*__html\s*:", "", rest)
    if "insertAdjacentHTML" in sink or re.search(r"\b(?:spawn|spawnSync|execFile)\s*\($", sink):
        return re.sub(r"^\s*[^,()]*,\s*\[?", "", rest)
    return rest


def _guard_on_line(value: str, guards: set[str], recent: dict[str, str], kind: str = "") -> str:
    """交給危險操作的值(危險操作後面那一段)是不是直接用了把關函式,或前面由把關函式算出來的變數;
    回傳那個函式,沒有就回傳空字串。只看緊接著的值:isValidId(id) ? userHtml : '' 交出去的不是把關過的值。"""
    fits = KIND_GUARD.get(kind)
    value = value.lstrip()
    for name in guards:
        if (fits is None or fits.search(name)) and re.match(rf"(?:[\w$]+\.)*{re.escape(name)}\s*\(", value):
            return name
    for variable, guard in recent.items():
        if (fits is None or fits.search(guard)) and re.match(rf"{re.escape(variable)}\b(?!\s*[?(])", value):
            return guard
    return ""


def scan_sites(sources: dict[str, str], guards: set[str]) -> list[dict]:
    """每一個危險操作:{path, line, kind, guard(用了哪個把關函式,沒有就空), text, dynamic}。"""
    sites = []
    for path, text in sources.items():
        if _is_test_file(path):
            continue
        recent: dict[str, tuple[str, int]] = {}
        for number, line in enumerate(text.splitlines(), 1):
            if len(line) > LONG_LINE:
                continue
            assigned = ASSIGN.search(line)
            if assigned and assigned.group(2).split(".")[-1] in guards:
                recent[assigned.group(1)] = (assigned.group(2).split(".")[-1], number)
            recent = {v: g for v, g in recent.items() if number - g[1] <= LOOKBACK}
            for kind, pattern in SINKS.items():
                if not (sink := pattern.search(line)):
                    continue
                guard = _guard_on_line(_handed_value(sink.group(0), line[sink.end():]), guards,
                                       {v: g[0] for v, g in recent.items() if g[1] != number}, kind)
                sites.append({"path": path, "line": number, "kind": kind, "guard": guard, "text": line.strip()[:300],
                              "dynamic": _dynamic(line.split(pattern.search(line).group(0), 1)[-1])})
    return sites


def _rule_kind(rule_id: str) -> str:
    return next((kind for prefix, kind in RULE_KIND.items() if rule_id.startswith(prefix)), "")


def analyze(sources: dict[str, str], findings: list[Finding]) -> list[Finding]:
    """sources:{路徑: 內容}(只放 JS/TS)。回傳 GUARD001 問題;findings 裡落在「有先經過把關函式」那一行的規則問題,
    在這裡改列為僅供參考(直接改)。"""
    sources = {p: t for p, t in sources.items() if p.lower().endswith(JS_SUFFIXES)}
    guards = defined_guards(sources)
    if not guards:
        return []
    sites = scan_sites(sources, set(guards))
    uses: dict[tuple[str, str], int] = defaultdict(int)
    for site in sites:
        if site["guard"]:
            uses[(site["guard"], site["kind"])] += 1
    guarded_at = {(s["path"], s["line"], s["kind"]): s["guard"] for s in sites if s["guard"]}
    for finding in findings:
        through = guarded_at.get((finding.file_path, finding.line_start, _rule_kind(finding.rule_id)))
        if through and finding.verified:
            finding.verified = False
            finding.message += f"\n值先經過專案自己的 {through}() 才交給這個操作;先列為僅供參考。確認 {through}() 真的有把關即可。"
    out = []
    for site in sites:
        if site["guard"] or not site["dynamic"]:
            continue
        helpers = sorted(((count, name) for (name, kind), count in uses.items() if kind == site["kind"] and count >= MIN_USES),
                         reverse=True)
        if not helpers:
            continue
        count, best = helpers[0]
        what = KIND_TEXT[site["kind"]]
        out.append(Finding(
            rule_id="GUARD001", source="logic", category="security", severity=Severity.MEDIUM,
            title=f"沒有用專案自己的 {best}()",
            message=(f"專案裡的 {best}()(定義在 {guards[best]})已經在 {count} 個地方先處理過值,再{what};"
                     f"這裡卻直接{what}。"),
            risk="和專案其他地方的做法不一致,通常是忘了;同一類操作在別處有把關,這裡就是缺口。",
            suggestion=f"照專案其他地方的寫法,先用 {best}() 處理再使用;確定不需要的話,在這裡寫明原因。",
            file_path=site["path"], line_start=site["line"], line_end=site["line"], snippet=site["text"],
            cwe={"html": "CWE-79", "sql": "CWE-89", "cmd": "CWE-78", "redirect": "CWE-601", "path": "CWE-22"}[site["kind"]],
            confidence=0.8))
    return out
