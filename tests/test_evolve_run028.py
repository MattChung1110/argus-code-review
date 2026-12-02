"""第 28 輪:行為比對拆開(結果不變);複雜度不能長回去。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_behaviour_functions_stay_small():
    pytest.importorskip("radon")
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", str(ROOT / "src" / "codereview" / "trust" / "behaviour.py")],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    worst = max(item["complexity"] for items in json.loads(done.stdout).values() for item in items if isinstance(item, dict))
    assert worst <= 20


def test_differing_skips_unstable_and_incomparable_cases():
    from codereview.trust import behaviour

    by_symbol = {"m.f": {"path": "m.py"}}
    baseline = {"m.f|a": {"h": "1", "inp": "x", "st": "pass"}, "m.f|b": {"h": "1", "inp": "x", "st": "pass", "unstable": True},
                "m.f|c": {"h": "1", "inp": "x", "st": "timeout"}}
    observed = {"m.f|a": {"h": "2", "inp": "x", "st": "pass"}, "m.f|b": {"h": "2", "inp": "x", "st": "pass"},
                "m.f|c": {"h": "2", "inp": "x", "st": "pass"}}
    state = {"unstable": 0}
    differing = behaviour._differing({"m.f|a", "m.f|b", "m.f|c"}, baseline, observed, by_symbol, state)
    assert [case for case, _base, _now in differing["m.f"]] == ["a"] and state["unstable"] == 1


def test_accepted_change_becomes_the_new_baseline():
    from codereview.trust import behaviour

    function = {"path": "m.py", "name": "f", "signature": "f(x)", "line": 1, "endLine": 2}
    differing = {"m.f": [("normal", {"h": "1", "st": "pass", "say": "回傳 1"}, {"h": "2", "st": "pass", "say": "回傳 2"})]}
    state = {"changed": 0}
    first = behaviour._changed_functions(differing, {"m.f": function}, {}, {}, set(), state)
    assert [f.rule_id for f in first] == ["BEH001"] and state["changed"] == 1
    baseline = {}
    again = behaviour._changed_functions(differing, {"m.f": function}, {}, baseline, {first[0].fingerprint}, state)
    assert again == [] and baseline["m.f|normal"]["h"] == "2"
