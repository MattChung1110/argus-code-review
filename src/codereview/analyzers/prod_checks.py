"""上線之後才會出事的寫法(規則式,不執行程式)。

由三組專家五輪討論決定:A 組列出上線後可能發生的問題,B 組挑戰值不值得檢查、會不會誤報,
C 組依兩組的意見決定、照 B 組的建議收窄。開發時資料少、只在自己的電腦上跑,這些問題都看不出來。

  PRD001 呼叫外部(網路、子程式、連線)沒有設逾時:對方沒有回應時,整個程式一直等下去
  PRD002 用文字模式開檔沒有指定編碼:中文 Windows 預設是 cp950,檔案裡有它不認得的字就讀不了
  PRD003 用相對路徑開檔:結果依「從哪個資料夾啟動」而不同,換一種方式啟動就找不到檔案
  PRD004 模組層的快取只進不出:程式開越久用越多記憶體
  PRD005 SQL 查詢沒有條件也沒有上限,又一次全部取回:資料表變大後很慢、吃光記憶體
  PRD006 失敗就馬上重試、沒有等待也沒有次數上限:對方故障時把 CPU 與對方一起拖垮
  PRD007 迴圈裡每一筆資料開一個執行緒:資料多時開出幾千個執行緒
  PRD008 記錄檔只寫不輪替:跑久了記錄檔把硬碟寫滿
  PRD009 SQLite 給多個執行緒用卻沒有設等待時間:同時寫入時馬上出現 database is locked
  PRD010 介面的處理函式(Qt 的 Slot)裡直接做慢的事:那段時間整個畫面沒有回應
  PRD011 寫死某台電腦的路徑:換一台電腦就找不到
  PRD012 暫存資料夾或暫存檔建了不刪:跑久了把暫存空間塞滿
  PRD013 匯出 CSV 沒有防公式:= + - @ 開頭的格子,用試算表打開時會被當成公式執行(第 15 代的突變:
         Argus 自己犯過這個錯,AI 深度檢測找到之後,做成規則替使用者的專案檢查)
"""
from __future__ import annotations

import ast
import re

from codereview.models import Finding, Severity

TIMEOUT_CALLS = {
    # 名稱 → 逾時參數的位置(None 表示只能用關鍵字給)
    "urllib.request.urlopen": 2, "urlopen": 2,
    "subprocess.run": None, "subprocess.call": None, "subprocess.check_call": None, "subprocess.check_output": None,
    "socket.create_connection": 1, "smtplib.SMTP": None, "smtplib.SMTP_SSL": None, "ftplib.FTP": None,
    "http.client.HTTPConnection": None, "http.client.HTTPSConnection": None,
}
BLOCKING_IN_UI = ("subprocess.run", "subprocess.call", "subprocess.check_call", "subprocess.check_output",
                  "requests.get", "requests.post", "requests.put", "requests.delete", "requests.request",
                  "urllib.request.urlopen", "urlopen", "time.sleep", "os.walk", "shutil.copytree", "shutil.rmtree",
                  "socket.create_connection")
TEST_PATH = re.compile(r"(^|/)(tests?|testing)/|(^|/)test_[^/]*\.py$|_test\.py$|(^|/)conftest\.py$"
                       r"|(^|/)\.[^/]+/"                          # 隱藏資料夾(.work、.tmp…)裡的暫存腳本
                       r"|(^|/)(build|release|deploy|make|setup|install)[^/]*\.py$"   # 打包、發佈、安裝用的腳本
                       r"|(^|/)(scripts?|tools|qa|e2e|benchmarks?|examples?|demos?|samples?)/"   # 測試、示範用的腳本
                       r"|(^|/)(gen|generate|bench)_[^/]*\.py$")                      # 產生資料、量效能的一次性腳本
_HOME_PATH = re.compile(r"^(?:[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\\/]+|/home/[^/]+|/Users/[^/]+)(?:[\\/]|$)")


def _name(node: ast.AST) -> str:
    """呼叫的完整名稱:subprocess.run、open、self.x.y(拿不到時是空字串)。"""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _name(node.value)
        return f"{base}.{node.attr}" if base else f"?.{node.attr}"     # 前面是呼叫或運算(看不出名稱)
    return ""


def _kw(call: ast.Call, name: str):
    return next((k.value for k in call.keywords if k.arg == name), None)


def _has_kwargs_splat(call: ast.Call) -> bool:
    return any(k.arg is None for k in call.keywords)


def _finding(rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str, path: str,
             node: ast.AST, lines: list[str], symbol: str = "") -> Finding:
    line = getattr(node, "lineno", 1)
    end = getattr(node, "end_lineno", line) or line
    return Finding(rule_id=rule, source="production", category="reliability", severity=severity, title=title,
                   message=message, risk=risk, suggestion=suggestion, file_path=path, line_start=line,
                   line_end=max(line, end), symbol=symbol,
                   snippet="\n".join(lines[line - 1:min(end, line + 4)])[:400])


class _Scan:
    def __init__(self, path: str, text: str, module: str):
        self.path, self.module = path, module
        self.lines = text.splitlines()
        self.tree = ast.parse(text)
        self.parents = {child: parent for parent in ast.walk(self.tree) for child in ast.iter_child_nodes(parent)}
        self.findings: list[Finding] = []
        self.imports = self._imports()

    def _imports(self) -> dict[str, str]:
        """from x import y 的對照(y → x.y),用來把 urlopen 認成 urllib.request.urlopen。"""
        out = {}
        for node in ast.walk(self.tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                for alias in node.names:
                    out[alias.asname or alias.name] = f"{node.module}.{alias.name}"
            elif isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.asname:
                        out[alias.asname] = alias.name
        return out

    def full(self, node: ast.AST) -> str:
        name = _name(node)
        head, _, rest = name.partition(".")
        if head in self.imports:
            return self.imports[head] + (f".{rest}" if rest else "")
        return name

    def function_of(self, node: ast.AST):
        current = self.parents.get(node)
        while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef)):
            current = self.parents.get(current)
        return current

    def symbol(self, node: ast.AST) -> str:
        fn = self.function_of(node)
        return f"{self.module}.{fn.name}" if fn is not None else self.module

    def add(self, *args, node: ast.AST) -> None:
        self.findings.append(_finding(*args[:6], self.path, node, self.lines, self.symbol(node)))

    def in_loop(self, node: ast.AST, stop: ast.AST | None = None) -> ast.AST | None:
        current = self.parents.get(node)
        while current is not None and current is not stop:
            if isinstance(current, (ast.For, ast.AsyncFor, ast.While)):
                return current
            if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                return None
            current = self.parents.get(current)
        return None


# ---------------------------------------------------------------- 各項檢查
def _timeouts(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not isinstance(node, ast.Call):
            continue
        name = s.full(node.func)
        if name not in TIMEOUT_CALLS or _has_kwargs_splat(node):
            continue
        position = TIMEOUT_CALLS[name]
        if _kw(node, "timeout") is not None or (position is not None and len(node.args) > position):
            continue
        if name.startswith("subprocess."):
            # 第 5 輪:只報「要拿回輸出」的呼叫(capture_output、stdout=PIPE、check_output)。
            # 直接啟動另一個程式並等它做完(打包、安裝、開啟工具)本來就該等到結束,不設逾時是對的
            capture = _kw(node, "capture_output")
            captures = name.endswith("check_output") or (isinstance(capture, ast.Constant) and capture.value is True) \
                or "PIPE" in ast.unparse(node)
            if not captures:
                continue
        short = name.rsplit(".", 1)[-1]
        s.add("PRD001", Severity.MEDIUM, f"{short} 沒有設逾時",
              f"{name}(...) 沒有給 timeout:對方(網站、伺服器、外部程式)沒有回應時,這裡會一直等下去,不會出錯也不會結束。",
              "開發時對方都正常,看不出來;上線後只要網路不穩、對方當掉或外部程式卡住,這個功能(甚至整個程式)就停住,"
              "使用者只看到沒有回應。",
              "加上 timeout=(秒數),並處理逾時的例外(提示使用者、重試幾次或放棄)。", node=node)


_NOT_TEXT_OPEN = object()          # 不是要檢查的開檔呼叫(或已經用位置參數給了 encoding)


def _text_open_mode(s: _Scan, node: ast.Call, name: str):
    """open()、io.open()、codecs.open()、Path(...).read_text / write_text / open 的「模式」參數(沒給是 None)。
    不是這些呼叫、看不出是 Path、或已經用位置參數給了 encoding 時回傳 _NOT_TEXT_OPEN。"""
    if name in ("open", "io.open", "codecs.open"):
        return node.args[1] if len(node.args) > 1 else _kw(node, "mode")
    if not (isinstance(node.func, ast.Attribute) and node.func.attr in ("read_text", "write_text", "open")) \
            or name.startswith(("os.", "io.", "zipfile", "tarfile", "gzip", "bz2", "lzma", "webbrowser", "self")):
        return _NOT_TEXT_OPEN
    # Path(...).read_text() / write_text() / open():只看看得出是 Path 的(Path(...) 或名稱有 path/file)
    base = node.func.value
    looks_path = (isinstance(base, ast.Call) and s.full(base.func).endswith("Path")) or \
        re.search(r"path|file|dir|folder", _name(base), re.I)
    if not looks_path:
        return _NOT_TEXT_OPEN
    if node.func.attr == "open":
        if len(node.args) > 2:
            return _NOT_TEXT_OPEN                          # 第三個位置參數就是 encoding
        return node.args[0] if node.args else _kw(node, "mode")
    if (node.func.attr == "read_text" and node.args) or (node.func.attr == "write_text" and len(node.args) > 1):
        return _NOT_TEXT_OPEN                              # 用位置給了 encoding
    return None


def _encodings(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not isinstance(node, ast.Call):
            continue
        name = s.full(node.func)
        mode = _text_open_mode(s, node, name)
        if mode is _NOT_TEXT_OPEN:
            continue
        if isinstance(mode, ast.Constant) and isinstance(mode.value, str) and "b" in mode.value:
            continue                                         # 二進位模式不需要編碼
        if mode is not None and not isinstance(mode, ast.Constant):
            continue                                         # 模式是變數:看不出來,不報
        if _kw(node, "encoding") is not None or _has_kwargs_splat(node):
            continue
        if len(node.args) > (2 if name == "codecs.open" else 3):
            continue                                         # 位置參數裡已經有 encoding:open 是第四個,codecs.open 是第三個
        s.add("PRD002", Severity.LOW, "開檔沒有指定編碼",
              "用文字模式讀寫檔案,沒有給 encoding:Windows(中文版)預設用 cp950,Linux、macOS 預設用 UTF-8。",
              "在自己的電腦上讀寫自己產生的檔案沒問題;換到另一台電腦、或讀到別人產生的 UTF-8 檔案(emoji、"
              "簡體字、日文)時,會出現 UnicodeDecodeError 或寫出亂碼。",
              "加上 encoding=\"utf-8\"(要和其他程式交換的檔案依對方的編碼);讀不確定來源的檔案時再加 errors=\"replace\"。",
              node=node)


def _relative_paths(s: _Scan) -> None:
    anchored = "__file__" in "\n".join(s.lines) or "sys._MEIPASS" in "\n".join(s.lines)
    for node in ast.walk(s.tree):
        if not isinstance(node, ast.Call):
            continue
        name = s.full(node.func)
        if name not in ("open", "io.open", "pathlib.Path", "Path", "sqlite3.connect", "json.load", "pd.read_csv",
                        "pandas.read_csv"):
            continue
        target = node.args[0] if node.args else None
        if not (isinstance(target, ast.Constant) and isinstance(target.value, str)):
            continue
        value = target.value
        if not re.search(r"\.[A-Za-z0-9]{1,5}$", value) or value.startswith(("/", "\\")) or re.match(r"^[A-Za-z]:", value) \
                or value in (":memory:",) or "://" in value:
            continue
        if name in ("pathlib.Path", "Path"):
            parent = s.parents.get(node)
            if isinstance(parent, ast.BinOp):              # Path(__file__).parent / "x.json" 這類組出來的不報
                continue
            # Path("~/.config/app.json").expanduser():相對於家目錄,不是相對於工作目錄
            if value.startswith("~") and isinstance(parent, ast.Attribute) and parent.attr == "expanduser":
                continue
        if anchored and name in ("pathlib.Path", "Path"):
            continue
        s.add("PRD003", Severity.LOW, f"用相對路徑開檔:{value}",
              f"\"{value}\" 是相對路徑,會從「啟動程式時所在的資料夾」找起,而不是從這個程式檔的資料夾。",
              "在開發工具裡啟動時剛好在專案資料夾,所以找得到;上線後用捷徑、排程、服務或別的資料夾啟動,"
              "就變成找不到檔案,或讀寫到別的地方的同名檔案。",
              "用程式檔的位置組出路徑:Path(__file__).resolve().parent / \"" + value + "\";"
              "使用者的資料放在使用者資料夾(例如 %LOCALAPPDATA%)。", node=node)


_CONTAINER_CALLS = ("dict", "list", "set", "defaultdict", "OrderedDict", "collections.defaultdict", "collections.OrderedDict")
_GROW_METHODS = ("append", "add", "update", "setdefault", "extend", "insert", "appendleft")
_SHRINK_METHODS = ("pop", "popitem", "clear", "remove", "discard", "popleft")


def _module_containers(tree: ast.Module) -> dict[str, ast.AST]:
    """模組層一開始是空的容器({}、[]、set()、defaultdict(…)…)而且名稱不是全大寫(常數):{名稱: 那一行}。"""
    found = {}
    for node in tree.body:
        targets = node.targets if isinstance(node, ast.Assign) else [node.target] if isinstance(node, ast.AnnAssign) else []
        value = getattr(node, "value", None)
        literal = isinstance(value, (ast.Dict, ast.List, ast.Set))
        is_container = literal or (isinstance(value, ast.Call) and _name(value.func) in _CONTAINER_CALLS)
        if not is_container or (literal and (getattr(value, "keys", None) or getattr(value, "elts", None))):
            continue
        found.update({t.id: node for t in targets if isinstance(t, ast.Name) and not t.id.isupper()})
    return found


def _method_call(node: ast.Call) -> tuple[str, str]:
    """name.method(...) 的 (name, method);不是這種寫法回傳 ("", "")。"""
    if isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name):
        return node.func.value.id, node.func.attr
    return "", ""


def _track_container_use(node: ast.AST, module_level: dict, grows: set[str], shrinks: set[str]) -> None:
    """函式裡對模組層容器的操作:加東西(append、x[k] = v…)記到 grows,刪或清(pop、del、整個換掉)記到 shrinks。"""
    if isinstance(node, ast.Call):
        owner, attr = _method_call(node)
        if owner in module_level:
            (grows if attr in _GROW_METHODS else shrinks if attr in _SHRINK_METHODS else set()).add(owner)
    elif isinstance(node, (ast.Assign, ast.AugAssign)):
        for target in (node.targets if isinstance(node, ast.Assign) else [node.target]):
            if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id in module_level:
                grows.add(target.value.id)
            if isinstance(target, ast.Name) and target.id in module_level and isinstance(node, ast.Assign):
                shrinks.add(target.id)                   # 整個換掉(global x; x = {}) 也算清掉
    elif isinstance(node, ast.Delete):
        shrinks.update(t.value.id for t in node.targets if isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name))


def _growing_caches(s: _Scan) -> None:
    module_level = _module_containers(s.tree)
    _unbounded_cache_decorators(s)
    if not module_level:
        return
    grows, shrinks = set(), set()
    for node in ast.walk(s.tree):
        if s.function_of(node) is not None:
            _track_container_use(node, module_level, grows, shrinks)
    for name in sorted(grows - shrinks):
        s.add("PRD004", Severity.LOW, f"模組層的 {name} 只會變大",
              f"{name} 是模組層(整個程式共用)的容器,函式裡會往裡面加東西,卻沒有任何地方刪除或清空。",
              "測試時程式開一下就關,看不出來;上線後程式一直開著(伺服器、常駐的桌面程式),每處理一次就多留一份,"
              "記憶體越用越多,最後變慢或被系統結束。",
              "設上限(例如 functools.lru_cache(maxsize=…)、或超過幾筆就刪掉最舊的),或在用完時清掉;"
              "不是快取的話,改成函式裡的區域變數。", node=module_level[name])


def _unbounded_cache_decorators(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.args.args and \
                not (node.args.args[0].arg in ("self", "cls") and len(node.args.args) == 1):
            for deco in node.decorator_list:
                call = deco if isinstance(deco, ast.Call) else None
                name = s.full(call.func if call else deco)
                unbounded = name in ("functools.cache", "cache") or (
                    name in ("functools.lru_cache", "lru_cache") and call is not None and
                    isinstance(_kw(call, "maxsize"), ast.Constant) and _kw(call, "maxsize").value is None)
                if unbounded:
                    s.add("PRD004", Severity.LOW, f"{node.name} 的快取沒有上限",
                          f"{node.name} 用了沒有上限的快取(@cache 或 lru_cache(maxsize=None)):每一組不同的參數都會永遠留著。",
                          "參數的種類有限時沒問題;參數會跟著資料變(檔名、使用者、時間)時,程式開越久記憶體越多。",
                          "改成 lru_cache(maxsize=幾百或幾千),或確定參數的種類真的有限。", node=node)


_SELECT = re.compile(r"^\s*select\b", re.I | re.S)


def _unbounded_queries(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "fetchall"):
            continue
        fn = s.function_of(node)
        if fn is None:
            continue
        # 同一個函式裡,緊接在前面的 execute("SELECT …")
        # ast.walk 是一層一層走的,不是照行號:要自己挑行號最大(最接近)的那一個
        # 先找 fetchall 前面最近的那個 execute,再看它的查詢是不是字串常值:不能先濾掉再挑,會配到更早的另一句
        before = [other for other in ast.walk(fn)
                  if isinstance(other, ast.Call) and isinstance(other.func, ast.Attribute) and other.func.attr == "execute"
                  and other.args and other.lineno <= node.lineno]
        nearest = max(before, key=lambda c: (c.lineno, c.col_offset)) if before else None
        query = nearest.args[0].value if nearest is not None and isinstance(nearest.args[0], ast.Constant) \
            and isinstance(nearest.args[0].value, str) else None
        if not query or not _SELECT.match(query):
            continue
        lowered = " ".join(query.lower().split())
        if "pragma_" in lowered:
            continue                                         # pragma_table_info(...) 這類只是讀表的結構
        # \b 只套在文字關鍵字上:count(*) 的「(」和「*」之間沒有字詞邊界,整組放在 \b 裡會比對不到
        if re.search(r"\b(?:where|limit|top|fetch first|group by|sqlite_master|pragma)\b|\b(?:count|sum|max|min|avg)\s*\(", lowered):
            continue
        s.add("PRD005", Severity.LOW, "整張表一次全部取回",
              f"查詢「{' '.join(query.split())[:80]}」沒有條件也沒有上限,再用 fetchall() 一次取回全部。",
              "開發時表裡只有幾十筆,很快;上線後資料累積到幾萬、幾十萬筆,這裡會很慢、吃掉大量記憶體,畫面也會卡住。",
              "只取需要的:加 WHERE 條件或 LIMIT/分頁;真的要全部處理時,用 fetchmany() 或直接迭代游標,一批一批處理。",
              node=node)


_WAIT_CALLS = ("sleep", "wait", "get", "select", "accept", "recv", "read", "readline", "join", "acquire")


def _retries_at_once(handler: ast.ExceptHandler) -> bool:
    """出錯時直接再試(continue / pass),而且不會跳出(break、return、raise)。"""
    return (any(isinstance(n, (ast.Continue, ast.Pass)) for n in handler.body)
            and not any(isinstance(n, (ast.Break, ast.Return, ast.Raise)) for n in ast.walk(handler)))


def _waits_between(body: list[ast.AST]) -> bool:
    return any(isinstance(n, ast.Call) and _name(n.func).split(".")[-1] in _WAIT_CALLS for n in body)


def _has_limit(body: list[ast.AST]) -> bool:
    """有次數上限:有計數(attempt += 1,加的是數字),或有「次數到了就停」的 break/return/raise
    (寫在和數字比較的 if 裡:if attempt >= 3)。成功時離開(if resp.ok: return resp、if data: break)不算上限,
    buf += chunk 也不是計數。"""
    counts = any(isinstance(n, ast.AugAssign) and isinstance(n.value, ast.Constant) and isinstance(n.value.value, int)
                 for n in body)
    # 次數上限的 if 要拿「計數的變數」和數字比(if attempt >= 3),而且只看 if 自己的 body:
    # if resp.status_code == 200: return 是成功就離開,不是上限
    counters = {n.target.id for n in body if isinstance(n, ast.AugAssign) and isinstance(n.target, ast.Name)}
    return counts or any(
        isinstance(n, (ast.Break, ast.Return, ast.Raise)) for i in body
        if isinstance(i, ast.If) and _compares_counter(i.test, counters) for stmt in i.body for n in ast.walk(stmt))


def _compares_counter(test: ast.AST, counters: set[str]) -> bool:
    """條件裡有「計數的變數 比 數字(或全大寫的常數)」。"""
    def number(x):
        return (isinstance(x, ast.Constant) and isinstance(x.value, int) and not isinstance(x.value, bool)) or \
            (isinstance(x, ast.Name) and x.id.isupper())
    for c in ast.walk(test):
        if isinstance(c, ast.Compare):
            sides = [c.left, *c.comparators]
            if any(isinstance(s, ast.Name) and s.id in counters for s in sides) and any(number(s) for s in sides):
                return True
    return False




def _hot_retries(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not (isinstance(node, ast.While) and isinstance(node.test, ast.Constant) and node.test.value is True):
            continue
        body = list(ast.walk(node))
        handlers = [n for n in body if isinstance(n, ast.ExceptHandler)]
        if not handlers:
            continue
        if not any(_retries_at_once(h) for h in handlers):
            continue
        if _waits_between(body) or _has_limit(body):
            continue
        s.add("PRD006", Severity.MEDIUM, "失敗就馬上重試,沒有等待也沒有次數上限",
              "while True 迴圈裡出錯時直接再試一次(continue / pass),中間不等待,也沒有最多試幾次。",
              "平常一次就成功看不出來;上線後只要對方(網路、資料庫、檔案)故障,這裡會每秒重試幾千次:"
              "CPU 滿載、記錄檔爆量,也可能把對方打得更慘。",
              "設最多重試幾次,每次失敗後等一下再試(而且越等越久,例如 1、2、4 秒),超過次數就回報錯誤。", node=node)


def _threads_per_item(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not (isinstance(node, ast.Call) and s.full(node.func) in ("threading.Thread", "Thread", "multiprocessing.Process",
                                                                     "Process")):
            continue
        loop = s.in_loop(node)
        if loop is None or isinstance(loop, ast.While):
            continue
        if any(isinstance(n, (ast.Break, ast.Return)) and n.lineno < node.lineno for n in ast.walk(loop)):
            continue                                         # 迴圈裡有「夠多了就停」的判斷:同時開的數量有上限
        if isinstance(loop.iter, ast.Call) and _name(loop.iter.func) == "range" and loop.iter.args and \
                all(isinstance(a, ast.Constant) for a in loop.iter.args):
            continue                                         # for i in range(4):固定的數量
        s.add("PRD007", Severity.MEDIUM, "迴圈裡每一筆資料開一個執行緒",
              "在走過資料的迴圈裡,每一圈都建立一個新的執行緒(或行程)。",
              "測試資料只有幾筆時很快;上線後資料有幾千筆,就會同時開幾千個執行緒,記憶體與 CPU 被吃光,程式反而更慢甚至當掉。",
              "用 concurrent.futures.ThreadPoolExecutor(max_workers=幾個) 之類的工作池,固定幾個執行緒輪流處理全部的資料。",
              node=node)


def _sqlite_threads(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if not (isinstance(node, ast.Call) and s.full(node.func) in ("sqlite3.connect",)):
            continue
        shared = _kw(node, "check_same_thread")
        if not (isinstance(shared, ast.Constant) and shared.value is False):
            continue
        if _kw(node, "timeout") is not None or len(node.args) > 1:
            continue
        s.add("PRD009", Severity.LOW, "SQLite 給多個執行緒用,卻沒有設等待時間",
              "sqlite3.connect(..., check_same_thread=False) 表示會有多個執行緒用同一個資料庫,但沒有給 timeout。",
              "一個人測試時不會同時寫入;上線後兩件事同時寫,另一個會等不到 5 秒就失敗(database is locked)。",
              "給 timeout=30 之類比較長的等待時間;寫入很頻繁時開啟 WAL 模式(PRAGMA journal_mode=WAL),或讓寫入集中在一個執行緒。",
              node=node)


def _ui_thread(s: _Scan) -> None:
    for fn in ast.walk(s.tree):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not any(s.full(d.func if isinstance(d, ast.Call) else d).split(".")[-1] in ("Slot", "pyqtSlot")
                   for d in fn.decorator_list):
            continue
        for node in ast.walk(fn):
            if isinstance(node, ast.Call):
                name = s.full(node.func)
                if name in BLOCKING_IN_UI or (isinstance(node.func, ast.Attribute) and node.func.attr in ("fetchall",)):
                    short = name.rsplit(".", 1)[-1] if name else "fetchall"
                    s.add("PRD010", Severity.MEDIUM, f"畫面的處理函式 {fn.name} 裡直接呼叫 {short}",
                          f"{fn.name} 是 Qt 的 Slot(畫面按鈕或事件會直接呼叫它),裡面直接做 {short} 這種可能很慢的事。",
                          "開發時資料少、網路快,一下就做完;上線後資料大或網路慢,這段時間整個畫面沒有回應,Windows 會顯示「沒有回應」,"
                          "使用者以為當機。",
                          "把慢的工作放到背景執行緒(QThread、QThreadPool)或另一個行程,做完再用訊號更新畫面;畫面上顯示進度或轉圈。",
                          node=node)
                    break


def _home_paths(s: _Scan) -> None:
    for node in ast.walk(s.tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 300 and _HOME_PATH.match(node.value):
            parent = s.parents.get(node)
            if isinstance(parent, ast.Expr):
                continue                                     # 說明字串
            s.add("PRD011", Severity.LOW, "寫死某一台電腦的路徑",
                  f"程式裡寫死了「{node.value[:60]}」,這是某個使用者自己電腦上的路徑。",
                  "在開發者自己的電腦上正常;換一台電腦、換一個帳號,或包成安裝檔給別人用,就找不到這個路徑。",
                  "改成相對於程式的位置(Path(__file__).parent)、使用者資料夾(Path.home()、%LOCALAPPDATA%),或放進設定檔。",
                  node=node)


def _temp_leaks(s: _Scan) -> None:
    text = "\n".join(s.lines)
    cleans = re.search(r"rmtree|\.unlink\(|os\.remove\(|os\.unlink\(|cleanup\(|TemporaryDirectory", text)
    for node in ast.walk(s.tree):
        if not isinstance(node, ast.Call):
            continue
        name = s.full(node.func)
        leaks = name in ("tempfile.mkdtemp", "mkdtemp") or (
            name in ("tempfile.NamedTemporaryFile", "NamedTemporaryFile") and isinstance(_kw(node, "delete"), ast.Constant)
            and _kw(node, "delete").value is False)
        if not leaks or cleans:
            continue
        s.add("PRD012", Severity.LOW, "建了暫存資料夾或暫存檔,沒有刪掉",
              "用 mkdtemp() 或 NamedTemporaryFile(delete=False) 建了暫存的東西,這個檔案裡沒有任何地方把它刪掉。",
              "開發時偶爾跑一次看不出來;上線後每次都留下一份,暫存資料夾越來越大,最後把硬碟塞滿。",
              "用 with tempfile.TemporaryDirectory() as folder: 讓它用完自動刪;或在 finally 裡 shutil.rmtree / unlink。",
              node=node)


_CSV_GUARD = re.compile(r"""startswith\(\s*\(?\s*['"][=+@-]|['"]=['"]\s*,\s*['"][+@-]['"]|['"]'['"]\s*\+|"""
                        # 只認明確針對 CSV 公式的寫法;sanitize_filename、註解裡的 formula 這類和 CSV 無關的不算
                        r"""_plain\(|(?:csv|cell|formula)_?(?:safe|sanitiz|escape)|(?:sanitiz\w*|escape)_?(?:csv|cell|formula)|"""
                        r"""escape_csv|csv_safe|defusedcsv""", re.IGNORECASE)


def _csv_formulas(s: _Scan) -> None:
    """PRD013:用 csv 模組寫出變數的內容,而整個檔案看不到任何防公式的處理。只寫固定文字(標題列)的不報。"""
    text = "\n".join(s.lines)
    if "csv" not in text or _CSV_GUARD.search(text):
        return
    for node in ast.walk(s.tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr in ("writerow", "writerows") and node.args):
            continue
        row = node.args[0]
        if isinstance(row, (ast.List, ast.Tuple)) and all(isinstance(e, ast.Constant) for e in row.elts):
            continue                                       # 標題列:全部是固定文字
        s.add("PRD013", Severity.LOW, "匯出 CSV 沒有防公式",
              "寫進 CSV 的內容如果以 = + - @ 開頭,用 Excel、Google 試算表打開時會被當成公式。",
              "內容來自使用者、資料庫或外部(名稱、備註、網址)時,有心人可以放進 =HYPERLINK(…) 或 =cmd|… 這類公式:"
              "打開的人一點就連到釣魚網站,舊版的 Excel 甚至會執行指令(CSV 注入,CWE-1236)。",
              "寫出之前,開頭是 = + - @(或 Tab、換行)的文字前面加一個單引號,試算表就會當成文字;數字不用動。",
              node=node)
        return                                             # 一個檔案報一次就夠了


CHECKS = (_timeouts, _encodings, _relative_paths, _growing_caches, _unbounded_queries, _hot_retries, _threads_per_item,
          _sqlite_threads, _ui_thread, _home_paths, _temp_leaks, _csv_formulas)


def python_findings(path: str, text: str, module: str) -> list[Finding]:
    if TEST_PATH.search(path.replace("\\", "/")):
        return []                                            # 測試程式不是上線的程式
    try:
        scan = _Scan(path, text, module)
    except (SyntaxError, ValueError, RecursionError):
        return []
    for check in CHECKS:
        check(scan)
    seen = set()
    out = []
    for f in scan.findings:
        key = (f.rule_id, f.line_start)
        if key not in seen:
            seen.add(key)
            out.append(f)
    return out


def log_rotation_findings(sources: dict[str, str]) -> list[Finding]:
    """PRD008:整個專案有寫記錄檔(FileHandler 或 basicConfig(filename=…)),卻沒有任何地方用會輪替的記錄檔。"""
    rotating = any(re.search(r"RotatingFileHandler|TimedRotatingFileHandler|WatchedFileHandler|logrotate", text)
                   for text in sources.values())
    if rotating:
        return []
    out = []
    for path, text in sorted(sources.items()):
        if not path.endswith(".py") or TEST_PATH.search(path.replace("\\", "/")):
            continue
        for number, line in enumerate(text.splitlines(), 1):
            if re.search(r"\bFileHandler\(|basicConfig\([^)]*filename\s*=", line) and not line.lstrip().startswith("#"):
                out.append(Finding(
                    rule_id="PRD008", source="production", category="reliability", severity=Severity.LOW,
                    title="記錄檔只寫不輪替",
                    message="程式把記錄寫進檔案,但整個專案沒有用會輪替的記錄檔(RotatingFileHandler、TimedRotatingFileHandler)。",
                    risk="開發時記錄檔只有幾 KB;上線後程式一直開著、每天寫,記錄檔長到幾 GB,最後把硬碟寫滿,程式與系統一起出問題。",
                    suggestion="改用 logging.handlers.RotatingFileHandler(檔名, maxBytes=10_000_000, backupCount=5) "
                               "或依日期輪替的 TimedRotatingFileHandler。",
                    file_path=path, line_start=number, line_end=number, snippet=line.strip()[:200], symbol=path))
                break
    return out
