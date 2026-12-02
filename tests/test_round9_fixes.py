"""第 8 輪延伸修改包(批次 ARGUS-R8-202611251130-9c62d1)改掉的問題。"""
from __future__ import annotations

import sys

from codereview.analyzers import base, change_checks
from codereview.dbschema import extract
from codereview.reports import fixreport


# ---- T014 用 python -m 執行的工具,版本要算進快取的鍵 ----
def test_t014_module_version_is_part_of_the_cache_key(monkeypatch):
    import importlib.metadata

    cmd = [sys.executable, "-m", "pytest", "-q"]
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "1.0")
    first = base.module_stamp(cmd, sys.executable)
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "2.0")
    assert first == "|pytest==1.0" and base.module_stamp(cmd, sys.executable) == "|pytest==2.0"
    assert base.module_stamp(["ruff", "check", "."], "ruff") == ""               # 不是 -m:看執行檔的修改時間就夠
    assert base.module_stamp(cmd, "C:/other/python.exe") == ""                   # 別的 Python:查不到它的套件


def test_t014_upgrading_the_tool_misses_the_cache(tmp_path, monkeypatch):
    import importlib.metadata

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    (tmp_path / "proj").mkdir()
    calls = []

    def runner(cmd, cwd):
        calls.append(cmd)
        return "output"

    cmd = [sys.executable, "-m", "pytest", "--version"]
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "1.0")
    hits: list = []
    run = base.cached(runner, tmp_path / "proj", "state", hits)
    run(cmd, tmp_path / "proj")
    run(cmd, tmp_path / "proj")
    assert len(calls) == 1 and len(hits) == 1                                    # 同一個版本:第二次用快取
    monkeypatch.setattr(importlib.metadata, "version", lambda name: "2.0")
    base.cached(runner, tmp_path / "proj", "state", hits)(cmd, tmp_path / "proj")
    assert len(calls) == 2                                                       # 升級之後:重新執行


# ---- T017 行數相同的改寫,raise 換成別的敘述也要報 ----
def test_t017_raise_replaced_by_a_log_call_in_an_equal_sized_block():
    old = "def f(x):\n    if x < 0:\n        raise ValueError(x)\n    return x\n"
    new = "def f(x):\n    if x < 0:\n        logger.warning(x)\n    return x\n"
    found = change_checks.risky_changes(old, new)
    assert [(item["line"], item["kind"]) for item in found] == [(3, "swallowed")]
    assert found[0]["before"] == "raise ValueError(x)" and found[0]["after"] == "logger.warning(x)"


def test_t017_no_duplicate_and_no_report_when_the_raise_is_kept():
    swallowed = change_checks.risky_changes("def f():\n    raise E()\n", "def f():\n    pass\n")
    assert [(item["line"], item["kind"]) for item in swallowed] == [(2, "swallowed")]        # 只報一次
    moved = change_checks.risky_changes("def f(x):\n    raise E(x)\n    y = 1\n", "def f(x):\n    y = 2\n    raise E(x)\n")
    assert [item for item in moved if item["kind"] == "swallowed"] == []


# ---- T046 for row in conn.execute(...) 只查一次 ----
def _db005(code: str) -> list[int]:
    return [f.line_start for f in extract.analyze_python("app.py", code, "app")[2] if f.rule_id == "DB005"]


def test_t046_query_in_the_for_header_is_not_a_query_per_round():
    assert _db005("def f(conn):\n    for row in conn.execute('SELECT id FROM t'):\n        print(row)\n") == []
    assert _db005("def f(conn, ids):\n    for i in ids:\n        pass\n    else:\n"
                  "        conn.execute('SELECT id FROM t')\n") == []


def test_t046_real_queries_inside_loops_are_still_reported():
    assert _db005("def f(conn, ids):\n    for i in ids:\n        conn.execute('SELECT id FROM t WHERE id = ?', (i,))\n") == [3]
    assert _db005("def f(conn, ids):\n    for i in ids:\n        for row in conn.execute('SELECT id FROM t'):\n"
                  "            print(row)\n") == [3]
    assert _db005("def f(conn):\n    while conn.execute('SELECT 1 FROM t').fetchone():\n        pass\n") == [2]


# ---- 拆開之後的 parse_report、_orm_tables:行為要和原本一樣 ----
def test_parse_report_helpers_keep_the_same_result():
    text = ("<!-- argus-report version=2 batch=B1 round=3 -->\n- 開工確認:2026-11-25 10:00\n- 代理:某代理\n\n## T001\n\n"
            "- 批次:B1\n- 指紋:`abcdef0123456789`\n- **結論**: 已修正\n- 根本原因:第一行\n  第二行\n- 修改前後:\n\n```diff\n"
            "- 結論:這一行在區塊裡\n+ x\n```\n\n- 測試:\n- 測試:有寫\n- 測試:\n\n## T002\n\n- 批次:B2\n- 指紋:1234567890abcdef\n"
            "- 結論:不知道\n\n## 沒有內容的段落\n")
    result = fixreport.parse_report(text)
    first, second = result["items"]
    assert (result["version"], result["batch"], result["round"], result["ack"], result["agent"]) == \
        (2, "B1", 3, "2026-11-25 10:00", "某代理")
    assert first["status"] == "fixed" and first["fingerprint"] == "abcdef0123456789" and first["problem"] == ""
    assert first["cause"] == "第一行\n第二行" and first["diff"] == "- 結論:這一行在區塊裡\n+ x" and first["tests"] == "有寫"
    assert second["status"] == "" and second["problem"] == "看不懂結論「不知道」"
    assert result["problems"] == ["回報裡混了 2 個批次的任務:B1、B2。"]
