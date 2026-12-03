"""內建的密碼與金鑰外洩掃描(不需要安裝 gitleaks)。問題片段中的秘密值一律遮罩,不會存進資料庫。"""
from __future__ import annotations

import re

from codereview.ai.redact import mask_secrets
from codereview.models import Finding, Severity
from codereview.secret_formats import COMBINED, service_of

_PATTERNS = [
    ("SEC001", "寫死在程式裡的密碼或金鑰", Severity.HIGH, re.compile(
        r"""(?i)(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|private[_-]?key)\w*['"]?\s*[:=]\s*['"]([^'"\s]{6,})['"]""")),
    ("SEC002", "AWS 存取金鑰", Severity.CRITICAL, re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SEC003", "私密金鑰檔案內容", Severity.CRITICAL, re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----")),
    # 第 27 代:各家服務的金鑰格式和送給 AI 之前的遮罩用同一份(secret_formats)
    ("SEC004", "API 金鑰", Severity.CRITICAL, COMBINED),
    ("SEC005", "連線字串含有密碼", Severity.HIGH, re.compile(r"\b\w+://[^/\s:@'\"]+:([^@\s'\"{}<>$]{3,})@[\w.\-]+")),
]
_PLACEHOLDER = re.compile(r"(?i)^(?:x+|\*+|changeme|change_me|your[_-]?\w*|example\w*|placeholder|password|secret|none|null|todo|<.*>|\$\{.*\}|%\(.*\)s|test)$")


def _not_a_secret(value: str) -> bool:
    """「密碼 = 值」樣式比對到的值其實不是秘密:佔位字、畫面上的中文說明(TOOL_LABELS 的 "secrets": "密碼外洩掃描")、
    檔案路徑("secret_lib": "private/key.py")。真正的金鑰與密碼都是 ASCII,也不會是有副檔名的路徑。"""
    return bool(_PLACEHOLDER.match(value)) or not value.isascii() or bool(re.fullmatch(r"[\w.-]*/[\w./-]*\.\w{1,5}", value))


def _names_itself(match: re.Match) -> bool:
    """值就是鍵的名字(第 38 代):英文的顯示名稱表 {"secrets": "Secrets"}、{"token": "Token"},不是密碼。"""
    key = re.match(r"\w+", match.group(0))
    return bool(key) and key.group(0).lower() == match.group(1).lower()


def _ignored(rule_id: str, match: re.Match) -> bool:
    """這次比對到的不算:「密碼 = 值」的值是佔位字或鍵自己的名字;連線字串的密碼位置是佔位字(user:password@host)。"""
    if rule_id == "SEC001":
        return _not_a_secret(match.group(1)) or _names_itself(match)
    return rule_id == "SEC005" and bool(_PLACEHOLDER.match(match.group(1)))


def _what(rule_id: str, title: str, match: re.Match) -> str:
    """問題說明裡寫出是哪一家的金鑰(SEC004)。"""
    return f"{service_of(match)} 的{title}" if rule_id == "SEC004" else title


def _is_test_path(path: str) -> bool:
    from codereview.analyzers.hygiene import is_test_path

    return is_test_path(path)


def secret_findings(path: str, text: str) -> list[Finding]:
    findings = []
    for number, line in enumerate(text.splitlines(), 1):
        # 超長的行(壓縮過的 JS、單行 JSON)只查明確的金鑰格式(AKIA、sk-ant-、私鑰…),不跑一般的「密碼 = 值」樣式
        patterns = _PATTERNS[1:] if len(line) > 2000 else _PATTERNS[1:] + _PATTERNS[:1]   # 明確的金鑰格式優先
        for rule_id, title, severity, pattern in patterns:
            match = next((m for m in pattern.finditer(line) if not _ignored(rule_id, m)), None)
            if not match:
                continue
            # 先用通用的遮罩,再用這條規則自己的樣式補一次。不能只看「整行有沒有變」:
            # 通用遮罩可能只遮到同一行的別的東西,這次比對到的秘密還留著
            # 同一行可能不只一個秘密(例如連線字串後面的註解又貼了一把金鑰),所以每一條規則的樣式都套一次
            masked = mask_secrets(line)
            for _, _, _, other in _PATTERNS:
                masked = other.sub("<REDACTED>", masked)
            masked = masked.strip()
            if len(line) > 2000:                    # 超長的行只留比對到的那一段前後,不把整行放進問題
                # 整行已經遮好了:以遮罩後的位置為中心截取,不會切出沒被遮到的半截秘密
                center = max(masked.find("<REDACTED>"), 0)
                masked = masked[max(0, center - 100):center + 110].strip()
            if rule_id == "SEC001" and _is_test_path(path):
                severity = Severity.LOW                 # 第 29 代:測試裡的假帳密;真實專案的測試裡 54 個都是
            findings.append(Finding(
                rule_id=rule_id, source="secrets", category="security", severity=severity,
                title=title, message=f"第 {number} 行出現{_what(rule_id, title, match)}(內容已遮罩)。",
                risk="程式碼會被複製、備份、送進版本控制;寫在裡面的密碼等於公開,任何拿到程式碼的人都能使用。",
                suggestion="把值移到環境變數或密碼管理服務,並更換這組已經外洩的密碼或金鑰。",
                cwe="CWE-798", file_path=path, line_start=number, line_end=number, snippet=masked,
            ))
            break
    return findings
