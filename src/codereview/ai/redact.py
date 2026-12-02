"""送給 AI 前遮罩密碼、金鑰與個資。只替換值,不改變行數,行號因此仍然正確。

遮罩是比對樣式,一定有遮不到的(例如寫在註解裡的姓名)。它是最後一層保護,不是唯一的一層:
真正不能外傳的程式,請用「只允許本機 AI」或專案設定裡「不送 AI 的路徑」擋下來。
"""
from __future__ import annotations

import re

from codereview.secret_formats import EACH

_SECRET_WORD = r"(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|conn(?:ection)?_?str(?:ing)?)"
# 有引號的值。關鍵字後面可以先接一個引號(JSON、dict 的鍵:"password": "x"),分隔可以是 :、= 或 Go 的 :=;
# 值裡面跳脫過的引號(\")算在值裡,整段一起遮
# 第 15 代(AI 深度檢測找到的):型別註記(password: str = "x")、比較(token == "x")、
# 字串前綴(b"x"、r"x"、f"x")原本都遮不到
_ASSIGNMENT = re.compile(
    rf"""(?i)({_SECRET_WORD}\w*['"]?(?:\s*:\s*[A-Za-z_][\w.]*(?:\[[\w\[\], .|]*\])?(?:\s*\|\s*[\w.]+)*)?\s*(?:===|!==|:=|==|!=|[:=])\s*[rbuf]{{0,2}})"""
    rf"""(['"])((?:\\.|(?!\2)[^\\\n]){{4,}})\2"""
)
# 沒有引號的值:只認 .env 與 properties 的寫法(從行首開始、等號兩邊沒有空白)。
# 程式裡的 password = get_password() 不能遮,遮了 AI 就看不懂程式在做什麼
# 值裡面可以有 #(密碼很常有):只有前面是空白的 # 才是註解,所以整段非空白都算值
_BARE_ASSIGNMENT = re.compile(rf"(?im)^((?:export[ \t]+)?\w*{_SECRET_WORD}\w*=)([^\s'\"#<]\S{{3,}})")
_RAW_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),                 # AWS access key
    re.compile(r"sk-ant-[A-Za-z0-9_\-]{10,}"),       # Anthropic key(遮罩比檢查寬:短一點的也遮)
    *EACH,                                           # 各家服務的金鑰與權杖(第 27 代:和金鑰檢查用同一份)
]
# PEM 私鑰(第 15 代):整段換掉,但保留換行,行號不變
_PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]*PRIVATE KEY)-----[\s\S]*?-----END \1-----")


def _mask_pem(match: re.Match) -> str:
    body = match.group(0)
    head = f"-----BEGIN {match.group(1)}-----"
    return head + "<REDACTED>" + "\n" * body.count("\n") + f"-----END {match.group(1)}-----"


def mask_secrets(text: str) -> str:
    text = _PEM.sub(_mask_pem, text)
    text = _ASSIGNMENT.sub(lambda m: f"{m.group(1)}{m.group(2)}<REDACTED>{m.group(2)}", text)
    text = _BARE_ASSIGNMENT.sub(lambda m: f"{m.group(1)}<REDACTED>", text)
    for pattern in _RAW_PATTERNS:
        text = pattern.sub("<REDACTED>", text)
    return text


# 個資的樣式:信箱、手機、身分證字號、信用卡卡號。寧可多遮(換成記號不影響 AI 判斷程式邏輯)。
_PERSONAL = [
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9-]{1,63}(?:\.[A-Za-z0-9-]{1,63}){1,8}\b"), "<EMAIL>"),
    ("phone", re.compile(r"(?<![\w.])(?:\+?886[- ]?9\d{2}|09\d{2})[- ]?\d{3}[- ]?\d{3}(?![\w.])"), "<PHONE>"),
    ("national_id", re.compile(r"(?<![A-Za-z0-9])[A-Z][12]\d{8}(?![A-Za-z0-9])"), "<ID_NUMBER>"),
    # 卡號:13 到 19 碼,每 4 碼之間的分隔符號可有可無(連續 16 碼、15 碼的 AmEx 4-6-5 都算)。
    # 連續的數字很常見(訂單編號、時間戳記),所以沒有分隔符號的要通過 Luhn 檢查才遮(見 _is_card)
    ("card", re.compile(r"(?<![\w.])(?:\d{4}[- ]?\d{6}[- ]?\d{5}|\d{4}(?:[- ]?\d{4}){2}[- ]?\d{1,7})(?![\w.])"), "<CARD_NUMBER>"),
]
MASK_LABELS = {"secret": "密碼與金鑰", "email": "電子郵件", "phone": "電話", "national_id": "身分證字號", "card": "卡號"}
# 範例與測試用的網域不算個資,留著 AI 才看得懂程式在做什麼
_SAFE_EMAIL = re.compile(r"@(?:example\.(?:com|org|net)|localhost|test\.\w+)$", re.I)


def _is_card(text: str) -> bool:
    """有分隔符號的照舊都算;連續數字要通過 Luhn 檢查(信用卡號的檢查碼),不然一般的長數字都會被遮掉。"""
    if not text.isdigit():
        return True
    total = 0
    for position, char in enumerate(reversed(text)):
        digit = int(char)
        if position % 2 == 1:
            digit = digit * 2 - 9 if digit > 4 else digit * 2
        total += digit
    return total % 10 == 0


def mask_sensitive(text: str) -> tuple[str, dict[str, int]]:
    """遮掉金鑰與個資。回傳 (遮過的文字, {種類: 遮了幾處})。行數不變。"""
    counts: dict[str, int] = {}
    masked = mask_secrets(text)
    if masked != text:
        counts["secret"] = sum(1 for a, b in zip(text.splitlines(), masked.splitlines(), strict=False) if a != b)
    for kind, pattern, token in _PERSONAL:
        def replace(match, kind=kind, token=token):
            if kind == "email" and _SAFE_EMAIL.search(match.group(0)):
                return match.group(0)
            if kind == "card" and not _is_card(match.group(0)):
                return match.group(0)
            counts[kind] = counts.get(kind, 0) + 1
            return token
        masked = pattern.sub(replace, masked)
    return masked, counts
