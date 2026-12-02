"""第 25 輪:資料流分析與結構檢查拆開(結果不變);複雜度不能長回去。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _worst(path: Path, name: str) -> int:
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", str(path)], capture_output=True, text=True,
                          encoding="utf-8", check=True)
    return max(item["complexity"] for items in json.loads(done.stdout).values() for item in items
               if isinstance(item, dict) and item["name"] == name)


def test_split_entry_points_stay_small():
    pytest.importorskip("radon")
    assert _worst(ROOT / "src" / "codereview" / "dataflow" / "taint.py", "analyze_python") <= 20
    assert _worst(ROOT / "src" / "codereview" / "analyzers" / "deep_checks.py", "python_findings") <= 20


def test_deep_rules_still_fire_in_order():
    from codereview.analyzers.deep_checks import python_findings

    text = (
        "def is_allowed(user):\n    try:\n        return user.ok\n    except Exception:\n        return True\n\n"
        "def upload(request):\n    f = request.files['f']\n    f.save('/data/' + f.filename)\n\n"
        "def buy(item):\n    if item.stock > 0:\n        item.stock -= 1\n        item.save()\n\n"
        "def gone():\n    return 1\n    print('never')\n")
    rules = [f.rule_id for f in python_findings("app.py", text, "app")[0]]
    assert rules == ["DEAD002", "EXC001", "UPL001", "RACE002"]


def test_cross_file_taint_still_reaches_the_sink():
    from codereview.dataflow import taint

    files = {"db.py": ("def run(cur, q):\n    cur.execute(q)\n", "db"),
             "web.py": ("from flask import request\nfrom db import run\n\ndef view(cur):\n"
                        "    run(cur, request.args['q'])\n", "web")}
    external = taint.project_summaries(files)
    _flows, findings = taint.analyze_python("web.py", files["web.py"][0], "web", external)
    assert any(f.rule_id.startswith("TAINT") for f in findings)
