"""第 11 輪:複雜度 > 20 的函式降到 25 個以內(可維護性 4 級);拆出來的小函式行為和原本一樣。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_complex_functions_reach_level_four():
    import static_metrics

    assert static_metrics.maintain_metrics()["cc_over_20"] <= 25


def test_nested_quantifier_still_spots_the_same_shapes():
    from codereview.analyzers.deep_checks import nested_quantifier

    for bad in ("(a+)+", r"(\w*)*", "(x+){2,}", "([a-z]+)*$"):
        assert nested_quantifier(bad), bad
    for good in ("a+b+", r"[(a+)]+", r"\(a+\)+", "(ab){2}", "(a|b)+"):
        assert not nested_quantifier(good), good


def test_catalog_states_keep_their_reasons():
    from codereview.checks import catalog

    rows = {r["id"]: r for r in catalog.evaluate({"languages": {"python"}, "mode": "quick", "tools": {"ruff": "failed"}}, [])}
    assert any(r["state"] == "failed" and "失敗" in r["reason"] for r in rows.values())
    assert any(r["state"] == "notrun" and "檢測不包含" in r["reason"] for r in rows.values())
    assert any(r["state"] == "na" and "專案裡沒有" in r["reason"] for r in rows.values())
