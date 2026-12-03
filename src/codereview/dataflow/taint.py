"""Python 函式層的資料流與污點分析。

每個函式整理成三欄:輸入(參數、HTTP 請求、環境變數、檔案、使用者輸入)→ 處理 → 輸出
(回傳、資料庫、檔案、HTTP、系統指令、日誌)。外部輸入沒有經過驗證就流到危險出口時,產生一筆問題。

範圍:只看單一函式內、依行號先後的指派傳遞;不跨函式追蹤。
"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field

from codereview.models import Finding, Severity

ROUTE_DECORATORS = {"route", "get", "post", "put", "delete", "patch", "api_view", "websocket"}
SANITIZERS = {"int", "float", "bool", "len", "escape", "quote", "quote_plus", "secure_filename", "abs",
              "validate", "clean", "sanitize", "basename", "uuid", "UUID", "isoformat", "hexdigest"}

# 危險出口:名稱結尾 → (規則, 標題, CWE, 嚴重度, 風險, 建議)
SINKS = {
    "execute": ("TAINT-SQL", "外部輸入未經處理就組進 SQL", "CWE-89", Severity.CRITICAL,
                "攻擊者可以改寫查詢,讀出、竄改或刪除資料庫內容(SQL 注入)。",
                "改用參數化查詢,例如 cur.execute(\"... WHERE id = ?\", (value,)),不要用字串組合。"),
    "system": ("TAINT-CMD", "外部輸入未經處理就當成系統指令執行", "CWE-78", Severity.CRITICAL,
               "攻擊者可以在輸入裡夾帶指令,在伺服器上執行任意程式。",
               "改用 subprocess.run([...]) 的清單形式並避免 shell=True,或先用白名單檢查輸入。"),
    "eval": ("TAINT-EVAL", "外部輸入被當成程式碼執行", "CWE-95", Severity.CRITICAL,
             "攻擊者可以執行任意 Python 程式。", "不要對外部輸入使用 eval/exec;需要解析資料時改用 json 或 ast.literal_eval。"),
    "open": ("TAINT-PATH", "外部輸入直接當成檔案路徑", "CWE-22", Severity.HIGH,
             "攻擊者可以用 ../ 讀寫預期以外的檔案(路徑穿越)。",
             "只取檔名(os.path.basename 或 secure_filename),並確認解析後的路徑仍在允許的資料夾內。"),
    "loads": ("TAINT-DESER", "外部輸入被反序列化", "CWE-502", Severity.HIGH,
              "pickle 或不安全的 YAML 載入會執行資料裡夾帶的程式。", "外部資料改用 json;YAML 使用 yaml.safe_load。"),
    "render_template_string": ("TAINT-XSS", "外部輸入直接組進 HTML 樣板", "CWE-79", Severity.HIGH,
                               "攻擊者可以注入腳本或樣板語法,竊取使用者的登入狀態。",
                               "用 render_template 搭配變數,讓樣板引擎自動跳脫。"),
    "urlopen": ("TAINT-SSRF", "外部輸入直接當成要連線的網址", "CWE-918", Severity.MEDIUM,
                "攻擊者可以讓伺服器去連內部網路的服務(SSRF)。", "用白名單限制可以連線的主機。"),
    "redirect": ("TAINT-REDIRECT", "外部輸入直接當成轉址的目的地", "CWE-601", Severity.MEDIUM,
                 "攻擊者可以做一個看起來是你們網站的連結,點了之後被轉到釣魚網站(開放式轉址)。",
                 "只允許轉到站內的路徑(檢查開頭是單一個 /,而且不是 //),或用白名單限制目的地。"),
}
SINK_ALIASES = {"HttpResponseRedirect": "redirect", "RedirectResponse": "redirect", "executemany": "execute", "executescript": "execute", "raw": "execute", "popen": "system",
                "run": "system", "call": "system", "check_output": "system", "check_call": "system",
                "Popen": "system", "exec": "eval", "load": "loads", "Markup": "render_template_string"}
SINK_MODULES = {"system": {"os", "subprocess"}, "loads": {"pickle", "yaml", "marshal"}}
HTTP_CALLS = {"get", "post", "put", "delete", "patch", "request"}
CONTAINER_WRITES = {"put", "put_nowait", "append", "appendleft", "add", "extend", "insert", "setdefault", "update", "push"}


_INLINE_FLAGS = {"-c", "-e", "/c", "/C", "-Command", "-command", "--eval", "-EncodedCommand"}


def _shell_true(node: ast.Call) -> bool:
    return any(k.arg == "shell" and not (isinstance(k.value, ast.Constant) and k.value.value in (False, None, 0))
               for k in node.keywords)


def _command_spots(command: ast.List | ast.Tuple) -> list[ast.AST]:
    """參數陣列裡真的會被當成程式執行的位置:第一個(執行哪個程式),以及 -c、/c、-e 這類「後面是一段程式」的旗標的下一個。
    其他位置是傳給程式的參數,不經過 shell,不會變成另一個指令(第 29 代:sys.argv 傳給自己的子行程被報成嚴重)。"""
    items = list(command.elts)
    spots = items[:1]
    for index, item in enumerate(items[:-1]):
        if isinstance(item, ast.Constant) and item.value in _INLINE_FLAGS:
            spots.append(items[index + 1])
    # 第 38 代:sys.executable 是正在執行的 Python 本身,不是外部輸入;常數也不是
    return [s.value if isinstance(s, ast.Starred) else s for s in spots
            if not (isinstance(s, ast.Constant) or _dotted(s) == "sys.executable")]


@dataclass
class FunctionFlow:
    symbol: str
    path: str
    line: int
    inputs: list[dict] = field(default_factory=list)      # {label, kind, tainted}
    steps: list[str] = field(default_factory=list)        # 主要呼叫
    outputs: list[dict] = field(default_factory=list)     # {label, kind, tainted, line}
    validated: bool = False

    @property
    def tainted(self) -> bool:
        return any(o["tainted"] for o in self.outputs)

    def to_dict(self) -> dict:
        return {"symbol": self.symbol, "path": self.path, "line": self.line, "inputs": self.inputs,
                "steps": self.steps, "outputs": self.outputs, "validated": self.validated,
                "tainted": self.tainted}


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Call):
        return _dotted(node.func) + "()." + ".".join(reversed(parts)) if parts else _dotted(node.func)
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _names(node: ast.AST) -> set[str]:
    return {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}


# 第 38 代:「request」要真的是網站框架的請求物件才算外部輸入。從這些模組匯入的 request,
# 或在有匯入這些框架的檔案裡、函式參數叫 request(Django、Starlette、FastAPI 的 view)
WEB_MODULES = {"flask", "quart", "django", "rest_framework", "ninja", "starlette", "fastapi", "aiohttp", "tornado",
               "pyramid", "sanic", "bottle", "falcon", "werkzeug", "litestar", "cherrypy", "channels"}
CLIENT_MODULES = {"urllib", "urllib2", "urllib3", "requests", "httpx", "http", "six", "PySide6", "PySide2", "PyQt5", "PyQt6"}
# 本機使用者自己給的值:在桌面程式、命令列工具裡,打參數的人就是執行程式的人,不是攻擊者。
# 流到危險操作仍然列出來(程式被別人用參數呼叫時才有風險,例如網頁後端拼出指令列),但只算低
LOCAL_SOURCES = {"sys.argv"}
LOCAL_NOTE = ("值來自命令列參數:打參數的人就是執行程式的人,桌面程式與命令列工具本身沒有越權,所以只算低。"
              "只有這支程式會被別人用參數呼叫時(網頁後端、排程拼出指令列)才有下面的風險。")


def _web_module(full: str) -> bool:
    return full.split(".", 1)[0] in WEB_MODULES


def _binds_request(node: ast.AST) -> bool:
    """這個節點在函式裡把名稱 request 綁定成別的東西(指派、for、with … as、匯入、定義)。"""
    if isinstance(node, ast.Name):
        return node.id == "request" and isinstance(node.ctx, ast.Store)
    if isinstance(node, ast.ImportFrom):           # 函式裡 from flask import request 照算網站的請求
        return not _web_module(node.module or "") and any((a.asname or a.name) == "request" for a in node.names)
    if isinstance(node, ast.Import):
        return any((a.asname or a.name.split(".")[0]) == "request" and not _web_module(a.name) for a in node.names)
    return isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.name == "request"


def request_is_web(fn: ast.AST, aliases: dict[str, str], module_names: set[str] | None = None) -> bool:
    """這個函式裡的名稱 request 是不是網站框架的請求物件。

    不算:函式自己把 request 綁定成別的值(request = urllib.request.Request(url))、從 urllib 這類模組匯入的 request、
    模組最上層指派的 request;參數叫 request 但檔案沒有匯入任何網站框架(桌面程式的函式收一個 urllib 的 Request)。
    算:從網站框架匯入的 request;參數叫 request 而且檔案匯入了網站框架(Django、Starlette、FastAPI 的 view);
    完全沒有綁定(from flask import * 這類,不會是區域變數)。
    """
    params = {a.arg for a in [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]} \
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) else set()
    if "request" in params:
        # 檔案匯入了網站框架:是 view 的請求。沒有匯入框架、卻從 urllib、requests、Qt 匯入了 Request 類別:
        # 參數是要送出去的請求物件(桌面程式),不是外部輸入。兩者都沒有(片段、植入測試):照舊算
        if any(_web_module(full) for full in aliases.values()):
            return True
        return not any(full.split(".", 1)[0] in CLIENT_MODULES and full.endswith("Request") for full in aliases.values())
    if any(_binds_request(n) for n in _own_nodes(fn)):
        return False
    imported = aliases.get("request")
    if imported is not None:
        return _web_module(imported)
    return "request" not in (module_names or set())


def _source_kind(node: ast.AST, web_request: bool = True) -> tuple[str, str] | None:
    """這個運算式是不是外部輸入?回傳 (種類, 標籤)。web_request:這個範圍裡的 request 是不是網站框架的請求物件。"""
    local = None                     # 命令列參數只算低:同一個運算式裡還有別的外部輸入時,報那一個
    for sub in ast.walk(node):
        name = _dotted(sub) if isinstance(sub, (ast.Attribute, ast.Name)) else ""
        if web_request and (name.startswith("request.") or name == "request"):
            return "http", name
        if name == "sys.argv":
            local = ("argv", "sys.argv")
        if isinstance(sub, ast.Call):
            called = _dotted(sub.func)
            if called == "input":
                return "user", "input()"
            if web_request and called.startswith("request."):
                return "http", called
    return local


def _soft_input(node: ast.AST) -> tuple[str, str] | None:
    """不算污點、但屬於輸入的來源:環境變數、檔案讀取、資料庫查詢結果。"""
    for sub in ast.walk(node):
        if not isinstance(sub, ast.Call):
            continue
        called = _dotted(sub.func)
        last = called.rsplit(".", 1)[-1]
        if called in ("os.getenv", "os.environ.get"):
            return "env", called
        if last in ("read", "readlines", "read_text", "read_bytes") or called == "open":
            return "file", called
        if last in ("fetchone", "fetchall", "fetchmany", "scalar", "scalars"):
            return "db", called
    return None


def _is_sanitized(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _dotted(node.func).rsplit(".", 1)[-1] in SANITIZERS


SYMBOLIC = "§"        # 參數的代號:這個值是呼叫的人傳進來的,還不知道它是不是外部輸入
CTOR = "ctor:"        # 建構子的參數(存進 self 屬性,之後別的方法才用到)


@dataclass
class Summary:
    """一個函式的摘要,給呼叫它的地方用。

    params:參數名稱(不含 self);sinks:哪個參數會流進危險操作 {參數名稱: (規則的鍵, 危險操作的名稱, 行號, 檔案)};
    returns_source:回傳值本身就是外部輸入時,它的來源標籤。
    """
    params: list[str] = field(default_factory=list)
    sinks: dict[str, tuple[str, str, int, str]] = field(default_factory=dict)
    returns_source: str = ""
    module: str = ""          # 定義它的模組(跨檔案的摘要才有);用來確認「模組.函式()」叫的真的是它


class _FunctionAnalyzer:
    def __init__(self, path: str, symbol: str, fn: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str],
                 summaries: dict[str, Summary] | None = None, attrs: dict[str, str] | None = None, owner: str = "",
                 shared: dict[str, str] | None = None, module_names: set[str] | None = None):
        self.path, self.symbol, self.fn, self.lines = path, symbol, fn, lines
        self.flow = FunctionFlow(symbol, path, fn.lineno)
        self.tainted: dict[str, str] = {}       # 變數 → 來源標籤
        self.findings: list[Finding] = []
        self.summaries = summaries or {}        # 其他函式的摘要(同檔案的,以及專案裡名稱唯一的)
        self.attrs = attrs or {}                # 同一個類別裡,哪些 self.屬性 存了外部輸入
        self.owner = owner                      # 所在的類別名稱
        self.summary = Summary()
        self.attr_taints: dict[str, str] = {}
        self.shared = shared or {}              # 模組層的變數裡,哪些被某個函式放進了外部輸入
        self.module_names = module_names or set()
        self.shared_taints: dict[str, str] = {}
        self.aliases: dict[str, str] = {}              # 這個檔案匯入的名稱 → 它原本的完整名稱
        self.outside: set[str] = set()                 # 哪些摘要是別的檔案的
        self.dispatch: dict[str, list[str]] = {}       # 模組層的字典 → 它的值是哪些函式(用來查出要呼叫誰)
        self.methods: dict[str, list[str]] = {}        # 類別 → 它的方法(getattr 挑方法時,每一個都可能被呼叫)
        self.web_request = True                        # 這個函式裡的 request 是不是網站框架的請求(run() 會重算)

    def run(self) -> None:
        self.web_request = request_is_web(self.fn, self.aliases, self.module_names)
        is_route =any(_dotted(d.func if isinstance(d, ast.Call) else d).rsplit(".", 1)[-1] in ROUTE_DECORATORS
                       for d in self.fn.decorator_list)
        for arg in [*self.fn.args.posonlyargs, *self.fn.args.args, *self.fn.args.kwonlyargs]:
            if arg.arg in ("self", "cls"):
                continue
            self.summary.params.append(arg.arg)
            self.flow.inputs.append({"label": arg.arg, "kind": "http" if is_route else "param", "tainted": is_route})
            # 路由函式的參數就是外部輸入。其他函式的參數先用代號記著:它流到危險操作的話,寫進摘要,
            # 等有人把外部輸入傳進來時才算問題。
            self.tainted[arg.arg] = f"路由參數 {arg.arg}" if is_route else SYMBOLIC + arg.arg
        nodes = [n for n in ast.walk(self.fn) if hasattr(n, "lineno") and n is not self.fn]
        for node in sorted(nodes, key=lambda n: (n.lineno, n.col_offset)):
            self._visit(node)

    def _add_input(self, kind: str, label: str, tainted: bool) -> None:
        if not any(i["label"] == label for i in self.flow.inputs):
            self.flow.inputs.append({"label": label, "kind": kind, "tainted": tainted})

    def _callee(self, called: str) -> Summary | None:
        if called.startswith("self.") and self.owner and called.count(".") == 1:
            return self.summaries.get(f"{self.owner}.{called[5:]}")
        if not called:
            return None
        owner, _, last = called.rpartition(".")
        summary = self.summaries.get(last)
        foreign = last in self.outside                  # 別的檔案的函式
        if summary is None or not (foreign and summary.module):
            # 這個檔案自己的函式:只接沒有前綴的呼叫。沒有模組資訊的外來摘要(呼叫端自己給的):照舊
            return summary if not owner or (foreign and "(" not in owner) else None
        return summary if self._imported_as(owner, last, summary.module) else None

    def _imported_as(self, owner: str, name: str, module: str) -> bool:
        """這個檔案是不是真的匯入了 module 的 name,而且就是這樣呼叫的。

        沒有前綴(name()):要匯入過這個名稱,不然只是剛好同名的內建函式或區域變數。
        有前綴(owner.name()):owner 要是匯入的那個模組。path.resolve()、session.execute()、obj.save() 這些是物件的方法,
        不能因為專案裡剛好有同名的函式就當成它。
        """
        if not owner:
            return name in self.aliases
        first = owner.split(".", 1)[0]
        if "(" in owner or first not in self.aliases:
            return False
        tail = owner.rsplit(".", 1)[-1] if "." in owner else self.aliases[first].rsplit(".", 1)[-1]
        return tail == module.rsplit(".", 1)[-1]

    def _taint_of(self, node: ast.AST) -> str:
        """運算式帶有污點時回傳來源標籤(以 § 開頭的是參數代號),否則回傳空字串。"""
        if _is_sanitized(node):
            self.flow.validated = True
            return ""
        if isinstance(node, ast.Call) and _dotted(node.func) in ("str", "repr") and len(node.args) == 1:
            return self._taint_of(node.args[0])           # str(int(x)) is as safe as int(x)
        source = _source_kind(node, self.web_request)
        if source:
            self._add_input(source[0], source[1], True)
            return source[1]
        symbolic = ""
        for sub in ast.walk(node):
            origin = ""
            if isinstance(sub, ast.Name):
                origin = self.tainted.get(sub.id, "") or self.shared.get(sub.id, "")
            elif isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name) and sub.value.id == "self":
                origin = self.attrs.get(sub.attr, "")           # 同一個類別的別的方法存進來的外部輸入
            elif isinstance(sub, ast.Call):
                callee = self._callee(_dotted(sub.func))
                origin = callee.returns_source if callee else ""   # 被呼叫的函式回傳的就是外部輸入
            if origin and not origin.startswith(SYMBOLIC):
                return origin
            symbolic = symbolic or origin
        return symbolic

    def _visit(self, node: ast.AST) -> None:
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            origin = self._taint_of(node.value)
            soft = _soft_input(node.value)
            if soft and not origin:
                self._add_input(soft[0], soft[1], False)
            for target in targets:
                self._assign(target, origin, isinstance(node, ast.AugAssign))
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            origin = self._taint_of(node.iter)
            for name in _names(node.target):
                if origin:
                    self.tainted[name] = origin
        elif isinstance(node, ast.Return) and node.value is not None:
            origin = self._taint_of(node.value)
            if origin and not origin.startswith(SYMBOLIC):
                self.summary.returns_source = origin
            self._output("回傳值", "return", False, node.lineno)
        elif isinstance(node, ast.Raise):
            self._output("拋出例外", "raise", False, node.lineno)
        elif isinstance(node, ast.Call):
            self._call(node)

    def _shares(self, name: str, origin: str) -> bool:
        """外部輸入被放進模組層的變數或字典(不是這個函式的參數)。"""
        return bool(origin) and not origin.startswith(SYMBOLIC) and name in self.module_names \
            and name not in self.summary.params

    def _assign(self, target: ast.AST, origin: str, augmented: bool) -> None:
        """指派的一個對象:self 的屬性、容器的一格或物件的屬性、一般的名稱。"""
        if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name) and target.value.id == "self":
            self._assign_self(target.attr, origin)
            return
        if isinstance(target, (ast.Subscript, ast.Attribute)):
            # 只改了容器裡的一格或物件的一個屬性:容器其他的內容還在,不能把整個容器當成乾淨的;
            # 索引用的名稱(d[k] 的 k)也不是被指派的對象
            base, under = target, None
            while isinstance(base, (ast.Subscript, ast.Attribute)):
                base, under = base.value, base
            if isinstance(base, ast.Name) and base.id == "self" and isinstance(under, ast.Attribute):
                # self.cache[k] = …、self.a.b = …:改的是 self 的 cache、a 這個屬性的一部分,記在那個屬性上,
                # 不能把整個 self 當成外部輸入(之後的 self.base_dir 都會被當成有污點);只加不清,其他內容還在
                if origin:
                    self._assign_self(under.attr, origin)
                return
            if isinstance(base, ast.Name) and "." not in self.aliases.get(base.id, ".") \
                    and base.id not in self.tainted:
                # 第 38 代:改匯入的模組的屬性(測試裡 sys.argv = 原本的值 還原):不能把整個 sys 當成外部輸入,
                # 不然之後的 sys.executable 都算有污點(Popen([sys.executable, '-c', 'pass']) 被報成嚴重)
                return
            if origin and isinstance(base, ast.Name):
                self.tainted[base.id] = origin
                if self._shares(base.id, origin):
                    self.shared_taints[base.id] = origin      # 外部輸入被放進模組層的字典
            return
        for name in _names(target):
            if self._shares(name, origin):
                self.shared_taints[name] = origin          # 外部輸入被放進模組層的變數
            if origin:
                self.tainted[name] = origin
            elif not augmented:
                self.tainted.pop(name, None)

    def _assign_self(self, attr: str, origin: str) -> None:
        if origin and not origin.startswith(SYMBOLIC):
            self.attr_taints[attr] = origin
        elif origin and self.fn.name == "__init__" and not origin.startswith(SYMBOLIC + CTOR):
            # 建構子把參數存起來:之後哪個方法把它送進危險操作,就記在類別的摘要上
            self.attr_taints.setdefault(attr, SYMBOLIC + CTOR + origin[len(SYMBOLIC):])

    def _output(self, label: str, kind: str, tainted: bool, line: int) -> None:
        for existing in self.flow.outputs:
            if existing["label"] == label and existing["kind"] == kind:
                existing["tainted"] = existing["tainted"] or tainted
                return
        self.flow.outputs.append({"label": label, "kind": kind, "tainted": tainted, "line": line})

    def _reaches(self, origin: str, sink: str, called: str, line: int, path: str) -> bool:
        """origin 流進了危險操作。參數代號 → 記進摘要,回傳 False;真的外部輸入 → 回傳 True(要報問題)。"""
        if origin.startswith(SYMBOLIC):
            self.summary.sinks.setdefault(origin[len(SYMBOLIC):], (sink, called, line, path))
            return False
        return bool(origin)

    def _report(self, sink: str, node: ast.Call, message: str, fix_at: str = "", origin: str = "") -> None:
        rule, title, cwe, severity, risk, suggestion = SINKS[sink]
        if origin in LOCAL_SOURCES:                      # 第 38 代:命令列參數是執行程式的人自己給的,只算低
            severity = Severity.LOW
            risk = LOCAL_NOTE + "\n" + risk
        if fix_at:                                       # 第 30 代:經過另一個函式才出事的,說清楚要改哪裡
            suggestion = (f"出事的地方在{fix_at}:{suggestion}"
                          "如果那個函式也給別的地方用(值本來就安全),改成在這裡呼叫之前先檢查或轉換。")
        end = getattr(node, "end_lineno", node.lineno) or node.lineno
        self.findings.append(Finding(
            rule_id=rule, source="taint", category="security", severity=severity, title=title, message=message,
            risk=risk, suggestion=suggestion, cwe=cwe, file_path=self.path, line_start=node.lineno, line_end=end,
            symbol=self.symbol, snippet="\n".join(self.lines[node.lineno - 1:end])))

    def _candidates(self, func: ast.AST) -> tuple[str, list[str]]:
        """執行時才決定呼叫誰的寫法:回傳 (怎麼寫的, 可能被呼叫的函式摘要的鍵)。認不出來回傳空的。"""
        if isinstance(func, ast.Subscript) and isinstance(func.value, ast.Name) and func.value.id in self.dispatch:
            return f"{func.value.id}[...]", self.dispatch[func.value.id]
        if isinstance(func, ast.Call) and _dotted(func.func) == "getattr" and len(func.args) >= 2:
            target = func.args[0]
            name = _dotted(target.func) if isinstance(target, ast.Call) else ""
            name = name.rsplit(".", 1)[-1]
            if name in self.methods:
                return f"getattr({name}(), ...)", [f"{name}.{method}" for method in self.methods[name]]
        return "", []

    def _dynamic_call(self, node: ast.Call) -> None:
        written, keys = self._candidates(node.func)
        for key in keys:
            callee = self.summaries.get(key)
            if callee is None or not callee.sinks:
                continue
            passed = dict(zip(callee.params, node.args, strict=False))      # 呼叫時可以少給參數(有預設值),長度本來就可能不同
            passed.update({k.arg: k.value for k in node.keywords if k.arg})
            for name, (inner_sink, inner_called, inner_line, inner_path) in callee.sinks.items():
                if name not in passed:
                    continue
                origin = self._taint_of(passed[name])
                if self._reaches(origin, inner_sink, inner_called, inner_line, inner_path):
                    self._output(written, "call", True, node.lineno)
                    self._report(inner_sink, node,
                                 f"{origin} 沒有經過驗證或轉換,就傳給第 {node.lineno} 行的 {written}(...);"
                                 f"執行時可能呼叫到 {key}(),它在第 {inner_line} 行把這個值傳進 {inner_called}()。",
                                 origin=origin)
                    return

    def _call(self, node: ast.Call) -> None:
        called = _dotted(node.func)
        if isinstance(node.func, (ast.Subscript, ast.Call)):
            self._dynamic_call(node)
        if not called:
            return
        last = called.rsplit(".", 1)[-1]
        owner = called.split(".", 1)[0]
        self._shared_write(node, called, last, owner)
        sink = SINK_ALIASES.get(last, last)
        if called not in self.flow.steps and len(self.flow.steps) < 8 and last not in ("append", "get", "format"):
            self.flow.steps.append(called)
        if last in SANITIZERS:
            self.flow.validated = True
        callee = self._callee(called)
        if self._is_sink(sink, called, owner):
            self._sink_call(node, called, sink)
        elif owner in ("requests", "httpx") and last in HTTP_CALLS:
            origin = self._taint_of(node.args[0]) if node.args else ""
            real = self._reaches(origin, "urlopen", called, node.lineno, self.path)
            self._output(called, "http", real, node.lineno)
            if real:
                self._report("urlopen", node, f"{origin} 沒有經過檢查,就當成 {called}() 的網址。", origin=origin)
        elif callee is not None and callee.sinks:
            self._project_call(node, called, callee)
        else:
            self._plain_output(node, called, last, owner)

    def _shared_write(self, node: ast.Call, called: str, last: str, owner: str) -> None:
        """外部輸入被放進模組層的佇列、清單、字典:之後從裡面拿出來的也算外部輸入。"""
        if not (last in CONTAINER_WRITES and called.count(".") == 1 and owner in self.module_names
                and owner not in self.tainted):
            return
        for argument in node.args:
            origin = self._taint_of(argument)
            if origin and not origin.startswith(SYMBOLIC):
                self.shared_taints[owner] = origin
                return

    def _is_sink(self, sink: str, called: str, owner: str) -> bool:
        module = self.aliases.get(owner, owner).split(".", 1)[0]       # sp → subprocess、system → os.system
        return sink in SINKS and (sink not in SINK_MODULES or module in SINK_MODULES[sink]) \
            and not (sink == "eval" and "." in called) and not (sink == "open" and called != "open")

    def _sink_call(self, node: ast.Call, called: str, sink: str) -> None:
        """危險操作(SQL、指令、eval、開檔…):傳進去的是外部輸入就是問題。"""
        arguments = [*node.args, *[k.value for k in node.keywords]]
        first = node.args[0] if node.args else None
        parameterized = sink == "execute" and isinstance(first, ast.Constant) and len(node.args) > 1
        checked = [first] if sink in ("execute", "open", "eval", "urlopen", "redirect") and first is not None else arguments
        if sink == "system" and isinstance(first, (ast.List, ast.Tuple)) and not _shell_true(node):
            checked = _command_spots(first)                # 第 29 代:參數陣列不經過 shell,只看程式與 -c 的內容
        origins = [] if parameterized else [o for o in map(self._taint_of, checked) if o]
        real_origins = [o for o in origins if not o.startswith(SYMBOLIC)]
        # 同時有網站的輸入與命令列參數時,報網站的那一個(嚴重度不會因為命令列參數被降低)
        origin = next((o for o in real_origins if o not in LOCAL_SOURCES),
                      real_origins[0] if real_origins else origins[0] if origins else "")
        real = self._reaches(origin, sink, called, node.lineno, self.path)
        kind = {"execute": "db", "system": "command", "eval": "code", "open": "file",
                "loads": "deserialize", "render_template_string": "html", "urlopen": "http", "redirect": "http"}[sink]
        self._output(called, kind, real, node.lineno)
        if real:
            self._report(sink, node, f"{origin} 沒有經過驗證或轉換,就傳進第 {node.lineno} 行的 {called}()。", origin=origin)

    def _project_call(self, node: ast.Call, called: str, callee) -> None:
        """呼叫專案裡的另一個函式:它會把某個參數送進危險操作。傳進去的如果是外部輸入,問題在這裡成立。"""
        passed = dict(zip(callee.params, node.args, strict=False))      # 呼叫時可以少給參數(有預設值),長度本來就可能不同
        passed.update({k.arg: k.value for k in node.keywords if k.arg})
        for name, (inner_sink, inner_called, inner_line, inner_path) in callee.sinks.items():
            if name not in passed:
                continue
            origin = self._taint_of(passed[name])
            if self._reaches(origin, inner_sink, inner_called, inner_line, inner_path):
                where = f"第 {inner_line} 行" if inner_path == self.path else f"{inner_path} 第 {inner_line} 行"
                self._output(called, "call", True, node.lineno)
                self._report(inner_sink, node,
                             f"{origin} 沒有經過驗證或轉換,就傳給第 {node.lineno} 行的 {called}();"
                             f"它在{where}把這個值傳進 {inner_called}()。", fix_at=f"{where}的 {inner_called}()",
                             origin=origin)
                return

    def _plain_output(self, node: ast.Call, called: str, last: str, owner: str) -> None:
        """不是危險操作的輸出:寫檔、寫資料庫、日誌、回應。資料流圖上畫出資料最後到哪裡。"""
        if last in ("write", "writelines", "write_text", "write_bytes", "dump"):
            self._output(called, "file", False, node.lineno)
        elif last in ("commit", "add", "save", "bulk_create", "insert", "update", "delete"):
            self._output(called, "db", False, node.lineno)
        elif called == "print" or owner in ("logging", "logger", "log") \
                and last in ("info", "warning", "error", "debug", "exception", "critical"):
            self._output("日誌輸出", "log", False, node.lineno)
        elif last in ("jsonify", "render_template", "JSONResponse", "HttpResponse", "redirect"):
            self._output(called, "http", False, node.lineno)


MAX_ROUNDS = 4        # 摘要要算幾輪:每多一輪,可以多追一層呼叫


def _functions_in(tree: ast.Module, module: str) -> list[tuple[str, ast.AST, str, str]]:
    """檔案裡每一個函式:(符號, 節點, 類別, 摘要的鍵)。巢狀的函式也算;類別裡的方法記下類別。"""
    functions: list[tuple[str, ast.AST, str, str]] = []

    def walk(node: ast.AST, prefix: str, owner: str) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                functions.append((f"{prefix}.{child.name}", child, owner, f"{owner}.{child.name}" if owner else child.name))
                walk(child, f"{prefix}.{child.name}", "")
            elif isinstance(child, ast.ClassDef):
                walk(child, f"{prefix}.{child.name}", child.name)

    walk(tree, module, "")
    return functions


def _module_level_names(tree: ast.Module) -> set[str]:
    """模組最上層指派的變數名稱(外部輸入放進這些變數,之後別的函式拿出來也算外部輸入)。"""
    return {name for child in tree.body if isinstance(child, (ast.Assign, ast.AnnAssign, ast.AugAssign))
            for target in (child.targets if isinstance(child, ast.Assign) else [child.target])
            for name in _names(target)}


def _methods_by_class(functions: list[tuple[str, ast.AST, str, str]]) -> dict[str, list[str]]:
    """每個類別的方法(不含 __xxx__)。"""
    methods: dict[str, list[str]] = {}
    for _symbol, node, owner, _key in functions:
        if owner and not node.name.startswith("__"):
            methods.setdefault(owner, []).append(node.name)
    return methods


def _dispatch_tables(tree: ast.Module) -> dict[str, list[str]]:
    """模組層的字典,值是函式名稱:ACTIONS = {'read': read_file}。"""
    dispatch: dict[str, list[str]] = {}
    for child in tree.body:
        if isinstance(child, ast.Assign) and isinstance(child.value, ast.Dict):
            names = [value.id for value in child.value.values if isinstance(value, ast.Name)]
            for target in child.targets:
                if names and isinstance(target, ast.Name):
                    dispatch[target.id] = names
    return dispatch


def _statements(tree: ast.AST):
    """只走敘述(import 一定是敘述),不走進運算式:和 ast.walk 一樣一層一層走,但節點少很多。"""
    from collections import deque

    queue = deque([tree])
    while queue:
        node = queue.popleft()
        yield node
        for name in ("body", "orelse", "finalbody", "handlers", "cases"):
            queue.extend(child for child in getattr(node, name, ()) or () if isinstance(child, ast.AST))


def _import_aliases(tree: ast.Module) -> dict[str, str]:
    """匯入時取的名字對應到哪個模組或名稱:import subprocess as sp → sp: subprocess。
    第 30 代:只走敘述,不走每一個運算式(大專案的資料流每一輪少 0.8 秒,一次檢測走好幾輪)。"""
    aliases: dict[str, str] = {}
    for child in _statements(tree):
        if isinstance(child, ast.Import):
            for alias in child.names:
                aliases[alias.asname or alias.name.split(".")[0]] = alias.name if alias.asname else alias.name.split(".")[0]
        elif isinstance(child, ast.ImportFrom):
            for alias in child.names:
                aliases[alias.asname or alias.name] = f"{child.module or ''}.{alias.name}".strip(".")
    return aliases


def _class_summaries(local: dict[str, Summary], owners: set[str]) -> None:
    """類別的摘要:建構子的參數被存起來,之後某個方法把它送進危險操作 → 建立物件的地方就要檢查傳進去的值。"""
    for owner in owners:
        init = local.get(f"{owner}.__init__")
        if init is None:
            continue
        reached = {name[len(CTOR):]: info for key, summary in local.items() if key.startswith(owner + ".")
                   for name, info in summary.sinks.items() if name.startswith(CTOR)}
        # 建構子自己就把參數送進危險操作(不是存起來給別的方法用):Foo(外部輸入) 一樣要報
        reached = {**{name: info for name, info in init.sinks.items() if not name.startswith(CTOR)}, **reached}
        if reached:
            local[owner] = Summary(list(init.params), reached)


class _FileContext:
    """一個檔案裡每一輪分析都共用的資料。attrs、shared 會在每一輪累積(類別屬性、模組層變數上的外部輸入)。"""

    def __init__(self, path, lines, functions, attrs, shared, module_names, dispatch, methods, aliases, outside_names):
        self.path, self.lines, self.functions = path, lines, functions
        self.attrs, self.shared, self.module_names = attrs, shared, module_names
        self.dispatch, self.methods, self.aliases, self.outside_names = dispatch, methods, aliases, outside_names

    def run(self, summaries: dict[str, Summary]) -> tuple[list[FunctionFlow], list[Finding], dict[str, Summary]]:
        """分析每一個函式一輪:回傳 (資料流, 問題, 這個檔案的函式摘要)。"""
        flows, findings, local = [], [], {}
        for symbol, node, owner, key in self.functions:
            analyzer = _FunctionAnalyzer(self.path, symbol, node, self.lines, summaries, self.attrs.get(owner, {}), owner,
                                         self.shared, self.module_names)
            analyzer.dispatch, analyzer.methods = self.dispatch, self.methods
            analyzer.aliases, analyzer.outside = self.aliases, self.outside_names
            analyzer.run()
            local[key] = analyzer.summary
            self.shared.update(analyzer.shared_taints)
            if owner and analyzer.attr_taints:
                self.attrs.setdefault(owner, {}).update(analyzer.attr_taints)
            if analyzer.flow.inputs or analyzer.flow.outputs:
                flows.append(analyzer.flow)
            findings.extend(analyzer.findings)
        _class_summaries(local, {o for _symbol, _node, o, _key in self.functions if o})
        return flows, findings, local


def analyze_python(path: str, text: str, module: str, external: dict[str, Summary] | None = None,
                   export: dict[str, Summary] | None = None) -> tuple[list[FunctionFlow], list[Finding]]:
    """分析一個檔案的資料流。

    函式之間:先算每個函式的摘要(哪個參數會流進危險操作、回傳值是不是外部輸入),呼叫的地方再用摘要判斷,
    重複幾輪,所以追得到「外部輸入經過另一個函式才到危險操作」。同一個類別裡,存在 self 屬性上的外部輸入
    也追得到。
    external:專案裡其他檔案的函式摘要(名稱在專案裡唯一的才有);export:把這個檔案最上層函式的摘要寫進去。
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return [], []
    lines = text.splitlines()
    functions = _functions_in(tree, module)
    outside = {name: summary for name, summary in (external or {}).items()}
    summaries: dict[str, Summary] = dict(outside)
    attrs: dict[str, dict[str, str]] = {}
    module_names = _module_level_names(tree)
    shared: dict[str, str] = {}
    dispatch = _dispatch_tables(tree)
    methods = _methods_by_class(functions)
    aliases = _import_aliases(tree)
    # 別的檔案的摘要裡,名稱沒有被這個檔案自己的函式或類別蓋掉的
    outside_names = set(outside) - {key for _symbol, _node, _owner, key in functions} \
        - {owner for _symbol, _node, owner, _key in functions if owner}
    flows: list[FunctionFlow] = []
    findings: list[Finding] = []
    previous = None
    context = _FileContext(path, lines, functions, attrs, shared, module_names, dispatch, methods, aliases, outside_names)
    for _round in range(MAX_ROUNDS):
        flows, findings, local = context.run(summaries)
        state = ({k: (tuple(v.params), tuple(sorted(v.sinks.items())), v.returns_source) for k, v in local.items()},
                 {k: tuple(sorted(v.items())) for k, v in attrs.items()}, tuple(sorted(shared.items())))
        summaries = {**outside, **local}
        if state == previous:
            break
        previous = state
    if export is not None:
        top = {child.name for child in tree.body
               if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))}
        export.update({name: summaries[name] for name in top if name in summaries})
    return flows, findings


def project_summaries(files: dict[str, tuple[str, str]]) -> dict[str, Summary]:
    """整個專案的函式摘要,給跨檔案的追蹤用。files:{路徑: (內容, 模組名稱)}。

    只留名稱在專案裡唯一、而且真的會把參數送進危險操作(或回傳外部輸入)的函式:同名的函式分不出是哪一個,寧可不追。
    算兩輪,第二輪用得到第一輪別的檔案的摘要。
    """
    known: dict[str, Summary] = {}
    for _round in range(2):
        seen: dict[str, list[Summary]] = {}
        for path, (text, module) in files.items():
            exported: dict[str, Summary] = {}
            analyze_python(path, text, module, external=known, export=exported)
            for name, summary in exported.items():
                summary.module = summary.module or module
                seen.setdefault(name, []).append(summary)
        known = {name: found[0] for name, found in seen.items()
                 if len(found) == 1 and (found[0].sinks or found[0].returns_source)}
    return known


NUMERIC = {"int", "float", "bool", "len", "abs"}


def _own_nodes(fn: ast.AST) -> list[ast.AST]:
    """函式自己的節點,不走進巢狀的函式、lambda 與類別(它們的變數是另一個範圍)。"""
    out, stack = [], list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        out.append(node)
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            stack.extend(ast.iter_child_nodes(node))
    return out


def _is_number(value: ast.AST) -> bool:
    return isinstance(value, ast.Call) and _dotted(value.func) in NUMERIC \
        or isinstance(value, ast.Constant) and isinstance(value.value, (int, float))


def _rebound_names(node: ast.AST) -> set[str]:
    """這個節點用「直接指派」以外的方式綁定的名稱。"""
    if isinstance(node, (ast.For, ast.AsyncFor, ast.comprehension)):
        return _names(node.target)
    if isinstance(node, (ast.AugAssign, ast.AnnAssign, ast.NamedExpr)):
        return _names(node.target)
    if isinstance(node, ast.withitem) and node.optional_vars is not None:
        return _names(node.optional_vars)
    if isinstance(node, ast.Assign) and not (len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)):
        return {n for target in node.targets for n in _names(target)}
    if isinstance(node, ast.ExceptHandler) and node.name:
        return {node.name}
    return set()


def numeric_sql_lines(text: str) -> set[int]:
    """組進 SQL 字串的值全部都先轉成數字的那些行。數字不可能夾帶 SQL,別的工具在這些行報的 SQL 注入是誤報。"""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return set()
    safe_lines: set[int] = set()
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            safe_lines |= _numeric_sql_lines_in(fn)
    return safe_lines


def _is_simple_assign(node: ast.AST) -> bool:
    return isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)


def _not_only_numbers(fn: ast.AST) -> set[str]:
    """保守:一個名稱只要有任何一處不是「直接指派成數字」的綁定(for、拆開、+=、with … as、:=),就不算數字。
    分支裡有一處指派成不是數字的值也一樣不算(不分哪一條路徑會走到)。"""
    own = _own_nodes(fn)
    rebound = {name for node in own for name in _rebound_names(node)}
    rebound |= {node.targets[0].id for node in own if _is_simple_assign(node) and not _is_number(node.value)}
    # 參數本身就是一處不是數字的綁定(呼叫端傳進來的原始值),只在某個分支裡轉成數字不夠;
    # 在函式最外層(不在 if、for、try 裡)就轉成數字的(n = int(n))才算。global、nonlocal 的名稱別處也會改
    arguments = getattr(fn, "args", None)
    if isinstance(arguments, ast.arguments):
        # 最外層的 n = int(n) 要在這個名稱第一次被用到或在分支裡被改之前,才保證每條路徑都轉過
        always, seen = set(), set()
        for node in getattr(fn, "body", []):
            if _is_simple_assign(node) and _is_number(node.value) and node.targets[0].id not in seen:
                always.add(node.targets[0].id)
            seen |= {n.id for n in ast.walk(node) if isinstance(n, ast.Name)}
        rebound |= {a.arg for a in [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs,
                                    *filter(None, [arguments.vararg, arguments.kwarg])]} - always
    rebound |= {name for node in own if isinstance(node, (ast.Global, ast.Nonlocal)) for name in node.names}
    return rebound


def _sql_dynamic_parts(query: ast.AST) -> list[ast.AST]:
    """SQL 字串裡組進去的值:% 的右邊、f 字串的 {…}、.format(…) 的參數。"""
    if isinstance(query, ast.BinOp) and isinstance(query.op, ast.Mod):
        return [query.right]
    if isinstance(query, ast.JoinedStr):
        return [v.value for v in query.values if isinstance(v, ast.FormattedValue)]
    if isinstance(query, ast.Call) and isinstance(query.func, ast.Attribute) and query.func.attr == "format":
        return [*query.args, *[k.value for k in query.keywords]]
    return []


def _is_execute(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and bool(node.args) \
        and _dotted(node.func).rsplit(".", 1)[-1] in ("execute", "executemany")


def _numeric_sql_lines_in(fn: ast.AST) -> set[int]:
    """一個函式裡,組進 SQL 的值全部是數字變數的 execute 那幾行。"""
    numeric: set[str] = set()
    rebound = _not_only_numbers(fn)
    safe_lines: set[int] = set()
    nodes = sorted((n for n in _own_nodes(fn) if hasattr(n, "lineno")), key=lambda n: (n.lineno, n.col_offset))
    for node in nodes:
        if _is_simple_assign(node):
            name = node.targets[0].id
            (numeric.add if _is_number(node.value) and name not in rebound else numeric.discard)(name)
        elif _is_execute(node):
            dynamic = _sql_dynamic_parts(node.args[0])
            used = [n for part in dynamic for n in ast.walk(part) if isinstance(n, (ast.Name, ast.Call, ast.Attribute))]
            if dynamic and used and all(isinstance(n, ast.Name) and n.id in numeric for n in used):
                safe_lines.update(range(node.lineno, (node.end_lineno or node.lineno) + 1))
    return safe_lines
