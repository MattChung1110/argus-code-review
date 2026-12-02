"""JS/TS、Java、C#、Go 的輕量解析:只抓「這個檔案匯入了專案裡的誰」,用來畫架構圖。

不做完整語法分析;以每種語言的 import 寫法(正規表示式)取出依賴,再對應到專案內的檔案。
"""
from __future__ import annotations

import posixpath
import re

from codereview.parsing.python_parser import ParsedFile, Symbol

SUPPORTED = {"javascript", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby", "kotlin", "scala", "rust", "dart", "lua", "perl", "groovy", "elixir"}

_JS_IMPORT = re.compile(r"""(?:import\s[^'"]*?from\s*|import\s*\(\s*|require\s*\(\s*|import\s+)['"](\.{1,2}/[^'"]+)['"]""")
_JS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx")
_JAVA_PACKAGE = re.compile(r"^\s*package\s+([\w.]+)\s*;", re.M)
_JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+?)(\.\*)?\s*;", re.M)
_CS_NAMESPACE = re.compile(r"^\s*namespace\s+([\w.]+)", re.M)
_CS_USING = re.compile(r"^\s*using\s+(?:static\s+)?([\w.]+)\s*;", re.M)
_GO_IMPORT_BLOCK = re.compile(r"import\s*\(([^)]*)\)", re.S)
_GO_IMPORT_LINE = re.compile(r"""^\s*import\s+(?:\w+\s+)?"([^"]+)\"""", re.M)
_GO_QUOTED = re.compile(r'"([^"]+)"')
_C_INCLUDE = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.M)
_PHP_NAMESPACE = re.compile(r"^\s*namespace\s+([\w\\\\]+)\s*;", re.M)
_PHP_USE = re.compile(r"^\s*use\s+(?:function\s+|const\s+)?([\w\\\\]+)(?:\s+as\s+\w+)?\s*;", re.M)
_PHP_REQUIRE = re.compile(r"""\b(?:require|include)(?:_once)?\s*\(?\s*(?:__DIR__\s*\.\s*)?['"]/?([^'"]+\.php)['"]""")
_RUBY_RELATIVE = re.compile(r"""^\s*require_relative\s+['"]([^'"]+)['"]""", re.M)
_RUBY_REQUIRE = re.compile(r"""^\s*require\s+['"]([^'"]+)['"]""", re.M)
# 第 19 代:Kotlin、Scala(和 Java 同一套套件與類別;沒有分號,Scala 的萬用是 ._,也可以用 {A, B} 一次匯入好幾個)
_JVM_PACKAGE = re.compile(r"^\s*package\s+([\w.`]+)", re.M)
_JVM_IMPORT = re.compile(r"^\s*import\s+([\w.`]+?)(?:(\.\*|\._)|\.\{([^}]*)\}|\s+as\s+\w+)?\s*;?\s*$", re.M)
_DART_IMPORT = re.compile(r"""^\s*(?:import|export|part)\s+['"]([^'"]+\.dart)['"]""", re.M)
# Rust:mod 子模組;、use crate::a::b、use super::x
_RUST_MOD = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?mod\s+(\w+)\s*;", re.M)
_RUST_USE = re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?use\s+((?:crate|super|self)(?:::\w+)+)", re.M)  # argus: ignore[REDOS001] 每一段都要對到固定的關鍵字或符號,切法只有一種(第 19 代實測最壞情況 0.0001 秒)


def module_id(path: str) -> str:
    stem = path.rsplit(".", 1)[0]
    return stem.replace("/", ".")


def _raw_js(path: str, text: str, directory: str) -> dict:
    return {"provides": [], "needs": [posixpath.normpath(posixpath.join(directory, spec)) for spec in _JS_IMPORT.findall(text)]}


def _raw_java(path: str, text: str, directory: str) -> dict:
    package = (_JAVA_PACKAGE.search(text) or [None, ""])[1]
    stem = posixpath.basename(path).rsplit(".", 1)[0]
    needs = [name + (".*" if star else "") for name, star in _JAVA_IMPORT.findall(text)]
    return {"provides": [f"{package}.{stem}" if package else stem], "package": package, "needs": needs}


def _raw_go(path: str, text: str, directory: str) -> dict:
    needs = _GO_IMPORT_LINE.findall(text)
    for block in _GO_IMPORT_BLOCK.findall(text):
        needs += _GO_QUOTED.findall(block)
    return {"provides": [directory], "needs": needs}


def _raw_php(path: str, text: str, directory: str) -> dict:
    namespace = (_PHP_NAMESPACE.search(text) or [None, ""])[1]
    stem = posixpath.basename(path).rsplit(".", 1)[0]
    return {"provides": [f"{namespace}\\{stem}" if namespace else stem], "needs": _PHP_USE.findall(text),
            "files": [posixpath.normpath(posixpath.join(directory, spec)) for spec in _PHP_REQUIRE.findall(text)]}


def _raw_dart(path: str, text: str, directory: str) -> dict:
    """第 21 代:相對路徑的 import 與 package:<自己的套件>/…"""
    specs = _DART_IMPORT.findall(text)
    return {"provides": [], "needs": [s for s in specs if s.startswith("package:")],
            "files": [posixpath.normpath(posixpath.join(directory, s)) for s in specs if ":" not in s]}


def _raw_rust(path: str, text: str, directory: str) -> dict:
    return {"provides": [], "needs": _RUST_USE.findall(text), "files": _rust_mod_files(path, _RUST_MOD.findall(text))}


def _raw_ruby(path: str, text: str, directory: str) -> dict:
    relative_needs = [posixpath.normpath(posixpath.join(directory, spec)) for spec in _RUBY_RELATIVE.findall(text)]
    return {"provides": [], "needs": _RUBY_REQUIRE.findall(text), "files": relative_needs}


_LUA_REQUIRE = re.compile(r"""\brequire\s*\(?\s*['"]([\w.\-/]+)['"]""")


def _raw_lua(path: str, text: str, directory: str) -> dict:
    """第 21 代:require("app.db") 對到 app/db.lua 或 app/db/init.lua(從專案的任何一層找)。"""
    files = []
    for name in _LUA_REQUIRE.findall(text):
        base = name.replace(".", "/")
        files += [base + ".lua", base + "/init.lua"]
    return {"provides": [], "needs": [], "suffixes": files}


_PERL_USE = re.compile(r"^\s*(?:use|require)\s+([A-Z][\w:]*)", re.M)


def _raw_perl(path: str, text: str, directory: str) -> dict:
    """第 21 代:use App::Db 對到 lib/App/Db.pm(從專案的任何一層找)。"""
    return {"provides": [], "needs": [], "suffixes": [name.replace("::", "/") + ".pm" for name in _PERL_USE.findall(text)]}


_EX_MODULE = re.compile(r"^\s*defmodule\s+([\w.]+)", re.M)
_EX_USES = re.compile(r"^\s*(?:alias|import|use|require)\s+([A-Z][\w.]*)", re.M)


def _raw_elixir(path: str, text: str, directory: str) -> dict:
    """第 21 代:defmodule 提供模組名稱,alias / import / use 需要模組名稱(對到同一個專案裡 defmodule 的檔案)。"""
    return {"provides": _EX_MODULE.findall(text), "needs": _EX_USES.findall(text)}


_RAW = {"javascript": _raw_js, "lua": _raw_lua, "perl": _raw_perl, "elixir": _raw_elixir, "typescript": _raw_js, "java": _raw_java, "go": _raw_go, "php": _raw_php, "dart": _raw_dart,
        "rust": _raw_rust, "ruby": _raw_ruby,
        "csharp": lambda path, text, directory: {"provides": _CS_NAMESPACE.findall(text), "needs": _CS_USING.findall(text)},
        "c": lambda path, text, directory: {"provides": [], "needs": _C_INCLUDE.findall(text)},
        "cpp": lambda path, text, directory: {"provides": [], "needs": _C_INCLUDE.findall(text)},
        "kotlin": lambda path, text, directory: _jvm_raw(path, text),
        "groovy": lambda path, text, directory: _jvm_raw(path, text),
        "scala": lambda path, text, directory: _jvm_raw(path, text)}


def _raw(path: str, text: str, language: str) -> dict:
    """回傳這個檔案「提供」與「需要」的名稱(尚未對應到專案檔案)。每種語言一個函式(第 21 代拆開)。"""
    reader = _RAW.get(language)
    return reader(path, text, posixpath.dirname(path)) if reader else {"provides": [], "needs": []}


def _jvm_raw(path: str, text: str) -> dict:
    """Kotlin、Scala:package 與 import 和 Java 一樣對到套件與類別(檔名就是主要的類別名稱)。"""
    package = (_JVM_PACKAGE.search(text) or [None, ""])[1].replace("`", "")
    stem = posixpath.basename(path).rsplit(".", 1)[0]
    needs = []
    for name, star, group in _JVM_IMPORT.findall(text):
        name = name.replace("`", "")
        if group:
            needs += [f"{name}.{item.split('=>')[0].strip()}" for item in group.split(",") if item.strip() not in ("", "_")]
        else:
            needs.append(name + (".*" if star else ""))
    return {"provides": [f"{package}.{stem}" if package else stem], "package": package, "needs": needs}


def _rust_mod_files(path: str, names: list[str]) -> list[str]:
    """mod x; 的檔案:main.rs、lib.rs、mod.rs 的子模組在同一個資料夾;a.rs 的子模組在 a/ 裡。兩種寫法(x.rs、x/mod.rs)都算。"""
    directory, base = posixpath.dirname(path), posixpath.basename(path)
    here = directory if base in ("main.rs", "lib.rs", "mod.rs") else posixpath.join(directory, base[:-3])
    return [candidate for name in names for candidate in (posixpath.join(here, name + ".rs"), posixpath.join(here, name, "mod.rs"))]


def _rust_targets(project: "_Project", path: str, need: str) -> list[str]:
    """use crate::a::b::C → 從這個 crate 的根(src/)找 a/b.rs、a/b/mod.rs、a.rs;use super::x → 上一層。"""
    parts = need.split("::")
    if parts[0] == "crate":
        segments = path.split("/")
        root = "/".join(segments[:segments.index("src") + 1]) if "src" in segments else posixpath.dirname(path)
    else:                                              # 這個模組的資料夾;super:每一個往上一層;self:同一層
        base = posixpath.basename(path)
        root = posixpath.dirname(path) if base in ("main.rs", "lib.rs", "mod.rs") else path[:-3]
        for _ in range(sum(1 for p in parts if p == "super")):
            root = posixpath.dirname(root)
    names = [p for p in parts[1:] if p not in ("super", "self")]
    for size in range(len(names), 0, -1):              # 最長的先試:a::b::C 的 C 可能是型別,不是檔案
        base = posixpath.join(root, *names[:size]) if root else posixpath.join(*names[:size])
        for candidate in (base + ".rs", base + "/mod.rs"):
            if candidate in project.paths and candidate != path:
                return [candidate]
    return []


class _Project:
    """整個專案裡「誰提供什麼」的索引:用來把一個檔案寫的匯入對回專案裡的檔案。"""

    def __init__(self, raws: dict[str, dict], languages: dict[str, str]):
        self.raws, self.languages, self.paths = raws, languages, set(raws)
        self.java_classes: dict[str, str] = {}
        self.java_packages: dict[str, list[str]] = {}
        self.cs_namespaces: dict[str, list[str]] = {}
        self.go_dirs: dict[str, list[str]] = {}
        self.php_classes: dict[str, str] = {}
        self.elixir_modules: dict[str, str] = {}
        self.by_name: dict[str, list[str]] = {}
        for path in self.paths:
            self.by_name.setdefault(posixpath.basename(path), []).append(path)
        for path, raw in raws.items():
            self._register(path, raw, languages[path])

    def _register(self, path: str, raw: dict, language: str) -> None:
        if language in ("java", "kotlin", "scala", "groovy"):          # 第 19 代:同一個 JVM 專案裡三種語言互相匯入
            self.java_classes[raw["provides"][0]] = path
            self.java_packages.setdefault(raw.get("package", ""), []).append(path)
        elif language == "csharp":
            for namespace in raw["provides"]:
                self.cs_namespaces.setdefault(namespace, []).append(path)
        elif language == "go":
            self.go_dirs.setdefault(raw["provides"][0], []).append(path)
        elif language == "php":
            self.php_classes[raw["provides"][0]] = path
        elif language == "elixir":
            self.elixir_modules.update(dict.fromkeys(raw["provides"], path))


def _javascript_targets(project: _Project, path: str, need: str) -> list[str]:
    candidates = [need] + [need + ext for ext in _JS_EXTENSIONS] + [f"{need}/index{ext}" for ext in _JS_EXTENSIONS]
    return [c for c in candidates if c in project.paths][:1]


def _java_targets(project: _Project, path: str, need: str) -> list[str]:
    # import static a.b.C.method、import a.b.Outer.Inner、import static a.b.C.*:
    # 整個名稱找不到類別時,去掉最後一段再找(a.b.C.method → a.b.C)
    name = need[:-2] if need.endswith(".*") else need
    owner = name
    while owner and owner not in project.java_classes:
        owner = owner.rpartition(".")[0]
    if owner:
        return [project.java_classes[owner]]
    return list(project.java_packages.get(name, [])) if need.endswith(".*") else []


def _csharp_targets(project: _Project, path: str, need: str) -> list[str]:
    return list(project.cs_namespaces.get(need, []))


# Go 標準函式庫最上層的套件名稱(net/http 的 net、encoding/json 的 encoding…)
_GO_STDLIB = {"archive", "bufio", "builtin", "bytes", "cmp", "compress", "container", "context", "crypto", "database",
              "debug", "embed", "encoding", "errors", "expvar", "flag", "fmt", "go", "hash", "html", "image", "index",
              "io", "iter", "log", "maps", "math", "mime", "net", "os", "path", "plugin", "reflect", "regexp", "runtime",
              "slices", "sort", "strconv", "strings", "structs", "sync", "syscall", "testing", "text", "time", "unicode",
              "unique", "unsafe", "weak", "C"}


def _go_targets(project: _Project, path: str, need: str) -> list[str]:
    head = need.split("/")[0]
    if head in _GO_STDLIB:
        return []                                      # 標準函式庫(fmt、net/http、encoding/json),不是專案裡的資料夾
    if "." not in head:
        # 第一段沒有網域、也不是標準函式庫:沒有網域的模組名稱(go.mod 寫 module myapp)。
        # 只取對得最長的那一個資料夾:myapp/pkg/utils 對到 pkg/utils,不會連最上層的 utils 也算
        matches = [directory for directory in project.go_dirs
                   if directory and "/" in need and (need == directory or need.endswith("/" + directory))]
        return list(project.go_dirs[max(matches, key=len)]) if matches else []
    tail = "/".join(need.split("/")[-2:])              # 模組路徑的前綴不在資料夾裡,用最後兩段比對
    targets: list[str] = []
    for directory, members in project.go_dirs.items():
        if directory and (need == directory or need.endswith("/" + directory)
                          or directory == tail or directory.endswith("/" + tail)):
            targets += members
    return targets


def _c_targets(project: _Project, path: str, need: str) -> list[str]:
    local = posixpath.normpath(posixpath.join(posixpath.dirname(path), need))
    if local in project.paths:
        return [local]
    # 以檔名找(include 路徑通常由編譯選項決定);只有一個同名檔時才算
    same = project.by_name.get(posixpath.basename(need), [])
    return list(same) if len(same) == 1 else []


def _php_targets(project: _Project, path: str, need: str) -> list[str]:
    name = need.lstrip("\\")
    return [project.php_classes[name]] if name in project.php_classes else []


def _ruby_targets(project: _Project, path: str, need: str) -> list[str]:
    suffix = need if need.endswith(".rb") else need + ".rb"
    found = sorted(p for p in project.paths if p == suffix or p == "lib/" + suffix or p.endswith("/lib/" + suffix))
    return found[:1] if len(found) == 1 else [p for p in found if p in (suffix, "lib/" + suffix)][:1]


_TARGETS = {"javascript": _javascript_targets, "typescript": _javascript_targets, "java": _java_targets,
            "csharp": _csharp_targets, "go": _go_targets, "c": _c_targets, "cpp": _c_targets, "php": _php_targets,
            "ruby": _ruby_targets, "kotlin": _java_targets, "scala": _java_targets, "groovy": _java_targets, "rust": _rust_targets,
            "elixir": lambda project, path, need: [project.elixir_modules[need]] if need in project.elixir_modules else [],
            "dart": lambda project, path, need: [p for p in project.paths if p.endswith("lib/" + need.split("/", 1)[-1])][:1]}


def _imports_of(project: _Project, path: str) -> list[str]:
    """這個檔案匯入了專案裡的哪些模組(模組代號,排序、不含自己)。"""
    raw, language = project.raws[path], project.languages[path]
    find = _TARGETS.get(language)
    targets: list[str] = []
    for need in raw["needs"] if find else ():
        targets += find(project, path, need)
    for suffix in raw.get("suffixes", []):             # 只知道路徑的結尾(Lua 的 require):最短的那一個
        found = sorted((p for p in project.paths if p == suffix or p.endswith("/" + suffix)), key=len)
        targets += found[:1]
    for spec in raw.get("files", []):                  # 直接寫檔案路徑的匯入(PHP 的 require、Ruby 的 require_relative)
        candidates = [spec, spec + ".rb"] if language == "ruby" else [spec]       # Rust 的 mod 已經是 x.rs 與 x/mod.rs 兩種
        targets += [c for c in candidates if c in project.paths][:1]
    return sorted({module_id(t) for t in targets if t != path} - {module_id(path)})      # 代號相同也算自己


def parse_generic_files(files: list[tuple[str, str, str]]) -> list[ParsedFile]:
    """files:[(路徑, 語言, 內容)]。回傳的 ParsedFile.imports 已是專案內的模組代號。"""
    raws = {path: _raw(path, text, language) for path, language, text in files}
    project = _Project(raws, {path: language for path, language, _ in files})
    parsed = []
    for path, _language, text in files:
        module = module_id(path)
        lines = max(1, len(text.splitlines()))
        parsed.append(ParsedFile(path, module, _imports_of(project, path), [Symbol(module, "module", 1, lines)], []))
    return parsed
