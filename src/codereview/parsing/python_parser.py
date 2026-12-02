"""以標準庫 ast 解析 Python:符號、匯入、呼叫。"""
from __future__ import annotations

import ast
from dataclasses import dataclass, field


@dataclass
class Symbol:
    qualname: str
    kind: str          # module / class / function
    line_start: int
    line_end: int


@dataclass
class ParsedFile:
    path: str
    module: str
    imports: list[str] = field(default_factory=list)
    symbols: list[Symbol] = field(default_factory=list)
    calls: list[tuple[str, str]] = field(default_factory=list)   # (呼叫者, 被呼叫名稱)
    error: str = ""


def module_name(path: str) -> str:
    parts = path[:-3].split("/") if path.endswith(".py") else path.split("/")
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def _resolve(current: str, is_package: bool, module: str | None, level: int) -> str:
    if level == 0:
        return module or ""
    package = current if is_package else current.rpartition(".")[0]
    parts = package.split(".") if package else []
    # 往上超出頂層套件(a.b 裡寫 from ..x import y):Python 會報錯,這裡當成解析不了
    if level - 1 > len(parts) or (level > 1 and level - 1 == len(parts)):
        return ""
    parts = parts[: len(parts) - (level - 1)]
    if module:
        parts.append(module)
    return ".".join(parts)


def _call_name(node: ast.AST) -> str:
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


class _Visitor(ast.NodeVisitor):
    def __init__(self, module: str):
        self.stack = [module]
        self.symbols: list[Symbol] = []
        self.calls: list[tuple[str, str]] = []

    def _define(self, node, kind: str) -> None:
        qualname = f"{self.stack[-1]}.{node.name}"
        self.symbols.append(Symbol(qualname, kind, node.lineno, node.end_lineno or node.lineno))
        self.stack.append(qualname)
        self.generic_visit(node)
        self.stack.pop()

    def visit_ClassDef(self, node):
        self._define(node, "class")

    def visit_FunctionDef(self, node):
        self._define(node, "function")

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        name = _call_name(node.func)
        if name:
            self.calls.append((self.stack[-1], name))
        self.generic_visit(node)


def parse_python(path: str, text: str) -> ParsedFile:
    module = module_name(path)
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return ParsedFile(path, module, error=f"SyntaxError line {exc.lineno}: {exc.msg}")
    except (ValueError, RecursionError, MemoryError) as exc:      # NUL 位元組、巢狀太深:只放棄這個檔案,不中斷整次檢測
        return ParsedFile(path, module, error=f"{type(exc).__name__}: {str(exc)[:200]}")

    imports: list[str] = []
    is_package = path.endswith("__init__.py")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = _resolve(module, is_package, node.module, node.level)
            if base:
                imports.append(base)
                imports.extend(f"{base}.{a.name}" for a in node.names if a.name != "*")

    visitor = _Visitor(module)
    try:
        visitor.visit(tree)
    except RecursionError as exc:
        return ParsedFile(path, module, imports, error=f"RecursionError: {str(exc)[:200]}")
    total_lines = max(1, len(text.splitlines()))
    symbols = [Symbol(module, "module", 1, total_lines), *visitor.symbols]
    return ParsedFile(path, module, imports, symbols, visitor.calls)


def symbol_at(parsed: ParsedFile, line: int) -> str:
    containing = [s for s in parsed.symbols if s.line_start <= line <= s.line_end]
    if not containing:
        return parsed.module
    # 範圍一樣大時(例如整個檔案只有一個函式),取巢狀最深的符號
    return min(containing, key=lambda s: (s.line_end - s.line_start, -s.qualname.count("."))).qualname
