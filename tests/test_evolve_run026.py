"""第 26 輪:模擬值的產生與植入測試的變異拆開(結果不變)。"""
from __future__ import annotations

import dataclasses
import datetime
import enum
import json
import pathlib
import subprocess
import sys
import typing
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_split_functions_stay_small():
    pytest.importorskip("radon")
    files = [str(ROOT / "src" / "codereview" / "trial" / "harness.py"), str(ROOT / "src" / "codereview" / "trust" / "seeded.py")]
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", *files], capture_output=True, text=True,
                          encoding="utf-8", check=True)
    sizes = {item["name"]: item["complexity"] for items in json.loads(done.stdout).values() for item in items
             if isinstance(item, dict)}
    assert sizes["synthesize"] <= 20 and sizes["_mutations"] <= 20


class _Tone(enum.Enum):
    LOW = "low"


@dataclasses.dataclass
class _Order:
    id: int
    when: datetime.date
    note: str = ""


def test_synthesized_values_follow_annotations():
    from codereview.trial import harness

    assert harness.synthesize(int, "price") == 100 and harness.synthesize(typing.Optional[str], "name")
    assert harness.synthesize(tuple[int, ...], "n") == (1,) and list(harness.synthesize(dict[str, int], "x").values()) == [1]
    assert harness.synthesize(set[int], "n") == {1} and harness.synthesize(typing.Literal["a", "b"]) == "a"
    assert harness.synthesize(_Tone) is _Tone.LOW and harness.synthesize(datetime.date) == datetime.date(2026, 1, 15)
    order = harness.synthesize(_Order)
    assert order.id == 1 and order.when == datetime.date(2026, 1, 15) and order.note == ""
    assert isinstance(harness.synthesize(pathlib.Path, "root_dir"), pathlib.Path)


def test_mutations_cover_every_operator():
    from codereview.trust.seeded import _mutations

    text = ("def total(a, b):\n    return a + b\n\n"
            "def check(x, items):\n    if x == 1:\n        return True\n    if x <= 2 and items:\n        pass\n"
            "    for i in range(x):\n        pass\n    try:\n        total(x, 1)\n    except ValueError:\n        raise\n"
            "    if items:\n        return False\n    return False\n")
    kinds = {m[0] for m in _mutations(text)}
    assert {"arithmetic", "flipped_condition", "wrong_return", "bool_swap", "off_by_one", "swallowed_exception",
            "negated_condition", "undefined_name", "missing_argument"} <= kinds
