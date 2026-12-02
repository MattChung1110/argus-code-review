"""每個檔案裡的函式、類別與方法:給網狀圖畫成檔案節點周圍的小節點。

Python 用語法樹,其他語言用逐行比對認出宣告(認不出來的寫法就沒有節點,不影響檢測)。
回傳的每一項是 [名稱, 種類(function / class / method), 開始行, 結束行]。
"""
from __future__ import annotations

import ast
import re

PER_FILE = 80
TOTAL = 60000          # 幾十萬行的專案大約有兩三萬個函式;畫面上一次只畫得出一部分,但統計要用全部
_DECLARATIONS = {
    "javascript": [("class", r"^\s*(?:export\s+)?(?:default\s+)?class\s+(\w+)"),
                   ("function", r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s*\*?\s*(\w+)\s*\("),
                   ("function", r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>"),
                   ("method", r"^\s{2,}(?:static\s+|async\s+|get\s+|set\s+)*(\w+)\s*\([^)]*\)\s*\{")],
    "java": [("class", r"^\s*(?:public|private|protected|abstract|final|static|\s)*(?:class|interface|enum|record)\s+(\w+)"),
             ("method", r"^\s+(?:public|private|protected|static|final|abstract|synchronized|\s)+[\w<>\[\], ?]+\s+(\w+)\s*\([^;]*$")],
    "csharp": [("class", r"^\s*(?:public|private|protected|internal|abstract|sealed|static|partial|\s)*(?:class|interface|struct|enum|record)\s+(\w+)"),
               ("method", r"^\s+(?:public|private|protected|internal|static|virtual|override|async|sealed|\s)+[\w<>\[\], ?]+\s+(\w+)\s*\([^;]*$")],
    "go": [("function", r"^func\s+(?:\([^)]*\)\s*)?(\w+)\s*\("), ("class", r"^type\s+(\w+)\s+(?:struct|interface)")],
    "php": [("class", r"^\s*(?:abstract\s+|final\s+)?(?:class|interface|trait)\s+(\w+)"),
            ("function", r"^\s*(?:public|private|protected|static|abstract|final|\s)*function\s+&?(\w+)\s*\(")],
    "ruby": [("class", r"^\s*(?:class|module)\s+([\w:]+)"), ("function", r"^\s*def\s+(?:self\.)?([\w?!]+)")],
    "c": [("function", r"^[A-Za-z_][\w\s\*]*?\b(\w+)\s*\([^;]*\)\s*\{?\s*$")],
}
_DECLARATIONS.update({                              # 第 18 代
    "elixir": [
    ("class", r"^\s*defmodule\s+([\w.]+)"),
    ("function", r"^\s*defp?\s+(\w+[?!]?)"),
    ],
    "groovy": [
    ("class", r"^\s*(?:abstract\s+|final\s+)*(?:class|interface|trait|enum)\s+(\w+)"),
    ("function", r"^\s*(?:(?:public|private|protected|static)\s+)*def\s+(\w+)\s*\("),
    ],
    "perl": [
    ("function", r"^\s*sub\s+(\w+)"),
    ("class", r"^\s*package\s+([\w:]+)"),
    ],
    "lua": [
    ("function", r"^\s*(?:local\s+)?function\s+([\w.:]+)\s*\("),
    ("function", r"^\s*(?:local\s+)?([\w.]+)\s*=\s*function\s*\("),
    ],
    "dart": [
    ("class", r"^\s*(?:abstract\s+|sealed\s+|base\s+|final\s+)*(?:class|mixin|enum|extension)\s+(\w+)"),
    ("function", r"^\s*(?:static\s+|external\s+)*(?:Future<[^>]*>|Stream<[^>]*>|void|[A-Z]\w*(?:<[^>]*>)?\??|int|double|bool|String|dynamic)\s+(\w+)\s*\("),
    ],
    "kotlin": [("class", r"^\s*(?:(?:public|private|internal|open|abstract|data|sealed|enum)\s+)*(?:class|interface|object)\s+(\w+)"),
               ("function", r"^\s*(?:(?:public|private|internal|override|suspend|inline|open)\s+)*fun\s+(?:<[^>]*>\s*)?(?:\w+\.)?(\w+)\s*\(")],
    "swift": [("class", r"^\s*(?:(?:public|private|internal|open|final)\s+)*(?:class|struct|enum|protocol|actor)\s+(\w+)"),
              ("function", r"^\s*(?:(?:public|private|internal|open|static|override|mutating)\s+)*func\s+(\w+)")],
    "rust": [("class", r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:struct|enum|trait)\s+(\w+)"),
             ("function", r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:unsafe\s+)?fn\s+(\w+)")],
    "scala": [("class", r"^\s*(?:(?:case|abstract|sealed|final)\s+)*(?:class|trait|object)\s+(\w+)"),
              ("function", r"^\s*(?:(?:private|protected|override|final)\s+)*def\s+(\w+)")],
})
_DECLARATIONS["typescript"] = _DECLARATIONS["javascript"]
_DECLARATIONS["cpp"] = _DECLARATIONS["c"] + [("class", r"^\s*(?:class|struct)\s+(\w+)")]
_KEYWORDS = {"if", "for", "while", "switch", "catch", "return", "else", "function", "constructor", "new", "do", "try"}


def extract(path: str, language: str, text: str) -> list[list]:
    if language == "python":
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return []
        found: list[list] = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                found.append([node.name, "function", node.lineno, node.end_lineno or node.lineno])
            elif isinstance(node, ast.ClassDef):
                found.append([node.name, "class", node.lineno, node.lineno])
                found += [[f"{node.name}.{member.name}", "method", member.lineno, member.end_lineno or member.lineno]
                          for member in node.body if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))]
        return found[:PER_FILE]
    patterns = [(kind, re.compile(pattern)) for kind, pattern in _DECLARATIONS.get(language, [])]
    if not patterns:
        return []
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 300:
            continue
        for kind, pattern in patterns:
            match = pattern.match(line)
            if match and match.group(1) not in _KEYWORDS:
                found.append([match.group(1), kind, number, number])
                break
    total = text.count("\n") + 1
    for position, item in enumerate(found):                     # 結束行:下一個宣告的前一行
        item[3] = found[position + 1][2] - 1 if position + 1 < len(found) else total
    return found[:PER_FILE]


def extract_all(files: list, sources: dict[str, str]) -> dict[str, list[list]]:
    """files:SourceFile 或 {path, language}。總數有上限,大專案只取前面的檔案。"""
    result: dict[str, list[list]] = {}
    count = 0
    for f in files:
        path, language = (f["path"], f["language"]) if isinstance(f, dict) else (f.path, f.language)
        if path not in sources:
            continue
        items = extract(path, language, sources[path])
        if items and count + len(items) <= TOTAL:
            result[path] = items
            count += len(items)
    return result


CALL_LIMIT = 8000


def _dotted(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _function_bodies(tree: ast.Module) -> list[tuple[str, str, ast.AST]]:
    """檔案最上層的函式與類別的方法:(名稱, 所屬類別, 節點)。方法的名稱是「類別.方法」。"""
    bodies: list[tuple[str, str, ast.AST]] = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            bodies.append((node.name, "", node))
        elif isinstance(node, ast.ClassDef):
            bodies += [(f"{node.name}.{member.name}", node.name, member) for member in node.body
                       if isinstance(member, (ast.FunctionDef, ast.AsyncFunctionDef))]
    return bodies


def call_links(symbols: dict[str, list[list]], sources: dict[str, str], imports: dict[str, set[str]]) -> list[list]:
    """函式之間的呼叫:[[呼叫的檔案, 第幾個函式, 被呼叫的檔案, 第幾個函式], ...](編號是 symbols 裡的順序)。

    只認得出 Python,而且只接「看名稱就能確定是誰」的呼叫:同一個檔案的函式、同一個類別的方法(self.方法)、
    以及這個檔案匯入的檔案裡同名的函式。執行時才決定呼叫誰的接不起來。
    imports:{檔案: 它匯入的檔案}。
    """
    index = {path: {item[0]: position for position, item in enumerate(items)} for path, items in symbols.items()}
    # 同名的(@property 與 setter、overload):呼叫的一方用「名稱 + 開始的行」找到自己那一個
    at_line = {path: {(item[0], item[2]): position for position, item in enumerate(items) if len(item) > 2}
               for path, items in symbols.items()}
    links: list[list] = []
    seen: set[tuple] = set()

    def target(path: str, owner: str, called: str):
        if not called:
            return None
        mine = index[path]
        base, _, last = called.rpartition(".")
        if not base:
            if called in mine:
                return path, mine[called]
        elif base in ("self", "cls") and owner and f"{owner}.{last}" in mine:
            return path, mine[f"{owner}.{last}"]
        elif f"{base}.{last}" in mine:                       # 類別.方法
            return path, mine[f"{base}.{last}"]
        if base in ("self", "cls"):
            return None                      # 自己類別裡沒有的方法(繼承來的):看名稱猜不出是誰,不接
        tail = base.rpartition(".")[2]
        for other in sorted(imports.get(path, ())):
            names = index.get(other, {})
            folder, _, filename = other.rpartition("/")
            stem = filename.rsplit(".", 1)[0]
            if stem == "__init__":
                stem = folder.rpartition("/")[2]
            # 沒有前綴的名稱(from x import f):看名稱。有前綴的:前綴要是那個檔案的模組名稱(utils.save()),
            # 或是它裡面的類別(Repo.save())。x.append()、logger.info() 這種物件的方法不接
            candidates = (last,) if not base else (f"{tail}.{last}", last if tail == stem else "")
            for candidate in candidates:
                if candidate and candidate in names:
                    return other, names[candidate]
        return None

    for path in symbols:
        if not path.endswith(".py") or path not in sources:
            continue
        try:
            tree = ast.parse(sources[path])
        except (SyntaxError, ValueError):
            continue
        for name, owner, node in _function_bodies(tree):
            source_index = at_line[path].get((name, node.lineno), index[path].get(name))
            if source_index is None:
                continue
            for call in ast.walk(node):
                if not isinstance(call, ast.Call):
                    continue
                found = target(path, owner, _dotted(call.func))
                key = (path, source_index, *found) if found else None
                if found and key not in seen and (found[0], found[1]) != (path, source_index):
                    seen.add(key)
                    links.append([path, source_index, found[0], found[1]])
                    if len(links) >= CALL_LIMIT:
                        return links
    return links
