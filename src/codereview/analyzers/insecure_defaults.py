"""不安全的預設值(第 3 代,規則 DEF001–DEF004)。

做法來自 Trail of Bits 公開的審查方法(trailofbits/skills 的 insecure-defaults 與 sharp-edges,CC-BY-SA 4.0;
只採用方法,用自己的話重新實作,沒有複製內容):

- 關鍵是「沒有設定時,程式會不會照不安全的值跑下去」。`os.environ["X"]` 沒設定會停下來(安全的失敗),
  `os.environ.get("X", "寫死的值")` 會用寫死的值繼續跑(不安全的失敗)。
- 看的是預設值本身,不是設定的名稱:DEBUG 預設開、REQUIRE_AUTH 預設關、允許的來源預設「*」才算。
- 安全相關的參數預設成不檢查(verify=False 這類),呼叫的人不知道要打開。
- 驗證函式收到空的金鑰或簽章時直接回傳 True(空值讓檢查失效)。

測試檔不檢查(測試裡寫死的值是刻意的)。每次啟動隨機產生的預設值(secrets.token_hex() 這類)不算。
"""
from __future__ import annotations

import ast
import re

from codereview.models import Finding, Severity

SECRET_PARTS = {"SECRET", "PASSWORD", "PASSWD", "PWD", "PASS", "TOKEN", "APIKEY", "PRIVATE", "SIGNING", "JWT", "SALT",
                "CREDENTIAL", "CREDENTIALS", "HMAC"}
CONTROL_NAME = re.compile(r"(REQUIRE|ENFORCE|VERIFY|AUTH|CSRF|SSL|TLS|SECURE|HTTPS|VALIDATE|CHECK_|SIGNATURE)",
                          re.IGNORECASE)
DEBUG_NAME = re.compile(r"(^|_)DEBUG($|_)|DEV_MODE|DEVELOPMENT", re.IGNORECASE)
ORIGIN_NAME = re.compile(r"(CORS|ORIGIN|ALLOWED_HOSTS|ALLOW_HOSTS)", re.IGNORECASE)
TRUE_TEXT = {"1", "true", "yes", "on"}
FALSE_TEXT = {"0", "false", "no", "off", ""}
# 只收「安全檢查的開關」;validate 這種一般的資料檢查不算(實測在套件裡誤報很多)
SECURITY_PARAMS = re.compile(r"^(verify|verify_ssl|verify_tls|ssl_verify|check_signature|verify_signature|"
                             r"check_hostname|secure|require_auth|csrf|csrf_protect|check_permissions|authenticate)$")
VERIFY_FUNC = re.compile(r"^(verify|check|authenticate|is_valid|validate|is_authorized|has_permission)", re.IGNORECASE)
KEYISH_PARAM = re.compile(r"(key|token|signature|sig|password|secret|hmac|digest)", re.IGNORECASE)
RANDOM_CALLS = {"token_hex", "token_urlsafe", "token_bytes", "urandom", "uuid4", "getrandbits", "randbytes"}

# JavaScript / TypeScript:process.env.X || '寫死的值'、process.env.X ?? '寫死的值'
JS_FALLBACK = re.compile(r"""process\.env(?:\.([A-Za-z_][A-Za-z0-9_]*)|\[\s*['"]([A-Za-z_][A-Za-z0-9_]*)['"]\s*\])"""
                         r"""\s*(?:\|\||\?\?)\s*(['"`])((?:(?!\3).){0,200})\3""")

SOURCE = "logic"


def _is_test_file(path: str) -> bool:
    parts = path.replace("\\", "/").lower().split("/")
    name = parts[-1]
    return any(p in ("test", "tests", "__tests__", "spec", "fixtures") for p in parts[:-1]) or name.startswith("test_") \
        or name.endswith(("_test.py", ".test.js", ".test.ts", ".spec.js", ".spec.ts", ".test.tsx", ".spec.tsx")) \
        or name == "conftest.py"


def _finding(rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str, path: str,
             line: int, snippet: str, cwe: str, confidence: float = 0.9) -> Finding:
    return Finding(rule_id=rule, source=SOURCE, category="security", severity=severity, title=title, message=message,
                   risk=risk, suggestion=suggestion, file_path=path, line_start=line, line_end=line, snippet=snippet,
                   cwe=cwe, confidence=confidence)


def _secret_name(name: str) -> bool:
    """設定名稱看起來是機密:以底線分段比對(PWD、TOKEN…),或以 _KEY 結尾(SECRET_KEY、STRIPE_KEY)。
    分段比對才不會把 TOKENIZER_PATH 當成機密。"""
    upper = name.upper()
    if upper in ("PWD", "OLDPWD"):                    # 殼層的「目前資料夾」,不是密碼
        return False
    parts = set(re.split(r"[_.\-]+", upper))
    return bool(parts & SECRET_PARTS) or upper.endswith("_KEY") or upper in ("KEY", "APIKEY")


# 名稱以這些字結尾的是網址、路徑、名稱這類「值」,不是開關:OAUTH_REDIRECT_URL、SSL_CERT_FILE 預設是空的很正常
NOT_TOGGLE_PARTS = {"URL", "URI", "PATH", "FILE", "DIR", "HOST", "PORT", "NAME", "ENDPOINT", "SERVER", "DOMAIN",
                    "ID", "EMAIL", "PROVIDER", "SERVICE", "CALLBACK", "ISSUER", "AUDIENCE", "CA", "CERT", "BUNDLE"}


def _control_toggle(name: str) -> bool:
    """名稱看起來是安全檢查的開關(REQUIRE_AUTH、VERIFY_SSL…)。分段比對:AUTHOR_NAME 不是 AUTH,
    最後一段是 URL、PATH、FILE 這類的(SSL_CERT_FILE、AUTH_SERVICE_URL)也不是開關。"""
    parts = [p for p in re.split(r"[_.\-]+", name.upper()) if p]
    verb = any(p.startswith(("VERIFY", "REQUIRE", "ENFORCE", "VALIDATE", "CHECK")) for p in parts)
    if not parts or (parts[-1] in NOT_TOGGLE_PARTS and not verb):     # VERIFY_CERT、SSL_VERIFY_HOST 仍是開關
        return False
    # 開頭是這些字的也算(AUTHENTICATION、SSLVERIFY、TLSVERIFY);AUTHOR 不是 AUTH,AUTHORIZATION 才是
    return any(CONTROL_NAME.fullmatch(p) or CONTROL_NAME.fullmatch(p + "_") for p in parts) or any(
        p.startswith(("VERIFY", "REQUIRE", "ENFORCE", "VALIDATE", "SSL", "TLS", "CSRF"))
        or (p.startswith("AUTH") and (not p.startswith("AUTHOR") or p.startswith("AUTHORIZ"))) for p in parts)


def _classify(name: str, value) -> tuple[str, Severity] | None:
    """設定名稱與沒有設定時的預設值:不安全就回傳 (規則, 嚴重度)。"""
    text = str(value).strip().lower() if not isinstance(value, bool) else ("true" if value else "false")
    if _control_toggle(name) and not _secret_name(name) and text in FALSE_TEXT:
        return "DEF002", Severity.HIGH
    if DEBUG_NAME.search(name) and text in TRUE_TEXT:
        return "DEF002", Severity.MEDIUM
    if _secret_name(name) and isinstance(value, str) and value.strip() and text not in TRUE_TEXT | FALSE_TEXT:
        return "DEF001", Severity.HIGH
    if ORIGIN_NAME.search(name) and text.strip("[]'\" ") == "*":
        return "DEF002", Severity.MEDIUM
    return None


TEXTS = {
    "DEF001": ("",
               "沒有設定環境變數 {name} 時,程式會用寫死在這裡的值繼續跑;這個值拿來簽章、加密或驗證身分。",
               "部署時忘了設定,正式環境就用這個公開在原始碼裡的值:任何看得到原始碼的人都能偽造登入或解密資料。",
               "改成沒有設定就停下來:os.environ[\"{name}\"](或明確檢查後丟出錯誤);開發用的值放在不會提交的 .env。",
               "CWE-1188"),
    "DEF002": ("",
               "沒有設定 {name} 時預設是「{value}」,等於把一項保護關掉(除錯模式打開、驗證關閉或允許任何來源)。",
               "部署時忘了設定,正式環境就以不安全的狀態上線,而且看起來一切正常。",
               "讓預設值是安全的一邊(除錯預設關、驗證預設開、來源預設只允許自己的網域);要放寬時才明確設定。",
               "CWE-1188"),
}


def _title(rule: str, name: str) -> str:
    """標題用 f 字串寫(英文對照表靠程式裡的樣板比對)。"""
    return f"沒有設定 {name} 時用寫死的值" if rule == "DEF001" else f"沒有設定 {name} 時預設成不安全"


def _env_lookup(node: ast.Call) -> tuple[str, ast.AST] | None:
    """os.environ.get("X", 預設)、os.getenv("X", 預設)、environ.get(...):回傳 (名稱, 預設值的節點)。"""
    func = node.func
    name = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
    owner = func.value if isinstance(func, ast.Attribute) else None
    is_get = name == "get" and owner is not None and (
        (isinstance(owner, ast.Attribute) and owner.attr == "environ") or (isinstance(owner, ast.Name) and owner.id == "environ"))
    if not (is_get or name == "getenv") or not node.args or not isinstance(node.args[0], ast.Constant) \
            or not isinstance(node.args[0].value, str):
        return None
    default = node.args[1] if len(node.args) > 1 else next((k.value for k in node.keywords if k.arg == "default"), None)
    return (node.args[0].value, default) if default is not None else None


def _random_default(node: ast.AST) -> bool:
    return any(isinstance(n, ast.Call) and (getattr(n.func, "attr", "") or getattr(n.func, "id", "")) in RANDOM_CALLS
               for n in ast.walk(node))


def _env_findings(tree: ast.AST, path: str, lines: list[str]) -> list[Finding]:
    out = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or (found := _env_lookup(node)) is None:
            continue
        name, default = found
        if _random_default(default) or not isinstance(default, ast.Constant):
            continue
        verdict = _classify(name, default.value)
        if verdict is None:
            continue
        rule, severity = verdict
        _, message, risk, suggestion, cwe = TEXTS[rule]
        shown = "(寫死的值)" if rule == "DEF001" else str(default.value)
        out.append(_finding(rule, severity, _title(rule, name), message.format(name=name, value=shown),
                            risk, suggestion.format(name=name), path, node.lineno,
                            lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "", cwe))
    return out


def _param_defaults(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> list[tuple[ast.arg, ast.AST]]:
    args = fn.args
    positional = [*args.posonlyargs, *args.args]
    pairs = list(zip(positional[len(positional) - len(args.defaults):], args.defaults, strict=True))
    pairs += [(a, d) for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True) if d is not None]
    return pairs


def _sharp_edges(tree: ast.AST, path: str, lines: list[str]) -> list[Finding]:
    """安全相關的參數預設成不檢查(DEF003);驗證函式收到空值就回傳 True(DEF004)。"""
    out = []
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) or fn.name.startswith("test"):
            continue
        public = not fn.name.startswith("_") or fn.name == "__init__"     # 私有函式只在自己的模組裡呼叫,作者知道要打開
        for arg, default in _param_defaults(fn) if public else []:
            if SECURITY_PARAMS.match(arg.arg) and isinstance(default, ast.Constant) and default.value is False:
                out.append(_finding(
                    "DEF003", Severity.MEDIUM, f"{fn.name}() 的 {arg.arg} 預設是 False",
                    f"安全檢查的開關 {arg.arg} 預設關閉:呼叫 {fn.name}() 時沒有特別寫,就不會檢查。",
                    "呼叫的人不知道要打開,最常見的用法剛好是不安全的用法。",
                    f"把預設改成 {arg.arg}=True;真的需要關掉的地方明確寫 {arg.arg}=False 並註明原因。",
                    path, fn.lineno, lines[fn.lineno - 1].strip() if fn.lineno <= len(lines) else "", "CWE-1188", 0.8))
        if VERIFY_FUNC.match(fn.name):
            out += _empty_accepts(fn, path, lines)
    return out


def _empty_accepts(fn: ast.FunctionDef | ast.AsyncFunctionDef, path: str, lines: list[str]) -> list[Finding]:
    keyish = {a.arg for a in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs] if KEYISH_PARAM.search(a.arg)}
    out = []
    for node in ast.walk(fn):
        if not (isinstance(node, ast.If) and isinstance(node.test, ast.UnaryOp) and isinstance(node.test.op, ast.Not)
                and isinstance(node.test.operand, ast.Name) and node.test.operand.id in keyish):
            continue
        returns_true = any(isinstance(s, ast.Return) and isinstance(s.value, ast.Constant) and s.value.value is True
                           for s in node.body)
        if returns_true:
            name = node.test.operand.id
            out.append(_finding(
                "DEF004", Severity.HIGH, f"{fn.name}() 收到空的 {name} 就通過",
                f"{fn.name}() 在 {name} 是空的時候直接回傳 True:不給金鑰或簽章,檢查反而通過。",
                "攻擊者只要把這個值留空(或刪掉那個欄位)就能繞過驗證。",
                f"{name} 是空的時候應該拒絕(回傳 False 或丟出錯誤);沒有設定金鑰是設定錯誤,不是「不用檢查」。",
                path, node.lineno, lines[node.lineno - 1].strip() if node.lineno <= len(lines) else "", "CWE-287"))
    return out


def _js_findings(path: str, text: str) -> list[Finding]:
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000 or "process.env" not in line:           # 壓縮過的超長行不看;沒讀環境變數的行跳過
            continue
        for match in JS_FALLBACK.finditer(line):
            name, value = match.group(1) or match.group(2), match.group(4)
            verdict = _classify(name, value)
            if verdict is None:
                continue
            rule, severity = verdict
            _, message, risk, suggestion, cwe = TEXTS[rule]
            shown = "(寫死的值)" if rule == "DEF001" else value
            out.append(_finding(rule, severity, _title(rule, name), message.format(name=name, value=shown),
                                risk, suggestion.replace("os.environ[\"{name}\"]", "沒有 process.env.{name} 時丟出錯誤")
                                .format(name=name), path, number, line.strip()[:300], cwe))
    return out


# docker-compose、Dockerfile、shell、YAML 裡「沒設定就用預設值」的寫法:${SECRET_KEY:-changeme}、${DEBUG-true}
SHELL_FALLBACK = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*):?-([^}]{0,200})\}")
CONFIG_SUFFIXES = (".yml", ".yaml", ".sh", ".env.example", ".env.sample", ".env.template")


def _config_findings(path: str, text: str) -> list[Finding]:
    out = []
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 2000 or "${" not in line or line.lstrip().startswith("#"):
            continue
        for match in SHELL_FALLBACK.finditer(line):
            name, value = match.group(1), match.group(2).strip().strip("'\"")
            if value.startswith("${"):              # 巢狀:${JWT_SECRET:-${APP_SECRET:-changeme}},看最裡面的預設值
                inner = SHELL_FALLBACK.search(value + "}" * value.count("${"))
                if inner is None:
                    continue
                name, value = inner.group(1), inner.group(2).strip().strip("'\"")
                while value.startswith("${") and (deeper := SHELL_FALLBACK.search(value + "}")):
                    name, value = deeper.group(1), deeper.group(2).strip().strip("'\"")
            if value.startswith("$"):              # ${JWT-$APP_SECRET}、${SECRET:-${FALLBACK}}:只是改讀另一個變數
                continue
            verdict = _classify(name, value)
            if verdict is None:
                continue
            rule, severity = verdict
            _, message, risk, suggestion, cwe = TEXTS[rule]
            shown = "(寫死的值)" if rule == "DEF001" else value
            out.append(_finding(rule, severity, _title(rule, name), message.format(name=name, value=shown), risk,
                                "改成沒有設定就停下來:${" + name + ":?必須設定 " + name + "};開發用的值放在不會提交的 .env。",
                                path, number, line.strip()[:300], cwe))
    return out


def is_config(path: str) -> bool:
    lower = path.lower().replace("\\", "/")
    name = lower.rsplit("/", 1)[-1]
    return name.endswith(CONFIG_SUFFIXES) or name == "dockerfile" or name.startswith("dockerfile.") \
        or name.endswith(".dockerfile") or "docker-compose" in name or name.startswith("compose.")


def findings(path: str, text: str) -> list[Finding]:
    """一個檔案裡不安全的預設值。語言看副檔名:Python 用語法樹,JavaScript、TypeScript 用逐行比對。"""
    if _is_test_file(path):
        return []
    lower = path.lower()
    if is_config(path):                    # 設定檔(第 4 代)
        return _config_findings(path, text)
    if lower.endswith((".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")):
        return _js_findings(path, text)
    if not lower.endswith((".py", ".pyw")):
        return []
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    return _env_findings(tree, path, lines) + _sharp_edges(tree, path, lines)
