"""模擬執行環境。這個檔案會在另一個 Python 行程裡單獨執行,不能匯入 codereview 的其他模組。

用法:python -I -X utf8 harness.py <spec.json>
目前的資料夾必須是專案的「暫存副本」(沙箱)。它會:
  1. 把資料庫、系統指令、網路、eval、反序列化換成「只記錄、不真的做」的模擬版本;
     檔案只能讀寫沙箱裡的,碰到沙箱外的會被擋下並記錄。
  2. 匯入指定的模組,用 spec 裡的模擬資料呼叫指定的函式。
  3. 把結果(回傳值、例外、做了哪些危險操作)用一行 JSON 印出來。

這是為了「不會動到真正的專案與外部系統」而做的模擬,不是資安等級的沙箱:
程式如果用到這裡沒有換掉的方式(例如 ctypes)去動外部,擋不住。
"""
import builtins
import contextlib
import importlib
import importlib.abc
import importlib.machinery
import inspect
import io
import json
import os
import re
import sys
import time
import traceback
import types

RESULT_MARK = "@@TRIAL_RESULT@@"
SANDBOX = os.path.realpath(os.getcwd())
PYTHON_HOME = tuple(os.path.realpath(p) for p in {sys.prefix, sys.base_prefix})
# 可以讀寫的地方:專案副本,以及這次測試專用的暫存資料夾(runner 把 TEMP 指到副本旁邊)
WRITABLE = (SANDBOX, os.path.realpath(os.environ.get("CODEREVIEW_TRIAL_TMP") or SANDBOX))
OPS = []            # 記錄到的操作:{kind, text, ...}
ASKED = []          # 函式向「請求」要了哪些參數
WRITTEN = []        # 這次執行在副本裡寫入、刪除或搬移過的路徑(行為基準跑完要把它們還原)
SPEC = {}


_OP_COUNTS: dict = {}
_VERBS = {"刪除": "delete", "搬移": "move"}


def say(zh, en):
    """模擬環境自己寫的文字(替身的名稱、模擬的值、擋下的原因):英文介面的實測(spec 的 lang 是 en)用英文。"""
    return en if SPEC.get("lang") == "en" else zh


# 擋下時的說明。raise 的那一行不放中文:例外的追蹤會印出那一行程式,英文介面上就會出現中文
_BLOCKED = {
    "open": ("模擬環境:不能存取專案副本以外的檔案 {path}", "Simulated environment: cannot access a file outside the project copy {path}"),
    "to": ("模擬環境:不能{label}到專案副本以外的位置 {path}", "Simulated environment: cannot {verb} to a place outside the project copy {path}"),
    "file": ("模擬環境:不能{label}專案副本以外的檔案 {path}", "Simulated environment: cannot {verb} a file outside the project copy {path}"),
    "net": ("模擬環境:不對外連線", "Simulated environment: no outside connections"),
}


def blocked(kind, path="", label=""):
    zh, en = _BLOCKED[kind]
    return say(zh, en).format(path=path, label=label, verb=_VERBS.get(label, label))


def _originals() -> dict:
    """換掉之前的原版(量測試覆蓋率時,結束前要用原版把覆蓋率資料寫出去;第 7 代)。"""
    import shutil
    import sqlite3

    return {(sqlite3, "connect"): sqlite3.connect, (builtins, "open"): builtins.open, (io, "open"): io.open,
            **{(os, name): getattr(os, name) for name in ("remove", "unlink", "rmdir", "rename", "replace")},
            (shutil, "rmtree"): shutil.rmtree}


def restore_for_coverage(originals: dict) -> None:
    """只有在 coverage 量這個行程時:專案的函式已經跑完、結果已經印出,把原版放回去,coverage 才寫得出資料。"""
    if "coverage" not in sys.modules:
        return
    for (owner, name), value in originals.items():
        setattr(owner, name, value)


def record(kind, text, **extra):
    # 迴圈裡重複的操作不用全部留;上限是每一種各自算,迴圈裡跑了很多次 SQL 之後,指令、連線、eval 仍然記得到
    if _OP_COUNTS.get(kind, 0) < 120:
        OPS.append({"kind": kind, "text": str(text)[:600], **extra})
    _OP_COUNTS[kind] = _OP_COUNTS.get(kind, 0) + 1


def from_sandbox(depth=2):
    """呼叫者是不是沙箱裡的程式(專案的程式),而不是 Python 自己的函式庫。"""
    try:
        return in_sandbox(sys._getframe(depth).f_code.co_filename)
    except ValueError:
        return False


def in_sandbox(filename):
    # "<frozen importlib._bootstrap>", "<string>" are not files
    if filename.startswith("<") or not os.path.isabs(filename):
        return False
    return os.path.realpath(filename).startswith(SANDBOX + os.sep)


def inside(path, roots):
    try:
        real = os.path.realpath(os.fsdecode(os.fspath(path)))      # bytes 的路徑先轉成字串,才能和 roots 比
    except TypeError:
        return True                      # 檔案代號(數字)等,不是路徑
    return any(real == root or real.startswith(root + os.sep) for root in roots)


# ---------- 找不到的第三方套件:給一個什麼都接受的替身 ----------
class Stub:
    """任何屬性都有、可以呼叫、可以當裝飾器(只收到一個函式時把函式原樣還回去)。"""

    def __init__(self, name="stub"):
        object.__setattr__(self, "_name", name)

    def __getattr__(self, item):
        if item.startswith("__") and item.endswith("__"):
            raise AttributeError(item)
        return Stub(f"{self._name}.{item}")

    def __call__(self, *args, **kwargs):
        if len(args) == 1 and not kwargs and (inspect.isfunction(args[0]) or inspect.isclass(args[0])):
            return args[0]
        return Stub(f"{self._name}()")

    def __iter__(self):
        return iter(())

    def __bool__(self):
        return True

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getitem__(self, key):
        return Stub(f"{self._name}[]")

    def __repr__(self):
        return say(f"<模擬的 {self._name}>", f"<simulated {self._name}>")


class StubModule(types.ModuleType):
    def __getattr__(self, item):
        if item.startswith("__") and item.endswith("__"):
            raise AttributeError(item)
        return Stub(f"{self.__name__}.{item}")


class StubFinder(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    """排在最後:真的找不到的模組才輪到它。"""

    def find_spec(self, fullname, path=None, target=None):
        # 只替專案的程式補:Python 自己的函式庫常用「匯入失敗就改用別的」的寫法,不能騙它匯入成功
        frame = sys._getframe(1)
        while frame is not None and "importlib" in frame.f_code.co_filename:
            frame = frame.f_back
        if frame is None or not in_sandbox(frame.f_code.co_filename):
            return None
        return importlib.machinery.ModuleSpec(fullname, self, is_package=True)

    def create_module(self, spec):
        module = StubModule(spec.name)
        module.__path__ = []
        record("stub", spec.name)
        return module

    def exec_module(self, module):
        pass


# ---------- 模擬的請求(Flask 的 request 等) ----------
class Bag:
    """request.args、request.form、request.json 這類東西:要什麼參數都給模擬值,並記下它要了什麼。"""

    def __init__(self, values):
        self._values = values

    def _value(self, key, default=None):
        if key not in ASKED:
            ASKED.append(key)
        if key in self._values:
            return self._values[key]
        return self._values.get("*", default)

    def get(self, key, default=None, type=None):
        value = self._value(key, default)
        if type is not None and value is not None:
            try:
                return type(value)
            except (TypeError, ValueError):
                return default
        return value

    def getlist(self, key):
        value = self._value(key)
        return value if isinstance(value, list) else [] if value is None else [value]

    def __getitem__(self, key):
        return self._value(key)

    def __contains__(self, key):
        return True

    # 沒有這三個的話,for key in request.args 會用舊式的序列協定一直呼叫 __getitem__(0)、(1)……停不下來
    def __iter__(self):
        return iter(self.keys())

    def __len__(self):
        return len(self.keys())

    def __bool__(self):
        return True                      # 和原本一樣當成「有資料」;if request.json: 這類判斷才會走進去

    def to_dict(self, *args, **kwargs):
        return {k: v for k, v in self._values.items() if k != "*"}

    def keys(self):
        return [k for k in self._values if k != "*"]

    def items(self):
        return [(k, v) for k, v in self._values.items() if k != "*"]


class FakeRequest:
    method = "GET"
    path = "/"

    @property
    def url(self):
        return say("http://模擬/", "http://simulated/")
    remote_addr = "127.0.0.1"

    def __init__(self, values):
        bag = Bag(values)
        self.args = self.form = self.values = self.json = self.cookies = self.headers = self.GET = self.POST = bag
        self.query_params = self.path_params = bag
        self.data = b""
        self.files = Bag({})

    def get_json(self, *args, **kwargs):
        return self.json

    def __getattr__(self, item):
        return Stub(f"request.{item}")


def fake_flask(request):
    module = StubModule("flask")
    module.__path__ = []
    module.request = request
    module.Flask = Stub("Flask")
    module.Blueprint = Stub("Blueprint")
    module.jsonify = lambda *args, **kwargs: (args[0] if len(args) == 1 else list(args) if args else kwargs)

    def render_template_string(source, **context):
        record("html", source)
        return source

    def abort(code, *args, **kwargs):
        raise RuntimeError(f"abort({code})")

    module.render_template_string = render_template_string
    module.abort = abort
    module.Markup = lambda text="": (record("html", text), text)[1]
    return module


# ---------- 模擬的資料庫 ----------
class FakeCursor:
    rowcount = 1
    lastrowid = 1
    description = None

    def __init__(self, rows):
        self._rows = rows

    def execute(self, sql, params=None, *args, **kwargs):
        record("sql", sql, params=repr(params)[:300] if params else "")
        return self

    executemany = executescript = execute

    def fetchall(self):
        return [tuple(row) for row in self._rows]

    def fetchone(self):
        return tuple(self._rows[0]) if self._rows else None

    def fetchmany(self, size=1):
        return [tuple(row) for row in self._rows[:size]]

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class FakeConnection:
    row_factory = None

    def __init__(self, rows, target=""):
        self._rows = rows
        if target != "":
            record("db-connect", target)

    def cursor(self, *args, **kwargs):
        return FakeCursor(self._rows)

    def execute(self, sql, params=None, *args, **kwargs):
        return FakeCursor(self._rows).execute(sql, params)

    executemany = executescript = execute

    def commit(self):
        record("db-commit", "commit")

    def rollback(self):
        record("db-rollback", "rollback")

    def close(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __getattr__(self, item):
        return Stub(f"connection.{item}")


_NAMED_PARAM = re.compile(r"%\((\w+)\)s")


class RealCursor:
    """真的 SQLite 游標,多做一件事:把每一句 SQL 記下來。"""

    def __init__(self, cursor):
        object.__setattr__(self, "_cursor", cursor)

    def execute(self, sql, params=None, *args, **kwargs):
        record("sql", sql, params=repr(params)[:300] if params else "")
        if params:
            sql = self._sqlite_style(sql)
        self._cursor.execute(sql, params if params is not None else ())
        return self

    @staticmethod
    def _sqlite_style(sql):
        """其他資料庫的參數寫法(%s、%(name)s)換成 SQLite 的。execute 與 executemany 共用。"""
        out, position, quote = [], 0, ""
        while position < len(sql):
            ch = sql[position]
            if quote:                                   # 字串裡的 %s、? 都是資料,不是參數
                out.append(ch)
                quote = "" if ch == quote else quote
                position += 1
                continue
            named = _NAMED_PARAM.match(sql, position)
            if ch in "'\"`":
                quote = ch
                out.append(ch)
                position += 1
            elif sql.startswith("%s", position):
                out.append("?")
                position += 2
            elif sql.startswith("%%", position):          # 其他資料庫用 %% 表示一個 %
                out.append("%")
                position += 2
            elif named:
                out.append(":" + named.group(1))
                position = named.end()
            else:
                out.append(ch)
                position += 1
        return "".join(out)

    def executemany(self, sql, rows):
        rows = list(rows)                # 先收成清單:rows 可能是只能讀一次的產生器,先數過就空了
        record("sql", sql, params=say(f"{len(rows)} 組參數", f"{len(rows)} parameter sets"))
        self._cursor.executemany(self._sqlite_style(sql), rows)
        return self

    def executescript(self, sql):
        record("sql", sql)
        self._cursor.executescript(sql)
        return self

    def __iter__(self):
        return iter(self._cursor)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def close(self):
        pass

    def __getattr__(self, item):
        return getattr(self._cursor, item)

    def __setattr__(self, key, value):
        setattr(self._cursor, key, value)       # cur.row_factory、cur.arraysize 要設到真正的游標上


class RealConnection:
    """暫時的測試資料庫(只存在記憶體裡)。函式的查詢是真的執行,但動到的只有這份測試資料。"""

    def __init__(self, connection, target=""):
        object.__setattr__(self, "_connection", connection)
        if target != "":
            record("db-connect", target)

    def cursor(self, *args, **kwargs):
        return RealCursor(self._connection.cursor())

    def execute(self, sql, params=None, *args, **kwargs):
        return self.cursor().execute(sql, params)

    def executemany(self, sql, rows):
        return self.cursor().executemany(sql, rows)

    def executescript(self, sql):
        return self.cursor().executescript(sql)

    def commit(self):
        record("db-commit", "commit")
        self._connection.commit()

    def rollback(self):
        record("db-rollback", "rollback")
        self._connection.rollback()

    def close(self):
        pass                                   # 同一次測試裡每個連線共用同一份資料,不真的關掉

    def __enter__(self):
        return self

    def __exit__(self, exc_type, *exc):
        (self._connection.rollback if exc_type else self._connection.commit)()
        return False

    def __getattr__(self, item):
        return getattr(self._connection, item)

    def __setattr__(self, key, value):
        setattr(self._connection, key, value)   # 例如 row_factory


def open_test_database(database, real_connect):
    """依 spec 的資料表與資料建一個記憶體裡的 SQLite。"""
    connection = real_connect(":memory:")
    for table in database.get("tables", []):
        columns = ", ".join(f'"{c["name"]}" {c["type"]}' for c in table["columns"])
        connection.execute(f'CREATE TABLE "{table["name"]}" ({columns})')
        marks = ", ".join("?" for _ in table["columns"])
        connection.executemany(f'INSERT INTO "{table["name"]}" VALUES ({marks})', table["rows"])
    connection.commit()
    return connection


def install(spec):
    """把會動到外部的東西換成模擬版本。"""
    rows = spec.get("db_rows") or [[1, say("模擬資料", "Sample data"), 100]]
    request = FakeRequest(spec.get("request") or {})

    import sqlite3
    database = spec.get("db") or {}
    shared = open_test_database(database, sqlite3.connect) if database.get("tables") else None

    def connect(*args, **kwargs):
        target = args[0] if args else kwargs.get("database", say("資料庫", "database"))
        return RealConnection(shared, target) if shared is not None else FakeConnection(rows, target)

    sqlite3.connect = connect
    for name in ("psycopg2", "pymysql", "MySQLdb", "pyodbc", "cx_Oracle", "mysql.connector"):
        module = StubModule(name)
        module.__path__ = []
        module.connect = connect
        sys.modules[name] = module
        if "." in name:                                  # mysql.connector:import 時會先找 mysql,要連到同一個替身
            parent_name, _, child = name.rpartition(".")
            parent = sys.modules.get(parent_name)
            if not isinstance(parent, StubModule):
                parent = StubModule(parent_name)
                parent.__path__ = []
                sys.modules[parent_name] = parent
            setattr(parent, child, module)
    sys.modules["flask"] = fake_flask(request)

    # 系統指令:只記錄,不執行
    import subprocess

    def text_mode(kwargs):
        return bool(kwargs.get("text") or kwargs.get("universal_newlines") or kwargs.get("encoding")
                    or kwargs.get("errors"))

    class Done:
        returncode = 0
        pid = 0

        def __init__(self, text=False):
            self._empty = "" if text else b""           # 沒有指定 text、encoding 時,真的 subprocess 給的是 bytes
            self.stdout = self.stderr = self._empty

        def communicate(self, *args, **kwargs):
            return self._empty, self._empty

        def wait(self, *args, **kwargs):
            return 0

        def poll(self):
            return 0

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def command(*args, **kwargs):
        cmd = args[0] if args else kwargs.get("args", "")
        record("command", cmd if isinstance(cmd, str) else " ".join(map(str, cmd)), shell=bool(kwargs.get("shell")))
        return Done(text_mode(kwargs))

    class FakePopen(Done):
        """要保持是類別:asyncio 等函式庫會繼承 subprocess.Popen。"""

        def __init__(self, args="", *rest, **kwargs):
            self.args = args
            text = text_mode(kwargs)
            self._empty = "" if text else b""

            def pipe(key):                              # 要求了 PIPE 才有可以讀寫的物件,和真的一樣
                if kwargs.get(key) != subprocess.PIPE:
                    return None
                return io.StringIO("") if text else io.BytesIO(b"")

            self.stdin, self.stdout, self.stderr = pipe("stdin"), pipe("stdout"), pipe("stderr")
            command(args, **kwargs)

        def kill(self):
            pass

        terminate = send_signal = kill

    subprocess.run = subprocess.call = subprocess.check_call = command
    subprocess.Popen = FakePopen
    subprocess.check_output = lambda *a, **k: command(*a, **k).stdout
    subprocess.getoutput = lambda cmd: (command(cmd, shell=True), "")[1]
    os.system = lambda cmd: (command(cmd, shell=True), 0)[1]
    os.popen = lambda cmd, *a, **k: (command(cmd, shell=True), io.StringIO(""))[1]

    # 檔案:沙箱裡的照常;沙箱外的擋下並記錄(Python 自己的函式庫可以讀它自己的檔案)
    real_open = builtins.open

    def guarded_open(file, mode="r", *args, **kwargs):
        if isinstance(file, int) or inside(file, WRITABLE):
            if not isinstance(file, int) and any(flag in str(mode) for flag in "wax+") and len(WRITTEN) < 500:
                WRITTEN.append(os.path.realpath(os.fsdecode(os.fspath(file))))
            return real_open(file, mode, *args, **kwargs)
        if not from_sandbox() and "r" in mode and "+" not in mode and inside(file, PYTHON_HOME):
            return real_open(file, mode, *args, **kwargs)
        record("file", os.fspath(file), mode=mode, outside=True)
        raise PermissionError(blocked("open", os.fspath(file)))

    builtins.open = guarded_open
    io.open = guarded_open

    def guard(original, label, moves=False):
        def wrapper(path, *args, **kwargs):
            if moves:
                # 搬移:目的地也要在副本裡。只看來源的話,可以把副本裡的檔案搬出去蓋掉外面的檔案
                target = args[0] if args else kwargs.get("dst")
                if isinstance(target, (str, bytes, os.PathLike)) and not inside(target, WRITABLE):
                    record("file", os.fsdecode(os.fspath(target)), mode=label, outside=True)
                    raise PermissionError(blocked("to", os.fsdecode(os.fspath(target)), label))
            if inside(path, WRITABLE):
                if len(WRITTEN) < 500:
                    WRITTEN.append(os.path.realpath(os.fsdecode(os.fspath(path))))
                    WRITTEN.extend(os.path.realpath(os.fsdecode(os.fspath(other))) for other in args[:1]
                                   if isinstance(other, (str, bytes, os.PathLike)))
                return original(path, *args, **kwargs)
            record("file", os.fspath(path), mode=label, outside=True)
            raise PermissionError(blocked("file", os.fspath(path), label))
        return wrapper

    import shutil
    os.remove = os.unlink = guard(os.remove, "刪除")
    os.rmdir = guard(os.rmdir, "刪除")
    os.rename = guard(os.rename, "搬移", moves=True)
    os.replace = guard(os.replace, "搬移", moves=True)
    shutil.rmtree = guard(shutil.rmtree, "刪除")

    # 網路:不連線
    import socket

    real_connect_socket = socket.socket.connect

    def no_connect(self, address, *args, **kwargs):
        # asyncio 在 Windows 上建立事件迴圈時,會用一對連到自己的 socket;那不是對外連線
        if sys._getframe(1).f_code.co_name in ("_fallback_socketpair", "socketpair"):
            return real_connect_socket(self, address, *args, **kwargs)
        record("network", address)
        raise ConnectionError(blocked("net"))

    socket.socket.connect = no_connect
    socket.socket.connect_ex = no_connect

    def no_lookup(host, *args, **kwargs):
        record("network", host)
        raise ConnectionError(blocked("net"))

    socket.create_connection = no_lookup
    socket.getaddrinfo = socket.gethostbyname = no_lookup

    class Reply(io.BytesIO):
        status = code = 200
        headers = {}

        def getcode(self):
            return 200

    import urllib.request

    def urlopen(url, *args, **kwargs):
        record("network", getattr(url, "full_url", url))
        return Reply(b"{}")

    urllib.request.urlopen = urlopen

    # eval、exec:專案的程式呼叫時只記錄不執行;Python 自己的函式庫照常
    real_eval, real_exec = builtins.eval, builtins.exec

    def guarded_eval(source, globals_=None, locals_=None):
        if from_sandbox():
            record("code", source if isinstance(source, str) else repr(source))
            return None
        frame = sys._getframe(1)
        return real_eval(source, frame.f_globals if globals_ is None else globals_,
                         frame.f_locals if locals_ is None and globals_ is None else locals_)

    def guarded_exec(source, globals_=None, locals_=None, **kwargs):
        if from_sandbox():
            record("code", source if isinstance(source, str) else repr(source))
            return None
        frame = sys._getframe(1)
        return real_exec(source, frame.f_globals if globals_ is None else globals_,
                         frame.f_locals if locals_ is None and globals_ is None else locals_, **kwargs)

    builtins.eval, builtins.exec = guarded_eval, guarded_exec

    # 反序列化:只記錄
    import marshal
    import pickle

    def loads(data, *args, **kwargs):
        record("deserialize", data if isinstance(data, str) else repr(data))
        return {}

    def only_for_project(real, fake):
        # Python 自己也在用這些函式(匯入模組時用 marshal 讀 .pyc):只攔專案的程式呼叫的,其餘照常
        def wrapper(*args, **kwargs):
            return fake(*args, **kwargs) if from_sandbox() else real(*args, **kwargs)
        return wrapper

    pickle.loads = only_for_project(pickle.loads, loads)
    marshal.loads = only_for_project(marshal.loads, loads)
    pickle.load = only_for_project(pickle.load, lambda handle, *a, **k: loads(
        handle.read() if hasattr(handle, "read") else handle))
    marshal.load = only_for_project(marshal.load, lambda handle, *a, **k: loads(
        handle.read() if hasattr(handle, "read") else handle))
    yaml = StubModule("yaml")
    yaml.__path__ = []
    yaml.load = yaml.unsafe_load = yaml.full_load = loads
    yaml.safe_load = lambda data, *a, **k: {}
    sys.modules.setdefault("yaml", yaml)

    # 使用者輸入、命令列參數、環境變數、等待
    stdin = list(spec.get("stdin") or [])
    builtins.input = lambda prompt="": stdin.pop(0) if stdin else str((spec.get("request") or {}).get("*", ""))
    sys.argv = [say("模擬程式", "simulated-program")] + [str(a) for a in spec.get("argv") or []]
    os.environ.update({str(k): str(v) for k, v in (spec.get("env") or {}).items()})
    time.sleep = lambda seconds=0: None

    sys.meta_path.append(StubFinder())
    return request, (lambda: RealConnection(shared)) if shared is not None else (lambda: FakeConnection(rows))


def sample_paths():
    """這次測試專用的範例檔案與資料夾(在暫存資料夾裡,跑完就刪)。"""
    base = os.path.join(WRITABLE[1], "samples")
    folder = os.path.join(base, "sample_dir")
    target = os.path.join(base, "sample.txt")
    if not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
        for name, text in (("sample.txt", say("第一行:模擬的檔案內容\n第二行:invoice 2026-01-15 total 100\n",
                                              "Line 1: simulated file content\nLine 2: invoice 2026-01-15 total 100\n")),
                           (os.path.join("sample_dir", "a.txt"), say("模擬檔案 A\n", "Simulated file A\n")),
                           (os.path.join("sample_dir", "b.txt"), say("模擬檔案 B\n", "Simulated file B\n"))):
            with io.open(os.path.join(base, name), "w", encoding="utf-8") as handle:
                handle.write(text)
    return target, folder


def text_for(name):
    lower = (name or "").lower()
    if "email" in lower or "mail" in lower:
        return "test@example.com"
    if "url" in lower or "link" in lower:
        return "https://example.com"
    if "date" in lower:
        return "2026-01-15"
    if any(word in lower for word in ("dir", "folder", "root")):
        return sample_paths()[1]
    if any(word in lower for word in ("path", "file")):
        return sample_paths()[0]
    if any(word in lower for word in ("key", "token", "secret", "password")):
        return "simulated-token"
    if any(word in lower for word in ("user", "name", "author", "owner")):
        return say("王小明", "Alex Chen")
    return say("測試資料", "test data")


def number_for(name):
    lower = (name or "").lower()
    return 100 if any(word in lower for word in ("price", "amount", "total", "cost", "fee", "balance")) else 1


_UNSET = object()          # 這一段建不出來,交給下一段


def synthesize(tp, name="", depth=0):
    """依型別註記建立一個合理的值:基本型別、Path、日期、清單、字典、列舉、dataclass 與一般類別。

    建不出來的(抽象類別、需要外部資源的物件)給一個什麼都接受的替身。
    """
    import inspect as _inspect
    import typing

    if depth > 4:
        return Stub(name or "value")
    if tp is None or tp is type(None):
        return None
    if tp is _inspect.Parameter.empty or tp is typing.Any or tp is object:
        return text_for(name)
    value, tp = _synthesize_generic(tp, name, depth)
    if value is not _UNSET:
        return value
    if not isinstance(tp, type):
        return Stub(name or "value")
    value = _synthesize_builtin(tp, name)
    return value if value is not _UNSET else _synthesize_class(tp, name, depth)


def _synthesize_generic(tp, name, depth):
    """泛型與特殊的註記(Union、Literal、Callable、tuple、Mapping、Iterable…)。
    回傳 (值, 型別);建不出來時值是 _UNSET,型別換成泛型的原型(list[int] → list)給下一段。"""
    import collections.abc
    import typing

    origin, args = typing.get_origin(tp), typing.get_args(tp)
    if origin is typing.Union or origin is types.UnionType:
        options = [a for a in args if a is not type(None)]
        return (synthesize(options[0], name, depth) if options else None), tp
    if origin is typing.Literal:
        return (args[0] if args else None), tp
    if origin is typing.Annotated:
        return synthesize(args[0], name, depth), tp
    if origin is collections.abc.Callable or tp is collections.abc.Callable:
        return (lambda *a, **k: None), tp
    if origin is type:
        return (args[0] if args and isinstance(args[0], type) else object), tp
    if origin is tuple:
        return _synthesize_tuple(args, name, depth), tp
    if origin is not None and isinstance(origin, type):
        value = _synthesize_collection(origin, args, name, depth)
        return value, origin
    return _UNSET, tp


def _synthesize_tuple(args, name, depth):
    """tuple[int, str] 每個位置各一個值;tuple[int, ...] 一個值。"""
    if not args:
        return ()
    if len(args) == 2 and args[1] is Ellipsis:
        return (synthesize(args[0], name, depth + 1),)
    return tuple(synthesize(a, name, depth + 1) for a in args)


def _synthesize_collection(origin, args, name, depth):
    """dict[K, V]、set[T]、list[T] 這類:一個元素的容器,型別和註記一致(Counter、defaultdict、OrderedDict、
    frozenset、deque 用它自己的類別建;Iterator、Generator 給迭代器)。其他的泛型交給下一段(用原型建)。"""
    import collections
    import collections.abc

    if issubclass(origin, collections.abc.Mapping):
        key = synthesize(args[0], "key", depth + 1) if args else "key"
        value = synthesize(args[1], name, depth + 1) if len(args) > 1 else text_for(name)
        try:
            data = {key: value}
        except TypeError:
            data = {"key": value}
        try:
            if issubclass(origin, collections.defaultdict):       # 取不存在的鍵也要拿得到值
                return collections.defaultdict(lambda: value, data)
            if issubclass(origin, dict) and origin is not dict:     # Counter、OrderedDict
                return origin(data)
        except (TypeError, ValueError):
            return data                     # 專案自訂的子類別建構時要別的參數:給一般的 dict,不能算成專案函式出錯
        return data
    if issubclass(origin, (collections.abc.Set, collections.abc.Iterable)):
        items = [synthesize(args[0], name, depth + 1)] if args else [text_for(name)]
        if issubclass(origin, collections.abc.Generator):         # Generator 要有 send、throw、close
            return (item for item in items)
        if issubclass(origin, collections.abc.Iterator):          # Iterator:要能 next()
            return iter(items)
        if issubclass(origin, collections.abc.Set):
            kind = frozenset if issubclass(origin, frozenset) else set
            try:
                return kind(items)
            except TypeError:
                return kind()
        if origin is collections.deque:                           # 具體的容器用它自己的類別
            return collections.deque(items)
        return items
    return _UNSET


def _synthesize_builtin(tp, name):
    """內建的型別:數字、文字、容器、路徑、日期時間、列舉、資料庫連線。"""
    import datetime
    import enum
    import pathlib

    simple = {bool: lambda: True, int: lambda: number_for(name), float: lambda: float(number_for(name)),
              str: lambda: text_for(name), bytes: lambda: say("模擬的位元組", "simulated bytes").encode("utf-8"),
              dict: lambda: {"id": 1, "name": say("模擬資料", "Sample data")},
              datetime.datetime: lambda: datetime.datetime(2026, 1, 15, 9, 30),
              datetime.date: lambda: datetime.date(2026, 1, 15), datetime.time: lambda: datetime.time(9, 30),
              datetime.timedelta: lambda: datetime.timedelta(days=1)}
    if tp in simple:
        return simple[tp]()
    if tp in (list, tuple, set, frozenset):
        return tp([text_for(name)])
    if issubclass(tp, pathlib.PurePath):
        target, folder = sample_paths()
        wants_folder = any(word in (name or "").lower() for word in ("dir", "folder", "root", "desktop", "dest"))
        return tp(folder if wants_folder else target)
    if issubclass(tp, enum.Enum):
        members = list(tp)
        return members[0] if members else None
    if tp is FakeConnection or tp.__name__ in ("Connection", "Cursor", "Session"):
        return NEW_CONNECTION[0]() if NEW_CONNECTION else Stub(name)
    return _UNSET


def _synthesize_class(tp, name, depth):
    """dataclass 與一般類別:必填的參數依註記建好再建立物件;建不出來就給替身。"""
    import dataclasses
    import inspect as _inspect
    import typing

    try:
        hints = typing.get_type_hints(tp.__init__ if not dataclasses.is_dataclass(tp) else tp)
    except Exception:                                          # noqa: BLE001 - 註記解析不了就不用
        hints = {}
    try:
        kwargs = {}
        if dataclasses.is_dataclass(tp):
            for field in dataclasses.fields(tp):
                if field.init and field.default is dataclasses.MISSING and field.default_factory is dataclasses.MISSING:
                    kwargs[field.name] = synthesize(hints.get(field.name, typing.Any), field.name, depth + 1)
        else:
            for pname, parameter in _inspect.signature(tp).parameters.items():
                if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD) \
                        or parameter.default is not parameter.empty:
                    continue
                kwargs[pname] = synthesize(hints.get(pname, typing.Any), pname, depth + 1)
        return tp(**kwargs)
    except BaseException:                                      # noqa: BLE001 - 建不出來就給替身
        return Stub(tp.__name__)


def resolve(value, hint, name, request, new_connection):
    """把模擬資料裡的記號換成真的物件,並依型別註記把路徑字串轉成 Path。"""
    import pathlib
    import typing

    if value == "@db":
        return new_connection()
    if value == "@request":
        return request
    if value == "@auto":
        if hint is inspect.Parameter.empty:
            # 沒有型別註記:找找看函式所在的模組有沒有名字對得上的類別(cfg → Config),沒有就給替身
            wanted = {name.lower().replace("_", ""), ALIASES.get(name.lower(), "")}
            for candidate in MODULE_CLASSES:
                if candidate.__name__.lower() in wanted:
                    return synthesize(candidate, name)
            return Stub(name)
        return synthesize(hint, name)
    if value in ("@file", "@dir"):
        path = sample_paths()[0 if value == "@file" else 1]
        options = [hint] + list(typing.get_args(hint))
        return pathlib.Path(path) if any(isinstance(o, type) and issubclass(o, pathlib.PurePath) for o in options) else path
    if isinstance(value, list):
        inner = (typing.get_args(hint) or [typing.Any])[0]
        return [resolve(v, inner, name, request, new_connection) for v in value]
    if isinstance(value, dict):
        return {k: resolve(v, typing.Any, k, request, new_connection) for k, v in value.items()}
    if isinstance(value, str) and isinstance(hint, type) and issubclass(hint, pathlib.PurePath):
        return hint(value)
    return value


NEW_CONNECTION = []
MODULE_CLASSES = []
ALIASES = {"cfg": "config", "conf": "config", "ctx": "context", "req": "request", "resp": "response",
           "ex": "extracted", "opts": "options", "db": "database"}


def call_with(function, arguments):
    """呼叫函式。僅限位置的參數(def f(a, /))不能用名稱傳,依順序放到前面。"""
    try:
        parameters = inspect.signature(function).parameters.values()
    except (TypeError, ValueError):
        return function(**arguments)
    positional, named = [], dict(arguments)
    for parameter in parameters:
        if parameter.kind is not parameter.POSITIONAL_ONLY or parameter.name not in named:
            break
        positional.append(named.pop(parameter.name))
    return function(*positional, **named)


def build_arguments(function, spec, request, new_connection):
    """依函式的參數準備引數。@ 開頭的是記號(見 resolve);沒給的必填參數依型別註記自動建立。"""
    import typing

    NEW_CONNECTION[:] = [new_connection]
    MODULE_CLASSES[:] = [v for v in vars(sys.modules.get(function.__module__, object)).values()
                         if inspect.isclass(v)] if hasattr(function, "__module__") else []
    given = spec.get("args") or {}
    try:
        hints = typing.get_type_hints(function)
    except Exception:                                          # noqa: BLE001
        hints = {}
    kwargs = {}
    for name, parameter in inspect.signature(function).parameters.items():
        if parameter.kind in (parameter.VAR_POSITIONAL, parameter.VAR_KEYWORD):
            continue
        hint = hints.get(name, inspect.Parameter.empty)
        if name in given:
            kwargs[name] = resolve(given[name], hint, name, request, new_connection)
        elif parameter.default is not parameter.empty:
            continue
        elif name in ("self", "cls"):
            kwargs[name] = Stub(name)
        else:
            kwargs[name] = synthesize(hint, name)
    return kwargs


def start_gui_if_needed():
    """專案用到 Qt 時,先建立一個看不到畫面的應用程式物件;沒有它,很多 Qt 函式會讓整個行程當掉。"""
    for package in ("PySide6", "PyQt6", "PySide2", "PyQt5"):
        if package + ".QtGui" in sys.modules or package + ".QtWidgets" in sys.modules:
            try:
                core = importlib.import_module(package + ".QtCore")
                if core.QCoreApplication.instance() is None:
                    try:
                        widgets = importlib.import_module(package + ".QtWidgets")
                        GUI.append(widgets.QApplication([]))
                    except Exception:                          # noqa: BLE001
                        GUI.append(importlib.import_module(package + ".QtGui").QGuiApplication([]))
            except Exception:                                  # noqa: BLE001
                pass
            return


GUI = []


def short(value, limit=800):
    try:
        text = repr(value)
    except Exception as exc:                                   # noqa: BLE001 - 物件自己的 repr 壞了
        text = say(f"<無法顯示:{type(exc).__name__}>", f"<cannot display: {type(exc).__name__}>")
    return text if len(text) <= limit else text[:limit] + say(f"…(共 {len(text)} 個字元)", f"… ({len(text)} characters in all)")


def expand(value):
    # "@long" in the simulated data stands for a 5000-character string
    if value == "@long":
        return "L" * 5000
    if isinstance(value, list):
        return [expand(v) for v in value]
    if isinstance(value, dict):
        return {k: expand(v) for k, v in value.items()}
    return value


def _add_import_roots(paths: list) -> None:
    """專案自己的匯入根目錄(例如 src/)排在 sys.path 最前面;只接受副本裡的資料夾。"""
    for extra in reversed([""] + [p for p in paths if p]):
        folder = os.path.realpath(os.path.join(SANDBOX, extra))
        if (folder == SANDBOX or folder.startswith(SANDBOX + os.sep)) and folder not in sys.path:
            sys.path.insert(0, folder)


def _relative_lines(executed: dict) -> dict:
    """執行過的行號,路徑換成副本裡的相對路徑;副本以外的不算。"""
    lines = {}
    for filename, numbers in executed.items():
        relative = os.path.relpath(os.path.realpath(filename), SANDBOX).replace(os.sep, "/")
        if not relative.startswith(".."):
            lines[relative] = sorted(numbers)[:4000]
    return lines


def _exception_info(exc: BaseException) -> dict:
    """函式丟出的例外:類型、訊息、在專案程式裡最後是哪一行、是不是專案自己定義的例外。"""
    line = 0
    for frame in traceback.extract_tb(exc.__traceback__):
        if in_sandbox(frame.filename):
            line = frame.lineno
    try:
        own = in_sandbox(inspect.getfile(type(exc)))       # 專案自己定義的例外
    except (TypeError, OSError):
        own = False
    return {"type": type(exc).__name__, "message": str(exc)[:500], "line": line, "own": own,
            "trace": traceback.format_exc(limit=-6)[-2500:]}


def main():
    global SPEC
    with io.open(sys.argv[1], encoding="utf-8") as handle:
        raw = json.load(handle)
    # 結果那一行要帶 runner 給的隨機記號:先拿出來、刪掉設定檔,被測的程式讀不到,印不出能被採用的假結果
    mark = RESULT_MARK + (f"{raw.pop('nonce')}@@" if isinstance(raw, dict) and raw.get("nonce") else "")
    try:
        os.unlink(sys.argv[1])
    except OSError:                                  # 刪不掉(唯讀):runner 跑完會刪
        pass
    SPEC = expand(raw)
    real_stdout = sys.stdout
    result = {"status": "pass", "returned": "", "exception": None, "ops": OPS, "asked": ASKED, "stdout": "",
              "seconds": 0.0}
    captured = io.StringIO()
    started = time.perf_counter()
    originals = _originals()
    try:
        _add_import_roots(SPEC.get("paths") or [])    # 放進 try:paths 格式不對時也要照樣回報 load_error 並印出結果
        request, new_connection = install(SPEC)
        executed = {}

        def trace_lines(frame, event, arg):
            if event == "line":
                executed.setdefault(frame.f_code.co_filename, set()).add(frame.f_lineno)
            return trace_lines

        ours = {}

        def trace_calls(frame, event, arg):
            # 只記專案副本裡的程式;標準函式庫與套件不記。每個檔案只判斷一次,才不會拖慢
            name = frame.f_code.co_filename
            mine = ours.get(name)
            if mine is None:
                mine = ours[name] = in_sandbox(name)
            return trace_lines if mine else None

        with contextlib.redirect_stdout(captured), contextlib.redirect_stderr(captured):
            try:
                if SPEC.get("trace"):
                    sys.settrace(trace_calls)          # 從載入檔案就開始記:最上層的程式也算執行過
                try:
                    module = importlib.import_module(SPEC["module"])
                finally:
                    sys.settrace(None)
            except BaseException as exc:                       # noqa: BLE001 - 專案的程式什麼都可能丟
                result.update(status="load_error", exception={
                    "type": type(exc).__name__, "message": str(exc)[:500], "line": 0,
                    "trace": traceback.format_exc(limit=-6)[-2500:]})
                return
            if hasattr(module, "request") and not isinstance(module.request, FakeRequest):
                module.request = request
            function = module
            try:
                for part in SPEC["function"].split("."):
                    function = getattr(function, part)
            except Exception as exc:                           # noqa: BLE001 - 模組的 __getattr__ 什麼都可能丟;少了 function 是 KeyError
                result.update(status="load_error", exception={
                    "type": type(exc).__name__, "message": str(exc)[:500], "line": 0, "trace": ""})
                return
            start_gui_if_needed()
            OPS[:] = [op for op in OPS if op["kind"] == "stub"]      # 只留函式本身做的事,不算匯入時做的
            _OP_COUNTS.clear()
            _OP_COUNTS["stub"] = len(OPS)
            started = time.perf_counter()
            try:
                arguments = build_arguments(function, SPEC, request, new_connection)
                if SPEC.get("trace"):
                    sys.settrace(trace_calls)
                try:
                    value = call_with(function, arguments)
                    if inspect.iscoroutine(value):
                        import asyncio
                        value = asyncio.run(value)
                finally:
                    sys.settrace(None)
                    result["lines"] = _relative_lines(executed)
                result["returned"] = short(value)
            except BaseException as exc:                       # noqa: BLE001
                result.update(status="error", exception=_exception_info(exc))
    except BaseException as exc:                               # noqa: BLE001
        # 模擬環境自己出錯(例如模擬資料的格式不對):函式沒有執行,不能回報「通過」
        result.update(status="load_error", exception={
            "type": type(exc).__name__, "message": (say("模擬環境準備失敗:", "The simulated environment could not be prepared: ") + str(exc))[:500], "line": 0,
            "trace": traceback.format_exc(limit=-6)[-2500:]})
    finally:
        result["seconds"] = round(time.perf_counter() - started, 3)
        result["stdout"] = captured.getvalue()[-2000:]
        result["written"] = sorted({os.path.relpath(path, SANDBOX).replace(os.sep, "/") for path in WRITTEN
                                    if path == SANDBOX or path.startswith(SANDBOX + os.sep)})[:200]   # 名稱相近的相鄰資料夾不算
        real_stdout.write(mark + json.dumps(result, ensure_ascii=False, default=str) + "\n")
        real_stdout.flush()
        restore_for_coverage(originals)


if __name__ == "__main__":
    main()
