"""第 12 代第 7 輪:補測試(模擬資料的產生:照名稱與型別給值、空值、極端值、攻擊字串、例外的說明)。"""
from __future__ import annotations

import pytest


@pytest.mark.parametrize(("name", "expected"), [
    ("email", "test@example.com"), ("mobile", "0912345678"), ("file_path", "sample.txt"), ("host", "https://example.com"),
    ("start_date", "2026-01-15"), ("created_time", "2026-01-15 09:30:00"), ("api_token", "simulated-token"),
    ("status", "active"), ("customer", "王小明"), ("sku", "A001"), ("note", "測試資料")])
def test_text_values_follow_the_name(name, expected):
    from codereview.trial.cases import _text_value

    assert _text_value(name) == expected


def test_typed_and_untyped_values():
    from codereview.trial import cases

    assert cases._typed_value("db", "Any") == "@db" and cases._typed_value("request", "") == "@request"
    assert cases._typed_value("n", "int") == 1 and cases._typed_value("p", "Decimal") == 100
    assert cases._typed_value("f", "bool") is True and cases._typed_value("ids", "list[int]") == [1, 2, 3]
    assert cases._typed_value("items", "list")[0]["name"] == "模擬商品"
    assert cases._typed_value("d", "dict") == {"id": 1, "name": "模擬資料"}
    assert cases._untyped_value("page") == 1 and cases._untyped_value("total_price") == 100
    assert cases._untyped_value("is_admin") is True and cases._untyped_value("tags") == [1, 2, 3]
    assert cases._untyped_value("payload")["email"] == "test@example.com"


def test_empty_extreme_and_poison():
    from codereview.trial import cases

    assert [cases._empty(v) for v in (True, 5, "x", "@db", [1], {"a": 1}, None)] == [False, 0, "", "@db", [], {}, None]
    assert cases._empty(5, optional=True) is None
    assert cases._extreme(3) == -999999999999 and cases._extreme("x") == "@long" and cases._extreme("@db") == "@db"
    assert cases._extreme([1]) == [None, -1, "@long"] and cases._extreme({})["qty"] == 10 ** 9 and cases._extreme(True) is True
    assert cases._poison({"a": "x", "b": 1, "c": ["y"], "d": "@db", "e": []}, "' OR 1=1") == {
        "a": "' OR 1=1", "b": 1, "c": ["' OR 1=1"], "d": "@db", "e": ["' OR 1=1"]}


def test_error_verdicts():
    from codereview.trial.cases import _error_verdict

    blocked = _error_verdict({"kind": "normal"}, {"type": "PermissionError"}, [2])
    assert blocked["verdict"] == "blocked" and blocked["flagged"] == [2]
    attack = _error_verdict({"kind": "attack"}, {"type": "RuntimeError", "message": "x", "line": 5}, [])
    assert attack["summary"].startswith("第 5 行丟出 RuntimeError") and "注入的字串" in attack["summary"]
    assert "專案自訂的例外" in _error_verdict({"kind": "normal"}, {"type": "OrderError", "own": True}, [])["summary"]
    assert "模擬資料的格式" in _error_verdict({"kind": "normal"}, {"type": "KeyError"}, [])["summary"]
    assert _error_verdict({"kind": "normal"}, {"type": "OSError"}, [])["summary"].endswith(":")
