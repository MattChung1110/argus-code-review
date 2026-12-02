"""第三組挑戰者要求的三件事:看得出來的邏輯錯誤、沒有被執行到的函式、最可能藏問題的檔案。"""
from __future__ import annotations

from codereview.analyzers.logic_checks import logic_findings
from codereview.scan import ScanOptions, run_scan
from codereview.trust import benchmark, reach


def rules(code: str) -> list[str]:
    return [f.rule_id for f in logic_findings("m.py", code, "m")]


def test_index_one_past_the_end_is_reported_and_the_normal_loop_is_not():
    assert rules("def f(xs):\n    for i in range(len(xs) + 1):\n        print(xs[i])\n") == ["LGC001"]
    assert rules("def f(xs):\n    for i in range(len(xs)):\n        print(xs[i])\n") == []
    # 多跑一圈但沒有拿來當索引:不報
    assert rules("def f(xs):\n    for i in range(len(xs) + 1):\n        print(i)\n") == []


def test_contradicting_conditions_are_reported_and_a_real_range_is_not():
    assert rules("def f(n):\n    return n > 10 and n < 5\n") == ["LGC002"]
    assert rules("def f(n):\n    return 5 > n and 10 < n\n") == ["LGC002"]
    assert rules("def f(n):\n    return n > 5 and n < 5\n") == ["LGC002"]
    assert rules("def f(n):\n    return n >= 5 and n <= 5\n") == []
    assert rules("def f(n):\n    return n > 5 and n < 10\n") == []
    assert rules("def f(n, m):\n    return n > 10 and m < 5\n") == []


def test_dividing_by_a_length_needs_a_check_somewhere_in_the_function():
    assert rules("def f(xs):\n    return sum(xs) / len(xs)\n") == ["LGC003"]
    assert rules("def f(xs):\n    if not xs:\n        return 0\n    return sum(xs) / len(xs)\n") == []
    assert rules("def f(xs):\n    return sum(xs) / len(xs) if xs else 0\n") == []
    assert rules("def f(xs):\n    try:\n        return sum(xs) / len(xs)\n    except ZeroDivisionError:\n        return 0\n") == []


def test_common_bug_family_is_measured_and_its_misses_are_listed():
    result = benchmark.run()
    family = next(row for row in result["families"] if row["family"] == "bugs")
    assert family["falseAlarms"] == 0
    assert family["caught"] >= 16
    assert family["missed"] >= 1            # 題庫裡故意留著抓不到的題目;抓不到要列出來,不能藏


def test_reach_counts_a_function_only_when_its_body_ran():
    symbols = {"a.py": [["used", "function", 1, 3], ["unused", "function", 5, 9], ["K", "class", 11, 11],
                        ["K.m", "method", 12, 14]]}
    result = reach.measure(symbols, {"a.py": [1, 2, 5, 12]}, True, {"a.py"})     # 5、12 是 def 那一行,不算
    assert (result["functions"], result["ran"], result["neverTotal"]) == (3, 1, 2)
    assert [row["name"] for row in result["never"]] == ["unused", "K.m"]         # 最長的在前面
    assert reach.never_in(result, "a.py") == ["unused", "K.m"]
    assert reach.measure(symbols, None, False, {"a.py"})["measured"] is False


def test_risk_map_explains_every_score():
    measured = reach.measure({"a.py": [["f", "function", 1, 9], ["g", "function", 11, 19]]}, {"a.py": [2]}, True, {"a.py"})
    rows = reach.risk([
        {"path": "a.py", "python": True, "loc": 200, "complexity": 14, "dependents": 5, "changed": True, "weighted": 8.0, "findings": 2},
        {"path": "b.py", "python": True, "loc": 10, "complexity": 1, "dependents": 0, "changed": False, "weighted": 0.0, "findings": 0},
    ], measured)
    assert [row["path"] for row in rows] == ["a.py"]
    assert len(rows[0]["reasons"]) == 5 and rows[0]["score"] <= 100
    assert "2 個函式裡有 1 個沒有被執行到" in rows[0]["reasonText"]


def test_scan_records_reach_and_reports_the_logic_bug(tmp_path, store):
    project = tmp_path / "p"
    project.mkdir()
    (project / "calc.py").write_text(
        "def average(values):\n    return sum(values) / len(values)\n\n\n"
        "def total(prices):\n    result = 0\n    for i in range(len(prices) + 1):\n        result += prices[i]\n    return result\n",
        encoding="utf-8")
    scan_id = run_scan(project, store, mode="dynamic", options=ScanOptions(behaviour=True)).scan_id
    found = {row["rule_id"] for row in store.findings_of(scan_id)}
    assert {"LGC001", "LGC003"} <= found
    extra = store.scan_info(scan_id)["extra"]
    assert extra["reach"]["measured"] and extra["reach"]["functions"] == 2
    assert extra["tools"]["logic"] == "ran"
    quick = run_scan(project, store, mode="quick").scan_id
    assert store.scan_info(quick)["extra"]["reach"]["measured"] is False
