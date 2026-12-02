"""畫面樣板:Vue、Svelte 單一檔案元件與 HTML(含 Jinja、Django 這類伺服器端樣板)(第 18 代第 4 輪)。

原本只檢查 .js、.ts;寫在 .vue、.svelte 的 <script> 與樣板裡的寫法完全看不到。這裡做兩件事:
  1. <script> 區塊裡的程式套用 JavaScript / TypeScript 的規則(其他行換成空行,行號不變)
  2. 樣板本身的寫法:
     TPL001  把資料當成 HTML 插入(v-html、{@html}、[innerHTML]、{{{ }}}、Jinja 的 |safe、autoescape 關掉)
     TPL002  從別的網站載入的 script 沒有 integrity(子資源完整性)
     TPL003  表單送到 http://(沒有加密)
"""
from __future__ import annotations

import re

from codereview.ai.redact import mask_secrets
from codereview.analyzers import extra_checks, patterns
from codereview.models import Finding, Severity

TEMPLATE_LANGUAGES = ("vue", "svelte", "html")
_SCRIPT_OPEN = re.compile(r"<script\b([^>]*)>", re.I)
_SCRIPT_CLOSE = re.compile(r"</script\s*>", re.I)

RULES = [
    ("TPL001", "把資料當成 HTML 插入畫面", Severity.MEDIUM, "CWE-79",
     re.compile(r"""\bv-html\s*=|\{@html\s|\[innerHTML\]\s*=|\{\{\{[^}]|\|\s*safe\b|\{%-?\s*autoescape\s+(?:false|off)\b|\{!!\s*\$|<%==|<%=\s*raw\b|\.html_safe\b"""),
     "這裡的內容不會被跳脫;內容只要有一部分來自使用者,對方就能插入 <script>,在別人的瀏覽器上執行(XSS)。",
     "改用一般的文字插值({{ }}、{x});真的需要 HTML 時先用 DOMPurify 這類工具清過,並寫明來源可信的理由。"),
    ("TPL002", "從別的網站載入的 script 沒有完整性檢查", Severity.LOW, "CWE-829",
     re.compile(r"""<script\b(?=[^>]*\bsrc\s*=\s*["']?(?:https?:)?//)(?![^>]*\bintegrity\s*=)[^>]*>""", re.I),
     "對方的伺服器或 CDN 被入侵時,換掉的程式會直接在你的網站上執行,拿得到使用者的登入狀態。",
     "加上 integrity=\"sha384-…\" 與 crossorigin=\"anonymous\",或把檔案放在自己的網站上。"),
    ("TPL003", "表單送到沒有加密的網址", Severity.MEDIUM, "CWE-319",
     re.compile(r"""<form\b[^>]*\baction\s*=\s*["']http://(?!localhost|127\.0\.0\.1)""", re.I),
     "表單的內容(包括密碼)會以明文在網路上傳送,同一個網路裡的人看得到。",
     "改成 https://,或用相對網址。"),
]


def script_blocks(text: str) -> tuple[str, str]:
    """<script> 區塊裡的程式,其他行換成空行(行號和原本的檔案一樣)。回傳 (程式, 語言)。
    lang="ts" 或 lang="typescript" 時是 TypeScript。type 是 JSON、樣板的 <script> 不算程式。"""
    lines = text.splitlines()
    keep = [""] * len(lines)
    language, inside = "javascript", False
    for number, line in enumerate(lines):
        if not inside:
            opening = _SCRIPT_OPEN.search(line)
            if opening is None:
                continue
            attrs = opening.group(1).lower()
            if re.search(r"""type\s*=\s*["']?(?:application/(?:ld\+)?json|text/(?:template|x-template|html))""", attrs):
                continue
            if re.search(r"""lang\s*=\s*["']?(?:ts|typescript)\b""", attrs):
                language = "typescript"
            rest = line[opening.end():]
            closing = _SCRIPT_CLOSE.search(rest)
            keep[number] = rest[:closing.start()] if closing else rest
            inside = closing is None
        else:
            closing = _SCRIPT_CLOSE.search(line)
            keep[number] = line[:closing.start()] if closing else line
            inside = closing is None
    return "\n".join(keep), language


def findings(path: str, text: str, language: str = "html") -> list[Finding]:
    code, script_language = script_blocks(text)
    out = []
    if code.strip():
        out += patterns.pattern_findings(path, code, script_language)
        out += extra_checks.javascript_findings(path, code)
    out += _template_findings(path, text)
    return out


def _template_findings(path: str, text: str) -> list[Finding]:
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000 or line.lstrip().startswith(("<!--", "//")):
            continue
        for rule_id, title, severity, cwe, pattern, risk, suggestion in RULES:
            if pattern.search(line):
                out.append(Finding(rule_id=rule_id, source="template", category="security", severity=severity, title=title,
                                   message=f"第 {number} 行{title}(樣式比對,請確認資料的來源)。", risk=risk,
                                   suggestion=suggestion, cwe=cwe, file_path=path, line_start=number, line_end=number,
                                   snippet=mask_secrets(line.strip()[:300])))
    return out
