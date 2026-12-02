"""第 3 代(P25):試跑沙箱(trial/harness.py)的純邏輯,在同一個行程裡測。

harness.py 平常在另一個 Python 行程裡執行(覆蓋率量不到)。這裡把它當成一般模組載入,只測不會改到行程狀態的部分
(建立模擬值、模擬的資料庫與請求、參數轉換、結果整理);會換掉 open、socket 的 install() 不在這裡呼叫。
載入前先切到暫存資料夾:模組載入時把「目前的資料夾」當成沙箱,範例檔案會建在那裡。
"""
from __future__ import annotations

import dataclasses
import enum
import importlib.util
import os
import pathlib
import sqlite3
import typing
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[1] / "src" / "codereview" / "trial" / "harness.py"


@pytest.fixture
def harness(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CODEREVIEW_TRIAL_TMP", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    spec = importlib.util.spec_from_file_location(f"harness_under_test_{id(tmp_path)}", HARNESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_record_keeps_at_most_120_of_each_kind(harness):
    for i in range(130):
        harness.record("sql", f"SELECT {i}")
    harness.record("cmd", "ls")
    kinds = [op["kind"] for op in harness.OPS]
    assert kinds.count("sql") == 120 and kinds.count("cmd") == 1 and harness._OP_COUNTS["sql"] == 130


def test_sandbox_paths(harness, tmp_path):
    inside = str(tmp_path / "a.py")
    assert harness.in_sandbox(inside) and not harness.in_sandbox("<string>") and not harness.in_sandbox("rel.py")
    assert harness.inside(tmp_path / "x", (harness.SANDBOX,)) and not harness.inside(os.path.join(os.path.abspath(os.sep), "elsewhere", "x"), (harness.SANDBOX,))
    assert harness.inside(3, (harness.SANDBOX,))                     # 檔案代號不是路徑


def test_stub_accepts_anything(harness):
    stub = harness.Stub("client")
    assert stub.anything.deeper("x", y=1) is not None and list(stub) == [] and bool(stub)
    with stub as inner:
        assert inner["key"] is not None
    assert "client" in repr(stub)


def test_bag_and_fake_request(harness):
    bag = harness.Bag({"page": "2", "tags": ["a", "b"]})
    assert bag.get("page", type=int) == 2 and bag.get("missing", "x") == "x" and bag.getlist("tags") == ["a", "b"]
    assert "page" in bag and len(bag) >= 2 and bag and dict(bag.items())["page"] == "2"
    request = harness.FakeRequest({"name": "王小明"})
    assert request.args.get("name") == "王小明" and request.get_json().get("name") == "王小明"


def test_fake_database_records_sql(harness):
    connection = harness.FakeConnection([{"id": 1}])
    with connection as db:
        cursor = db.cursor()
        cursor.execute("SELECT * FROM users WHERE id = %s", (1,))
        assert cursor.fetchall() and cursor.fetchone() is not None and list(cursor.fetchmany(1))
        db.commit()
    assert any(op["kind"] == "sql" and "users" in op["text"] for op in harness.OPS)


def test_real_cursor_rewrites_parameter_styles(harness):
    style = harness.RealCursor._sqlite_style
    assert style("SELECT * FROM t WHERE a = %s AND b = %(name)s") == "SELECT * FROM t WHERE a = ? AND b = :name"
    assert style("SELECT '%s' , 100%% FROM t WHERE a = %s") == "SELECT '%s' , 100% FROM t WHERE a = ?"
    real = harness.RealCursor(sqlite3.connect(":memory:").cursor())
    real.execute("CREATE TABLE t (a)")
    real.executemany("INSERT INTO t VALUES (%s)", [(1,), (2,)])
    assert real.execute("SELECT count(*) FROM t").fetchone()[0] == 2


class Color(enum.Enum):
    RED = 1


@dataclasses.dataclass
class Order:
    order_id: int
    price: float
    note: str = ""


class Plain:
    def __init__(self, name: str, when: "int"):
        self.name, self.when = name, when


def test_synthesize_builds_values_from_hints(harness):
    s = harness.synthesize
    assert s(int, "price") == 100 and s(int, "count") == 1 and s(str, "email") == "test@example.com"
    assert s(str, "url").startswith("https://") and s(bool) is True and s(None) is None
    assert s(list[int]) == [1] and s(dict[str, int], "amount") == {"simulated-token": 100} and s(tuple[int, ...]) == (1,)
    assert s(tuple[int, str], "x") == (1, "測試資料") and s(typing.Optional[int]) == 1
    assert s(typing.Literal["a", "b"]) == "a" and s(typing.Callable[[int], int])(1) is None
    assert s(set[str]) == {"測試資料"} and s(Color) is Color.RED and s(type[int]) is int
    assert isinstance(s(pathlib.Path, "folder"), pathlib.Path) and s(pathlib.Path, "folder").is_dir()
    order = s(Order)
    assert isinstance(order, Order) and order.price == 100.0
    assert isinstance(s(Plain), Plain) and list(s(typing.Iterator[int])) == [1] and isinstance(s(typing.Any, "x", depth=5), harness.Stub)


def test_resolve_markers_and_build_arguments(harness):
    request = harness.FakeRequest({})
    new_db = lambda: harness.FakeConnection([])  # noqa: E731
    assert harness.resolve("@request", typing.Any, "r", request, new_db) is request
    assert isinstance(harness.resolve("@db", typing.Any, "db", request, new_db), harness.FakeConnection)
    assert isinstance(harness.resolve("@file", pathlib.Path, "p", request, new_db), pathlib.Path)
    assert harness.resolve(["a.txt"], list[pathlib.Path], "p", request, new_db) == [pathlib.Path("a.txt")]

    def handler(order: Order, user_name: str, page: int = 1, *rest, **extra):
        return order, user_name, page

    kwargs = harness.build_arguments(handler, {"args": {"user_name": "x"}}, request, new_db)
    assert set(kwargs) == {"order", "user_name"} and kwargs["user_name"] == "x" and isinstance(kwargs["order"], Order)


def test_call_with_positional_only_and_helpers(harness, tmp_path):
    def f(a, /, b):
        return a, b

    assert harness.call_with(f, {"a": 1, "b": 2}) == (1, 2) and harness.call_with(print, {}) is None
    assert harness.short("x" * 900).endswith("(共 902 個字元)") and harness.short(1) == "1"
    assert harness.expand({"k": ["@long"]})["k"][0] == "L" * 5000
    lines = harness._relative_lines({str(tmp_path / "pkg" / "a.py"): {3, 1}, os.path.join(os.path.abspath(os.sep), "other", "b.py"): {1}})
    assert lines == {"pkg/a.py": [1, 3]}
    try:
        raise ValueError("壞掉了")
    except ValueError as exc:
        info = harness._exception_info(exc)
    assert info["type"] == "ValueError" and info["message"] == "壞掉了" and info["own"] is False
