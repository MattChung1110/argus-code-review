"""壓力測試:資料一多就變慢得很快、逾時或當掉的函式要被抓到;線性的不能誤報;沒改的檔案沿用結論。"""
from __future__ import annotations

import os

import textwrap
from pathlib import Path

from codereview.scan import ScanOptions, run_scan
from codereview.trust import stress


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


def _project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    _write(root, "app/__init__.py", "")
    _write(root, "app/lists.py", '''
        def unique(items: list[int]) -> list[int]:
            out = []
            for x in items:
                if x not in out:
                    out.append(x)
            return out


        def total(items: list[int]) -> int:
            result = 0
            for x in items:
                result += x
            return result


        def deep(items: list[int]) -> int:
            if not items:
                return 0
            for _ in range(1):
                return items[0] + deep(items[1:])
    ''')
    return root


def test_judge_growth_rules():
    linear = [{"size": 500, "status": "pass", "seconds": 0.05, "error": ""},
              {"size": 2000, "status": "pass", "seconds": 0.2, "error": ""},
              {"size": 8000, "status": "pass", "seconds": 0.8, "error": ""}]
    assert stress.judge(linear) is None
    square = [{"size": 500, "status": "pass", "seconds": 0.01, "error": ""},
              {"size": 2000, "status": "pass", "seconds": 0.07, "error": ""},
              {"size": 8000, "status": "pass", "seconds": 1.1, "error": ""}]
    assert stress.judge(square)["rule"] == "STR001"
    fast = [dict(t, seconds=t["seconds"] / 20) for t in square]
    assert stress.judge(fast) is None                          # 太快:量測雜訊,不判斷
    timeout = square[:2] + [{"size": 8000, "status": "timeout", "seconds": 8.0, "error": ""}]
    assert stress.judge(timeout)["rule"] == "STR002"
    crash = square[:1] + [{"size": 2000, "status": "error", "seconds": 0.0, "error": "RecursionError"}]
    assert stress.judge(crash)["rule"] == "STR003"
    broken = [{"size": 500, "status": "load_error", "seconds": 0, "error": ""}]
    assert stress.judge(broken) is None                        # 小量就跑不起來:不是壓力的問題


def test_grow_keeps_shape():
    assert stress._grow([1, 2, 3], 5) == [0, 1, 2, 3, 4]
    rows = stress._grow([{"id": 1, "name": "a"}], 3)
    assert [r["id"] for r in rows] == [1, 2, 3] and rows[2]["name"] == "a"
    assert len(stress._grow("測試資料", 10, "content")) == 10 and stress._grow("測試資料", 10, "notify") == "測試資料"
    assert stress._grow("@file", 10) == "@file"
    assert stress.scalable({"a": [1], "b": "@db", "c": 3, "text": "abc", "notify": "x"}) == ["a", "text"]


def test_scan_reports_quadratic_and_recursion_but_not_linear(tmp_path, store):
    root = _project(tmp_path)
    result = run_scan(root, store, "dynamic", options=ScanOptions(behaviour=True, run_tests=False))
    found = {(f.rule_id, f.symbol) for f in result.findings if f.source == "stress"}
    # 平方成長是量時間判斷的:CI 的共用主機快慢不定(8000 筆可能直接逾時),只在一般的電腦上要求一定抓到;
    # 遞迴太深與「線性的不能報」不看時間,哪裡都要成立
    if not os.environ.get("CI"):
        assert {("STR001", "app.lists.unique"), ("STR002", "app.lists.unique")} & found
    assert ("STR003", "app.lists.deep") in found
    assert not any(symbol == "app.lists.total" for _rule, symbol in found)
    assert result.extra["tools"]["stress"] == "ran"
    # 沒改的檔案:不重測,結論沿用,問題不會變成已修好
    again = run_scan(root, store, "dynamic", options=ScanOptions(behaviour=True, run_tests=False))
    assert again.extra["stress"]["tested"] == 0
    assert {(f.rule_id, f.symbol) for f in again.findings if f.source == "stress"} == found
    assert not [f for f in again.diff.fixed if f.source == "stress"]


def test_quick_mode_does_not_run_stress(tmp_path, store):
    root = _project(tmp_path)
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False))
    assert result.extra["tools"]["stress"] == "skipped"


def test_slow_at_any_size_and_path_arguments_are_not_stress_problems():
    slow = [{"size": 500, "status": "pass", "seconds": 4.6, "error": ""},
            {"size": 2000, "status": "timeout", "seconds": 8.0, "error": ""}]
    assert stress.judge(slow) is None                          # 本來就慢(例如轉檔),不是資料量造成的
    assert stress.scalable({"src": "sample.txt", "out_dir": "x", "text": "abc"}) == ["text"]
    assert stress.grown_spec({"args": {"path": "sample.txt", "text": "ab"}}, 6)["args"] == {"path": "sample.txt", "text": "ababab"}
