"""第五批檢查:上一輪研究過但沒做的幾項,加上讓企業可以自己擴充的自訂規則。

  MASS001  把整包請求資料直接展開成物件的欄位(CWE-915,大量指派)
  AUTH003  路由有登入檢查,但用網址裡的編號直接取資料,沒有確認是不是這個人的(CWE-639;推測)
  ARCH003  底層的檔案匯入了上層的檔案(依資料夾名稱推測分層;推測)
  LIC001   宣告的套件是傳染性的授權(GPL、AGPL 等;只查這台電腦上有安裝的)
  CUSTOM-* 專案自己定義的規則(正規表示式)
"""
from __future__ import annotations

import ast
import re
from pathlib import Path

from codereview.analyzers.deep_checks import _route, declared_dependencies
from codereview.analyzers.hygiene import is_test_path
from codereview.models import Finding, Severity

REQUEST_DATA = re.compile(r"request\.(json|form|args|data|values|POST|GET|get_json\(\)|query_params)|\.dict\(\)|\.model_dump\(\)")
# owner、tenant、member 前面不能是英文字母(remember 不算);前面是底線可以(is_owner、check_member、current_tenant)
OWNER_WORDS = re.compile(r"current_user|request\.user|g\.user|(?<![A-Za-z])owner|user_id|userid|account_id|(?<![A-Za-z])tenant|"
                         r"session\[|session\.get|get_current|belongs|can_access|has_perm|check_permission|authorize|is_admin|"
                         r"(?<![A-Za-z])member", re.I)
# 依資料夾或檔名推測在哪一層:數字越小越上層(越靠近使用者)
LAYERS = [
    (0, "介面層", ("api", "apis", "views", "view", "routes", "routers", "controllers", "handlers", "endpoints", "web", "ui", "cli", "pages", "desktop")),
    (1, "商業邏輯層", ("services", "service", "usecases", "use_cases", "domain", "core", "logic", "business")),
    (2, "資料層", ("models", "model", "db", "database", "repo", "repos", "repository", "repositories", "dao", "storage", "persistence", "entities", "schema")),
]
# 後面可以直接接版本(GPLv3、LGPLv2+、GPL-3.0);PyPI 的分類常這樣寫
COPYLEFT = re.compile(r"\b(AGPL|GPL|LGPL|SSPL|EUPL|OSL|CC-BY-SA|Affero)(?:[-v ]?\d[\d.]*\+?)?(?![A-Za-z])", re.I)
SEVERITIES = {"critical": Severity.CRITICAL, "high": Severity.HIGH, "medium": Severity.MEDIUM, "low": Severity.LOW,
              "嚴重": Severity.CRITICAL, "高": Severity.HIGH, "中": Severity.MEDIUM, "低": Severity.LOW}


def _own_nodes(fn: ast.AST):
    """函式自己的節點,不含裡面定義的函式、lambda 與類別。"""
    pending = list(ast.iter_child_nodes(fn))
    while pending:
        node = pending.pop()
        yield node
        if isinstance(node, ast.ClassDef):          # 類別本體的敘述照樣看,裡面的方法另外單獨檢查
            pending += [n for n in ast.iter_child_nodes(node) if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        elif not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):   # lambda 不會被單獨檢查:照樣展開
            pending += ast.iter_child_nodes(node)


def _outermost(tree: ast.AST) -> dict[int, ast.AST]:
    """每個函式最外層的那個函式(自己就是最外層時是自己):巢狀函式要看得到外層存的請求資料變數。"""
    out: dict[int, ast.AST] = {}
    pending = [(child, None) for child in ast.iter_child_nodes(tree)]
    while pending:
        node, top = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            top = top or node
            out[id(node)] = top
        pending += [(child, top) for child in ast.iter_child_nodes(node)]
    return out


def _mass_assignment(fn, path: str, lines: list[str], symbol: str, outer=None) -> list[Finding]:
    """MASS001:把整包請求資料(**request.json 之類)直接展開給建立或更新資料的函式。"""
    findings: list[Finding] = []
    # 從請求拿來的整包資料存在哪些變數裡
    own = list(_own_nodes(fn))                     # 不走進巢狀函式:它自己會被當成一個函式檢查,不能報兩次
    # 存整包請求資料的變數用 ast.walk 收(含外層):巢狀函式裡的 User(**data) 用的是外層的 data
    bags = {target.id for node in ast.walk(outer or fn) if isinstance(node, ast.Assign)
            and REQUEST_DATA.search(ast.unparse(node.value)) for target in node.targets if isinstance(target, ast.Name)}
    for node in own:
        if not isinstance(node, ast.Call):
            continue
        spread = [k.value for k in node.keywords if k.arg is None]
        for value in spread:
            shown = ast.unparse(value)
            if REQUEST_DATA.search(shown) or (isinstance(value, ast.Name) and value.id in bags):
                called = ast.unparse(node.func)
                if called.split(".")[-1] in ("dict", "jsonify", "format", "render_template", "url_for", "log", "info", "debug"):
                    continue
                findings.append(Finding(
                    rule_id="MASS001", source="deep", category="security", severity=Severity.HIGH,
                    title=f"把整包請求資料直接展開給 {called}()",
                    message=f"第 {node.lineno} 行用 **{shown} 把使用者送來的每個欄位都交給 {called}(),沒有先挑出允許的欄位。",
                    risk="使用者可以多送一個欄位(例如 is_admin、role、price、owner_id)來改到他不該改的資料(大量指派)。",
                    suggestion="明確列出允許的欄位,一個一個取;或用只含這些欄位的輸入模型先驗證。", cwe="CWE-915",
                    file_path=path, line_start=node.lineno, line_end=getattr(node, "end_lineno", node.lineno), symbol=symbol,
                    snippet="\n".join(lines[node.lineno - 1:getattr(node, "end_lineno", node.lineno)])[:400]))
                break
    return findings


def _missing_owner_check(fn, path: str, lines: list[str], symbol: str, source: str, end: int) -> Finding | None:
    """AUTH003:要登入的路由用網址裡的編號取資料,整個函式沒有提到「是誰的」。"""
    # AUTH003:有登入、用網址裡的編號取資料、整個函式沒有提到「是誰的」
    is_route, _mutating = _route(fn)
    if is_route and not is_test_path(path):
        decorators = " ".join(ast.unparse(d) for d in fn.decorator_list)
        ids = [a.arg for a in fn.args.args if a.arg == "id" or a.arg.endswith(("_id", "Id", "_pk", "_uuid"))]
        logged_in = re.search(r"login_required|jwt_required|token_required|authenticated|requires_auth|Depends\(", decorators + source)
        body = "\n".join(lines[fn.body[0].lineno - 1:end]) if fn.body else ""
        # 先把這幾個 id 參數的名稱從本體拿掉再找擁有者的檢查:不然 user_id 這個參數自己就會讓檢查被跳過
        scrubbed = re.sub(r"\b(?:" + "|".join(map(re.escape, ids)) + r")\b", " ", body) if ids else body
        if ids and logged_in and not OWNER_WORDS.search(scrubbed):
            used = next((n for n in ast.walk(fn) if isinstance(n, ast.Call) and any(
                isinstance(a, ast.Name) and a.id in ids for a in [*n.args, *[k.value for k in n.keywords]])), None)
            if used is not None:
                return Finding(
                    rule_id="AUTH003", source="quality", category="security", severity=Severity.MEDIUM,
                    title=f"{fn.name} 用網址裡的 {ids[0]} 取資料,沒有確認是不是這個人的",
                    message=f"這個路由要登入,但它直接用網址裡的 {ids[0]} 呼叫 {ast.unparse(used.func)}(),"
                            "整個函式沒有提到目前的使用者、擁有者或權限。",
                    risk="登入的人把網址裡的編號換成別人的,可能就看得到或改得到別人的資料。",
                    suggestion="查詢時加上擁有者的條件(例如 WHERE id = ? AND owner_id = 目前的使用者),或取出來之後確認擁有者。"
                               "如果這筆資料本來就是所有登入的人都能看的,標記為接受風險。", cwe="CWE-639",
                    file_path=path, line_start=fn.lineno, line_end=used.lineno, symbol=symbol,
                    snippet="\n".join(lines[max(0, fn.lineno - 3):used.lineno])[:400])
    return None


def python_findings(path: str, text: str, module: str) -> list[Finding]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    findings: list[Finding] = []
    outermost = _outermost(tree)
    for fn in ast.walk(tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        end = getattr(fn, "end_lineno", fn.lineno) or fn.lineno
        source = "\n".join(lines[fn.lineno - 1:end])
        symbol = f"{module}.{fn.name}"
        if "**" in source:                 # 第 31 代:沒有 ** 展開就不可能是大量指派(原本每個指派都要 unparse 一次)
            findings += _mass_assignment(fn, path, lines, symbol, outermost.get(id(fn)))
        owner = _missing_owner_check(fn, path, lines, symbol, source, end)
        if owner is not None:
            findings.append(owner)
    return findings


def layer_of(path: str) -> tuple[int, str] | None:
    parts = [p.lower() for p in Path(path).parts]
    parts[-1] = parts[-1].removesuffix(".py")
    best = None
    for rank, label, words in LAYERS:
        for depth, part in enumerate(parts):
            if part in words and (best is None or depth > best[2]):
                best = (rank, label, depth)                    # 最靠近檔案的那一層資料夾說了算
    return (best[0], best[1]) if best else None


def layer_findings(edges: list[tuple[str, str]], sources: dict[str, str]) -> list[Finding]:
    """edges:(匯入別人的檔案, 被匯入的檔案)。底層匯入上層就報。"""
    findings = []
    seen = set()
    for importer, imported in sorted(edges):
        a, b = layer_of(importer), layer_of(imported)
        if a is None or b is None or a[0] <= b[0] or is_test_path(importer) or (importer, imported) in seen:
            continue
        seen.add((importer, imported))
        lines = sources.get(importer, "").splitlines()
        stem = Path(imported).stem
        number = next((n for n, line in enumerate(lines, 1) if re.match(r"\s*(from|import)\s", line) and stem in line), 1)
        findings.append(Finding(
            rule_id="ARCH003", source="quality", category="architecture", severity=Severity.LOW,
            title=f"{a[1]}的檔案匯入了{b[1]}的檔案",
            message=f"{importer}(依資料夾名稱推測是{a[1]})匯入了 {imported}({b[1]})。一般的分層是上層用下層,不是反過來。",
            risk="底層開始依賴上層之後,兩層就拆不開了:改畫面可能弄壞資料存取,底層也沒辦法單獨測試或重複使用。",
            suggestion="把共用的部分搬到底層或獨立的模組;或把依賴的方向反過來(由上層把需要的東西傳進來)。"
                       "如果這個專案的分層不是照資料夾名稱,停用這條規則。",
            file_path=importer, line_start=number, line_end=number, snippet=lines[number - 1][:200] if lines else ""))
        if len(findings) >= 40:
            break
    return findings


def license_findings(root: Path) -> list[Finding]:
    """宣告的套件裡有傳染性授權的。只查得到這台電腦上有安裝的套件;沒安裝的不知道,不報。"""
    try:
        from importlib import metadata
    except ImportError:
        return []
    declared, dev, found = declared_dependencies(root)
    findings = []
    for name, (file_name, line, _version) in sorted(declared.items()):
        if name in dev:
            continue
        try:
            info = metadata.metadata(name)
        except Exception:  # noqa: BLE001 - 沒安裝就不知道
            continue
        text = " ".join([info.get("License-Expression") or "", (info.get("License") or "")[:200],
                         *[c for c in (info.get_all("Classifier") or []) if c.startswith("License")]])
        match = COPYLEFT.search(text)
        if match:
            findings.append(Finding(
                rule_id="LIC001", source="supply", category="maintainability",
                severity=Severity.LOW if match.group(1).upper() == "LGPL" else Severity.MEDIUM,      # LGPL 只要求動態連結,限制比較少
                title=f"套件 {name} 是傳染性的授權({match.group(1)})",
                message=f"{file_name} 宣告的 {name},它的授權資訊裡有 {match.group(1)}:{text.strip()[:120]}",
                risk="把這類授權的程式和自己的產品一起散布時,可能要連自己的原始碼一起公開。對內部工具通常沒有影響。",
                suggestion="請法務確認這個授權和產品的散布方式合不合;不行的話換一個授權寬鬆的套件。",
                file_path=file_name, line_start=line, line_end=line, snippet=name))
    return findings


def parse_custom_rules(text: str) -> tuple[list[dict], list[str]]:
    """每行一條:代號 | 嚴重度 | 正規表示式 | 說明。回傳 (規則, 看不懂的行的錯誤訊息)。"""
    rules, problems = [], []
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        # 代號與嚴重度從左邊切,說明從右邊切;中間剩下的整段是正規表示式,裡面可以有 |(例如 eval|exec)
        head = line.split("|", 2)
        tail = head[2].rsplit("|", 1) if len(head) == 3 else []
        parts = [p.strip() for p in head[:2] + tail]
        if len(parts) < 4 or not all(parts):
            problems.append(f"第 {number} 行要有四段:代號 | 嚴重度 | 正規表示式 | 說明")
            continue
        code, level, pattern, message = parts
        if level.lower() not in SEVERITIES and level not in SEVERITIES:
            problems.append(f"第 {number} 行的嚴重度要是 嚴重、高、中、低 其中一個")
            continue
        try:
            re.compile(pattern)
        except re.error as exc:
            problems.append(f"第 {number} 行的正規表示式有錯:{exc}")
            continue
        code = re.sub(r"[^A-Za-z0-9_-]", "", code).upper()[:24] or f"R{number}"
        rules.append({"id": code, "severity": SEVERITIES.get(level.lower(), SEVERITIES.get(level)).value, "pattern": pattern, "message": message})
    return rules, problems


def custom_findings(rules: list[dict], sources: dict[str, str]) -> list[Finding]:
    """專案自己定義的規則:一行一行比對。每條規則最多報 200 個。"""
    findings = []
    for rule in rules:
        try:
            pattern = re.compile(rule["pattern"])
        except re.error:
            continue
        count = 0
        for path in sorted(sources):
            for number, line in enumerate(sources[path].splitlines(), 1):
                if len(line) <= 2000 and pattern.search(line) and "argus: custom-rule-definition" not in line:
                    findings.append(Finding(
                        rule_id=f"CUSTOM-{rule['id']}", source="custom", category="maintainability",
                        severity=Severity(rule["severity"]), title=rule["message"][:80],
                        message=f"這一行符合專案自己定義的規則 {rule['id']}:{rule['message']}",
                        risk="這是這個專案自己訂的規則;為什麼不能這樣寫,請看專案設定裡這條規則的說明。",
                        suggestion="照專案的規定改掉;如果這一行是例外,用註解略過並寫理由。",
                        file_path=path, line_start=number, line_end=number, snippet=line.strip()[:300]))
                    count += 1
                    if count >= 200:
                        break
            if count >= 200:
                break
    return findings
