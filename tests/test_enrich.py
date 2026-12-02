from factories import make

from codereview.findings.enrich import dedupe, enrich
from codereview.parsing.python_parser import parse_python

SRC = "def f(x):\n    y = x\n    return eval(y)\n"


def test_enrich_fills_snippet_and_symbol():
    f = make(file_path="m.py", line_start=3, line_end=3, snippet="", symbol="")
    enrich([f], {"m.py": SRC}, {"m.py": parse_python("m.py", SRC)})
    assert f.snippet == "    return eval(y)"
    assert f.symbol == "m.f"


def test_enrich_keeps_existing_values():
    f = make(file_path="m.py", line_start=3, line_end=3, snippet="keep", symbol="keep.me")
    enrich([f], {"m.py": SRC}, {"m.py": parse_python("m.py", SRC)})
    assert (f.snippet, f.symbol) == ("keep", "keep.me")


def test_dedupe_by_fingerprint():
    assert len(dedupe([make(), make(line_start=99), make(rule_id="X")])) == 2
