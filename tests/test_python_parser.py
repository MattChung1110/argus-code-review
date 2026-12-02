from codereview.parsing.python_parser import module_name, parse_python, symbol_at

SRC = '''from . import service
import os

class Repo:
    def load(self):
        return os.path.join("a", "b")

def run():
    Repo().load()
    service.go()
'''


def test_parse_python_symbols_imports_calls():
    p = parse_python("app/db.py", SRC)
    assert p.module == "app.db"
    assert {"app", "app.service", "os"} <= set(p.imports)
    kinds = {(s.qualname, s.kind) for s in p.symbols}
    assert ("app.db.Repo", "class") in kinds
    assert ("app.db.Repo.load", "function") in kinds
    assert ("app.db.run", "function") in kinds
    assert ("app.db.run", "service.go") in p.calls
    assert ("app.db.Repo.load", "os.path.join") in p.calls


def test_symbol_at_returns_innermost():
    p = parse_python("app/db.py", SRC)
    assert symbol_at(p, 6) == "app.db.Repo.load"
    assert symbol_at(p, 2) == "app.db"


def test_syntax_error_is_reported():
    p = parse_python("bad.py", "def (:\n")
    assert p.error.startswith("SyntaxError")


def test_init_module_name():
    assert module_name("app/__init__.py") == "app"
