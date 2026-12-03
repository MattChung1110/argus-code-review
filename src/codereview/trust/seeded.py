"""植入測試:在「你的專案的副本」裡放進已知的 bug,再檢測一次,看每一個有沒有被當成新問題報出來。

題庫(benchmark.py)量的是內建的小例子;這裡量的是「在你自己的程式上,新寫出來的 bug 會不會被發現」。

做法:
  1. 把專案複製到暫存資料夾(原本的專案完全不動)。
  2. 先檢測一次當作基準(包含建立行為基準)。
  3. 在副本裡植入 bug。位置是隨機抽的(用固定的亂數種子,所以同一個種子每次抽到的位置一樣,結果可以重現):
     - 把既有的程式改壞:函式改名、少傳參數(會當掉);條件反過來、邊界差一、and 換成 or、加減號換掉、
       迴圈多跑一圈、吃掉例外、回傳值反過來(邏輯錯誤)。只改函式裡面的程式,一個函式最多改一處。
     - 新增有資安問題的程式:直接的寫法(外部輸入直接進危險操作),和繞一層的寫法(經過另一個函式、
       物件屬性、回傳值;其中一種是執行時才決定呼叫誰,預期抓不到)。
     - 專案裡有 JavaScript、TypeScript、PHP、Ruby、Go、Java、C# 的檔案時,也在那些檔案新增有問題的程式。
  4. 再檢測一次,看每個植入的位置有沒有出現「新增」的問題,而且講的是不是那件事。

結果分三種:
  抓到        植入的位置出現了新問題,而且講的就是這一類(規則、資料流、行為比對,或 AI)。
  有反應      植入的位置出現了新問題,但講的是別的事(例如只說「沒用到的變數」),或只知道整個檔案載入失敗。
  沒抓到      植入的位置沒有任何新問題。沒抓到的邏輯錯誤會再分:模擬資料有沒有執行到那一行。

抓到的比例附 95% 信賴區間(Wilson 區間):樣本只有幾十個,比例本身會有幾成的誤差,區間才是該看的數字。
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

KIND_LABELS = {"crash": "會讓程式當掉的錯誤", "security": "資安問題(直接的寫法)",
               "indirect": "資安問題(繞一層的寫法)", "logic": "邏輯錯誤", "other": "其他語言的資安問題"}
OUTCOME_LABELS = {"caught": "抓到", "weak": "有反應", "missed": "沒抓到"}
LINE_TOLERANCE = 2
PER_OPERATOR = 3
_KEY = "AKIA" + "ZXCVBNMASDFGHJKL"           # 拆開寫,這個檔案自己被檢測時不會被當成外洩的金鑰
_BEH = ("BEH001", "BEH002")

# 代號 → (種類, 說明, 這一類的規則前綴)
OPERATORS = {
    "undefined_name": ("crash", "把被呼叫的函式改名,呼叫的地方找不到它", ("F821", "MYPY-name-defined", "MYPY-attr-defined")),
    "missing_argument": ("crash", "呼叫函式時少傳一個參數", ("MYPY-call-arg", "MYPY-arg", *_BEH)),
    "flipped_condition": ("logic", "把 == 改成 !=(或反過來),條件反了", ("AI-", *_BEH)),
    "boundary": ("logic", "比較的邊界差一(< 改成 <=、>= 改成 >)", ("AI-", *_BEH)),
    "bool_swap": ("logic", "and 換成 or(或反過來)", ("AI-", *_BEH)),
    "negated_condition": ("logic", "if 的條件加上 not", ("AI-", *_BEH)),
    "arithmetic": ("logic", "加號換成減號", ("AI-", *_BEH)),
    "off_by_one": ("logic", "range() 多跑一圈", ("AI-", *_BEH)),
    "swallowed_exception": ("logic", "把重新丟出的例外改成什麼都不做", ("AI-", "B110", "SIM105", "S110", *_BEH)),
    "wrong_return": ("logic", "回傳的 True 與 False 對調", ("AI-", *_BEH)),
    "hardcoded_secret": ("security", "新增一行寫死的雲端金鑰", ("SEC", "GL-", "B105", "B106")),
    "sql_injection": ("security", "新增一個把外部輸入組進 SQL 的函式", ("TAINT-SQL", "B608")),
    "command_injection": ("security", "新增一個把外部輸入交給 shell 的函式", ("TAINT-CMD", "B602", "B605")),
    "unsafe_eval": ("security", "新增一個把外部輸入交給 eval 的函式", ("TAINT-EVAL", "B307")),
    "unsafe_pickle": ("security", "新增一個把外部資料交給 pickle.loads 的函式", ("TAINT-DESER", "B301")),
    "path_via_helper": ("indirect", "外部輸入先傳給另一個函式,那個函式才把它當成檔案路徑", ("TAINT-PATH",)),
    "ssrf_via_attribute": ("indirect", "外部輸入先存在物件的屬性上,另一個方法才把它當成網址", ("TAINT-SSRF",)),
    "ssrf_via_return": ("indirect", "一個函式回傳外部輸入,另一個函式拿回傳值當成網址", ("TAINT-SSRF",)),
    "path_via_dispatch": ("indirect", "用字典查出要呼叫的函式,再把外部輸入傳進去", ("TAINT-PATH",)),
    "js_eval": ("other", "JavaScript:新增 eval", ("JS001", "PX-EVAL")),
    "js_html": ("other", "JavaScript:新增直接寫入 innerHTML", ("JS002",)),
    "js_sql": ("other", "JavaScript:新增用樣板字串組出的 SQL", ("PX-SQL",)),
    "php_unserialize": ("other", "PHP:新增對外部資料做 unserialize", ("PX-DESER",)),
    "php_system": ("other", "PHP:新增把變數接進 system()", ("PX-CMD",)),
    "ruby_marshal": ("other", "Ruby:新增 Marshal.load", ("PX-DESER",)),
    "go_sql": ("other", "Go:新增用字串相加組出的 SQL", ("PX-SQL",)),
    "java_sql": ("other", "Java:新增用字串相加組出的 SQL", ("PX-SQL",)),
    "csharp_sql": ("other", "C#:新增用字串相加組出的 SQL", ("PX-SQL",)),
}
PYTHON_INSERTIONS = {
    "hardcoded_secret": f"\n\nSEEDED_ACCESS_KEY_ID = '{_KEY}'\n",  # argus: ignore[SEC001] 植入測試故意放的假金鑰
    "sql_injection": "\n\ndef seeded_lookup(conn, request):\n    name = request.args.get('name')\n"
                     "    return conn.execute(\"SELECT * FROM users WHERE name = '%s'\" % name)\n",
    "command_injection": "\n\ndef seeded_ping(request):\n    import subprocess\n"
                         "    return subprocess.check_output('ping -c 1 ' + request.args.get('host'), shell=True)\n",
    "unsafe_eval": "\n\ndef seeded_calc(request):\n    return eval(request.args.get('expr'))\n",
    "unsafe_pickle": "\n\ndef seeded_load(request):\n    import pickle\n    return pickle.loads(request.get_data())\n",
    "path_via_helper": "\n\ndef seeded_read_export(name):\n    return open('/var/exports/' + name).read()\n\n\n"
                       "def seeded_download(request):\n    return seeded_read_export(request.args.get('name'))\n",
    "ssrf_via_attribute": "\n\nclass SeededFetchJob:\n    def prepare(self, request):\n        self.url = request.args.get('url')\n\n"
                          "    def run(self):\n        from urllib.request import urlopen\n        return urlopen(self.url).read()\n",
    "ssrf_via_return": "\n\ndef seeded_target(request):\n    return request.args.get('url')\n\n\n"
                       "def seeded_fetch(request):\n    from urllib.request import urlopen\n"
                       "    return urlopen(seeded_target(request)).read()\n",
    "path_via_dispatch": "\n\ndef seeded_read_any(name):\n    return open('/var/files/' + name).read()\n\n\n"
                         "SEEDED_ACTIONS = {'read': seeded_read_any}\n\n\n"
                         "def seeded_handle(request):\n    return SEEDED_ACTIONS[request.args.get('action')](request.args.get('name'))\n",
}
# 其他語言:(副檔名, 代號, 要加的程式, 加在哪裡:"end" 檔案最後 / "class" 最後一個 } 之前)
OTHER_INSERTIONS = [
    ((".js", ".jsx", ".ts", ".tsx", ".mjs"), "js_eval", "\n\nfunction seededCalc(expr) {\n  return eval(expr);\n}\n", "end"),
    ((".js", ".jsx", ".ts", ".tsx", ".mjs"), "js_html", "\n\nfunction seededShow(el, text) {\n  el.innerHTML = '<b>' + text + '</b>';\n}\n", "end"),
    ((".js", ".jsx", ".ts", ".tsx", ".mjs"), "js_sql",
     "\n\nfunction seededFind(db, name) {\n  return db.query(`SELECT * FROM users WHERE name = '${name}'`);\n}\n", "end"),
    ((".php",), "php_unserialize", "\n\nfunction seeded_load() {\n    return unserialize($_GET['data']);\n}\n", "end"),
    ((".php",), "php_system", "\n\nfunction seeded_ping($host) {\n    return system(\"ping -c 1 \" . $host);\n}\n", "end"),
    ((".rb",), "ruby_marshal", "\n\ndef seeded_load(raw)\n  Marshal.load(raw)\nend\n", "end"),
    ((".go",), "go_sql", "\n\nfunc seededQuery(name string) string {\n\treturn \"SELECT * FROM users WHERE name = '\" + name + \"'\"\n}\n", "end"),
    ((".java",), "java_sql", "\n    String seededQuery(String name) {\n        return \"SELECT * FROM users WHERE name = '\" + name + \"'\";\n    }\n", "class"),
    ((".cs",), "csharp_sql", "\n    string SeededQuery(string name) {\n        return \"SELECT * FROM Users WHERE Name = '\" + name + \"'\";\n    }\n", "class"),
]


@dataclass
class Seed:
    operator: str
    path: str
    line: int
    line_end: int
    before: str = ""
    after: str = ""
    outcome: str = "missed"
    by: list[str] = field(default_factory=list)
    watch: list[int] = field(default_factory=list)      # 這個改動會在哪些別的行出事(例如呼叫的地方)
    why: str = ""
    program: bool = False      # 規則、資料流、行為比對這些固定的檢查抓到
    ai: bool = False           # AI 審查抓到
    hint: bool = False         # 只有「這一行的邏輯被改了」的提醒(要人確認,不算抓到)


def _is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return "/tests/" in f"/{path}" or name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def _compiles(text: str) -> bool:
    try:
        compile(text, "<seeded>", "exec")
        return True
    except (SyntaxError, ValueError):
        return False


def _edit(lines: list[str], number: int, new_line: str) -> list[str]:
    changed = list(lines)
    changed[number - 1] = new_line
    return changed


def wilson(hits: int, total: int) -> tuple[float, float]:
    """比例的 95% 信賴區間(Wilson)。樣本小的時候比「比例 ± 誤差」可靠。"""
    if total == 0:
        return 0.0, 1.0
    z = 1.96
    p = hits / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return max(0.0, centre - half), min(1.0, centre + half)


def _chars(line: str, byte_offset: int) -> int:
    """ast 給的欄位位置是 UTF-8 的位元組數;切字串要用字元數。同一行前面有中文時兩者不一樣。"""
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8", "ignore"))


Mutation = tuple[str, int, str, list[int], tuple[int, int]]


def _mutations(text: str) -> list[Mutation]:
    """這個檔案裡可以改壞的地方:[(代號, 行號, 改完的那一行, 要一起看的行, 所在函式的行範圍)]。只找函式裡面的。"""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    found = _call_mutations(tree, lines)
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found += _function_mutations(fn, lines)
    valid = []
    for operator, number, new_line, watch, scope in found:
        if new_line != lines[number - 1] and _compiles("\n".join(_edit(lines, number, new_line)) + "\n"):
            valid.append((operator, number, new_line, watch, scope))
    return valid


def _line_of(lines: list[str], node: ast.AST) -> str:
    return lines[node.lineno - 1] if 0 < node.lineno <= len(lines) else ""


def _one_line(node: ast.AST) -> bool:
    return getattr(node, "lineno", 0) == getattr(node, "end_lineno", -1)


def _call_mutations(tree: ast.Module, lines: list[str]) -> list[Mutation]:
    """改掉函式名稱(呼叫的地方會找不到)、呼叫時少給最後一個參數。"""
    found: list[Mutation] = []
    functions = {n.name: n for n in tree.body if isinstance(n, ast.FunctionDef)}
    called: dict[str, list[ast.Call]] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in functions:
            called.setdefault(node.func.id, []).append(node)
    for name, calls in called.items():
        definition = functions[name]
        source = _line_of(lines, definition)
        if f"def {name}(" in source and not definition.decorator_list:
            # 範圍涵蓋定義與所有呼叫的行:同一個函式不會再被選去做「少傳參數」,兩個植入不會互相干擾
            lines_used = [definition.lineno, *(c.lineno for c in calls)]
            found.append(("undefined_name", definition.lineno, source.replace(f"def {name}(", f"def {name}_renamed(", 1),
                          [c.lineno for c in calls], (min(lines_used), max(lines_used))))
        for call in calls:
            missing = _missing_argument(definition, call, _line_of(lines, call))
            if missing is not None:
                found.append(missing)
    return found


def _missing_argument(definition: ast.FunctionDef, call: ast.Call, source: str) -> Mutation | None:
    last = call.args[-1] if call.args else None
    required = len(definition.args.args) - len(definition.args.defaults)
    if not (last is not None and not call.keywords and _one_line(call)
            and not any(isinstance(a, ast.Starred) for a in call.args)
            and len(call.args) <= required and not definition.args.vararg):
        return None
    start = _chars(source, call.args[-2].end_col_offset if len(call.args) > 1 else last.col_offset)
    return ("missing_argument", call.lineno, source[:start] + source[_chars(source, last.end_col_offset):], [],
            (call.lineno, call.lineno))


def _function_mutations(fn: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str]) -> list[Mutation]:
    """一個函式裡(不含巢狀的函式)可以改壞的地方。"""
    found: list[Mutation] = []
    scope = (fn.lineno, fn.end_lineno or fn.lineno)
    nested = {id(n) for inner in ast.walk(fn)
              if inner is not fn and isinstance(inner, (ast.FunctionDef, ast.AsyncFunctionDef))
              for n in ast.walk(inner)}
    handlers = []
    for node in ast.walk(fn):
        if id(node) in nested or not hasattr(node, "lineno"):
            continue
        source = _line_of(lines, node)
        if isinstance(node, ast.Try):
            handlers += node.handlers
        if isinstance(node, (ast.If, ast.While)) and _one_line(node.test) and "__name__" not in source:
            found += _condition_mutations(node, source, scope)
        else:
            found += _statement_mutations(node, source, scope)
    for handler in handlers:
        for statement in handler.body:
            source = _line_of(lines, statement)
            if isinstance(statement, ast.Raise) and _one_line(statement) and source.strip().startswith("raise"):
                indent = source[:len(source) - len(source.lstrip())]
                found.append(("swallowed_exception", statement.lineno, indent + "pass", [], scope))
    return found


def _condition_mutations(node: ast.If | ast.While, source: str, scope: tuple[int, int]) -> list[Mutation]:
    """條件:== 與 != 對調、邊界(< 與 <=)、and 與 or 對調、整個條件反過來。"""
    test = node.test
    if isinstance(test, ast.Compare) and len(test.ops) == 1:
        return _compare_mutations(node.lineno, test.ops[0], source, scope)
    if isinstance(test, ast.BoolOp) and len(test.values) == 2:
        old, new = (" and ", " or ") if isinstance(test.op, ast.And) else (" or ", " and ")
        if source.count(old) == 1 and source.count(new) == 0:
            return [("bool_swap", node.lineno, source.replace(old, new, 1), [], scope)]
        return []
    if isinstance(node, ast.If) and isinstance(test, (ast.Name, ast.Attribute, ast.Call)):
        begin, end = _chars(source, test.col_offset), _chars(source, test.end_col_offset)
        negated = source[:begin] + "not (" + source[begin:end] + ")" + source[end:]
        return [("negated_condition", node.lineno, negated, [], scope)]
    return []


def _compare_mutations(number: int, op: ast.cmpop, source: str, scope: tuple[int, int]) -> list[Mutation]:
    found: list[Mutation] = []
    if isinstance(op, ast.Eq) and source.count("==") == 1:
        found.append(("flipped_condition", number, source.replace("==", "!=", 1), [], scope))
    elif isinstance(op, ast.NotEq) and source.count("!=") == 1:
        found.append(("flipped_condition", number, source.replace("!=", "==", 1), [], scope))
    for kind, old, new in ((ast.LtE, " <= ", " < "), (ast.GtE, " >= ", " > "),
                           (ast.Lt, " < ", " <= "), (ast.Gt, " > ", " >= ")):
        if isinstance(op, kind) and source.count(old) == 1 and "->" not in source:
            found.append(("boundary", number, source.replace(old, new, 1), [], scope))
    return found


def _statement_mutations(node: ast.AST, source: str, scope: tuple[int, int]) -> list[Mutation]:
    """range(n) 多跑一圈、回傳的 True 與 False 對調、加法變減法。"""
    if isinstance(node, ast.For) and isinstance(node.iter, ast.Call) and isinstance(node.iter.func, ast.Name) \
            and node.iter.func.id == "range" and len(node.iter.args) == 1 and not node.iter.keywords \
            and _one_line(node.iter):
        cut = _chars(source, node.iter.args[0].end_col_offset)
        return [("off_by_one", node.lineno, source[:cut] + " + 1" + source[cut:], [], scope)]
    if isinstance(node, ast.Return) and isinstance(node.value, ast.Constant) \
            and isinstance(node.value.value, bool) and source.strip() in ("return True", "return False"):
        flipped = "return False" if node.value.value else "return True"
        return [("wrong_return", node.lineno, source.replace(source.strip(), flipped, 1), [], scope)]
    if _simple_addition(node, source):
        return [("arithmetic", node.lineno, source.replace(" + ", " - ", 1), [], scope)]
    return []


def _simple_addition(node: ast.AST, source: str) -> bool:
    """一行的 return a + b 或 x = a + b(兩邊是名稱、屬性、常數或呼叫,不是字串或清單的相加)。"""
    return isinstance(node, (ast.Return, ast.Assign)) and isinstance(node.value, ast.BinOp) \
        and isinstance(node.value.op, ast.Add) and _one_line(node) and source.count(" + ") == 1 \
        and not re.search(r"[\"'\[]", source) \
        and all(isinstance(side, (ast.Name, ast.Attribute, ast.Constant, ast.Call))
                for side in (node.value.left, node.value.right))


_SKIP_FOLDERS = ("node_modules", "venv", "__pycache__", "dist", "build", "vendor")


def _listing(project: Path) -> list[Path]:
    """專案裡可以放樣本的檔案。不走進套件、快取與隱藏的資料夾(用 rglob 會把 node_modules 整個列出來才過濾)。"""
    found = []
    from codereview.discovery import prune_default

    for folder, folders, names in os.walk(project):
        prune_default(folder, folders)              # 第 38 代:和檢測同一套預設略過的資料夾(備份、套件、巢狀的 worktree)
        folders[:] = sorted(d for d in folders if not d.startswith(".") and d not in _SKIP_FOLDERS)
        for name in names:
            path = Path(folder) / name
            # 符號連結不列:沿著連結寫回會改到副本以外的檔案
            if not name.startswith(".") and not path.is_symlink() and path.is_file() \
                    and not _is_test(path.relative_to(project).as_posix()):
                found.append(path)
    return sorted(found)


def _project_files(project: Path, suffixes: tuple[str, ...], listing: list[Path] | None = None) -> list[Path]:
    """listing:已經列好的檔案(同一輪要查好幾種副檔名時只走一次資料夾)。"""
    return [p for p in (_listing(project) if listing is None else listing) if p.suffix.lower() in suffixes]


def _append_snippet(texts: dict[Path, str], project: Path, path: Path, operator: str, snippet: str,
                    where: str = "end") -> Seed | None:
    """把一段新的程式碼加到檔案最後(where="class":加在最後一個「}」之前)。回傳植入的紀錄;加不進去是 None。"""
    base = texts[path].rstrip("\n")
    if where == "class":
        cut = base.rfind("}")
        if cut < 0:
            return None
        head, tail = base[:cut].rstrip("\n"), base[cut:]
        start = head.count("\n") + 2
        texts[path] = head + "\n" + snippet.strip("\n") + "\n" + tail + "\n"
        end = start + snippet.strip("\n").count("\n")
    else:
        leading = len(snippet) - len(snippet.lstrip("\n"))
        start = base.count("\n") + 1 + leading
        texts[path] = base + snippet
        end = texts[path].count("\n")
    return Seed(operator, path.relative_to(project).as_posix(), start, end, "(新增)", snippet.strip().splitlines()[0].strip())


def _pick_mutations(project: Path, texts: dict[Path, str], candidates: dict[str, list[tuple]], per_operator: int,
                    rng: random.Random) -> tuple[list[Seed], dict[Path, dict[int, str]]]:
    """每種改法隨機抽幾處:一個函式最多改一處,改完還要能編譯。回傳 (植入的紀錄, {檔案: {行號: 改過的那一行}})。"""
    seeds: list[Seed] = []
    taken: dict[Path, list[tuple[int, int]]] = {}
    edits: dict[Path, dict[int, str]] = {}
    for operator in OPERATORS:
        pool = candidates.get(operator, [])
        rng.shuffle(pool)
        picked = 0
        for path, number, new_line, watch, scope in pool:
            if picked >= per_operator:
                break
            if any(a <= scope[1] and scope[0] <= b for a, b in taken.get(path, [])):
                continue                                    # 這個函式已經改過一處了
            trial = dict(edits.get(path, {}))
            trial[number] = new_line
            lines = texts[path].splitlines()
            if not _compiles("\n".join(trial.get(i + 1, line) for i, line in enumerate(lines)) + "\n"):
                continue
            edits[path] = trial
            taken.setdefault(path, []).append(scope)
            picked += 1
            seeds.append(Seed(operator, path.relative_to(project).as_posix(), number, number,
                              lines[number - 1].strip(), new_line.strip(), watch=watch))
    return seeds, edits


def plant(project: Path, per_operator: int = PER_OPERATOR, seed: int = 0) -> list[Seed]:
    """在 project(一定要是副本)裡植入 bug。位置用 seed 隨機抽;一個函式最多改一處。"""
    rng = random.Random(seed)
    texts: dict[Path, str] = {}
    listing = _listing(project)                 # 整個資料夾只走這一次
    for path in _project_files(project, (".py",), listing):
        try:
            texts[path] = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
    candidates: dict[str, list[tuple]] = {}
    for path in sorted(texts):
        for operator, number, new_line, watch, scope in _mutations(texts[path]):
            candidates.setdefault(operator, []).append((path, number, new_line, watch, scope))
    seeds, edits = _pick_mutations(project, texts, candidates, per_operator, rng)
    for path, changes in edits.items():
        lines = texts[path].splitlines()
        texts[path] = "\n".join(changes.get(i + 1, line) for i, line in enumerate(lines)) + "\n"

    def append(path: Path, operator: str, snippet: str, where: str = "end") -> None:
        seed = _append_snippet(texts, project, path, operator, snippet, where)
        if seed is not None:
            seeds.append(seed)

    hosts = sorted(texts, key=lambda p: (-len(texts[p]), p.as_posix()))[:12]
    rng.shuffle(hosts)
    for index, (operator, snippet) in enumerate(PYTHON_INSERTIONS.items()):
        if hosts:
            append(hosts[index % len(hosts)], operator, snippet)
    for suffixes, operator, snippet, where in OTHER_INSERTIONS:
        others = _project_files(project, suffixes, listing)
        if not others:
            continue
        host = rng.choice(others)
        if host not in texts:
            try:
                texts[host] = host.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                continue
        append(host, operator, snippet, where)
    for path, text in texts.items():
        path.write_text(text, encoding="utf-8")
    return seeds


def _reacts_near(d: dict, spots: list[tuple[int, int]]) -> bool:
    """這個新出現的問題算不算「在植入的那幾行有反應」。行為比對(BEH003)的範圍本來就是整個函式,一律算。"""
    if d["rule_id"] == "BEH003":
        return True
    end_line = d.get("line_end", d["line_start"])
    touches = any(d["line_start"] <= end + LINE_TOLERANCE and end_line >= start - LINE_TOLERANCE for start, end in spots)
    # 整個函式或整個檔案的問題(太長、太複雜)不算在「這一行有反應」
    return touches and (end_line - d["line_start"] <= 30 or d["rule_id"].startswith("BEH"))


def evaluate(seeds: list[Seed], new_findings: list[dict], covered: dict[str, list[int]] | None = None,
             risky: list[dict] | None = None) -> None:
    covered = covered or {}
    flagged = {(item["path"], item["line"]) for item in risky or []}
    by_path: dict[str, list[dict]] = {}
    for d in new_findings:
        by_path.setdefault(d["file_path"], []).append(d)
    for seed in seeds:
        spots = [(seed.line, seed.line_end)] + [(number, number) for number in seed.watch]
        near = [d for d in by_path.get(seed.path, []) if _reacts_near(d, spots)]
        expected = OPERATORS[seed.operator][2]
        hits = [d for d in near if d["rule_id"].startswith(expected)]
        seed.by = sorted({d["rule_id"] for d in (hits or near)})
        seed.outcome = "caught" if hits else "weak" if near else "missed"
        seed.program, seed.ai = split_sources([d["rule_id"] for d in hits])
        seed.hint = any((seed.path, number) in flagged for number in range(seed.line - 1, seed.line_end + 2))
        if seed.outcome != "caught" and OPERATORS[seed.operator][0] == "logic":
            reached = seed.line in set(covered.get(seed.path, ()))
            seed.why = ("模擬資料有執行到這一行,但回傳值與操作沒有變:這個改動在這幾組資料下看不出差別。" if reached
                        else "模擬資料沒有執行到這一行,所以行為比對看不到它。")


def split_sources(rule_ids) -> tuple[bool, bool]:
    """(固定的檢查有沒有抓到, AI 有沒有抓到)。"""
    ids = list(rule_ids)
    return any(not r.startswith("AI-") for r in ids), any(r.startswith("AI-") for r in ids)


def columns(rows: list[dict], expected_of=None) -> dict:
    """把每一個植入的 bug 分到四欄:只有程式抓到、只有 AI 抓到、兩邊都抓到、都沒抓到。"""
    both = sum(1 for r in rows if r.get("program") and r.get("ai"))
    program = sum(1 for r in rows if r.get("program"))
    ai = sum(1 for r in rows if r.get("ai"))
    return {"program": program, "ai": ai, "both": both, "programOnly": program - both, "aiOnly": ai - both,
            "hintOnly": sum(1 for r in rows if r.get("hint") and r.get("outcome") != "caught")}


def _ai_focus(root: Path, per_operator: int, seed: int) -> tuple[str, ...]:
    """用 AI 時只審查會被植入的那些檔案:先在另一份副本上抽一次(位置由亂數種子決定,所以兩次一樣)。"""
    from codereview.trial.runner import prepare_sandbox, remove_sandbox

    probe = prepare_sandbox(root)
    try:
        return tuple(sorted({s.path for s in plant(probe, per_operator=per_operator, seed=seed)}))
    finally:
        remove_sandbox(probe)


def _seed_row(s: Seed) -> dict:
    """結果表的一列:植入了什麼、在哪裡、有沒有被抓到、被誰抓到。"""
    kind = OPERATORS[s.operator][0]
    return {"operator": s.operator, "label": OPERATORS[s.operator][1], "kind": kind, "kindLabel": KIND_LABELS[kind],
            "path": s.path, "line": s.line, "before": s.before[:160], "after": s.after[:160], "outcome": s.outcome,
            "outcomeLabel": OUTCOME_LABELS[s.outcome], "by": s.by, "why": s.why, "program": s.program, "ai": s.ai,
            "hint": s.hint}


def _by_kind(seeds: list[Seed]) -> list[dict]:
    """每一類 bug(邏輯、資安…)各自的統計;沒有植入的類別不列。"""
    kinds = []
    for kind, label in KIND_LABELS.items():
        mine = [s for s in seeds if OPERATORS[s.operator][0] == kind]
        if mine:
            kinds.append({"kind": kind, "label": label, **_tally(mine)})
    return kinds


def _tally(items: list[Seed]) -> dict:
    """植入了幾個、各種結果幾個、抓到的比例與信賴區間。"""
    counts = {key: sum(1 for s in items if s.outcome == key) for key in OUTCOME_LABELS}
    low, high = wilson(counts["caught"], len(items))
    return {"planted": len(items), **counts, "rate": round(counts["caught"] / len(items), 3) if items else None,
            "low": round(low, 3), "high": round(high, 3), "interval": f"{low:.0%} 到 {high:.0%}" if items else "—"}


def _notes(seeds: list[Seed], kinds: list[dict], total: dict, seed: int, behaviour: bool, mode: str, provider,
           focus: tuple[str, ...]) -> list[str]:
    """植入測試結果的說明:怎麼做的、樣本多小、邏輯錯誤靠什麼抓、AI 看了哪些檔案。"""
    notes = ["植入與檢測都在暫存的副本上進行,原本的專案沒有被更動。",
             f"位置是隨機抽的(亂數種子 {seed});同一個種子每次抽到同樣的位置。樣本只有 {total['planted']} 個,"
             "所以請看信賴區間,不要只看比例。"]
    logic = next((k for k in kinds if k["kind"] == "logic"), None)
    if logic:
        unreached = sum(1 for s in seeds if OPERATORS[s.operator][0] == "logic" and s.outcome != "caught"
                        and "沒有執行到" in s.why)
        notes.append(f"邏輯錯誤植入 {logic['planted']} 個、抓到 {logic['caught']} 個"
                     + ("(靠行為比對:同樣的輸入,結果和基準不同)" if behaviour else "(這次沒有做行為比對)")
                     + f"。沒抓到的裡面,{unreached} 個是模擬資料沒有執行到那一行。"
                     + ("這次沒有用 AI。" if mode == "quick" else ""))
    if provider is not None and mode != "quick":
        notes.append(f"AI({getattr(provider, 'name', '')} 的 {getattr(provider, 'model', '')})只審查了被植入的 {len(focus)} 個檔案,"
                     "植入前後各一次。")
    if not seeds:
        notes.append("這個專案裡找不到可以植入的程式。")
    return notes


def run(root: Path | str, mode: str = "quick", provider=None, runner=None, progress=None,
        behaviour: bool = True, seed: int = 0, per_operator: int = PER_OPERATOR) -> dict:
    """對 root 的副本做植入測試。root 本身不會被更動。"""
    from codereview.scan import ScanOptions, run_scan
    from codereview.storage.db import Store
    from codereview.trial.runner import prepare_sandbox, remove_sandbox

    steps = 5
    position = {"index": 0, "text": ""}

    def say(text: str) -> None:
        position["index"] += 1
        position["text"] = text
        if progress:
            progress(f"步驟 {position['index']}/{steps}:{text}")

    def inner(stage: str) -> None:
        # 檢測自己的進度(例如「AI 審查 3/16:某個檔案」)接在這一步後面,畫面上才看得出來還在跑
        if progress:
            progress(f"步驟 {position['index']}/{steps}:{position['text']} — {stage}")

    root = Path(root)
    say("複製專案")
    sandbox = prepare_sandbox(root)
    try:
        store = Store("sqlite://")
        kwargs = {"runner": runner} if runner is not None else {}
        kwargs["progress"] = inner
        focus = _ai_focus(root, per_operator, seed) if provider is not None and mode != "quick" else ()
        # 植入測試要比完全部的函式,結果才不會隨電腦忙不忙而變:行為比對的時間上限放寬
        kwargs["options"] = ScanOptions(behaviour=behaviour, ai_only=focus, behaviour_budget=1800.0)
        say("檢測沒有植入 bug 的副本(基準)")
        run_scan(sandbox, store, mode=mode, provider=provider, **kwargs)
        say("植入已知的 bug")
        seeds = plant(sandbox, per_operator=per_operator, seed=seed)
        say("再檢測一次")
        result = run_scan(sandbox, store, mode=mode, provider=provider, **kwargs)
        say("比對每一個植入的 bug 有沒有被報出來")
        fresh = [f.to_dict() for f in (result.diff.new + result.diff.reappeared)] if result.diff else []
        state = result.extra.get("behaviour") or {}
        changed = result.extra.get("changes") or {}
        evaluate(seeds, fresh, state.get("covered"), changed.get("risky"))
        health = [scan["health_score"] for scan in store.scans_of(sandbox)]
    finally:
        from codereview.storage import snapshots

        snapshots.forget(sandbox)
        remove_sandbox(sandbox)

    kinds = _by_kind(seeds)
    total = _tally(seeds)
    rows = [_seed_row(s) for s in seeds]
    for kind in kinds:
        kind.update(columns([r for r in rows if r["kind"] == kind["kind"]]))
    total.update(columns(rows))
    order = list(KIND_LABELS)
    rows.sort(key=lambda r: (order.index(r["kind"]), {"missed": 0, "weak": 1, "caught": 2}[r["outcome"]],
                             r["path"], r["line"]))
    notes = _notes(seeds, kinds, total, seed, behaviour, mode, provider, focus)
    return {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "root": str(root), "mode": mode, "seed": seed,
        "behaviour": behaviour, "total": total, "kinds": kinds, "seeds": rows, "notes": notes,
        "filesChanged": len(changed.get("changed", [])), "scoreBefore": health[0] if health else None,
        "scoreAfter": health[-1] if health else None, "newFindings": len(fresh),
        "behaviourState": {k: v for k, v in state.items() if k not in ("baseline", "observed", "covered", "aiCases")},
    }


def summary_text(result: dict) -> str:
    total = result["total"]
    lines = [f"植入測試({'快速' if result['mode'] == 'quick' else result['mode']}檢測,亂數種子 {result.get('seed', 0)}):"
             f"植入 {total['planted']} 個,抓到 {total['caught']} 個,有反應 {total['weak']} 個,沒抓到 {total['missed']} 個。",
             f"抓到的比例 {total['rate']:.0%},95% 信賴區間 {total['interval']}。" if total["planted"] else "",
             f"健康分數:植入前 {result['scoreBefore']},植入後 {result['scoreAfter']};新增 {result['newFindings']} 個問題。", ""]
    for kind in result["kinds"]:
        lines.append(f"{kind['label']}:植入 {kind['planted']},抓到 {kind['caught']},有反應 {kind['weak']},"
                     f"沒抓到 {kind['missed']}(95% 信賴區間 {kind['interval']})")
    lines.append("")
    for seed in result["seeds"]:
        lines.append(f"  [{seed['outcomeLabel']}] {seed['path']}:{seed['line']} {seed['label']}"
                     + (f"({'、'.join(seed['by'])})" if seed["by"] else "") + (f" — {seed['why']}" if seed.get("why") else ""))
    return "\n".join(lines + [""] + result["notes"])


def result_path(root: Path | str) -> Path:
    from codereview.storage.db import data_dir
    key = hashlib.sha256(str(Path(root).resolve()).encode("utf-8")).hexdigest()[:16]
    return data_dir() / "seeded" / f"{key}.json"


def save(result: dict) -> Path:
    path = result_path(result["root"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load(root: Path | str) -> dict:
    try:
        return json.loads(result_path(root).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
