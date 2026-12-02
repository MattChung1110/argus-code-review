"""手機 App 與 Spring 的設定檔(第 20 代第 4、5 輪)。

  MAN001  AndroidManifest.xml:android:debuggable="true"(上架版本可以被附加除錯器)
  MAN002  AndroidManifest.xml:android:allowBackup="true"(App 的資料可以被 adb 備份出來)
  MAN003  AndroidManifest.xml:android:usesCleartextTraffic="true"(允許沒有加密的 HTTP)
  MAN004  AndroidManifest.xml:元件 exported="true" 又沒有 android:permission(別的 App 可以直接呼叫)
  PLIST001 Info.plist:NSAllowsArbitraryLoads 是 true(整個 App 關掉 HTTPS 的要求)
  PLIST002 Info.plist:NSExceptionAllowsInsecureHTTPLoads 是 true(某些網域允許 HTTP)
  SPR001  Spring:actuator 的端點全部開放(management.endpoints.web.exposure.include=*)
  SPR002  Spring:錯誤頁面帶出堆疊或訊息(server.error.include-stacktrace / include-message = always)
  SPR003  Spring:H2 的網頁主控台打開(spring.h2.console.enabled=true)
  SPR004  Spring:CSRF 或安全性設定整個關掉(security.basic.enabled=false、management.security.enabled=false)

只用正規表示式讀,不解析 XML(不會被惡意的 XML 拖住)。測試用與範例的設定也會被報:路徑裡有 test、example 的,嚴重度降一級。
"""
from __future__ import annotations

import re

from codereview.models import Finding, Severity

KINDS = ("manifest", "plist", "properties")
_LOWER = {Severity.CRITICAL: Severity.HIGH, Severity.HIGH: Severity.MEDIUM, Severity.MEDIUM: Severity.LOW, Severity.LOW: Severity.LOW}

RULES = {
    "MAN001": (Severity.HIGH, "Android App 開著除錯模式", "CWE-489",
               "debuggable 的 App 可以被附加除錯器,讀出記憶體裡的資料、繞過檢查。", "上架的版本拿掉 android:debuggable(建置工具會依版本自動設定)。"),
    "MAN002": (Severity.LOW, "Android App 允許備份資料", "CWE-530",
               "拿到手機的人可以用 adb 把 App 的資料(登入權杖、資料庫)備份出來。", "設成 android:allowBackup=\"false\",或用 dataExtractionRules 排除敏感的檔案。"),
    "MAN003": (Severity.MEDIUM, "Android App 允許沒有加密的連線", "CWE-319",
               "HTTP 的內容在網路上可以被看到與竄改。", "拿掉 usesCleartextTraffic,或用 network security config 只對開發用的網域允許。"),
    "MAN004": (Severity.MEDIUM, "Android 元件對外開放又沒有權限", "CWE-926",
               "別的 App 可以直接啟動這個元件、傳資料給它,或讀它提供的資料。", "不需要對外的設成 exported=\"false\";需要的加上 android:permission。"),
    "PLIST001": (Severity.MEDIUM, "iOS App 整個關掉 HTTPS 的要求", "CWE-319",
                 "App Transport Security 關掉後,所有連線都可以用沒有加密的 HTTP。", "拿掉 NSAllowsArbitraryLoads;真的需要的網域用 NSExceptionDomains 個別允許。"),
    "PLIST002": (Severity.LOW, "iOS App 對某些網域允許 HTTP", "CWE-319",
                 "這些網域的內容在網路上可以被看到與竄改。", "請對方網站改用 HTTPS,或只在開發的建置允許。"),
    "SPR001": (Severity.MEDIUM, "Spring Boot 的 actuator 端點全部開放", "CWE-200",
               "env、heapdump、configprops 這些端點會洩漏設定、密碼與記憶體內容。", "只開需要的端點(例如 health,info),其他的要登入才能看。"),
    "SPR002": (Severity.LOW, "錯誤頁面帶出堆疊或內部訊息", "CWE-209",
               "使用者看得到程式的路徑、類別名稱與內部的錯誤訊息,有助於攻擊。", "設成 never 或 on_param,細節只寫進日誌。"),
    "SPR003": (Severity.MEDIUM, "H2 資料庫的網頁主控台打開", "CWE-489",
               "主控台可以直接下 SQL;如果對外開放,等於把資料庫交出去。", "只在開發環境的設定檔打開,上線的設定關掉。"),
    "SPR004": (Severity.MEDIUM, "安全性設定整個關掉", "CWE-1188",
               "登入檢查或管理端點的保護被關掉,任何人都能存取。", "拿掉這個設定,用正式的安全性設定限制需要保護的路徑。"),
}

_MANIFEST_LINES = [
    ("MAN001", re.compile(r"""android:debuggable\s*=\s*["']true["']""")),
    ("MAN002", re.compile(r"""android:allowBackup\s*=\s*["']true["']""")),
    ("MAN003", re.compile(r"""android:usesCleartextTraffic\s*=\s*["']true["']""")),
]
_COMPONENT = re.compile(r"""<(activity|activity-alias|service|receiver|provider)\b[^>]*>""", re.DOTALL)
_PROPERTIES = [
    ("SPR001", re.compile(r"""^management\.endpoints\.web\.exposure\.include\s*$"""), re.compile(r"""^\s*["']?\*["']?\s*$|(?:^|,)\s*\*\s*(?:,|$)""")),
    ("SPR002", re.compile(r"""^server\.error\.include-(?:stacktrace|message|exception|binding-errors)\s*$"""), re.compile(r"""^\s*(?:always|true)\s*$""", re.IGNORECASE)),
    ("SPR003", re.compile(r"""^spring\.h2\.console\.enabled\s*$"""), re.compile(r"""^\s*true\s*$""", re.IGNORECASE)),
    ("SPR004", re.compile(r"""^(?:security\.basic\.enabled|management\.security\.enabled|spring\.security\.enabled)\s*$"""),
     re.compile(r"""^\s*false\s*$""", re.IGNORECASE)),
]


def kind_of(path: str) -> str:
    name = path.rsplit("/", 1)[-1].lower()
    if name == "androidmanifest.xml":
        return "manifest"
    if name == "info.plist":
        return "plist"
    if name.endswith(".properties") or (name.startswith(("application", "bootstrap")) and name.endswith((".yml", ".yaml"))):
        return "properties"
    return ""


def _finding(path: str, rule: str, line: int, snippet: str) -> Finding:
    severity, title, cwe, risk, suggestion = RULES[rule]
    if re.search(r"(?i)(?:^|/)(?:test|tests|example|examples|sample|samples|debug)(?:/|$)", path):
        severity = _LOWER[severity]
    return Finding(rule_id=rule, source="config", category="security", severity=severity, title=title,
                   message=f"第 {line} 行:{title}。", risk=risk, suggestion=suggestion, cwe=cwe, file_path=path,
                   line_start=line, line_end=line, snippet=snippet.strip()[:200])


def findings(path: str, text: str) -> list[Finding]:
    kind = kind_of(path)
    if kind == "manifest":
        return _manifest(path, text)
    if kind == "plist":
        return _plist(path, text)
    if kind == "properties":
        return _properties(path, text)
    return []


def _line_of(text: str, index: int) -> int:
    return text.count("\n", 0, index) + 1


def _manifest(path: str, text: str) -> list[Finding]:
    out = []
    lines = text.splitlines()
    for number, line in enumerate(lines, 1):
        for rule, pattern in _MANIFEST_LINES:
            if pattern.search(line):
                out.append(_finding(path, rule, number, line))
    for match in _COMPONENT.finditer(text):
        tag = match.group(0)
        if re.search(r"""android:exported\s*=\s*["']true["']""", tag) and not re.search(r"""android:(?:permission|readPermission)\s*=""", tag):
            if match.group(1) in ("activity", "activity-alias") and _is_launcher(text, match.end()):
                continue                                   # 啟動畫面(LAUNCHER)本來就要對外
            line = _line_of(text, match.start())
            out.append(_finding(path, "MAN004", line, lines[line - 1] if line <= len(lines) else tag[:200]))
    return out


def _is_launcher(text: str, start: int) -> bool:
    end = text.find("</", start)
    return "android.intent.category.LAUNCHER" in text[start:end if end > 0 else start + 2000]


def _plist(path: str, text: str) -> list[Finding]:
    out = []
    for rule, key in (("PLIST001", "NSAllowsArbitraryLoads"), ("PLIST002", "NSExceptionAllowsInsecureHTTPLoads")):
        for match in re.finditer(rf"<key>\s*{key}\s*</key>\s*<true\s*/>", text):
            line = _line_of(text, match.start())
            out.append(_finding(path, rule, line, text.splitlines()[line - 1]))
    return out


def _properties(path: str, text: str) -> list[Finding]:
    """.properties 的 a.b.c=值,與 yml 的巢狀寫法(縮排換成點)都換成「完整的鍵、值」再比對。"""
    out = []
    for number, key, value, raw in _flatten(text, path.lower().endswith((".yml", ".yaml"))):
        for rule, key_pattern, value_pattern in _PROPERTIES:
            if key_pattern.match(key) and value_pattern.search(value):
                out.append(_finding(path, rule, number, raw))
    return out


def _flatten(text: str, yaml: bool):
    stack: list[tuple[int, str]] = []
    for number, raw in enumerate(text.splitlines(), 1):
        stripped = raw.strip()
        if not stripped or stripped.startswith(("#", "!", "---")):
            continue
        if not yaml:
            match = re.match(r"""^\s*([\w.\-\[\]]+)\s*[=:]\s*(.*)$""", raw)
            if match:
                yield number, match.group(1), match.group(2), raw
            continue
        match = re.match(r"""^(\s*)([\w.\-]+)\s*:\s*(.*?)\s*(?:#.*)?$""", raw)
        if not match:
            continue
        indent = len(match.group(1))
        while stack and stack[-1][0] >= indent:
            stack.pop()
        key = ".".join([k for _i, k in stack] + [match.group(2)])
        if match.group(3):
            yield number, key, match.group(3), raw
        else:
            stack.append((indent, match.group(2)))
