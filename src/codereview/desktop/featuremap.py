"""功能地圖:從「介面上看得到的東西」出發,把它牽涉到的程式、資料表、資料流都找出來。

一張有方向的關聯圖,節點有六種:
  screen   畫面(一個 QML 檔)                      例:總覽、問題清單
  action   畫面上的按鈕、開關、選項(介面上的中文字)  例:「開始標準檢測」
  function 函式或方法(中文說明由名稱推出來)         例:start_scan(開始檢測)
  module   檔案(模組)
  table    資料表
  data     資料的來源或去向(外部輸入、寫入檔案、執行指令…)
線的方向就是「誰用到誰、資料往哪裡走」:
  畫面 → 按鈕(畫面上有這個按鈕);按鈕 → 函式(按下去呼叫);畫面 → 函式(畫面顯示的資料由它算出來);
  函式 → 函式(呼叫);函式 → 資料表(寫入);資料表 → 函式(被讀出來);資料來源 → 函式;函式 → 資料去向;
  函式 → 模組(屬於哪個檔案)。

資料來自一次檢測存下來的結果(函式、呼叫、資料表、資料流),再加上直接讀專案裡的 QML 檔(介面)。
不是 QML 的專案沒有「畫面」與「按鈕」,只有程式、資料表與資料流,一樣可以搜尋與往外找。
"""
from __future__ import annotations

import ast
import math
import re
from collections import defaultdict
from pathlib import Path

from codereview.desktop import flowlabels
from codereview.parsing.python_parser import module_name

KINDS = ("screen", "action", "function", "module", "table", "data")
KIND_LABELS = {"screen": "畫面", "action": "按鈕與選項", "function": "函式", "module": "模組", "table": "資料表",
               "data": "資料來源與去向"}
MAX_NODES = 220                   # 圖上最多幾個節點(再多就看不清楚,也畫不動)
PER_HOP = 70                      # 每一階最多加幾個
_CONTROL = re.compile(r"^\s*(\w*(?:Button|CheckBox|Check|Switch|MenuItem|Segmented|Picker|Tab|Radio|RadioButton|ComboBox|Combo|"
                      r"Field|Slider|Delegate|Chip|Toggle))\s*\{")
_TEXT = re.compile(r"(?<![\w.])(?:text|label|title|placeholderText)\s*:\s*(?:qsTr\(|\w+\.tr?\()?\s*\"((?:[^\"\\]|\\.)+)\"")
# 介面上的字:qsTr("…")、自己做的翻譯函式(I18n.t("…"))、或直接寫在 text: "…" 上的
_ANY_TEXT = re.compile(r"(?:qsTr|qsTranslate|\b\w+\.tr?)\(\s*\"((?:[^\"\\]|\\.)+)\""
                       r"|(?<![\w.])(?:text|title|label|tooltip|placeholderText)\s*:\s*\"((?:[^\"\\]|\\.)+)\"")
_LITERAL = re.compile(r"\"((?:[^\"\\]|\\.)+)\"")
_TRANSLATED = re.compile(r"(?:qsTr|qsTranslate|\b\w+\.tr?)\(\s*\"((?:[^\"\\]|\\.)+)\"")


def _pick_literal(text: str, start: int) -> str:
    """運算式裡顯示出來的字:先找翻譯函式裡的,再找一般的字串;拿來比較的(=== "en")不算。"""
    found = _TRANSLATED.search(text, start)
    if found:
        return found.group(1)
    for match in _LITERAL.finditer(text, start):
        before, after = text[:match.start()].rstrip(), text[match.end():].lstrip()
        if before.endswith(("==", "!=", "===", "!==")) or after.startswith(("==", "!=")):
            continue
        return match.group(1)
    return ""


def _ui_strings(text: str) -> list[str]:
    return [a or b for a, b in _ANY_TEXT.findall(text)]
_CONTEXT_NAME = re.compile(r"""setContextProperty\(\s*["'](\w+)["']|@QmlSingleton[\s\S]{0,200}?class (\w+)|"""
                           r"""qmlRegisterSingleton\w*\([^)]*?["'](\w+)["']\s*,\s*[\w.]+\s*\)""")


def _bridge_names(root: Path, python_paths: list[str]) -> list[str]:
    """QML 用來呼叫 Python 的名稱:setContextProperty 註冊的、QML 單例,再加上常見的 Backend。"""
    names = {"Backend"}
    for path in python_paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "setContextProperty" in text or "Singleton" in text:
            for groups in _CONTEXT_NAME.findall(text):
                names.update(g for g in groups if g)
    return sorted(names)


def context_names(root: Path, python_paths: list[str]) -> list[str]:
    """Python 用 setContextProperty 塞給 QML 的名稱(畫畫面時要先給空值,不然畫面整片出錯)。"""
    names = set()
    for path in python_paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "setContextProperty" in text:
            names.update(re.findall(r"""setContextProperty\(\s*["'](\w+)["']""", text))
    return sorted(names)


def context_defaults(root: Path, python_paths: list[str]) -> list[list]:
    """setContextProperty 塞給 QML 的名稱,以及畫畫面時給的預設值(看塞進去的是什麼猜型別):
    字串("…".join、f"…"、"…")給空字串、真假(bool、not、True/False、比較)給 False、數字給 0,其他(物件)給 None。
    給對型別,畫面才會顯示「正常的空狀態」,而不是「設定還沒做好」之類的錯誤畫面。"""
    found: dict[str, object] = {}
    pattern = re.compile(r"""setContextProperty\(\s*["'](\w+)["']\s*,\s*(.+?)\)\s*(?:#.*)?$""")
    for path in python_paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "setContextProperty" not in text:
            continue
        for line in text.splitlines():
            match = pattern.search(line)
            if not match:
                continue
            name, expr = match.group(1), match.group(2).strip()
            if re.match(r"""^(?:f?["']|str\(|.*\.join\(|.*\.format\()""", expr):
                value: object = ""
            elif re.match(r"^(?:True|False|bool\(|not\s)", expr) or re.search(r"\s(?:==|!=|<=|>=|in|is)\s", expr):
                value = False
            elif re.match(r"^-?\d+(?:\.\d+)?$|^(?:int|float|len)\(", expr):
                value = 0
            else:
                value = None
            found.setdefault(name, value)
    return [[name, value] for name, value in sorted(found.items())]


def _bridge_patterns(names: list[str]) -> tuple[re.Pattern, re.Pattern]:
    alt = "|".join(re.escape(n) for n in names)
    return re.compile(rf"\b(?:{alt})\.(\w+)\s*\("), re.compile(rf"\b(?:{alt})\.(\w+)\b(?!\s*\()")
_SKIP_DATA = {"param", "return", "log", "self"}
_DATA_LABELS = {"http": "外部請求", "user": "使用者輸入", "argv": "指令列參數", "env": "環境變數", "file": "檔案",
                "db": "資料庫", "command": "執行指令", "network": "網路", "template": "網頁輸出", "response": "回應"}


def _without_comment(line: str) -> str:
    """拿掉一行 QML / JavaScript 的 // 註解;引號裡的 // 不算。"""
    quote, i = "", 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "\"'`":
            quote = ch
        elif line.startswith("//", i):
            return line[:i]
        i += 1
    return line


def _qml_blocks(lines: list[str]):
    """(種類, 開始行, 結束行) 的區塊;用大括號配對。只抓會操作的元件(按鈕、開關…)。"""
    stack, depth, out = [], 0, []
    for number, line in enumerate(lines, 1):
        code = _without_comment(line)                 # 字串裡的 //(網址)不是註解
        match = _CONTROL.match(code)
        if match:
            stack.append((match.group(1), number, depth))
        depth += code.count("{") - code.count("}")
        while stack and depth <= stack[-1][2]:
            kind, start, _ = stack.pop()
            out.append((kind, start, number))
    return out


def _clean(text: str) -> str:
    text = re.sub(r"%\d", "…", text).replace("\\n", " ").strip()
    return text[:40]


# 顯示的字:text、label、title 優先;只有圖示的按鈕用 Accessible.name 或 tooltip
_LABEL_START = re.compile(r"(?<![\w.])(?:text|label|title|tooltip)\s*:\s*|\bAccessible\.name\s*:\s*")
_CONTINUES = ("?", ":", "+", "&&", "||", "(", ",")


def _expression_at(body: str, i: int) -> str:
    """從 body[i] 開始取出一個 QML 屬性的整個運算式(可能跨好幾行,遇到行尾的 ? : + 之類會接下一行)。"""
    depth, quote, expr = 0, "", []
    while i < len(body):
        ch = body[i]
        if quote:
            if ch == "\\":
                expr.append(body[i:i + 2])
                i += 2
                continue
            if ch == quote:
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                break
            depth -= 1
        elif ch in "\n;" and depth == 0 and _expression_ends(ch, "".join(expr).rstrip(), body[i + 1:].lstrip()):
            break
        expr.append(ch)
        i += 1
    return "".join(expr)


def _expression_ends(ch: str, done: str, rest: str) -> bool:
    return ch == ";" or not (done.endswith(_CONTINUES) or rest.startswith(_CONTINUES))


def _last_else(text: str) -> int:
    """最後一個在最外層的「:」(三元運算的「否則」)的位置;沒有是 -1。"""
    depth, quote, last = 0, "", -1
    for j, ch in enumerate(text):
        if quote:
            if ch == quote and text[j - 1] != "\\":
                quote = ""
        elif ch in "\"'":
            quote = ch
        elif ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == ":" and depth == 0:
            last = j
    return last


def _label(body: str) -> str:
    """一個控制項上顯示的字。text 常常是條件式(忙的時候一句、平常一句):取最後一個分支裡的字,那是平常看到的。
    例如 text: busy ? qsTr("計算中…") : qsTr("開始%1檢測").arg(...) 取「開始%1檢測」。"""
    def rank(m: re.Match) -> tuple[int, int]:
        key = m.group(0)
        return (0 if key.startswith(("text", "label", "title")) else 1 if key.startswith("Accessible") else 2, m.start())

    starts = sorted(_LABEL_START.finditer(body), key=rank)
    for start in starts:
        text = _expression_at(body, start.end())
        if '"' not in text:
            continue
        last = _last_else(text)
        found = _pick_literal(text, last + 1) or _pick_literal(text, 0)
        if found:
            return found
    found = _TEXT.search(body)
    return found.group(1) if found else ""


def _read_sources(root: Path, qml_paths: list[str]) -> dict[str, str]:
    sources: dict[str, str] = {}
    for path in qml_paths:
        try:
            sources[path] = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
    return sources


def _wrapper_singletons(sources: dict[str, str], names: list[str]) -> list[str]:
    """QML 自己包一層的單例(例如 Api.qml 裡呼叫 backend,其他頁面呼叫 Api.xxx):單例的名字也算通往後端的入口。
    照檔案的順序找,先找到的單例也算入口(和原本一個一個加進去的結果一樣)。"""
    found: list[str] = []
    for path, text in sources.items():
        stem = Path(path).name.split(".")[0]
        known = names + found
        if "pragma Singleton" in text and stem not in known and any(f"{n}." in text for n in known):
            found.append(stem)
    return found


def _instances(lines: list[str]) -> dict[str, str]:
    """這個畫面裡放了哪些別的元件(有 id 的):按鈕寫 startDialog.open() 就是打開 StartScanDialog。回傳 {id: 型別}。"""
    instances = {}
    for i, row in enumerate(lines):
        typed = re.match(r"^\s*([A-Z]\w*)\s*\{(.*)$", row)
        if not typed:
            continue
        same_line = re.search(r"\bid\s*:\s*(\w+)", typed.group(2))
        next_line = re.match(r"^\s*id\s*:\s*(\w+)", lines[i + 1]) if i + 1 < len(lines) else None
        found = same_line or next_line
        if found:
            instances[found.group(1)] = typed.group(1)
    return instances


def _local_functions(body: str, functions: dict[str, str]) -> list[str]:
    """按鈕常常呼叫這個檔案裡的函式(onClicked: page.save()),函式裡才呼叫後端:往下找兩層,回傳那些函式的內容。"""
    used: list[str] = []
    seen, todo = set(), [body]
    for _level in range(2):
        nxt = []
        for chunk in todo:
            for name in _LOCAL_CALL.findall(chunk):
                if name in functions and name not in seen:
                    seen.add(name)
                    nxt.append(functions[name])
                    used.append(functions[name])
        todo = nxt
    return used


def read_ui(root: Path, qml_paths: list[str], bridges: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """讀 QML:回傳 (畫面, 按鈕)。畫面 {path, label, sub, props};按鈕 {path, line, label, kind, calls}。"""
    screens, actions = [], []
    names = list(bridges or ["Backend"])
    sources = _read_sources(root, qml_paths)
    names += _wrapper_singletons(sources, names)
    call_re, prop_re = _bridge_patterns(names)
    # QML 單例(pragma Singleton)裡的函式:很多專案把邏輯寫在這裡(Store.quickIssue()),再由它呼叫 Python
    singletons = {Path(path).name.split(".")[0]: set(_qml_functions(text))
                  for path, text in sources.items() if "pragma Singleton" in text}
    logic_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in singletons) + r")\.(\w+)\s*\(") if singletons else None

    def bridge_calls(body: str) -> set[str]:
        # 直接呼叫 Backend.xxx(...),或用名稱轉呼叫:Api.call("listCases", …) 算呼叫 listCases
        return set(call_re.findall(body)) - _DISPATCH | set(_STRING_CALL.findall(body))

    for path, text in sources.items():
        if not any(f"{n}." in text for n in names) or "pragma Singleton" in text:
            continue                                  # 不碰後端的元件(純外觀)與入口單例本身不算畫面
        lines = text.splitlines()
        stem = Path(path).name.split(".")[0]
        titles = _TEXT.findall(text)
        props = sorted(set(prop_re.findall(text)) - set(call_re.findall(text)))
        functions = _qml_functions(text)
        instances = _instances(lines)
        screens.append({"path": path, "label": stem, "sub": _clean(titles[0]) if titles else "", "props": props[:60],
                        "texts": "\n".join(_clean(x) for x in _ui_strings(text)[:120])})
        for kind, start, end in _qml_blocks(lines):
            body = "\n".join(lines[start - 1:end])
            label = _label(body)
            if not label:
                continue
            used = [body] + _local_functions(body, functions)
            calls = set().union(*(bridge_calls(chunk) for chunk in used))
            code = "\n".join(used)
            opens = _opened(instances, code)
            logic = _singleton_logic(logic_re, singletons, code)
            if calls or opens or logic:
                actions.append({"path": path, "line": start, "label": _clean(label), "kind": kind, "calls": sorted(calls),
                                "opens": opens, "logic": [list(x) for x in logic]})
    return screens, actions


def _opened(instances: dict[str, str], code: str) -> list[str]:
    """按鈕打開了哪些元件(startDialog.open()、.show()、visible = true)。"""
    return sorted({kind_name for ident, kind_name in instances.items()
                   if re.search(rf"\b{re.escape(ident)}\s*\.\s*(?:open|show|visible\s*=\s*true)", code)})


def _singleton_logic(logic_re, singletons: dict[str, set[str]], code: str) -> list[tuple[str, str]]:
    """按鈕呼叫了 QML 單例裡的哪些函式(Store.quickIssue())。"""
    return sorted({(s, f) for s, f in logic_re.findall(code) if f in singletons[s]}) if logic_re else []


_STRING_CALL = re.compile(r"\b\w+\.(?:call|invoke|request|callAsync)\(\s*[\"'](\w+)[\"']")
_DISPATCH = {"call", "invoke", "request", "callAsync"}
_LOCAL_CALL = re.compile(r"(?<![\w.\"'])(?:\w+\.)?(\w+)\s*\(")
_FUNCTION = re.compile(r"\bfunction\s+(\w+)\s*\([^)]*\)\s*\{")


def read_logic(root: Path, qml_paths: list[str], bridges: list[str]) -> list[dict]:
    """QML 單例裡的函式(介面的邏輯層):每個函式的位置、呼叫的其他單例函式、呼叫的 Python(橋接物件的方法)。
    回傳 [{path, stem, name, line, logic: [(單例, 函式)], calls: [方法名稱]}]。"""
    sources = {}
    for path in qml_paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "pragma Singleton" in text:
            sources[path] = text
    stems = {Path(path).name.split(".")[0]: path for path in sources}
    spans = {stem: _qml_function_spans(sources[path]) for stem, path in stems.items()}
    bridge_only = [n for n in bridges if n not in stems]
    call_re = _bridge_patterns(bridge_only)[0] if bridge_only else None
    other_re = re.compile(r"\b(" + "|".join(re.escape(s) for s in stems) + r")\.(\w+)\s*\(") if stems else None
    out = []
    for stem, path in stems.items():
        own = spans[stem]
        for name, (line, body) in own.items():
            logic = {(stem, n) for n in _LOCAL_CALL.findall(body) if n in own and n != name}
            if other_re:
                logic |= {(s, f) for s, f in other_re.findall(body) if f in spans.get(s, {})}
            calls = set(call_re.findall(body)) - _DISPATCH if call_re else set()
            calls |= set(_STRING_CALL.findall(body))
            out.append({"path": path, "stem": stem, "name": name, "line": line,
                        "logic": sorted(logic), "calls": sorted(calls)})
    return out


def _qml_function_spans(text: str) -> dict[str, tuple[int, str]]:
    """QML 檔案裡的 function:名稱 → (行號, 內容)。"""
    found = {}
    for match in _FUNCTION.finditer(text):
        depth, i = 1, match.end()
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        found.setdefault(match.group(1), (text.count("\n", 0, match.start()) + 1, text[match.end():i]))
    return found


def _qml_functions(text: str) -> dict[str, str]:
    """QML 檔案裡的 function name(...) { ... }:名稱 → 函式內容(大括號配對)。"""
    found = {}
    for match in _FUNCTION.finditer(text):
        depth, i = 1, match.end()
        while i < len(text) and depth:
            if text[i] == "{":
                depth += 1
            elif text[i] == "}":
                depth -= 1
            i += 1
        found.setdefault(match.group(1), text[match.end():i])
    return found


def _python_entry_points(root: Path, python_paths: list[str]) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    """介面能直接用的 Python 名稱:Slot(可以呼叫的)與 Property(可以讀的)。
    回傳 ({名稱: {函式 id}}, {屬性名稱: {它用到的方法 id}})。"""
    slots: dict[str, set[str]] = defaultdict(set)
    props: dict[str, set[str]] = defaultdict(set)
    for path in python_paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if "Slot" not in text and "Property(" not in text:
            continue
        module = module_name(path)
        defs = set(re.findall(r"^\s+def (\w+)\(", text, re.M))     # 這個檔案裡真的有的方法(屬性用到的名稱要是方法才接)
        owner = ""
        pending_slot = False
        for line in text.splitlines():
            cls = re.match(r"^class (\w+)", line)
            if cls:
                owner = cls.group(1)
                continue
            if re.match(r"^\s+@Slot\b|^\s+@pyqtSlot\b", line):
                pending_slot = True
                continue
            fn = re.match(r"^\s+def (\w+)\(", line)
            if fn:
                if pending_slot and owner:
                    slots[fn.group(1)].add(f"{module}.{owner}.{fn.group(1)}")
                pending_slot = False
                continue
            prop = re.match(r"^\s+(\w+)\s*=\s*Property\(", line)
            if prop and owner:
                # 屬性由哪個方法算出來:Property(型別, 方法名稱, …),或 lambda 裡用到的 s._方法(呼叫或當參數傳)
                used = set(re.findall(r"\bs(?:elf)?\.(_?\w+)", line))
                direct = re.match(r"^\s+\w+\s*=\s*Property\([^,]+,\s*(_?\w+)\s*[,)]", line)
                if direct:
                    used.add(direct.group(1))
                for name in used & defs:
                    props[prop.group(1)].add(f"{module}.{owner}.{name}")
    return slots, props


PY_FILE_LIMIT = 4000              # 最多讀幾個 Python 檔(超大專案只讀前面這些)
PY_SIZE_LIMIT = 1_500_000         # 單一檔案太大(產生出來的程式)不讀


def _extract(path: str, text: str) -> tuple[list, dict[str, str], list]:
    """讀一個 Python 檔:回傳 (定義 [(名稱, 行, 類別)], 匯入 {本地名稱: 完整名稱}, 每個定義用到的名稱 [(名稱, 類別, [參照])])。
    參照只記下「怎麼寫的」(name / self.attr / owner.attr),等所有檔案都讀完才解析;讀完就丟掉語法樹,大型專案才不會吃光記憶體。
    每個節點只走一次(呼叫與 import 一起收)。"""
    tree = ast.parse(text)
    mod = module_name(path)
    package = mod if path.endswith("__init__.py") else mod.rpartition(".")[0]
    table: dict[str, str] = {}
    defs, uses = [], []
    for item in tree.body:
        if isinstance(item, _FUNC_TYPES):
            defs.append((item.name, item.lineno, None))
            uses.append((item.name, None, _scan_refs(item, True, package, table)))
        elif isinstance(item, ast.ClassDef):
            for sub in item.body:
                if isinstance(sub, _FUNC_TYPES):
                    defs.append((f"{item.name}.{sub.name}", sub.lineno, item.name))
                    uses.append((f"{item.name}.{sub.name}", item.name, _scan_refs(sub, True, package, table)))
                else:
                    _scan_refs(sub, False, package, table)
        elif type(item) is ast.Import or type(item) is ast.ImportFrom:
            _note_import(item, package, table)
        elif isinstance(item, (ast.If, ast.Try)):                      # if TYPE_CHECKING: / try: import …
            _scan_refs(item, False, package, table)
    return defs, table, uses


_FUNC_TYPES = (ast.FunctionDef, ast.AsyncFunctionDef)


def _note_import(item, package: str, table: dict[str, str]) -> None:
    """把一個 import / from import 記進 table({本地名稱: 完整名稱});相對匯入依 package 換成完整名稱。"""
    if type(item) is ast.Import:
        for alias in item.names:
            if alias.asname:
                table[alias.asname] = alias.name
            else:
                table[alias.name.split(".")[0]] = alias.name.split(".")[0]
        return
    base = item.module or ""
    if item.level:
        parts = package.split(".") if package else []
        parts = parts[:max(0, len(parts) - (item.level - 1))]
        base = ".".join(parts + ([item.module] if item.module else []))
    for alias in item.names:
        table[alias.asname or alias.name] = f"{base}.{alias.name}" if base else alias.name


def _call_refs(call: ast.Call, found: set) -> None:
    """一個呼叫用到的名稱:被呼叫的,或被當成參數傳出去的方法(name 或 owner.attr)。"""
    name_t, attr_t = ast.Name, ast.Attribute
    for expr in [call.func, *call.args, *(k.value for k in call.keywords)]:
        kind = type(expr)
        if kind is name_t:
            found.add(("name", expr.id))
        elif kind is attr_t and type(expr.value) is name_t:
            found.add(("attr", expr.value.id, expr.attr))


def _scan_refs(node: ast.AST, want_calls: bool, package: str, table: dict[str, str]) -> list:
    """每個節點只走一次:收集呼叫(want_calls 時)與 import。"""
    found: set = set()
    call_t, imp_t, from_t = ast.Call, ast.Import, ast.ImportFrom
    for sub in ast.walk(node):
        kind = type(sub)
        if kind is call_t:
            if want_calls:
                _call_refs(sub, found)
        elif kind is imp_t or kind is from_t:
            _note_import(sub, package, table)
    return sorted(found)


def _extract_chunk(job: tuple[str, list[str]]) -> list:
    """子行程:讀一批檔案。回傳 [(路徑, 定義, 匯入, 用到的名稱)]。"""
    root, paths = Path(job[0]), job[1]
    out = []
    for path in paths:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
            if len(text) > PY_SIZE_LIMIT:
                continue
            out.append((path, *_extract(path, text)))
        except (OSError, SyntaxError, ValueError, RecursionError, MemoryError):
            continue
    return out


# 進度:建圖的行程會設定這個函式(完成的比例 0–1, 說明);在同一個行程裡建圖時是 None
progress = None


def _report(fraction: float, text: str) -> None:
    if progress is not None:
        try:
            progress(max(0.0, min(1.0, fraction)), text)
        except Exception:  # noqa: BLE001 - 回報進度失敗不能影響建圖
            pass


def _extract_all(root: Path, paths: list[str], workers: int) -> list:
    """讀所有的檔案。檔案多、又允許的時候分給幾個子行程同時讀(純 Python 的語法分析,一個行程裡只能一次讀一個)。
    讀的時候回報進度(佔整個建圖的 0% 到 70%)。"""
    total = max(1, len(paths))
    if workers <= 1 or len(paths) < 300:
        out = []
        for i in range(0, len(paths), 50):
            out += _extract_chunk((str(root), paths[i:i + 50]))
            _report(0.7 * min(len(paths), i + 50) / total, f"讀 Python 原始碼:{min(len(paths), i + 50):,} / {len(paths):,} 個檔案")
        return out
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    size = max(40, len(paths) // (workers * 8))
    chunks = [(str(root), paths[i:i + size]) for i in range(0, len(paths), size)]
    try:
        out, done = [], 0
        with ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn")) as pool:
            for part, chunk in zip(pool.map(_extract_chunk, chunks), chunks, strict=True):
                out += part
                done += len(chunk[1])
                _report(0.7 * done / total, f"讀 Python 原始碼:{done:,} / {len(paths):,} 個檔案({workers} 個行程同時讀)")
        return out
    except Exception:  # noqa: BLE001 - 開不了子行程(記憶體、權限):一個一個讀
        return _extract_chunk((str(root), paths))


def _call_target(ref: tuple, mod: str, cls: str, table: dict[str, str], defs: dict, resolve) -> str | None:
    """一個呼叫指的是哪一個函式。ref 是 ("name", 名稱) 或 ("attr", 前綴, 名稱);table 是這個檔案的匯入。"""
    if ref[0] == "name":
        name = ref[1]
        local = next((c for c in (f"{mod}.{name}", f"{mod}.{name}.__init__") if c in defs), None)
        if local is None and name in table:
            return resolve(table[name])
        return local
    owner, attr = ref[1], ref[2]
    if owner in ("self", "cls"):
        candidate = f"{mod}.{cls}.{attr}" if cls else ""
        return candidate if candidate in defs else None
    if f"{mod}.{owner}.{attr}" in defs:                          # Class.method()
        return f"{mod}.{owner}.{attr}"
    return resolve(f"{table[owner]}.{attr}") if owner in table else None


def _python_calls(root: Path, python_paths: list[str], workers: int = 1) -> tuple[dict[str, tuple[str, int, str]], set[tuple[str, str]]]:
    """直接讀 Python 原始碼,找出所有的函式與方法,以及它們之間的呼叫。
    檢測時存的函式清單有上限(一個檔案只存前幾十個),大檔案裡的方法會漏掉,關聯圖就接不起來,所以這裡重新讀一次。
    回傳 ({函式 id: (路徑, 行, 名稱)}, {(呼叫者, 被呼叫者)})。認得:
      同一個模組的函式、self./cls. 呼叫同一個類別的方法、Class.method()、建立物件(算呼叫 __init__)、
      import 進來的函式與模組(x.f())、把方法當參數傳出去(callback,例如背景執行緒要跑的函式)。"""
    defs: dict[str, tuple[str, int, str]] = {}
    files = []                                                   # (模組, 匯入, 用到的名稱)
    for path, found, table, uses in _extract_all(root, python_paths[:PY_FILE_LIMIT], workers):
        mod = module_name(path)
        for qual, line, _cls in found:
            defs[f"{mod}.{qual}"] = (path, line, qual)
        files.append((mod, table, uses))
    resolve = _Resolver({mod for mod, _t, _u in files}, defs).resolve
    calls: set[tuple[str, str]] = set()
    for mod, table, uses in files:
        for qual, cls, refs in uses:
            fid = f"{mod}.{qual}"
            for ref in refs:
                hit = _call_target(ref, mod, cls, table, defs, resolve)
                if hit and hit != fid:
                    calls.add((fid, hit))
    return defs, calls


class _Resolver:
    """把 import 寫的完整名稱(a.b.f、a.b.Class.method)對到 defs 裡的函式 id;結果記起來,同一個名稱只算一次。"""

    def __init__(self, modules: set[str], defs: dict):
        self.modules, self.defs = modules, defs
        self.by_suffix: dict[str, list[str]] = defaultdict(list)    # import 寫的名稱常常少了前面的 src. 之類:用結尾比對
        for mod in modules:
            parts = mod.split(".")
            for i in range(len(parts)):
                self.by_suffix[".".join(parts[i:])].append(mod)
        self.cache: dict[str, str | None] = {}

    def find_module(self, dotted: str) -> str | None:
        if dotted in self.modules:
            return dotted
        found = self.by_suffix.get(dotted, [])
        return found[0] if len(found) == 1 else None

    def _in_module(self, mod: str, rest: str) -> str | None:
        for candidate in (f"{mod}.{rest}", f"{mod}.{rest}.__init__"):
            if candidate in self.defs:
                return candidate
        return None

    def resolve(self, dotted: str) -> str | None:
        if dotted in self.cache:
            return self.cache[dotted]
        answer = None
        parts = dotted.split(".")
        for cut in range(len(parts) - 1, 0, -1):
            mod = self.find_module(".".join(parts[:cut]))
            answer = self._in_module(mod, ".".join(parts[cut:])) if mod else None
            if answer:
                break
        self.cache[dotted] = answer
        return answer


_BUNDLED_PARTS = {"_internal", "site-packages", "dist-packages", "node_modules", "__pycache__", ".venv", "venv"}


def bundled(path: str) -> bool:
    """打包出來或第三方的檔案(PyInstaller 的 _internal、套件資料夾、PySide6 自己的 QML):不是專案寫的,不算。"""
    from codereview.discovery import is_backup_dir

    parts = path.split("/")[:-1]
    # 隱藏資料夾(.work 之類的工作副本)與備份資料夾裡的,是同一份程式的複本,不算
    return any(part in _BUNDLED_PARTS or part.startswith(("PySide", "PyQt", "shiboken", ".")) or is_backup_dir(part)
               for part in parts)


class _Builder:
    """關聯圖的節點與連線。每一種關聯(函式、呼叫、資料表、資料流、介面)各一個方法,照固定的順序加。"""

    def __init__(self):
        self.nodes: dict[str, dict] = {}
        self.out: dict[str, list] = defaultdict(list)
        self.into: dict[str, list] = defaultdict(list)

    def node(self, nid: str, kind: str, label: str, sub: str = "", path: str = "", line: int = 0) -> str:
        if nid not in self.nodes:
            self.nodes[nid] = {"id": nid, "kind": kind, "label": label, "sub": sub, "path": path, "line": line}
        return nid

    def link(self, a: str, b: str, kind: str) -> None:
        if a != b and a in self.nodes and b in self.nodes and (b, kind) not in self.out[a]:
            self.out[a].append((b, kind))
            self.into[b].append((a, kind))

    def module(self, path: str) -> str:
        return self.node(f"module:{path}", "module", flowlabels.feature_of(path)[1], path, path)

    def function(self, fid: str, qual: str, path: str, line: int = 0) -> str:
        title = flowlabels.title_of(qual)
        return self.node(fid, "function", qual.rsplit(".", 1)[-1] + (f"({title})" if title else ""), qual, path, line)

    def add_symbols(self, symbols: dict[str, list]) -> None:
        """函式與模組。"""
        for path, items in symbols.items():
            module = module_name(path) if path.endswith(".py") else path
            mid = self.module(path)
            for item in items:
                name, kind, line = item[0], item[1], item[2]
                if kind == "class":
                    continue
                fid = f"{module}.{name}"
                self.function(fid, name, path, line)
                self.link(fid, mid, "belongs")

    def add_calls(self, symbols: dict[str, list], calls: list) -> None:
        """函式之間的呼叫(檢測時存的)。"""
        for a_path, a_index, b_path, b_index in calls:
            try:
                a = symbols[a_path][a_index][0]
                b = symbols[b_path][b_index][0]
            except (KeyError, IndexError):
                continue
            a_mod = module_name(a_path) if a_path.endswith(".py") else a_path
            b_mod = module_name(b_path) if b_path.endswith(".py") else b_path
            self.link(f"{a_mod}.{a}", f"{b_mod}.{b}", "calls")

    def add_python(self, defs: dict, more_calls: list) -> None:
        """檢測時存的函式清單有上限:直接讀 Python 原始碼找到的函式與呼叫,補齊。"""
        for fid, (path, line, qual) in defs.items():
            if fid not in self.nodes:
                self.function(fid, qual, path, line)
                self.link(fid, self.module(path), "belongs")
        for a, b in more_calls:
            self.link(a, b, "calls")

    def add_tables(self, tables: list[dict]) -> None:
        """資料表:寫入是 函式 → 表,讀取是 表 → 函式。"""
        for table in tables:
            tid = self.node(f"table:{table['name']}", "table", table["name"], f"{len(table.get('columns', []))} 個欄位")
            for writer in table.get("writers", []):
                self.link(writer, tid, "writes")
            for reader in table.get("readers", []):
                self.link(tid, reader, "reads")

    def add_flows(self, flows: list[dict]) -> None:
        """資料流:外部來源 → 函式 → 去向(只留真的進出程式的,參數、回傳值、日誌不算)。"""
        for flow in flows:
            fid = flow.get("symbol", "")
            if fid not in self.nodes:
                continue
            for item in flow.get("inputs", []):
                if item.get("kind") not in _SKIP_DATA:
                    self.link(self._data("in", "來源:", item["kind"]), fid, "flows")
            for item in flow.get("outputs", []):
                if item.get("kind") not in _SKIP_DATA:
                    self.link(fid, self._data("out", "去向:", item["kind"]), "flows")

    def _data(self, way: str, prefix: str, kind: str) -> str:
        return self.node(f"data:{way}:{kind}", "data", prefix + _DATA_LABELS.get(kind, kind), kind)

    def add_entry_functions(self, slots: dict, props: dict, python: list[str]) -> None:
        """介面直接用到的方法,檢測時存的函式清單裡不一定有(一個檔案最多存幾百個):補上,線才接得起來。"""
        path_of_module = {module_name(p): p for p in python}
        for fid in {f for group in list(slots.values()) + list(props.values()) for f in group}:
            if fid in self.nodes:
                continue
            parts = fid.split(".")
            for cut in range(len(parts) - 1, 0, -1):
                module = ".".join(parts[:cut])
                if module in path_of_module:
                    path = path_of_module[module]
                    self.function(fid, ".".join(parts[cut:]), path)
                    self.link(fid, self.module(path), "belongs")
                    break

    def add_screens(self, screens: list[dict], props: dict) -> tuple[list[str], dict[str, str]]:
        """畫面,與畫面顯示的屬性來自哪個函式。回傳 (畫面的編號, {名稱: 畫面}(名稱不重複的才算))。"""
        screen_list = []
        for screen in screens:
            sid = self.node(f"screen:{screen['path']}", "screen", screen["label"], screen["sub"], screen["path"], 1)
            self.nodes[sid]["texts"] = screen.get("texts", "")       # 畫面上所有的字:搜尋時用(例如搜「知識庫」找到 KnowledgePage)
            for prop in screen["props"]:
                for fid in props.get(prop, ()):
                    self.link(sid, fid, "shows")
            screen_list.append(sid)
        names = defaultdict(list)
        for sid in screen_list:
            names[self.nodes[sid]["label"]].append(sid)
        return screen_list, {name: ids[0] for name, ids in names.items() if len(ids) == 1}

    def add_logic(self, logic: list[dict], slots: dict) -> None:
        """QML 單例的函式(介面的邏輯層):它們之間的呼叫,與呼叫的後端方法。"""
        for fn in logic:
            lid = self.node(_logic_id(fn["stem"], fn["name"]), "function", f"{fn['stem']}.{fn['name']}", "QML 函式",
                            fn["path"], fn["line"])
            self.link(lid, self.node(f"module:{fn['path']}", "module", f"{fn['stem']}(QML 邏輯)", fn["path"], fn["path"]),
                      "belongs")
        for fn in logic:
            lid = _logic_id(fn["stem"], fn["name"])
            for stem, name in fn["logic"]:
                self.link(lid, _logic_id(stem, name), "calls")
            for call in fn["calls"]:
                for fid in slots.get(call, ()):
                    self.link(lid, fid, "calls")

    def add_actions(self, actions: list[dict], slots: dict, screen_by_name: dict[str, str]) -> None:
        """按鈕與選項:在哪個畫面、呼叫哪些後端方法與 QML 函式、按下去會打開什麼。"""
        for action in actions:
            aid = self.node(f"action:{action['path']}:{action['line']}", "action", action["label"], action["kind"],
                            action["path"], action["line"])
            for stem, name in action.get("logic", ()):
                self.link(aid, _logic_id(stem, name), "calls")
            self.link(f"screen:{action['path']}", aid, "contains")
            for call in action["calls"]:
                for fid in slots.get(call, ()):
                    self.link(aid, fid, "calls")
            for name in action.get("opens", ()):                       # 按下去會打開的對話框或畫面
                target = screen_by_name.get(name)
                if target:
                    self.link(aid, target, "opens")


def _logic_id(stem: str, name: str) -> str:
    return f"qml:{stem}.{name}"


def _named_slots(slots: dict, defs: dict, actions: list[dict], logic: list[dict]) -> None:
    """用名稱轉呼叫的(Api.call("listCases")):後端用 getattr 找同名的方法,所以找類別裡同名的公開方法。"""
    wanted = ({c for a in actions for c in a["calls"]} | {c for f in logic for c in f["calls"]}) - set(slots)
    if not wanted:
        return
    for fid, (_path, _line, qual) in defs.items():
        owner, _, name = qual.rpartition(".")
        if owner and name in wanted:
            slots.setdefault(name, set()).add(fid)


def build(root: Path | str, files: list[dict], symbols: dict[str, list], calls: list, tables: list[dict],
          flows: list[dict], workers: int = 1) -> dict:
    """建立整張關聯圖。workers > 1 時,讀 Python 原始碼分給幾個子行程同時做。回傳 {nodes: {id: 節點}, out: {id: [(目標, 種類)]}, into: {id: [(來源, 種類)]}, screens, hasUi}。"""
    root = Path(root)
    files = [f for f in files if not bundled(f["path"])]
    graph = _Builder()
    graph.add_symbols(symbols)
    graph.add_calls(symbols, calls)
    defs, more_calls = _python_calls(root, [f["path"] for f in files if f.get("language") == "python"], workers)
    graph.add_python(defs, more_calls)
    graph.add_tables(tables)
    graph.add_flows(flows)
    # 介面(QML)
    qml = [f["path"] for f in files if f.get("language") == "qml"]
    python = [f["path"] for f in files if f.get("language") == "python"]
    bridge_names = _bridge_names(root, python) if qml else []
    _report(0.72, f"讀介面(QML):{len(qml):,} 個檔案")
    screens, actions = read_ui(root, qml, bridge_names) if qml else ([], [])
    _report(0.85, "把按鈕、函式、資料表與資料流連起來")
    logic = read_logic(root, qml, bridge_names) if screens else []
    slots, props = _python_entry_points(root, python) if screens else ({}, {})
    _named_slots(slots, defs, actions, logic)
    graph.add_entry_functions(slots, props, python)
    screen_list, screen_by_name = graph.add_screens(screens, props)
    graph.add_logic(logic, slots)
    graph.add_actions(actions, slots, screen_by_name)
    return {"nodes": graph.nodes, "out": dict(graph.out), "into": dict(graph.into), "screens": screen_list,
            "hasUi": bool(screens), "context": context_defaults(root, python) if screens else []}


def search(graph: dict, text: str, limit: int = 40) -> list[dict]:
    """名稱、中文說明、檔案路徑、畫面上的字裡有這段文字的節點。
    排序:名稱或說明直接符合的最前面,其次是路徑,最後是「畫面上有這段字」;同一層裡介面上的東西(按鈕、畫面)排前面。
    只因為畫面上的字符合的,回傳的 match 是那一段字,讓人知道為什麼找到它。"""
    def squash(value: str) -> str:
        # 介面上的字常常中間插了變數(「開始%1檢測」記成「開始…檢測」):比對時不管「…」與空白
        return value.replace("…", "").replace(" ", "").lower()

    needle = squash(text)
    if not needle:
        return []
    order = {"action": 0, "screen": 1, "table": 2, "function": 3, "module": 4, "data": 5}
    hits = []
    for item in graph["nodes"].values():
        match = ""
        if needle in squash(f"{item['label']} {item['sub']}"):
            tier = 0
        elif needle in item["path"].lower():
            tier = 1
        else:
            match = next((line for line in item.get("texts", "").split("\n") if needle in squash(line)), "")
            if not match:
                continue
            tier = 2
        hits.append((tier, order.get(item["kind"], 9), not item["label"].lower().startswith(needle), len(item["label"]),
                     item["id"], match))
    hits.sort()
    return [{**_public(graph["nodes"][h[4]], graph), "match": h[5]} for h in hits[:limit]]


def _public(item: dict, graph: dict) -> dict:
    return {**{k: v for k, v in item.items() if k != "texts"}, "kindLabel": KIND_LABELS.get(item["kind"], item["kind"]),
            "degree": len(graph["out"].get(item["id"], ())) + len(graph["into"].get(item["id"], ()))}


def screen_actions(graph: dict, screen_id: str) -> list[dict]:
    """一個畫面上的按鈕與選項(照在檔案裡的順序)。"""
    items = [graph["nodes"][b] for b, kind in graph["out"].get(screen_id, ()) if kind == "contains"]
    items.sort(key=lambda n: n["line"])
    return [_public(n, graph) for n in items]


_HUBS = {"module", "screen", "data"}


def neighbourhood(graph: dict, centre: str, depth: int) -> dict:
    """從 centre 往外找 depth 階(兩個方向都找:它用到的、用到它的)。回傳節點(含第幾階與 3D 位置)與線(含方向)。

    模組、畫面、資料來源與去向只當「屬於哪裡、在哪裡、流到哪裡」的標示,不是中心時不從它們再往外擴:
    不然一個檔案會帶進裡面所有的函式、一個畫面會帶進上面所有的按鈕、「寫到資料庫」會帶進所有寫資料庫的函式,圖就糊成一團。
    每一階最多 PER_HOP 個,總共最多 MAX_NODES 個;超過時優先留連到越多已選節點的。
    """
    if centre not in graph["nodes"]:
        return {"nodes": [], "edges": [], "hidden": 0}
    hop = {centre: 0}
    parent: dict[str, str] = {}
    frontier = [centre]
    hidden = 0
    for level in range(1, max(1, depth) + 1):
        candidates: dict[str, int] = {}
        via: dict[str, str] = {}
        for nid in frontier:
            if graph["nodes"][nid]["kind"] in _HUBS and nid != centre:
                continue
            for other, _kind in list(graph["out"].get(nid, ())) + list(graph["into"].get(nid, ())):
                if other in hop:
                    continue
                candidates[other] = candidates.get(other, 0) + 1
                via.setdefault(other, nid)
        ranked = sorted(candidates, key=lambda n: (-candidates[n], graph["nodes"][n]["kind"] == "module", n))
        room = min(PER_HOP, MAX_NODES - len(hop))
        hidden += max(0, len(ranked) - room)
        frontier = ranked[:max(0, room)]
        for nid in frontier:
            hop[nid] = level
            parent[nid] = via[nid]
        if not frontier:
            break
    positions = _layout(hop, parent)
    ids = list(hop)
    index = {nid: i for i, nid in enumerate(ids)}
    nodes = []
    for nid in ids:
        item = graph["nodes"][nid]
        x, y, z = positions[nid]
        nodes.append({**_public(item, graph), "hop": hop[nid], "x": x, "y": y, "z": z})
    edges = []
    for nid in ids:
        for other, kind in graph["out"].get(nid, ()):
            if other in index:
                edges.append({"a": index[nid], "b": index[other], "kind": kind,
                              "hop": max(hop[nid], hop[other])})
    return {"nodes": nodes, "edges": edges, "hidden": hidden}


def _sphere(count: int) -> list[tuple[float, float, float]]:
    """球面上平均分布的 count 個方向(費氏螺旋)。"""
    golden = math.pi * (3 - math.sqrt(5))
    points = []
    for i in range(count):
        y = 1 - 2 * (i + 0.5) / count
        r = math.sqrt(max(0.0, 1 - y * y))
        points.append((r * math.cos(golden * i), y, r * math.sin(golden * i)))
    return points


def _layout(hop: dict[str, int], parent: dict[str, str]) -> dict[str, tuple[float, float, float]]:
    """3D 位置:中心在原點;第 k 階在半徑 k × 110 的球面上。
    第 1 階平均散開。之後每一階先在球面上平均放好兩倍數量的空位,每個節點挑離「把它帶進來的節點」方向最近的空位:
    看得出誰從哪裡延伸出來,又不會全部擠在同一邊。"""
    radius = 110.0
    pos: dict[str, tuple[float, float, float]] = {}
    direction: dict[str, tuple[float, float, float]] = {}
    by_level: dict[int, list[str]] = defaultdict(list)
    for nid, level in hop.items():
        by_level[level].append(nid)
    for level in sorted(by_level):
        members = by_level[level]
        if level == 0:
            for nid in members:
                pos[nid], direction[nid] = (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)
            continue
        if level == 1:
            chosen = dict(zip(members, _sphere(len(members)), strict=False))
        else:
            slots = _sphere(max(12, len(members) * 2))
            free = list(range(len(slots)))
            chosen = {}
            for nid in sorted(members, key=lambda n: parent.get(n, "")):
                base = direction.get(parent.get(nid, ""), (0.0, 0.0, 1.0))
                best = max(free, key=lambda s: slots[s][0] * base[0] + slots[s][1] * base[1] + slots[s][2] * base[2])
                free.remove(best)
                chosen[nid] = slots[best]
        for nid, d in chosen.items():
            direction[nid] = d
            pos[nid] = tuple(round(c * radius * level, 1) for c in d)
    return pos
