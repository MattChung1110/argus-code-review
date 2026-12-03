"""找出可以測的函式、隨機抽樣、產生模擬資料。

模擬資料分三種:
  一般資料:依參數名稱與型別猜的合理值(id 給 1、email 給信箱、金額給 100…)。
  邊界資料:空值與零、極端值(很長的字串、很大的數字、負數)。
  問題資料:這個函式被檢測出問題時,針對那個問題的輸入(例如 SQL 注入字串),用來實際重現問題。
"""
from __future__ import annotations

import ast
import json
import random
import re
from pathlib import Path

MARK = "7391"          # 放進問題資料裡的記號:在危險操作裡看到它,就代表輸入原封不動流進去了

# 問題類型 → (名稱, 要注入的字串, 要在哪種操作裡找到它, 說明)
ATTACKS = {
    "sql": ("SQL 注入", f"x' OR '1'='1' -- {MARK}", ("sql",),
            "如果這段字串原封不動出現在送給資料庫的 SQL 裡,代表可以被改寫查詢。"),
    "command": ("指令注入", f"x; echo INJECTED_{MARK}", ("command",),
                "如果這段字串原封不動出現在系統指令裡,代表可以被插入別的指令。"),
    "path": ("路徑穿越", f"../../outside_{MARK}.txt", ("file",),
             "如果程式因此去開專案以外的檔案,代表可以讀寫不該碰的檔案。"),
    "code": ("程式碼注入", f"__import__('os').getcwd()  # {MARK}", ("code",),
             "如果這段字串被拿去 eval 或 exec,代表可以執行任意程式。"),
    "deserialize": ("不安全的反序列化", f"INJECTED_{MARK}", ("deserialize",),
                    "如果外部資料直接被反序列化,代表可以被塞入惡意物件。"),
    "html": ("跨站腳本(XSS)", f"<script>alert({MARK})</script>", ("html", "return"),
             "如果這段標籤原封不動出現在輸出的 HTML 裡,代表可以在別人的瀏覽器執行腳本。"),
    "network": ("伺服器端請求偽造(SSRF)", f"http://169.254.169.254/{MARK}", ("network",),
                "如果程式因此連到這個內部位址,代表可以被用來探測內部網路。"),
}
# 英文介面(第 37 代 R10-1):問題資料的名稱與說明
ATTACKS_EN = {
    "sql": ("SQL injection", "If this string reaches the SQL sent to the database unchanged, the query can be rewritten."),
    "command": ("Command injection", "If this string reaches a system command unchanged, other commands can be inserted."),
    "path": ("Path traversal", "If the program then opens a file outside the project, files it should not touch can be read or written."),
    "code": ("Code injection", "If this string is passed to eval or exec, arbitrary code can run."),
    "deserialize": ("Unsafe deserialization", "If outside data is deserialized directly, a malicious object can be planted."),
    "html": ("Cross-site scripting (XSS)", "If this tag appears unchanged in the HTML output, scripts can run in other people's browsers."),
    "network": ("Server-side request forgery (SSRF)", "If the program then connects to this internal address, it can be used to probe the internal network."),
}
# 模擬資料裡工具自己給的文字:英文介面用英文(使用者自己改的資料照原樣)
MOCK_EN = {"測試資料": "test data", "第二筆": "second item", "王小明": "Alex Chen", "模擬商品": "Sample product",
           "模擬資料": "Sample data"}


def _mock_in(value, english: bool):
    if not english:
        return value
    if isinstance(value, str):
        return MOCK_EN.get(value, value)
    if isinstance(value, list):
        return [_mock_in(v, english) for v in value]
    if isinstance(value, dict):
        return {k: _mock_in(v, english) for k, v in value.items()}
    return value


def _say(english: bool, zh: str, en: str) -> str:
    return en if english else zh


_ATTACK_RULES = [
    ("sql", re.compile(r"SQL|CWE-89|B608|TAINT-SQL", re.I)),
    ("command", re.compile(r"CWE-78|B60[2-7]|TAINT-CMD|系統指令|指令注入|shell", re.I)),
    ("path", re.compile(r"CWE-22|TAINT-PATH|檔案路徑|路徑穿越", re.I)),
    ("code", re.compile(r"CWE-9[45]|TAINT-EVAL|B307|B102|\beval\b|\bexec\b", re.I)),
    ("deserialize", re.compile(r"CWE-502|TAINT-DESER|B301|反序列化|pickle", re.I)),
    ("html", re.compile(r"CWE-79|TAINT-XSS|XSS|HTML", re.I)),
    ("network", re.compile(r"CWE-918|TAINT-SSRF|B310|SSRF|連線的網址", re.I)),
]

_SKIP_FOLDERS = re.compile(r"(^|/)(tests?|migrations|scripts?|docs?|examples?)(/|$)|(^|/)(test_[^/]*|conftest|setup)\.py$")
_DB_NAMES = {"conn", "connection", "db", "database", "cursor", "cur", "session"}
_REQUEST_NAMES = {"request", "req"}
_OBJECT_NAMES = {"cfg", "config", "conf", "settings", "client", "ctx", "context", "app", "obj", "journal",
                 "logger", "log", "handler", "callback", "manager", "service", "engine", "window", "widget",
                 "parent", "event", "node", "tree", "model", "store", "cache", "state", "options", "opts"}


def attack_of(finding: dict) -> str:
    text = " ".join(str(finding.get(k, "")) for k in ("rule_id", "cwe", "title"))
    return next((kind for kind, pattern in _ATTACK_RULES if pattern.search(text)), "")


def discover_functions(root: Path | str, files: list[dict], everything: bool = False) -> list[dict]:
    """專案裡可以直接呼叫的 Python 函式:模組最上層、名稱不是底線開頭、不在測試與腳本資料夾裡。

    everything:連底線開頭的函式、以及最上層類別的方法一起找(行為基準用)。方法的 name 是「類別.方法」,
    呼叫時 self 由模擬環境給一個替身。
    """
    root = Path(root)
    found = []
    for f in files:
        path = f["path"]
        if f.get("language") != "python" or _SKIP_FOLDERS.search(path):
            continue
        try:
            tree = ast.parse((root / path).read_text(encoding="utf-8", errors="replace"))
        except (OSError, SyntaxError, ValueError):
            continue
        import_root, module = _module_of(root, path)
        if not module:
            continue
        for node, qualified in _callables(tree, everything):
            params = _params_of(node, "." in qualified)
            found.append({
                "symbol": f"{module}.{qualified}", "module": module, "name": qualified, "path": path,
                "root": import_root,
                "line": node.lineno, "endLine": node.end_lineno or node.lineno, "params": params,
                "signature": f"{qualified}({', '.join(p['name'] for p in params)})",
            })
    return found


def _module_of(root: Path, path: str) -> tuple[str, str]:
    """(匯入根目錄, 模組名稱)。往上找到第一個不是套件(沒有 __init__.py)的資料夾:src/pkg/mod.py → src、pkg.mod。"""
    parts = Path(path).with_suffix("").parts
    depth = len(parts) - 1
    while depth > 0 and (root / Path(*parts[:depth]) / "__init__.py").is_file():
        depth -= 1
    module = ".".join(parts[depth:])
    if module.endswith(".__init__"):
        module = module[: -len(".__init__")]
    return "/".join(parts[:depth]), module


def _callables(tree: ast.Module, everything: bool) -> list[tuple[ast.AST, str]]:
    """可以單獨呼叫來測的函式:(節點, 名稱或「類別.方法」)。"""
    candidates = [(node, getattr(node, "name", "")) for node in tree.body]
    if everything:
        for holder in tree.body:
            if isinstance(holder, ast.ClassDef):
                candidates += [(member, f"{holder.name}.{member.name}") for member in holder.body
                               if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))
                               and not (member.name.startswith("__") and member.name.endswith("__"))]
    return [(node, qualified) for node, qualified in candidates if _testable(node, everything)]


def _testable(node: ast.AST, everything: bool) -> bool:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    if node.name.startswith("_") and not everything:
        return False
    if node.name == "main":
        return False                                   # 主程式通常會把整個程式跑起來,不適合單獨測
    # 屬性不是用呼叫的
    return not any(isinstance(d, ast.Name) and d.id == "property" or isinstance(d, ast.Attribute) and d.attr in
                   ("setter", "getter", "deleter") for d in node.decorator_list)


def _params_of(node: ast.FunctionDef | ast.AsyncFunctionDef, method: bool) -> list[dict]:
    """參數:名稱、型別標註、有沒有預設值。方法的 self、cls 由模擬環境給替身,不列出來。"""
    args = node.args
    positional = args.posonlyargs + args.args
    defaults = [None] * (len(positional) - len(args.defaults)) + list(args.defaults)
    if method and positional and positional[0].arg in ("self", "cls"):
        positional, defaults = positional[1:], defaults[1:]
    params = [{"name": a.arg, "annotation": ast.unparse(a.annotation) if a.annotation else "",
               "optional": d is not None} for a, d in zip(positional, defaults, strict=True)]      # 上面已經補齊成一樣長
    params += [{"name": a.arg, "annotation": ast.unparse(a.annotation) if a.annotation else "",
                "optional": d is not None} for a, d in zip(args.kwonlyargs, args.kw_defaults, strict=True)]      # ast 保證一樣長
    return params


def open_by_file(findings: list[dict]) -> dict[str, list[dict]]:
    """還沒處理的問題,依檔案分好。函式很多時先分好再查,不要每個函式都把全部的問題掃一遍
    (5,000 個函式 × 33,000 個問題會讓畫面停將近一分鐘)。"""
    out: dict[str, list[dict]] = {}
    for d in findings:
        if d["verified"] and not d["mark"]:
            out.setdefault(d["file_path"], []).append(d)
    return out


def issues_of(function: dict, findings) -> list[dict]:
    """落在這個函式範圍裡、還沒處理的問題。findings 是問題清單,或 open_by_file 分好的 {檔案: 問題}。"""
    if isinstance(findings, dict):
        candidates = findings.get(function["path"], [])
    else:
        candidates = [d for d in findings if d["file_path"] == function["path"] and d["verified"] and not d["mark"]]
    return [d for d in candidates
            if d.get("symbol") == function["symbol"] or function["line"] <= d["line_start"] <= function["endLine"]]


def sample(functions: list[dict], findings: list[dict], count: int, only_issues: bool = False,
           rng: random.Random | None = None) -> list[dict]:
    """隨機抽 count 個函式。only_issues:只從有問題的函式裡抽。"""
    rng = rng or random.Random()
    index = open_by_file(findings) if only_issues else {}
    pool = [f for f in functions if issues_of(f, index)] if only_issues else list(functions)
    picked = rng.sample(pool, min(count, len(pool)))
    return sorted(picked, key=lambda f: (f["path"], f["line"]))


_SIMPLE = re.compile(r"^(str|int|float|bool|bytes|bytearray|list|dict|tuple|set|"
                     r"(list|List|Sequence|Iterable|set|Set|tuple|Tuple)\[(str|int|float|bool)(, \.\.\.)?\]|"
                     r"(dict|Dict|Mapping)\[str, (str|int|float|bool|Any)\])$")


def _plain(annotation: str) -> str:
    """去掉「可以是 None」的部分:Path | None → Path。"""
    text = re.sub(r"\s*\|\s*None|None\s*\|\s*", "", annotation).strip()
    match = re.fullmatch(r"(?:typing\.)?Optional\[(.*)\]", text)
    return match.group(1) if match else text


_ROWS_NAME = re.compile(r"items|lines|rows|products|orders|entries|records")


def _normal(name: str, annotation: str):
    """依參數名稱與型別註記產生一個合理的值。

    註記是專案自己的類別、Path、日期、函式等(JSON 寫不出來的東西)時回傳記號,由模擬環境在執行時建立:
      @auto 依型別自動建立物件(例如 Config 會用它的預設值建出來)
      @file、@dir 這次測試專用的範例檔案與資料夾
    """
    lower, kind = name.lower(), _plain(annotation)
    for guess in (_marker_value, _typed_value):
        value = guess(lower, kind)
        if value is not _NONE:
            return value
    kind = kind.lower()
    if kind.startswith(("bytes", "bytearray")):
        return "測試資料"                                 # bytes:給一段文字(JSON 寫不出 bytes,模擬環境照型別轉),不用名稱猜成 dict 或 int
    if not kind.startswith("str"):
        value = _untyped_value(lower)                    # 沒有註記:用名稱猜是哪一種
        if value is not _NONE:
            return value
    elif re.search(r"(^|_)id$", lower):
        return "1"                                       # 字串型別的編號
    return _text_value(lower)


_NONE = object()          # 這一步猜不出來,交給下一步


def _marker_value(lower: str, kind: str):
    """要由模擬環境建立的東西:資料庫、請求、專案自己的物件、檔案與資料夾。"""
    if not kind:
        if lower in _DB_NAMES:
            return "@db"
        if lower in _REQUEST_NAMES:
            return "@request"
        if lower in _OBJECT_NAMES:
            return "@auto"                  # 沒有註記但名稱看起來是物件:執行時找同名的類別,找不到就給替身
        return _NONE
    if re.search(r"\bPath\b|PathLike", kind) and not kind.startswith(("list", "List", "Sequence", "Iterable", "dict")):
        return "@dir" if re.search(r"dir|folder|root|desktop|dest", lower) else "@file"
    if kind in ("list[str]", "List[str]", "Sequence[str]", "Iterable[str]"):
        return ["測試資料", "第二筆"]
    if kind in ("list[int]", "List[int]", "Sequence[int]", "Iterable[int]"):
        return [1, 2, 3]
    return "@auto" if not _SIMPLE.match(kind) else _NONE


def _typed_value(lower: str, kind: str):
    """有型別註記就照型別給:user_id: str 要給字串,不能因為名稱像編號就給 1。"""
    kind = kind.lower()
    builtin = kind.startswith(("str", "int", "float", "bool", "bytes", "dict", "list", "tuple", "set",
                               "sequence", "iterable", "mapping"))        # _SIMPLE 認得的抽象型別也算
    if lower in _DB_NAMES and not builtin:          # db: str、cursor: int 照型別給,不給資料庫替身
        return "@db"
    if lower in _REQUEST_NAMES and not builtin:
        return "@request"
    if kind.startswith("int"):
        return 1
    if kind.startswith(("float", "decimal")):
        return 100
    if kind.startswith("bool"):
        return True
    if kind.startswith(("list", "sequence", "iterable", "tuple", "set")):
        return [{"id": 1, "name": "模擬商品", "price": 100, "qty": 2}] if _ROWS_NAME.search(lower) and "[" not in kind else [1, 2, 3]
    if kind.startswith(("dict", "mapping")):
        return {"id": 1, "name": "模擬資料"}
    return _NONE


def _untyped_value(lower: str):
    if re.search(r"(^|_)(id|count|num|number|qty|quantity|page|limit|size|age|year|index|offset)$", lower):
        return 1
    if re.search(r"price|amount|total|cost|rate|percent|discount|balance|fee", lower):
        return 100
    if re.match(r"(is|has|can|should|enable|use)_|flag|enabled|verbose|force|dry_run", lower):
        return True
    if _ROWS_NAME.search(lower):
        return [{"id": 1, "name": "模擬商品", "price": 100, "qty": 2}]
    if re.search(r"ids|list|values|numbers|tags|names", lower):
        return [1, 2, 3]
    if re.search(r"data|payload|body|params|options|config|settings|kwargs|info|record|row|item|order|user$|form", lower):
        return {"id": 1, "name": "模擬資料", "email": "test@example.com", "price": 100, "qty": 2}
    return _NONE


def _text_value(lower: str) -> str:
    """字串:照名稱給一個看起來合理的值。"""
    if "email" in lower or "mail" in lower:
        return "test@example.com"
    if "phone" in lower or "mobile" in lower:
        return "0912345678"
    if re.search(r"path|file|filename|dir|folder", lower):
        return "sample.txt"
    if "url" in lower or "link" in lower or "host" in lower:
        return "https://example.com"
    if "date" in lower or "day" in lower:
        return "2026-01-15"
    if "time" in lower:
        return "2026-01-15 09:30:00"
    if re.search(r"password|passwd|token|secret|key", lower):
        return "simulated-token"
    if re.search(r"status|state|type|kind|mode|role|level", lower):
        return "active"
    if re.search(r"user|name|author|owner|customer", lower):
        return "王小明"
    if "code" in lower or "sku" in lower:
        return "A001"
    return "測試資料"


def _empty(value, optional: bool = False):
    if optional:
        return None                    # 型別允許 None:空值就給 None
    if isinstance(value, bool):
        return False
    if isinstance(value, (int, float)):
        return 0
    if isinstance(value, str):
        return value if value.startswith("@") else ""
    if isinstance(value, list):
        return []
    if isinstance(value, dict):
        return {}
    return None


def _extreme(value):
    if isinstance(value, bool):
        return True
    if isinstance(value, (int, float)):
        return -999999999999
    if isinstance(value, str):
        return value if value.startswith("@") else "@long"
    if isinstance(value, list):
        return [None, -1, "@long"]
    if isinstance(value, dict):
        return {"id": -1, "name": None, "price": -100, "qty": 10 ** 9}
    return None


def _poison(value, payload: str):
    """把問題字串放進所有文字輸入(數字、開關、資料庫連線不動)。"""
    if isinstance(value, str):
        return value if value.startswith("@") else payload
    if isinstance(value, list):
        return [_poison(v, payload) for v in value] or [payload]
    if isinstance(value, dict):
        return {k: _poison(v, payload) for k, v in value.items()}
    return value


def _pretty(spec: dict) -> str:
    return json.dumps(spec, ensure_ascii=False, indent=2)


def generate_cases(function: dict, flow: dict | None, findings: list[dict], language: str = "zh_TW",
                   title=None) -> list[dict]:
    """替一個函式產生模擬資料。回傳 [{id, label, kind, why, expect, input}],input 是可以編輯的 JSON 文字。
    language 是 en 時名稱、說明與模擬的文字用英文;title 把問題的標題換成介面的語言。"""
    english = language == "en"
    normal = {p["name"]: _mock_in(_normal(p["name"], p["annotation"]), english) for p in function["params"]}
    optional = {p["name"] for p in function["params"] if re.search(r"\bNone\b|Optional\[", p["annotation"])}
    external = {i.get("kind") for i in (flow or {}).get("inputs", [])}
    reads_request = bool(external & {"http", "user"}) or not function["params"]

    def spec(args: dict, request_value) -> dict:
        out = {"args": args}
        if reads_request:
            out["request"] = {"*": request_value}           # * 代表「函式向請求要任何參數,都給這個值」
        if "argv" in external:
            out["argv"] = [request_value]
        if "env" in external:
            out["env"] = {}
        return out

    cases = [
        {"id": "normal", "label": _say(english, "一般資料", "Normal data"), "kind": "normal", "expect": [],
         "why": _say(english, "合理的輸入。應該正常結束,回傳合理的結果。",
                     "Reasonable input. It should finish normally and return a sensible result."),
         "input": _pretty(spec(normal, _say(english, "測試資料", "test data")))},
        {"id": "empty", "label": _say(english, "空值與零", "Empty and zero"), "kind": "edge", "expect": [],
         "why": _say(english, "空字串、0、空清單。常見的錯誤是沒檢查就直接用。",
                     "Empty strings, 0, empty lists. A common mistake is using them without checking."),
         "input": _pretty(spec({k: _empty(v, k in optional) for k, v in normal.items()}, ""))},
        {"id": "extreme", "label": _say(english, "極端值", "Extreme values"), "kind": "edge", "expect": [],
         "why": _say(english, "很長的字串、很大的負數、裡面有空值的清單。",
                     "Very long strings, very large negative numbers, lists containing empty values."),
         "input": _pretty(spec({k: _extreme(v) for k, v in normal.items()}, "@long"))},
    ]
    seen = set()
    for finding in findings:
        kind = attack_of(finding)
        if not kind or kind in seen:
            continue
        seen.add(kind)
        label, payload, expect, why = ATTACKS[kind]
        name = title(finding["title"]) if title else finding["title"]
        if english:
            label, why = ATTACKS_EN[kind]
        cases.append({"id": f"attack-{kind}", "label": _say(english, f"問題資料:{label}", f"Problem data: {label}"),
                      "kind": "attack", "expect": list(expect),
                      "why": _say(english, f"針對「{name}」。{why}", f"Aimed at “{name}”. {why}"),
                      "input": _pretty(spec({k: _poison(v, payload) for k, v in normal.items()}, payload))})
    return cases


def _flagged_ops(case: dict, result: dict, ops: list[dict]) -> list[int]:
    """攻擊資料:注入的字串原封不動進到哪些危險操作(索引;-1 是回傳值)。"""
    flagged = []
    for i, op in enumerate(ops):
        if op["kind"] in case["expect"] and MARK in op["text"] and op.get("shell", True):
            flagged.append(i)                      # a command run without a shell cannot be injected
        if op["kind"] == "file" and op.get("outside") and "file" in case["expect"]:
            flagged.append(i)
    if "return" in case["expect"] and MARK in result.get("returned", "") and "<script>" in result.get("returned", ""):
        flagged.append(-1)
    return flagged


def _error_verdict(case: dict, exc: dict, outside: list[int], english: bool = False) -> dict:
    """丟出例外時的判定:動到專案外被擋下,或說明常見的原因。"""
    if outside and exc.get("type") == "PermissionError":
        return {"verdict": "blocked", "label": _say(english, "被擋下", "Blocked"), "flagged": outside,
                "summary": _say(english, "函式想存取專案副本以外的檔案,模擬環境把它擋下了。請確認這個路徑是不是預期的。",
                                "The function tried to access a file outside the project copy and the simulated "
                                "environment blocked it. Check whether this path is expected.")}
    if english:
        line = f"Line {exc['line']} raised" if exc.get("line") else "Raised"
        summary = f"{line} {exc.get('type', 'an exception')}: {exc.get('message', '')}"
    else:
        line = f"第 {exc['line']} 行" if exc.get("line") else ""
        summary = f"{line}丟出 {exc.get('type', '例外')}:{exc.get('message', '')}"
    if case["kind"] == "attack":
        summary += _say(english, "。注入的字串沒有進到危險操作,但函式也沒有正常處理它。",
                        ". The injected string did not reach a dangerous operation, but the function did not handle it properly either.")
    elif exc.get("own"):
        summary += _say(english, "。這是函式自己丟出的錯誤(專案自訂的例外):它拒絕了這組資料。如果這組資料本來就不合理,這是正常的行為。",
                        ". The function raised this error itself (the project's own exception): it rejected this data. "
                        "If the data really is unreasonable, this is the expected behaviour.")
    elif exc.get("type") in ("TypeError", "AttributeError", "KeyError", "IndexError", "ValueError"):
        summary += _say(english, "。常見原因是模擬資料的格式和函式要的不一樣,可以直接改上面的資料再執行;如果真實資料也可能長這樣,就是函式少了檢查。",
                        ". A common cause is mock data in a different shape from what the function expects: edit the data "
                        "above and run again. If real data can look like this too, the function is missing a check.")
    return {"verdict": "error", "label": _say(english, "丟出例外", "Raised an exception"), "flagged": [], "summary": summary}


def judge(case: dict, result: dict, language: str = "zh_TW") -> dict:
    """依執行結果下判定。回傳 {verdict, label, summary, flagged:[操作的索引]}。

    verdict:reproduced(問題重現)/ error(丟出例外)/ blocked(動到專案外,被擋下)/ pass(正常結束)
            / timeout / load_error(模擬環境載入不了)
    """
    english = language == "en"
    ops = result.get("ops", [])
    flagged = _flagged_ops(case, result, ops) if case["kind"] == "attack" else []
    outside = [i for i, op in enumerate(ops) if op["kind"] == "file" and op.get("outside")]
    status = result.get("status", "error")
    exc = result.get("exception") or {}
    if status == "timeout":
        return {"verdict": "timeout", "label": _say(english, "逾時", "Timed out"), "flagged": [],
                "summary": _say(english, "超過時間限制還沒結束,已經中止。可能是無窮迴圈,或在等待外部回應。",
                                "It had not finished within the time limit and was stopped. It may be an endless loop "
                                "or waiting for an outside response.")}
    if status == "crash":
        return {"verdict": "crash", "label": _say(english, "行程當掉", "Process crashed"), "flagged": [],
                "summary": _say(english, f"執行到一半整個行程就結束了({exc.get('message', '')}),沒有丟出一般的例外。"
                                         "常見原因是函式需要真正的圖形介面、音效或驅動程式,模擬環境沒有。",
                                f"The whole process ended halfway ({exc.get('message', '')}) without a normal exception. "
                                "A common cause is a function that needs a real GUI, audio or driver, which the "
                                "simulated environment does not have.")}
    if status == "load_error":
        return {"verdict": "load_error", "label": _say(english, "無法載入", "Could not load"), "flagged": [],
                "summary": _say(english, f"這個檔案在模擬環境裡載入失敗({exc.get('type', '')}:{exc.get('message', '')}),沒有測到函式本身。",
                                f"This file failed to load in the simulated environment ({exc.get('type', '')}: "
                                f"{exc.get('message', '')}); the function itself was not tested.")}
    if flagged:
        kinds = {"sql": "SQL", "command": "系統指令", "file": "檔案路徑", "code": "執行的程式碼",
                 "deserialize": "反序列化", "html": "輸出的 HTML", "network": "連線位址"}
        if english:
            kinds = {"sql": "the SQL", "command": "a system command", "file": "a file path", "code": "executed code",
                     "deserialize": "deserialization", "html": "the HTML output", "network": "a connection address"}
        returned = _say(english, "回傳值", "the return value")
        where = _say(english, "、", ", ").join(dict.fromkeys(kinds.get(ops[i]["kind"], returned) if i >= 0 else returned
                                                             for i in flagged))
        return {"verdict": "reproduced", "label": _say(english, "問題重現", "Reproduced"), "flagged": sorted(set(flagged)),
                "summary": _say(english, f"注入的字串原封不動進到了{where}。這個問題是真的,用這組資料可以重現。",
                                f"The injected string reached {where} unchanged. The issue is real and this data reproduces it.")}
    if status == "error":
        return _error_verdict(case, exc, outside, english)
    if case["kind"] == "attack":
        return {"verdict": "pass", "label": _say(english, "沒有重現", "Not reproduced"), "flagged": [],
                "summary": _say(english, "注入的字串沒有進到危險操作。可能已經有防護,或是這組資料沒有走到那一段程式。",
                                "The injected string did not reach a dangerous operation. There may already be a "
                                "safeguard, or this data did not reach that part of the code.")}
    return {"verdict": "pass", "label": _say(english, "正常結束", "Finished normally"), "flagged": [],
            "summary": _say(english, "沒有丟出例外。請看回傳值是不是你預期的結果。",
                            "No exception was raised. Check whether the return value is what you expect.")}
