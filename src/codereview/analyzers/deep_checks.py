"""第四批檢查:把檢測的層面擴大到業界標準列出、而原本沒有的部分。

依據(2026-11 查的資料):
  CWE Top 25(2025):缺少授權(第 4)、不受限制的檔案上傳(第 12)、缺少身分驗證(第 21)。
  OWASP Top 10:2025:A03 軟體供應鏈失效、A10 例外狀況處理不當(失敗時放行、錯誤訊息洩漏)。
  開源工具各自查的東西:vulture(沒人用的程式)、deptry(套件宣告和實際匯入對不上)、zizmor(GitHub Actions)、
  SonarSource 的認知複雜度、regexploit(會卡死的正規表示式)。

每一個檔案的檢查(python_findings):
  CPX001 認知複雜度太高   CPX002 參數太多   CPX003 巢狀太深
  DEAD002 永遠執行不到的程式
  REDOS001 會卡死的正規表示式(巢狀的重複)
  EXC001 檢查函式在出錯時放行   EXC002 把錯誤的細節回給使用者
  UPL001 上傳的檔案用原本的檔名直接存
  RACE002 先檢查再更新,中間沒有鎖
  TST001 測試裡沒有任何檢查
整個專案的檢查(project_findings):
  DEAD001 沒有任何地方用到的函式與類別
  DEP001 匯入了沒有宣告的套件   DEP002 宣告了卻沒有用到的套件
  AUTH001 會改資料的路由沒有身分檢查(專案裡其他路由有)   AUTH002 整個專案找不到任何身分檢查
  CFG-GHA-TAG 第三方 action 只用標籤固定   CFG-GHA-NOPERM 流程沒有宣告權限

啟發式的幾項(DEAD001、AUTH、RACE002)是從結構推測的,分級一律是「需要人看」。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

from codereview.analyzers.hygiene import is_test_path
from codereview.models import Finding, Severity

COGNITIVE_LIMIT = 30
PARAM_LIMIT = 7
NESTING_LIMIT = 5
DEAD_LIMIT = 60
ROUTE_METHODS = {"route", "get", "post", "put", "delete", "patch", "api_route", "websocket"}
MUTATING = {"post", "put", "delete", "patch"}
AUTH_WORDS = ("login_required", "auth", "permission", "jwt_required", "token_required", "requires", "roles", "protected",
              "verify_token", "current_user", "get_user", "apikey", "api_key", "authenticated", "authorize", "is_admin",
              "check_admin", "require_", "identity")
PUBLIC_ROUTES = ("login", "logout", "register", "signup", "sign_up", "health", "ping", "webhook", "callback", "token",
                 "static", "index", "home", "favicon", "metrics", "ready", "live", "docs", "openapi", "reset", "forgot",
                 "verify", "oauth", "refresh", "status", "version")
CHECK_NAMES = re.compile(r"^(is_|has_|can_|may_|check|verify|valid|auth|allow|permit|ensure|require)", re.I)
# 匯入名稱和套件名稱不一樣的常見例子
IMPORT_TO_DIST = {
    "yaml": "pyyaml", "pil": "pillow", "cv2": "opencv-python", "sklearn": "scikit-learn", "bs4": "beautifulsoup4",
    "dateutil": "python-dateutil", "dotenv": "python-dotenv", "jwt": "pyjwt", "crypto": "pycryptodome",
    "attr": "attrs", "serial": "pyserial", "fitz": "pymupdf", "docx": "python-docx", "pptx": "python-pptx",
    "openssl": "pyopenssl", "magic": "python-magic", "git": "gitpython", "mysqldb": "mysqlclient", "zmq": "pyzmq",
    "usb": "pyusb", "skimage": "scikit-image", "win32api": "pywin32", "win32con": "pywin32", "win32gui": "pywin32",
    "win32com": "pywin32", "pythoncom": "pywin32", "pywintypes": "pywin32", "win32clipboard": "pywin32",
    "win32process": "pywin32", "win32event": "pywin32", "win32file": "pywin32", "google": "google", "markdown": "markdown",
    "telegram": "python-telegram-bot", "socks": "pysocks", "ldap": "python-ldap", "nacl": "pynacl", "jose": "python-jose",
    "multipart": "python-multipart", "slugify": "python-slugify", "Levenshtein": "levenshtein", "pkg_resources": "setuptools",
}
# 宣告了但不會被 import 的:工具、外掛、執行用的伺服器
NOT_IMPORTED = ("pytest", "ruff", "black", "mypy", "flake8", "pylint", "isort", "wheel", "setuptools", "pip", "gunicorn",
                "uvicorn", "tox", "coverage", "pre-commit", "types-", "build", "twine", "hatch", "poetry", "bandit",
                "pyinstaller", "nuitka", "celery", "alembic", "ipython", "jupyter", "notebook", "sphinx", "mkdocs",
                "psycopg2", "pymysql", "mysqlclient", "asyncpg", "aiosqlite", "cryptography", "python-multipart",
                "email-validator", "watchdog", "debugpy", "pip-audit", "semgrep", "radon", "pyside6-", "shiboken")


def _finding(rule: str, severity: Severity, category: str, title: str, message: str, risk: str, suggestion: str, path: str,
             line: int, end: int, lines: list[str], symbol: str = "", source: str = "deep", cwe: str = "") -> Finding:
    return Finding(rule_id=rule, source=source, category=category, severity=severity, title=title, message=message,
                   risk=risk, suggestion=suggestion, file_path=path, line_start=line, line_end=max(line, end),
                   symbol=symbol, cwe=cwe, snippet="\n".join(lines[line - 1:max(line, min(end, line + 11))])[:500])


# ---------------------------------------------------------------- 認知複雜度
def cognitive_complexity(fn: ast.AST) -> tuple[int, int]:
    """回傳 (認知複雜度, 最深的巢狀層數)。

    算法照 SonarSource 的定義:if、迴圈、except、三元運算各加 1,而且每多一層巢狀再多加一層的數字;
    elif 與 else 只加 1 不加巢狀;一串 and / or 加 1;巢狀的函式與 lambda 會讓裡面的東西多一層。
    """
    total = 0
    deepest = 0

    def visit(node: ast.AST, depth: int, chained: bool = False) -> None:
        nonlocal total, deepest
        if isinstance(node, ast.If):
            total += 1 if chained else 1 + depth
            deepest = max(deepest, depth + 1)
            visit(node.test, depth)                      # 條件本身是 a and b 也要算(以前只看條件的子節點)
            for child in node.body:
                visit(child, depth + 1)
            if len(node.orelse) == 1 and isinstance(node.orelse[0], ast.If):
                visit(node.orelse[0], depth, chained=True)                    # elif
            elif node.orelse:
                total += 1                                                   # else
                for child in node.orelse:
                    visit(child, depth + 1)
            return
        if isinstance(node, (ast.For, ast.AsyncFor, ast.While)):
            total += 1 + depth
            deepest = max(deepest, depth + 1)
            visit(node.test if isinstance(node, ast.While) else node.iter, depth)   # while x and y、迴圈條件裡的三元運算
            for child in [*node.body, *node.orelse]:
                visit(child, depth + 1)
            return
        if isinstance(node, ast.ExceptHandler):
            total += 1 + depth
            deepest = max(deepest, depth + 1)
            for child in node.body:
                visit(child, depth + 1)
            return
        if isinstance(node, ast.IfExp):
            total += 1 + depth
        elif isinstance(node, ast.BoolOp):
            total += 1
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)) and node is not fn:
            visit_all(ast.iter_child_nodes(node), depth + 1)
            return
        elif isinstance(node, ast.Match):
            total += 1 + depth
            for case in node.cases:
                for child in case.body:
                    visit(child, depth + 1)
            return
        visit_all(ast.iter_child_nodes(node), depth)

    def visit_all(nodes, depth: int) -> None:
        for child in nodes:
            visit(child, depth)

    visit_all(ast.iter_child_nodes(fn), 0)
    return total, deepest


# ---------------------------------------------------------------- 正規表示式
def _unbounded(pattern: str, at: int) -> int:
    """at 的位置是不是不限次數的量詞(+、*、{n,});是的話回傳它的長度,不是回傳 0。"""
    if at < len(pattern) and pattern[at] in "+*":
        return 1
    match = re.match(r"\{\d*,\}", pattern[at:])
    return len(match.group(0)) if match else 0


def _after_charset(pattern: str, i: int) -> int:
    """pattern[i] 是「[」:回傳字元集合結束(「]」)之後的位置。[^]…] 與 []…] 裡第一個「]」是字元。"""
    n = len(pattern)
    i += 1
    if i < n and pattern[i] == "^":
        i += 1
    if i < n and pattern[i] == "]":
        i += 1
    while i < n and pattern[i] != "]":
        i += 2 if pattern[i] == "\\" else 1
    return i + 1


def nested_quantifier(pattern: str) -> bool:
    """括號裡面已經有「不限次數的重複」,括號外面又接一個不限次數的重複:(a+)+、(\\w*)*、(x+){2,}。

    遇到不符合的輸入時,比對的時間會隨長度指數成長。只認這一種形狀;(a|a)+ 這種重疊的選項認不出來。
    """
    stack: list[bool] = []                       # 每一層括號裡有沒有不限次數的重複
    i, n = 0, len(pattern)

    def unbounded(at: int) -> int:
        return _unbounded(pattern, at)

    while i < n:
        ch = pattern[i]
        if ch in "\\[":                          # 跳脫的字元、字元集合:看成一個字元,後面可能接量詞
            i = i + 2 if ch == "\\" else _after_charset(pattern, i)
            size = unbounded(i)
            if size and stack:
                stack[-1] = True
            i += size
            continue
        if ch == "(":
            stack.append(False)
            i += 1
            continue
        if ch == ")":
            inner = stack.pop() if stack else False
            i += 1
            size = unbounded(i)
            if size and inner:
                return True
            if stack and (inner or size):
                stack[-1] = stack[-1] or inner or bool(size)
            i += size
            continue
        i += 1
        size = unbounded(i)
        if size and stack and ch not in "|^$":
            stack[-1] = True
        i += size
    return False


# ---------------------------------------------------------------- 一個檔案
def _decorators(fn: ast.AST) -> list[str]:
    names = []
    for decorator in getattr(fn, "decorator_list", []):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        try:
            names.append(ast.unparse(target))
        except Exception:  # noqa: BLE001
            pass
    return names


def _route(fn: ast.AST) -> tuple[bool, bool]:
    """(是不是路由, 會不會改資料)。看裝飾器:@app.route、@router.post、@bp.delete…"""
    is_route = mutating = False
    for decorator in getattr(fn, "decorator_list", []):
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if not isinstance(target, ast.Attribute) or target.attr not in ROUTE_METHODS:
            continue
        is_route = True
        if target.attr in MUTATING:
            mutating = True
        if isinstance(decorator, ast.Call):
            for keyword in decorator.keywords:
                if keyword.arg == "methods":
                    listed = {c.value.lower() for c in ast.walk(keyword.value) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
                    mutating = mutating or bool(listed & MUTATING)
    return is_route, mutating


def _has_auth(fn: ast.AST, source: str) -> bool:
    text = (" ".join(_decorators(fn)) + " " + source).lower()
    if any(word in text for word in AUTH_WORDS):
        return True
    return bool(re.search(r"session\s*(\[|\.get)|headers\.get\(\s*['\"]authorization|abort\(\s*40[13]|status_code\s*=\s*40[13]|\bg\.user", text))


def _is_public_route(name: str) -> bool:
    """路由的名稱看起來是不是本來就公開的(登入、健康檢查…)。

    要是名稱裡用底線分開的完整一段:shipping 裡的 ping、delivery 裡的 live、update_order_status 這種業務路由不算。
    status、index、docs、token、version 這幾個字太常出現在業務路由裡,只有整個名稱就是它,或前面接 get_、show_ 才算。
    """
    lowered = name.lower()
    words = lowered.split("_")
    loose = {"status", "index", "docs", "token", "version"}
    if "_sign_up_" in f"_{lowered}_":           # sign_up 是兩段,要完整出現(design_upload 不算)
        return True
    for word in PUBLIC_ROUTES:
        if word in loose:
            if lowered == word or (word in words and all(w in ("get", "show", "api", word) for w in words)):
                return True
        elif word in words:
            return True
    return False


def own_nodes(fn: ast.AST):
    """fn 自己的節點:不走進裡面巢狀的 def(那些會各自被檢查一次,走進去就重複回報了)。

    lambda 要走進去:它沒有自己的一輪,不走進去的話裡面的問題就沒有人檢查。
    """
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.extend(ast.iter_child_nodes(node))


def _redos_finding(node: ast.AST, path: str, lines: list[str], symbol: str):
    """REDOS001:re.xxx("樣式") 的樣式會不會卡死。回傳一個問題或 None。"""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) \
            and node.func.value.id in ("re", "regex") and node.args and isinstance(node.args[0], ast.Constant) \
            and isinstance(node.args[0].value, str) and nested_quantifier(node.args[0].value):
        return _finding(
            "REDOS001", Severity.MEDIUM, "security", "這個正規表示式可能卡死",
            f"樣式 {node.args[0].value[:80]!r} 的括號裡面有不限次數的重複,括號外面又接一個不限次數的重複。",
            "遇到幾十個字元、最後不符合的輸入時,比對的時間會指數成長,一個請求就能占住一個 CPU(ReDoS)。",
            "把內層或外層的重複改成有上限,或改寫成不會重疊的樣式;輸入先限制長度。", path, node.lineno, node.lineno,
            lines, symbol, cwe="CWE-1333")
    return None


def python_findings(path: str, text: str, module: str) -> tuple[list[Finding], list[dict]]:
    """回傳 (問題, 這個檔案裡的路由)。路由給整個專案的身分檢查用。"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):   # 產生出來的超深運算式也只略過這個檔案
        return [], []
    lines = text.splitlines()
    findings: list[Finding] = _dead_code(tree, path, lines, module)
    routes: list[dict] = []
    in_test = is_test_path(path)
    checking = _checking_functions(tree, lines) if in_test else set()
    for node in own_nodes(tree):                       # 不在任何函式裡的:模組與類別最上層
        redos = _redos_finding(node, path, lines, module)
        if redos:
            findings.append(redos)
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        where = _Function(fn, path, lines, module)
        if not in_test:
            try:
                findings += _complexity(where)
            except RecursionError:                     # 這一個函式深到算不了複雜度:只略過它
                pass
        if in_test and fn.name.startswith("test"):
            findings += _empty_test(where, checking)
        is_route, mutating = _route(fn)
        if is_route:
            routes.append({"path": path, "name": fn.name, "line": fn.lineno, "mutating": mutating,
                           "auth": _has_auth(fn, where.source), "symbol": where.symbol,
                           "snippet": "\n".join(lines[max(0, fn.lineno - 2):fn.lineno + 2])})
        for node in own_nodes(fn):                     # 巢狀函式裡的由它自己那一輪回報
            for found in (_fails_open(where, node), _leaks_error(where, node, is_route), _raw_upload(where, node),
                          _redos_finding(node, path, lines, where.symbol), _check_then_update(where, node)):
                if found is not None:
                    findings.append(found)
    return findings, routes


class _Function:
    """正在檢查的函式:原始碼、小寫的原始碼(找關鍵字用)、符號。"""

    def __init__(self, fn: ast.FunctionDef | ast.AsyncFunctionDef, path: str, lines: list[str], module: str):
        self.fn, self.path, self.lines = fn, path, lines
        self.symbol = f"{module}.{fn.name}"
        end = getattr(fn, "end_lineno", fn.lineno) or fn.lineno
        self.source = "\n".join(lines[fn.lineno - 1:end])
        self.lowered = self.source.lower()


def _dead_code(tree: ast.Module, path: str, lines: list[str], module: str) -> list[Finding]:
    """永遠執行不到的程式:return、raise、continue、break 後面同一層還有東西。"""
    findings = []
    for holder in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            block = getattr(holder, field, None)
            if not isinstance(block, list):
                continue
            for position, statement in enumerate(block[:-1]):
                if isinstance(statement, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
                    after = block[position + 1]
                    findings.append(_finding(
                        "DEAD002", Severity.MEDIUM, "bug", "這段程式永遠執行不到",
                        f"第 {statement.lineno} 行已經離開了這個區塊,後面第 {after.lineno} 行起的程式不會被執行。",
                        "通常是改程式時留下來的,或是提早 return 放錯位置,後面該做的事沒有做。",
                        "確認後面這段是不是還需要;需要的話把離開的那一行往後移。", path, after.lineno,
                        getattr(block[-1], "end_lineno", after.lineno), lines, module))
                    break
    return findings


def _complexity(where: _Function) -> list[Finding]:
    """CPX001 認知複雜度、CPX003 巢狀太深、CPX002 參數太多(測試檔不檢查)。"""
    fn, path, lines, symbol = where.fn, where.path, where.lines, where.symbol
    findings = []
    score, depth = cognitive_complexity(fn)
    if score > COGNITIVE_LIMIT:
        findings.append(_finding(
            "CPX001", Severity.HIGH if score > COGNITIVE_LIMIT * 2 else Severity.MEDIUM, "maintainability",
            f"{fn.name} 很難讀懂:認知複雜度 {score}",
            f"認知複雜度 {score}(超過 {COGNITIVE_LIMIT} 就算高)。它量的是「人要記住多少層條件才看得懂」:"
            "每個 if、迴圈、except 加 1,包在越多層裡面加越多。",
            "越難讀的函式越容易改錯,審查的人也越容易漏看。", "把內層的判斷抽成有名字的小函式,或用提早 return 減少巢狀。",
            path, fn.lineno, fn.lineno, lines, symbol))
    elif depth > NESTING_LIMIT:
        findings.append(_finding(
            "CPX003", Severity.LOW, "maintainability", f"{fn.name} 的巢狀有 {depth} 層",
            f"if、迴圈、try 一層包一層,最深 {depth} 層(超過 {NESTING_LIMIT} 層就算深)。",
            "最裡面那幾行要同時滿足外面每一層的條件才會執行,很難確認每種情況都對。",
            "用提早 return 或 continue 把外層的條件反過來,或把內層抽成函式。", path, fn.lineno, fn.lineno, lines, symbol))
    params = [a.arg for a in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs] if a.arg not in ("self", "cls")]
    if len(params) > PARAM_LIMIT and not fn.name.startswith("__"):
        findings.append(_finding(
            "CPX002", Severity.LOW, "maintainability", f"{fn.name} 有 {len(params)} 個參數",
            f"參數有 {len(params)} 個(超過 {PARAM_LIMIT} 個就算多):{'、'.join(params[:10])}。",
            "呼叫的地方很容易把順序放錯,而且同型別的參數放錯位置不會報錯。", "把相關的參數包成一個物件,或改成只能用名稱傳。",
            path, fn.lineno, fn.lineno, lines, symbol))
    return findings


_CHECK_WORDS = re.compile(r"assert|raises|expect|\.fail\(|should|verify|warns|check|compare|approx|snapshot|called")


def _has_checks(fn: ast.AST, lowered: str) -> bool:
    return any(isinstance(n, ast.Assert) for n in ast.walk(fn)) or bool(_CHECK_WORDS.search(lowered))


def _checking_functions(tree: ast.AST, lines: list[str]) -> set[str]:
    """這個測試檔裡有檢查的函式與方法(第 29 代):測試把檢查交給它們做也算有檢查。"""
    out = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(fn, "end_lineno", fn.lineno) or fn.lineno
            if _has_checks(fn, "\n".join(lines[fn.lineno - 1:end]).lower()):
                out.add(fn.name)
    return out


def _delegates(fn: ast.AST, checking: set[str]) -> bool:
    """呼叫了別的測試(self.test_roundtrip(),常常定義在父類別)或這個檔案裡有檢查的輔助函式。"""
    for node in ast.walk(fn):
        if isinstance(node, ast.Call):
            name = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", "")
            if name != getattr(fn, "name", "") and (name.startswith("test") or name in checking):
                return True
    return False


def _empty_test(where: _Function, checking: set[str] = frozenset()) -> list[Finding]:
    """TST001:測試裡沒有任何檢查(第 29 代:把檢查交給別的測試或輔助函式的不算)。"""
    fn = where.fn
    if _has_checks(fn, where.lowered) or _delegates(fn, set(checking)):
        return []
    return [_finding(
        "TST001", Severity.LOW, "maintainability", f"測試 {fn.name} 沒有任何檢查",
        "這個測試裡沒有 assert,也沒有預期會丟出例外的寫法:它只確認程式跑得完,不確認結果對不對。",
        "被測的函式算錯了,這個測試還是會通過。", "加上對回傳值或狀態的檢查。", where.path, fn.lineno, fn.lineno, where.lines,
        where.symbol, source="quality")]


def _fails_open(where: _Function, node: ast.AST) -> Finding | None:
    """EXC001:檢查用的函式在出錯時回傳 True。"""
    fn = where.fn
    if not (isinstance(node, ast.ExceptHandler) and CHECK_NAMES.match(fn.name)):
        return None
    broad = node.type is None or (isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException"))
    passes = [s for s in node.body if isinstance(s, ast.Return) and isinstance(s.value, ast.Constant) and s.value.value is True]
    if not (broad and passes):
        return None
    return _finding(
        "EXC001", Severity.HIGH, "security", f"{fn.name} 出錯時放行",
        f"{fn.name} 是做檢查的函式,但它在攔到例外時回傳 True。",
        "只要讓檢查的過程出錯(傳進格式不對的資料、讓它依賴的服務逾時),就能通過檢查。",
        "出錯時應該拒絕(回傳 False 或把例外丟出去),並記錄下來。", where.path, node.lineno, passes[0].lineno, where.lines,
        where.symbol, cwe="CWE-636")


def _leaks_error(where: _Function, node: ast.AST, is_route: bool) -> Finding | None:
    """EXC002:路由把例外的內容回給呼叫的人。"""
    if not (isinstance(node, ast.ExceptHandler) and node.name and is_route):
        return None
    name = re.escape(node.name)
    for inner in ast.walk(node):
        if not (isinstance(inner, ast.Return) and inner.value is not None):
            continue
        shown = ast.unparse(inner.value)
        if re.search(rf"\b(str|repr)\(\s*{name}\s*\)|format_exc\(|\{{\s*{name}\s*[!:}}]", shown) \
                or re.search(rf"[:(,]\s*{name}\s*[,)}}]", shown):
            return _finding(
                "EXC002", Severity.MEDIUM, "security", "把錯誤的細節回給使用者",
                f"路由 {where.fn.name} 在出錯時,把例外的內容({shown[:80]})放進回應。",
                "例外的訊息常帶有 SQL、檔案路徑、內部主機名稱或套件版本,攻擊者可以用它摸清系統。",
                "回應裡只給固定的錯誤訊息與一個追蹤代號;細節寫進日誌。", where.path, inner.lineno, inner.lineno, where.lines,
                where.symbol, cwe="CWE-209")
    return None


def _raw_upload(where: _Function, node: ast.AST) -> Finding | None:
    """UPL001:上傳的檔案用原本的檔名存。"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "save" and node.args):
        return None
    target = ast.unparse(node.args[0])
    if ".filename" not in target or "secure_filename" in where.source:
        return None
    checked = re.search(r"splitext|rsplit\(\s*['\"]\.|endswith\(|allowed|extension|mimetype|content_type", where.lowered)
    return _finding(
        "UPL001", Severity.HIGH, "security", "上傳的檔案用原本的檔名直接存",
        f"存檔的路徑({target[:80]})用了使用者給的檔名,沒有先經過 secure_filename()。"
        + ("" if checked else "這個函式裡也沒有檢查副檔名或檔案類型。"),
        "檔名裡的 ../ 可以把檔案寫到別的資料夾;上傳 .py、.php、.html 可能被伺服器當成程式或網頁執行。",
        "檔名用 secure_filename() 處理或自己產生;用白名單限制副檔名;存到網站根目錄以外。", where.path, node.lineno,
        getattr(node, "end_lineno", node.lineno), where.lines, where.symbol, cwe="CWE-434")


_LOCKED = re.compile(  # 原始碼已經全部小寫,所以 Django 的 F( 要寫成 f(;lock 要是完整的字,block、clock 不算
    r"\b(?:un)?lock(?:ed|s|ing)?\b|_lock\b|\block_|atomic|transaction|select_for_update|\bf\(|with_for_update|synchronized|mutex|semaphore")


def _updated_attribute(statement: ast.AST) -> str | None:
    """x.a += …,或 x.a = 用到 x.a 算出來的值:回傳 "x.a"。"""
    if isinstance(statement, ast.AugAssign) and isinstance(statement.target, ast.Attribute):
        return ast.unparse(statement.target)
    if isinstance(statement, ast.Assign) and len(statement.targets) == 1 and isinstance(statement.targets[0], ast.Attribute):
        name = ast.unparse(statement.targets[0])
        if any(isinstance(n, ast.Attribute) and ast.unparse(n) == name for n in ast.walk(statement.value)):
            return name
    return None


def _check_then_update(where: _Function, node: ast.AST) -> Finding | None:
    """RACE002:先檢查某個屬性,再用它自己算出新的值寫回去,中間沒有鎖。"""
    if not isinstance(node, ast.If) or _LOCKED.search(where.lowered):
        return None
    if not re.search(r"\.save\(|\.commit\(|\.execute\(|\.update\(|\.put\(", where.lowered):
        return None
    tested = {ast.unparse(n) for n in ast.walk(node.test) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)}
    for statement in node.body:
        target = _updated_attribute(statement)
        if target and target in tested and not target.startswith("self._"):
            return _finding(
                "RACE002", Severity.MEDIUM, "concurrency", f"先檢查 {target} 再更新它,中間沒有鎖",
                f"第 {node.lineno} 行檢查 {target},第 {statement.lineno} 行再用它現在的值算出新的值存回去。"
                "這個函式裡找不到鎖、交易或資料庫層的原子更新。",
                "兩個請求同時進來時,兩邊都通過檢查、各自扣一次,結果可能變成負的,或其中一次更新被蓋掉。",
                "把檢查和更新放進同一個交易並鎖住這一列(SELECT ... FOR UPDATE),或用一句帶條件的 UPDATE 完成。",
                where.path, node.lineno, statement.lineno, where.lines, where.symbol, cwe="CWE-362")
    return None


# ---------------------------------------------------------------- 整個專案
def _normal(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def declared_dependencies(root: Path) -> tuple[dict[str, tuple[str, int, str]], set[str], bool]:
    """回傳 ({套件: (檔案, 行號, 版本)}, 開發用的套件, 有沒有找到宣告的檔案)。"""
    declared: dict[str, tuple[str, int, str]] = {}
    dev: set[str] = set()
    found = False
    for name in ("requirements.txt", "requirements-dev.txt", "requirements_dev.txt", "dev-requirements.txt", "requirements-test.txt"):
        target = root / name
        if not target.is_file():
            continue
        found = True
        for number, raw in enumerate(target.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
            line = raw.split("#", 1)[0].strip()
            match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?:==\s*([^\s;,]+))?", line)
            if not match or line.startswith(("-", "git+")) or "://" in line:     # 網址的宣告;httpx 這類名稱照常
                continue
            key = _normal(match.group(1))
            declared.setdefault(key, (name, number, match.group(2) or ""))
            if name != "requirements.txt":
                dev.add(key)
    project = root / "pyproject.toml"
    if project.is_file():
        found = _pyproject_dependencies(project, declared, dev) or found
    return declared, dev, found


def _pyproject_dependencies(project: Path, declared: dict, dev: set[str]) -> bool:
    """pyproject.toml 裡宣告的套件(PEP 621、dependency-groups、Poetry)。回傳有沒有找到宣告。"""
    found = False
    try:
        import tomllib

        data = tomllib.loads(project.read_text(encoding="utf-8", errors="replace"))
    except Exception:  # noqa: BLE001 - 檔案格式不對就當成沒有
        data = {}
    text_lines = project.read_text(encoding="utf-8", errors="replace").splitlines()

    def add(spec: str, is_dev: bool) -> None:
        _add_spec(spec, is_dev, declared, dev, text_lines)

    main = data.get("project", {})
    if "dependencies" in main:
        found = True
        for spec in main.get("dependencies", []):
            add(spec, False)
    for group in main.get("optional-dependencies", {}).values():
        found = found or bool(group)
        for spec in group:
            add(spec, True)
    for group in data.get("dependency-groups", {}).values():
        for spec in group:
            if isinstance(spec, str):
                add(spec, True)
    poetry = data.get("tool", {}).get("poetry", {})
    if poetry.get("dependencies"):
        found = True
        for name in poetry["dependencies"]:
            if name.lower() != "python":
                add(name, False)
    for group in poetry.get("group", {}).values():
        for name in group.get("dependencies", {}):
            add(name, True)
    return found


def _add_spec(spec: str, is_dev: bool, declared: dict, dev: set[str], text_lines: list[str]) -> None:
    """記下一個套件宣告(例如 "requests==2.31"、"pytest[cov]");行號找 pyproject.toml 裡第一次出現它的那一行。"""
    match = re.match(r"^([A-Za-z0-9][A-Za-z0-9._-]*)\s*(?:\[[^\]]*\])?\s*(?:==\s*([^\s;,]+))?", spec.strip())
    if not match:
        return
    package = match.group(1)
    line = next((n for n, text in enumerate(text_lines, 1) if re.search(rf"['\"]?{re.escape(package)}\b", text, re.I)), 1)
    key = _normal(package)
    declared.setdefault(key, ("pyproject.toml", line, match.group(2) or ""))
    if is_dev:
        dev.add(key)


def _optional_import_ids(tree: ast.AST) -> set[int]:
    """放在 try(接住匯入錯誤)或 if TYPE_CHECKING 裡面的匯入:是選用的,沒裝也不會壞。"""
    optional: set[int] = set()
    for node in ast.walk(tree):
        guarded = False
        if isinstance(node, ast.Try):
            catches = " ".join(ast.unparse(h.type) for h in node.handlers if h.type is not None) or "Exception"
            guarded = any(word in catches for word in ("Import", "ModuleNotFound", "Exception"))
        elif isinstance(node, ast.If):
            guarded = "TYPE_CHECKING" in ast.unparse(node.test)
        if guarded:
            optional.update(id(n) for n in ast.walk(node) if isinstance(n, (ast.Import, ast.ImportFrom)))
    return optional


def _imports(tree: ast.AST) -> list[tuple[str, int, bool]]:
    """(最上層的模組名稱, 行號, 是不是放在 try 裡面的選用匯入)。相對匯入不算。"""
    optional = _optional_import_ids(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [(alias.name.split(".")[0], node.lineno, id(node) in optional) for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            found.append((node.module.split(".")[0], node.lineno, id(node) in optional))
    return found


def dependency_findings(root: Path, sources: dict[str, str]) -> tuple[list[Finding], str]:
    """DEP001、DEP002。回傳 (問題, "ran" 或 "skipped")。沒有任何宣告套件的檔案就不檢查。"""
    declared, dev, found = declared_dependencies(root)
    if not found:
        return [], "skipped"
    used, missing, misplaced = _dependency_uses(sources, declared, dev)
    findings = _dependency_problems(sources, missing, misplaced)
    findings += _unused_dependencies(declared, used, dev)
    return findings, "ran"


def _local_modules(sources: dict[str, str]) -> set[str]:
    """專案自己的模組名稱(資料夾與檔名):匯入它們不是外部套件。"""
    local = {Path(path).parts[0].removesuffix(".py") for path in sources if path.endswith(".py")}
    local |= {part for path in sources if path.endswith(".py") for part in Path(path).parts[:-1]}
    local |= {Path(path).stem for path in sources if path.endswith(".py")}
    return local


def _installed_distributions() -> dict[str, list[str]]:
    try:
        from importlib.metadata import packages_distributions

        return {name.lower(): [_normal(d) for d in dists] for name, dists in packages_distributions().items()}
    except Exception:  # noqa: BLE001
        return {}


def _dependency_uses(sources: dict[str, str], declared: dict, dev: set[str]):
    """(用到的宣告套件, 沒宣告卻匯入的, 只宣告成開發用卻在正式程式匯入的)。"""
    local, installed = _local_modules(sources), _installed_distributions()
    stdlib = set(sys.stdlib_module_names) | {"__future__", "typing_extensions"}
    has_requirements = "requirements.txt" in {declared[h][0] for h in declared}
    used: set[str] = set()
    missing: dict[str, tuple[str, int]] = {}
    misplaced: dict[str, tuple[str, int]] = {}
    for path in sorted(sources):
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(sources[path])
        except (SyntaxError, ValueError, RecursionError):   # 產生出來的超深運算式也只略過這個檔案
            continue
        production = not is_test_path(path)
        for name, line, optional in _imports(tree):
            if name in stdlib or name in local or name.startswith("_"):
                continue
            candidates = {_normal(name), _normal(IMPORT_TO_DIST.get(name.lower(), name)), *installed.get(name.lower(), [])}
            hit = candidates & set(declared)
            if not hit:
                if not optional and production:
                    missing.setdefault(name, (path, line))
                continue
            used |= hit
            if hit <= dev and not optional and production and has_requirements                     and not any(declared[h][0] == "requirements.txt" for h in hit):
                misplaced.setdefault(name, (path, line))
    return used, missing, misplaced


def _dependency_problems(sources: dict[str, str], missing: dict, misplaced: dict) -> list[Finding]:
    findings = []
    where = "requirements.txt 或 pyproject.toml"
    for name, (path, line) in sorted(missing.items()):
        lines = sources[path].splitlines()
        findings.append(_finding(
            "DEP001", Severity.MEDIUM, "bug", f"匯入了沒有宣告的套件:{name}",
            f"程式匯入 {name},但 {where} 裡沒有它(也沒有它常見的套件名稱 {IMPORT_TO_DIST.get(name.lower(), name)})。",
            "在開發的電腦上剛好有裝所以能跑;換一台機器或部署時會出現 ModuleNotFoundError。也可能是靠別的套件順便裝進來的,"
            "那個套件改版就會不見。", f"把它加進 {where} 並指定版本。", path, line, line, lines, source="supply"))
    for name, (path, line) in sorted(misplaced.items()):
        lines = sources[path].splitlines()
        findings.append(_finding(
            "DEP004", Severity.MEDIUM, "bug", f"正式的程式匯入了開發用的套件:{name}",
            f"{name} 只宣告在開發或測試用的套件清單裡,但 {path} 不是測試檔卻匯入了它。",
            "正式環境通常只裝 requirements.txt 裡的套件,部署之後這一行會出現 ModuleNotFoundError。",
            "把它移到正式的套件清單;或把這段只在開發時用的程式搬到測試裡。", path, line, line, lines, source="supply"))
    return findings


def _unused_dependencies(declared: dict, used: set[str], dev: set[str]) -> list[Finding]:
    findings = []
    for key, (file_name, line, _version) in sorted(declared.items()):
        if key in used or key in dev or key.startswith(NOT_IMPORTED) or any(key == _normal(tool) for tool in NOT_IMPORTED):
            continue
        findings.append(Finding(
            rule_id="DEP002", source="supply", category="maintainability", severity=Severity.LOW,
            title=f"宣告了卻沒有用到的套件:{key}", message=f"{file_name} 裡宣告了 {key},但專案的 Python 程式沒有任何地方匯入它。",
            risk="多裝一個套件就多一份要追的漏洞與授權,部署也比較慢。它也可能是外掛或只在設定檔裡用到,那就不是問題。",
            suggestion="確認沒有在用之後移除;如果是外掛或執行環境需要的,標記為接受風險。", file_path=file_name,
            line_start=line, line_end=line, snippet=key))
    return findings


def _collect_names(tree: ast.AST, used: set[str], words: set[str]) -> None:
    """檔案裡用到的名稱(變數、屬性、匯入)與字串裡的單字。"""
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            used.add(node.attr)
        elif isinstance(node, ast.alias):
            used.add(node.name.split(".")[-1])
            if node.asname:
                used.add(node.asname)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 200:
            words.update(re.findall(r"\w+", node.value))


def _top_level_candidates(tree: ast.Module) -> list[tuple[int, str, bool]]:
    """最上層可能沒人用的函式與類別:(行號, 名稱, 是不是類別)。有裝飾器、慣例名稱、繼承別人的類別不算。"""
    found = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        name = node.name
        if node.decorator_list or name.startswith(("__", "test")) or name in ("main", "run", "app", "application", "setup", "handler"):
            continue
        if isinstance(node, ast.ClassDef) and node.bases:
            continue                                   # 繼承別人的類別常常是框架用名字或登記找到的
        found.append((node.lineno, name, isinstance(node, ast.ClassDef)))
    return found


def dead_code_findings(sources: dict[str, str], extra_text: str = "") -> list[Finding]:
    """DEAD001:最上層的函式與類別,整個專案沒有任何地方提到它的名字。

    Python 可以用字串、裝飾器、框架的慣例來呼叫函式,所以這是推測。下列情況不報:有裝飾器的、名稱是 main 或以
    test 開頭的、雙底線的、出現在 __all__ 或任何字串裡的、出現在非 Python 檔案(設定、樣板、QML)裡的。
    """
    # 一個檔案解析完就丟掉語法樹,只留下:用到的名稱、字串裡的單字、最上層可能沒人用的函式與類別。
    # 以前把每個檔案的語法樹同時留著(5,600 個檔案時 1.8 GB),而且每個函式都用正規表示式掃一遍全部字串(很慢)
    used: set[str] = set()
    words: set[str] = set(re.findall(r"\w+", extra_text))
    candidates: list[tuple[str, int, str, bool]] = []          # (檔案, 行號, 名稱, 是不是類別)
    for path in sorted(sources):
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(sources[path])
        except (SyntaxError, ValueError, RecursionError):
            continue
        _collect_names(tree, used, words)
        name_of_file = Path(path).name
        if is_test_path(path) or name_of_file in ("__init__.py", "conftest.py", "setup.py", "manage.py", "wsgi.py", "asgi.py"):
            continue
        candidates += [(path, line, name, is_class) for line, name, is_class in _top_level_candidates(tree)]
        del tree
    findings: list[Finding] = []
    for path, line, name, is_class in candidates:
        if name in used or name in words:
            continue
        kind = "類別" if is_class else "函式"
        findings.append(_finding(
            "DEAD001", Severity.LOW, "maintainability", f"沒有任何地方用到的{kind}:{name}",
            f"整個專案(含設定檔與樣板)找不到任何地方提到 {name}。",
            "沒人用的程式還是要維護、要讀、要掃漏洞;它也可能是忘了接上去的功能。",
            "確認沒有從外部(其他專案、指令列、反射)呼叫之後刪掉。", path, line, line, sources[path].splitlines(),
            f"{path}:{name}", source="quality"))
        if len(findings) >= DEAD_LIMIT:
            return findings
    return findings


def auth_findings(routes: list[dict]) -> list[Finding]:
    """AUTH001 / AUTH002:看路由有沒有身分檢查。用「專案裡別的路由有沒有」當基準,所以每個專案的標準是它自己。"""
    risky = [r for r in routes if r["mutating"] and not r["auth"] and not _is_public_route(r["name"])
             and not is_test_path(r["path"])]
    if not risky:
        return []
    protected = [r for r in routes if r["auth"]]
    findings = []
    if protected:
        for route in risky[:40]:
            findings.append(Finding(
                rule_id="AUTH001", source="quality", category="security", severity=Severity.HIGH,
                title=f"會改資料的路由 {route['name']} 沒有身分檢查",
                message=f"{route['name']} 接受 POST、PUT、PATCH 或 DELETE,但它的裝飾器和內容裡找不到任何身分或權限的檢查。"
                        f"專案裡有 {len(protected)} 個路由有檢查(例如 {protected[0]['name']})。",
                risk="任何知道網址的人都可以呼叫它來新增、修改或刪除資料。",
                suggestion="加上和其他路由一樣的身分檢查;如果它本來就該公開(例如 webhook),改用簽章驗證,並標記為接受風險。",
                file_path=route["path"], line_start=route["line"], line_end=route["line"], symbol=route["symbol"],
                snippet=route["snippet"], cwe="CWE-862"))
    else:
        first = risky[0]
        findings.append(Finding(
            rule_id="AUTH002", source="quality", category="security", severity=Severity.MEDIUM,
            title=f"專案有 {len(risky)} 個會改資料的路由,但找不到任何身分檢查",
            message="所有路由的裝飾器和內容裡都找不到身分或權限的檢查:" + "、".join(r["name"] for r in risky[:8])
                    + ("…" if len(risky) > 8 else "") + "。",
            risk="如果這個服務直接對外,任何人都可以新增、修改或刪除資料。",
            suggestion="確認身分檢查是不是做在別的地方(閘道、反向代理、全域的中介層)。是的話標記為接受風險並寫下在哪裡;不是的話要補上。",
            file_path=first["path"], line_start=first["line"], line_end=first["line"], symbol=first["symbol"],
            snippet=first["snippet"], cwe="CWE-306"))
    return findings


def workflow_findings(root: Path) -> list[Finding]:
    """GitHub Actions:第三方 action 只用標籤固定、流程沒有宣告權限。(用分支固定、指令注入等原本就有檢查。)"""
    folder = root / ".github" / "workflows"
    if not folder.is_dir():
        return []
    findings = []
    for target in sorted([*folder.glob("*.yml"), *folder.glob("*.yaml")]):
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        path = target.relative_to(root).as_posix()
        lines = text.splitlines()
        for number, line in enumerate(lines, 1):
            match = re.match(r"^\s*-?\s*uses:\s*([\w.\-]+)/([\w.\-/]+)@([\w.\-]+)\s*(?:#.*)?$", line)
            if match and match.group(1) not in ("actions", "github") and not re.fullmatch(r"[0-9a-f]{40}", match.group(3)) \
                    and match.group(3) not in ("main", "master", "latest"):
                findings.append(_finding(
                    "CFG-GHA-TAG", Severity.LOW, "security", f"第三方 action 只用標籤固定:{match.group(1)}/{match.group(2)}@{match.group(3)}",
                    "標籤可以被 action 的作者(或拿到他帳號的人)移到另一個版本。",
                    "action 被入侵時,下一次執行流程就會跑到惡意的程式,而且拿得到這個流程的密碼(2025 年的 tj-actions 事件就是這樣)。",
                    "改用完整的 commit SHA 固定,後面用註解寫版本號。", path, number, number, lines, source="config", cwe="CWE-829"))
        if not re.search(r"^\s*permissions\s*:", text, re.M) and re.search(r"^\s*jobs\s*:", text, re.M):
            findings.append(_finding(
                "CFG-GHA-NOPERM", Severity.LOW, "security", "流程沒有宣告權限",
                "這個流程沒有 permissions: 區塊,它的 GITHUB_TOKEN 會用儲存庫的預設權限(舊的儲存庫預設是可以寫入)。",
                "流程裡任何一步被入侵,都能用這個權杖改程式碼、發版本。", "在最上面加 permissions: contents: read,需要寫入的工作再個別放寬。",
                path, 1, 1, lines, source="config", cwe="CWE-732"))
    return findings


# ---------------------------------------------------------------- 專案的體質數字
def project_metrics(sources: dict[str, str]) -> dict:
    """幾個不算問題、但看得出專案體質的數字:公開的函式有說明的比例、有標型別的比例、測試和程式的比例。"""
    public = documented = annotated = functions = tests = code_lines = test_lines = 0
    for path, text in sources.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError, RecursionError):   # 產生出來的超深運算式也只略過這個檔案
            continue
        in_test = is_test_path(path)
        count = sum(1 for line in text.splitlines() if line.strip() and not line.strip().startswith("#"))
        if in_test:
            test_lines += count
        else:
            code_lines += count
        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if in_test:
                tests += node.name.startswith("test")
                continue
            functions += 1
            arguments = [a for a in [*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs] if a.arg not in ("self", "cls")]
            if node.returns is not None and all(a.annotation is not None for a in arguments):
                annotated += 1
            if not node.name.startswith("_"):
                public += 1
                documented += ast.get_docstring(node) is not None
    return {"functions": functions, "public": public, "documented": documented,
            "docPercent": round(100 * documented / public) if public else 0,
            "annotated": annotated, "typePercent": round(100 * annotated / functions) if functions else 0,
            "tests": tests, "codeLines": code_lines, "testLines": test_lines,
            "testRatio": round(test_lines / code_lines, 2) if code_lines else 0.0}
