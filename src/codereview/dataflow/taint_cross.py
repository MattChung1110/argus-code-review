"""跨檔案資料流(第 26 代起):補上原本的資料流「只在同一個檔案裡」的缺口。

最常見的寫法是路由檔拿到 req.query,交給另一個檔案的函式去查資料庫:

    // routes/users.js                         // db/users.js
    import { findUser } from "../db/users";    export function findUser(name) {
    findUser(req.query.name);                    return db.query("SELECT … '" + name + "'");
                                               }

做法:
  1. 被呼叫的檔案:每個函式的每個參數都當成外部輸入走一次,記下「哪個參數會流到哪種落點」(函式摘要)
  2. 呼叫的檔案:傳了外部輸入(或被污染的變數)給摘要裡會出事的參數,就在呼叫的那一行報
認得的呼叫方式(第 27 代起更多):
  - JavaScript / TypeScript:相對路徑的 import { a, b as c }、const { a } = require(…)、
    整個模組 import * as m、const m = require(…) 之後的 m.a(…)、預設匯入 import a from(export default function a)
  - Go:同一個資料夾、同一個 package 的其他檔案裡的函式(不用匯入就能呼叫);
    import 專案裡的套件(用路徑的結尾對到專案裡的資料夾)之後的 pkg.Func(…)、別名 import d "…/db"
  - Java、Kotlin、C#:其他檔案裡的類別。靜態呼叫 UserDao.find(…),以及宣告成那個類別的變數、欄位、參數
    (Spring 注入的 private UserService userService;Kotlin 的 val repo: UserRepo)呼叫的 userService.find(…)
  - PHP(第 28 代):require / include 進來的檔案裡的函式;其他檔案的類別的靜態呼叫 UserRepo::find(…),
    以及宣告成那個類別(UserRepo $repo)或 $repo = new UserRepo(…) 的變數呼叫的 $repo->find(…)
不追的:外部套件、動態匯入、介面背後是哪個實作、同名方法的多載。和同一個檔案的資料流一樣歸在「需要人看」。
"""
from __future__ import annotations

import posixpath
import re

from codereview.dataflow import taint_lite
from codereview.models import Finding

LANGUAGES = ("javascript", "typescript", "go", "java", "kotlin", "csharp", "php")
FAMILY = {"java": "jvm", "kotlin": "jvm", "csharp": "dotnet", "php": "php"}      # Java 與 Kotlin 可以互相呼叫
JS = ("javascript", "typescript")
EXTENSIONS = ("", ".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs", "/index.js", "/index.ts", "/index.jsx", "/index.tsx")
_MODULE = r"""['"](?P<mod>\.{1,2}/[^'"]+)['"]"""
_IMPORT = re.compile(r"""^\s*import\s+(?:[A-Za-z_$][\w$]*\s*,\s*)?(?:type\s+)?\{(?P<names>[^}]*)\}\s*from\s*""" + _MODULE)
_REQUIRE = re.compile(r"""^\s*(?:const|let|var)\s*\{(?P<names>[^}]*)\}\s*=\s*require\(\s*""" + _MODULE + r"""\s*\)""")
_NAMESPACE = re.compile(r"""^\s*(?:import\s+\*\s+as\s+(?P<a>[A-Za-z_$][\w$]*)\s+from\s*|"""
                        r"""(?:const|let|var)\s+(?P<b>[A-Za-z_$][\w$]*)\s*=\s*require\(\s*)""" + _MODULE)
_DEFAULT = re.compile(r"""^\s*import\s+(?P<name>[A-Za-z_$][\w$]*)\s*(?:,\s*\{[^}]*\})?\s*from\s*""" + _MODULE)
_EXPORT_DEFAULT = re.compile(r"""^\s*export\s+default\s+(?:async\s+)?(?:function\s*\*?\s*)?(?P<name>[A-Za-z_$][\w$]*)""", re.M)
_IDENT = re.compile(r"[A-Za-z_$][\w$]*")
_MARK = re.compile(r"⟦(?P<fn>[\w$]+)·(?P<param>[\w$]+)⟧")
_CALL_LINE = re.compile(r"第 (\d+) 行呼叫")
MAX_LINES = 20_000
SEP = "__ARGUSNS__"                                     # 把 m.a( 改寫成 m__ARGUSNS__a(:行號不變,當成一般的函式名稱追


def _named(text: str) -> list[tuple[str, str, str]]:
    """具名匯入:[(本地名稱, 匯出的名稱, 相對路徑)]。"""
    out = []
    for line in text.split("\n")[:MAX_LINES]:
        match = _IMPORT.match(line) or _REQUIRE.match(line)
        if not match:
            continue
        separator = " as " if match.re is _IMPORT else ":"
        for part in match.group("names").split(","):
            part = part.strip()
            if not part or part.startswith("type "):
                continue
            exported, _, local = part.partition(separator)
            exported, local = exported.strip(), (local or exported).strip()
            if _IDENT.fullmatch(exported) and _IDENT.fullmatch(local):
                out.append((local, exported, match.group("mod")))
    return out


def _imports(text: str) -> list[tuple[str, str, str]]:
    """所有認得的匯入:[(本地名稱, 匯出的名稱或 * 或 default, 相對路徑)]。"""
    out = _named(text)
    for line in text.split("\n")[:MAX_LINES]:
        space = _NAMESPACE.match(line)
        if space:
            out.append((space.group("a") or space.group("b"), "*", space.group("mod")))
            continue
        default = _DEFAULT.match(line)
        if default:
            out.append((default.group("name"), "default", default.group("mod")))
    return out


def _resolve(importer: str, module: str, known: dict[str, tuple[str, str]]) -> str:
    base = posixpath.normpath(posixpath.join(posixpath.dirname(importer), module))
    return next((base + ext for ext in EXTENSIONS if base + ext in known), "")


def summary(path: str, text: str, language_name: str) -> dict[str, dict[str, tuple[int, str, str]]]:
    """{函式: {參數: (落點的行號, 規則, 標題)}}:這個參數流到落點(中間沒有淨化)。"""
    language = taint_lite.LANGUAGES[language_name]
    if not any(pattern.search(text) for _kind, pattern in language.sinks):
        return {}                                         # 沒有任何落點的檔案(大多數):不用走(第 27 代第 9 輪)
    lines = text.splitlines()[:MAX_LINES]
    params = taint_lite._params_by_function(lines, language)
    calls = {fn: {p: f"⟦{fn}·{p}⟧" for p in names} for fn, names in params.items()}
    # 只要落點:不用算「這個檔案裡又呼叫了誰」(第 4 個參數給空的,省掉每個檔案組一次所有函式名稱的樣式)
    sinks, _found = taint_lite._walk(path, lines, language, calls, {})
    out: dict[str, dict[str, tuple[int, str, str]]] = {}
    for f in sinks:
        for mark in _MARK.finditer(f.message):
            out.setdefault(mark.group("fn"), {}).setdefault(mark.group("param"), (f.line_start, f.rule_id, f.title, ""))
    return out


MAX_DEPTH = 3                                            # 經過幾層檔案(第 28 代):路由 → 服務 → 資料存取 → 落點


class _Library:
    """被呼叫的檔案:摘要與每個函式的參數,每個檔案只算一次。
    第 28 代:摘要也算「這個參數又傳給另一個檔案的函式,在那裡流到落點」(最多 MAX_DEPTH 層;互相呼叫不會一直繞)。"""

    def __init__(self, known: dict[str, tuple[str, str]]):
        self.known = known
        self._cache: dict[str, tuple[dict, dict]] = {}
        self._busy: set[str] = set()
        self.targets_of = None                           # (路徑, 內容, 語言) → (目標, 改寫過的內容)

    def of(self, target: str) -> tuple[dict, dict]:
        if target in self._cache:
            return self._cache[target]
        text, language = self.known[target]
        params = taint_lite._params_by_function(text.splitlines()[:MAX_LINES], taint_lite.LANGUAGES[language])
        if target in self._busy:
            return {}, params                            # 正在算(互相呼叫):這一層先當成沒有
        self._busy.add(target)
        try:
            sums = summary(target, text, language)
            if self.targets_of and len(self._busy) <= MAX_DEPTH:
                self._through(target, text, language, params, sums)
        finally:
            self._busy.discard(target)
        self._cache[target] = (sums, params)
        return self._cache[target]

    def _through(self, path: str, text: str, language: str, params: dict, sums: dict) -> None:
        """這個檔案的函式把自己的參數傳給別的檔案的函式,而那個參數會流到落點:也算進這個檔案的摘要。"""
        targets, rewritten = self.targets_of(path, text, language)
        imported = {}
        for local, (target, function) in targets.items():
            inner, inner_params = self.of(target)
            if inner_params.get(function) and function in inner:
                imported[local] = inner_params[function]
        if not imported:
            return
        lines = rewritten.splitlines()[:MAX_LINES]
        calls = {fn: {p: f"⟦{fn}·{p}⟧" for p in names} for fn, names in params.items()}
        lang = taint_lite.LANGUAGES[language]
        _out, found = taint_lite._walk(path, lines, lang, calls, {**params, **imported})
        for local, hits in found.items():
            if local not in imported:
                continue
            target, function = targets[local]
            for callee_param, origin in hits.items():
                sink = self.of(target)[0][function].get(callee_param)
                via = f"再傳給 {target} 的 {function}()," + (sink[3] or f"{target} 第 {sink[0]} 行") if sink else ""
                for mark in _MARK.finditer(origin) if sink else ():
                    sums.setdefault(mark.group("fn"), {}).setdefault(mark.group("param"), (sink[0], sink[1], sink[2], via))
        return self._cache[target]


def _tainted_calls(path: str, text: str, language_name: str, imported: dict[str, list[str]]) -> dict[str, dict[str, str]]:
    """這個檔案呼叫匯入的函式時,哪個參數傳了外部輸入:{本地名稱: {參數: 說明}}。同一個檔案裡的函式照樣多走幾次。"""
    language = taint_lite.LANGUAGES[language_name]
    lines = text.splitlines()[:MAX_LINES]
    params = {**taint_lite._params_by_function(lines, language), **imported}
    calls: dict[str, dict[str, str]] = {}
    found: dict[str, dict[str, str]] = {}
    for _ in range(3):
        _out, found = taint_lite._walk(path, lines, language, calls, params)
        if all(set(v) <= set(calls.get(k, {})) for k, v in found.items()):
            break
        for name, hit in found.items():
            calls.setdefault(name, {}).update(hit)
    return {name: hit for name, hit in found.items() if name in imported}


def _js_targets(path: str, text: str, known: dict) -> tuple[dict[str, tuple[str, str]], str]:
    """{本地名稱: (被匯入的檔案, 函式)} 與改寫過的內容(整個模組的 m.a( 換成一個名稱)。"""
    targets: dict[str, tuple[str, str]] = {}
    spaces: dict[str, str] = {}
    for local, exported, module in _imports(text):
        target = _resolve(path, module, known)
        if not target or target == path:
            continue
        if exported == "*":
            spaces[local] = target
        elif exported == "default":
            name = _EXPORT_DEFAULT.search(known[target][0])
            if name:
                targets[local] = (target, name.group("name"))
        else:
            targets[local] = (target, exported)
    for space, target in spaces.items():
        pattern = re.compile(rf"(?<![\w$.]){re.escape(space)}\.([A-Za-z_$][\w$]*)(?=\s*\()")
        names = set(pattern.findall(text))
        if names:
            text = pattern.sub(lambda m, s=space: f"{s}{SEP}{m.group(1)}", text)
            targets.update({f"{space}{SEP}{name}": (target, name) for name in names})
    return targets, text


def _report(path: str, text: str, rewritten: str, language: str, targets: dict, library: _Library,
            seen: set) -> list[Finding]:
    imported = {}
    for local, (target, function) in targets.items():
        sums, params = library.of(target)
        if params.get(function) and function in sums:
            imported[local] = params[function]
    out: list[Finding] = []
    if not imported:
        return out
    for local, hits in _tainted_calls(path, rewritten, language, imported).items():
        target, function = targets[local]
        for param, origin in hits.items():
            sink = library.of(target)[0][function].get(param)
            number = _CALL_LINE.search(origin)
            if not sink or not number or (path, int(number.group(1)), sink[1]) in seen:
                continue
            seen.add((path, int(number.group(1)), sink[1]))
            out.append(_finding(path, int(number.group(1)), text, origin.replace(SEP, "."), target, function, param, sink))
    return out


# ---- Go(第 27 代):同一個 package 的檔案互相呼叫不用匯入;專案裡的套件用路徑的結尾對到資料夾 ----
_GO_PACKAGE = re.compile(r"^\s*package\s+(\w+)", re.M)
_GO_ONE = re.compile(r"""^\s*import\s+(?:(?P<alias>[\w.]+)\s+)?"(?P<path>[^"]+)["]""", re.M)
_GO_BLOCK = re.compile(r"^\s*import\s*\((?P<body>[^)]*)\)", re.M)
_GO_SPEC = re.compile(r"""^\s*(?:(?P<alias>[\w.]+)\s+)?"(?P<path>[^"]+)["]""", re.M)


def _go_imports(text: str) -> list[tuple[str, str]]:
    """[(在這個檔案裡的名稱, 匯入路徑)];別名 _ 與 . 不算。"""
    specs = [(m.group("alias"), m.group("path")) for m in _GO_ONE.finditer(text)]
    for block in _GO_BLOCK.finditer(text):
        specs += [(m.group("alias"), m.group("path")) for m in _GO_SPEC.finditer(block.group("body"))]
    return [(alias or path.rstrip("/").split("/")[-1], path) for alias, path in specs if alias not in ("_", ".")]


class _GoProject:
    """專案裡的 Go 檔案:依資料夾與 package 分組(_test.go 不算)。"""

    def __init__(self, known: dict[str, tuple[str, str]]):
        self.groups: dict[tuple[str, str], list[str]] = {}
        for path, (text, language) in known.items():
            if language == "go" and not path.endswith("_test.go"):
                package = _GO_PACKAGE.search(text)
                if package:
                    self.groups.setdefault((posixpath.dirname(path), package.group(1)), []).append(path)
        self.folders = {folder for folder, _package in self.groups}

    def folder_of(self, import_path: str) -> str:
        """匯入路徑對到專案裡的哪個資料夾:路徑的結尾和資料夾一樣,取最長的。"""
        parts = import_path.strip("/").split("/")
        for start in range(len(parts)):
            candidate = "/".join(parts[start:])
            if candidate in self.folders:
                return candidate
        return ""

    def files_in(self, folder: str) -> list[str]:
        return [p for (f, _package), paths in self.groups.items() if f == folder for p in paths]


def _go_targets(path: str, text: str, project: _GoProject, library: _Library) -> tuple[dict, str]:
    own = set(library.of(path)[1]) if path in library.known else set()
    package = _GO_PACKAGE.search(text)
    targets: dict[str, tuple[str, str]] = {}
    for other in project.groups.get((posixpath.dirname(path), package.group(1) if package else ""), []):
        if other != path:
            targets.update({fn: (other, fn) for fn in library.of(other)[0] if fn not in own and fn not in targets})
    for name, import_path in _go_imports(text):
        folder = project.folder_of(import_path)
        if not folder or folder == posixpath.dirname(path):
            continue
        defined = {fn: other for other in project.files_in(folder) for fn in library.of(other)[0] if fn[:1].isupper()}
        pattern = re.compile(rf"(?<![\w.]){re.escape(name)}\.([A-Z]\w*)(?=\s*\()")
        called = {fn for fn in pattern.findall(text) if fn in defined}
        if called:
            text = pattern.sub(lambda m, n=name, c=frozenset(called): f"{n}{SEP}{m.group(1)}" if m.group(1) in c else m.group(0), text)
            targets.update({f"{name}{SEP}{fn}": (defined[fn], fn) for fn in called})
    return targets, text


# ---- Java、Kotlin、C#(第 27 代):類別在哪個檔案;靜態呼叫與宣告成那個類別的變數 ----
_CLASS = re.compile(r"\b(?:class|object|record|struct)\s+([A-Z]\w*)")
_TYPED = re.compile(r"\b([A-Z]\w*)(?:<[^<>]*>)?[?]?\s+(_?[a-z]\w*)\s*(?=[;=),])")          # Java、C#:UserService userService;
_KOTLIN_TYPED = re.compile(r"\b(_?[a-z]\w*)\s*:\s*([A-Z]\w*)\b")                          # Kotlin:repo: UserRepo


class _Classes:
    def __init__(self, known: dict[str, tuple[str, str]]):
        self.where: dict[tuple[str, str], str] = {}                 # (家族, 類別) → 檔案(同名的取第一個)
        for path, (text, language) in sorted(known.items()):
            if language in FAMILY:
                for name in _CLASS.findall(text):
                    self.where.setdefault((FAMILY[language], name), path)


def _object_targets(path: str, text: str, language: str, classes: _Classes, library: _Library) -> tuple[dict, str]:
    family = FAMILY[language]
    receivers = {name: name for name in {m for m in re.findall(r"\b([A-Z]\w*)\.[a-zA-Z_]\w*\s*\(", text)}}
    receivers.update({var: cls for cls, var in _TYPED.findall(text)})
    if language == "kotlin":
        receivers.update({var: cls for var, cls in _KOTLIN_TYPED.findall(text)})
    targets: dict[str, tuple[str, str]] = {}
    for receiver, cls in receivers.items():
        target = classes.where.get((family, cls))
        if not target or target == path:
            continue
        methods = library.of(target)[0]                 # 只看會流到落點的方法(第 27 代第 9 輪:大專案快很多)
        pattern = re.compile(rf"(?<![\w.]){re.escape(receiver)}\.([A-Za-z_]\w*)(?=\s*\()")
        called = {m for m in pattern.findall(text) if m in methods}
        if called:
            text = pattern.sub(lambda m, r=receiver, c=frozenset(called): f"{r}{SEP}{m.group(1)}" if m.group(1) in c
                               else m.group(0), text)
            targets.update({f"{receiver}{SEP}{m}": (target, m) for m in called})
    return targets, text


# ---- PHP(第 28 代):require 進來的函式、類別的靜態呼叫與物件的方法 ----
_PHP_REQUIRE = re.compile(r"""\b(?:require|include)(?:_once)?\s*\(?\s*(?:__DIR__\s*\.\s*)?['"](?P<file>[^'"]+\.php)['"]""")
_PHP_TYPED = re.compile(r"\b([A-Z]\w*)\s+\$(\w+)\b")
_PHP_NEW = re.compile(r"\$(\w+)\s*=\s*new\s+([A-Z]\w*)\b")


def _php_targets(path: str, text: str, known: dict, classes: _Classes, library: _Library) -> tuple[dict, str]:
    targets: dict[str, tuple[str, str]] = {}
    for match in _PHP_REQUIRE.finditer(text):
        target = posixpath.normpath(posixpath.join(posixpath.dirname(path), match.group("file").lstrip("/")))
        if target in known and target != path:
            targets.update({fn: (target, fn) for fn in library.of(target)[0] if fn not in targets})
    receivers = {cls: (cls, "::") for cls in set(re.findall(r"\b([A-Z]\w*)::\w+\s*\(", text))}
    receivers.update({var: (cls, "->") for cls, var in _PHP_TYPED.findall(text)})
    receivers.update({var: (cls, "->") for var, cls in _PHP_NEW.findall(text)})
    for receiver, (cls, arrow) in receivers.items():
        target = classes.where.get(("php", cls))
        if not target or target == path:
            continue
        methods = library.of(target)[0]
        head = re.escape(receiver) if arrow == "::" else r"\$" + re.escape(receiver)
        pattern = re.compile(rf"(?<![\w$]){head}{re.escape(arrow)}([A-Za-z_]\w*)(?=\s*\()")
        called = {m for m in pattern.findall(text) if m in methods}
        if called:
            text = pattern.sub(lambda m, r=receiver, c=frozenset(called): f"{r}{SEP}{m.group(1)}" if m.group(1) in c
                               else m.group(0), text)
            targets.update({f"{receiver}{SEP}{m}": (target, m) for m in called})
    return targets, text


def _reads_input(text: str, language_name: str) -> bool:
    language = taint_lite.LANGUAGES[language_name]
    # 第 31 代:路由直接解構請求({ query }, res)也算讀外部輸入,原本這種檔案被當成「沒有讀外部輸入」整個略過
    return bool(language.sources.search(text) or language.param_sources and language.param_sources.search(text)
                or language_name in JS and taint_lite._HANDLER.search(text))


def findings(files: list[tuple[str, str, str]]) -> list[Finding]:
    """files:[(路徑, 內容, 語言)]。"""
    known = {path: (text, language) for path, text, language in files if language in LANGUAGES}
    library = _Library(known)
    go = _GoProject(known)
    classes = _Classes(known)

    def targets_of(path: str, text: str, language: str) -> tuple[dict, str]:
        if language == "go":
            return _go_targets(path, text, go, library)
        if language == "php":
            return _php_targets(path, text, known, classes, library)
        if language in FAMILY:
            return _object_targets(path, text, language, classes, library)
        if "import" in text or "require" in text:
            return _js_targets(path, text, known)
        return {}, text

    library.targets_of = targets_of
    out: list[Finding] = []
    seen: set[tuple[str, int, str]] = set()
    for path, (text, language) in known.items():
        if not _reads_input(text, language):
            continue                                       # 沒有讀外部輸入的檔案:不會有傳出去的污染(第 27 代第 9 輪)
        targets, rewritten = targets_of(path, text, language)
        if targets:
            out += _report(path, text, rewritten, language, targets, library, seen)
    return out


def _finding(path, line_no, text, origin, target, exported, param, sink) -> Finding:
    rule, title, cwe, severity, risk, suggestion = next(v for v in taint_lite.KINDS.values() if v[0] == sink[1])
    lines = text.splitlines()
    line = lines[line_no - 1] if 0 < line_no <= len(lines) else ""
    return Finding(rule_id=rule, source="taint-lite", category="security", severity=severity, title=title,
                   message=f"{origin} → 傳給 {target} 的 {exported}() 的參數 {param},"
                           + (f"{sink[3]}流到這種落點。" if sink[3] else f"在那裡第 {sink[0]} 行流到這種落點。")
                           + "跨檔案追到的,請確認中間有沒有檢查。",
                   risk=risk, suggestion=fix_where(sink, target, suggestion), cwe=cwe, file_path=path, line_start=line_no,
                   line_end=line_no, snippet=taint_lite.mask_secrets(line.strip()[:300]))


def fix_where(sink: tuple, target: str, suggestion: str) -> str:
    """跨檔案的問題要改哪裡(第 30 代):問題報在呼叫的那一行,真正出事的地方在另一個檔案。
    修改包交給 AI 代理時,代理只看這個檔案會不知道要改哪裡。"""
    where = sink[3].rsplit(",", 1)[-1] if len(sink) > 3 and sink[3] else f"{target} 第 {sink[0]} 行"
    return (f"出事的地方在 {where}:{suggestion}"
            f"如果那個函式也給別的地方用(值本來就安全),改成在這裡呼叫之前先檢查或轉換。")
