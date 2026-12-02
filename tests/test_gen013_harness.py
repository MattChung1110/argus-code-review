"""第 13 代第 1 輪:補測試(試跑沙箱依型別建模擬值的每一種情況、名稱給的文字與數字)。

和第 3 代一樣把 harness.py 當成一般模組載入,只用不會改到行程狀態的函式。
"""
from __future__ import annotations

import collections.abc
import dataclasses
import datetime
import enum
import importlib.util
import pathlib
import typing
from pathlib import Path

import pytest

HARNESS = Path(__file__).resolve().parents[1] / "src" / "codereview" / "trial" / "harness.py"


@pytest.fixture
def harness(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CODEREVIEW_TRIAL_TMP", str(tmp_path / "tmp"))
    (tmp_path / "tmp").mkdir()
    spec = importlib.util.spec_from_file_location(f"harness_g13_{id(tmp_path)}", HARNESS)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Color(enum.Enum):
    RED = 1


class Empty(enum.Enum):
    pass


@dataclasses.dataclass
class Point:
    x: int
    label: str
    tags: list = dataclasses.field(default_factory=list)


class Needs:
    def __init__(self, amount: float, when: datetime.date, *args, flag=False, **kwargs):
        self.amount, self.when = amount, when


class Broken:
    def __init__(self, x):
        raise RuntimeError("不能建立")


def test_names_give_sensible_text_and_numbers(harness):
    assert harness.text_for("user_email") == "test@example.com" and harness.text_for("home_url") == "https://example.com"
    assert harness.text_for("start_date") == "2026-01-15" and harness.text_for("api_token") == "simulated-token"
    assert harness.text_for("owner") == "王小明" and harness.text_for("") == "測試資料"
    assert Path(harness.text_for("output_dir")).is_dir() and Path(harness.text_for("config_file")).is_file()
    assert harness.number_for("total_price") == 100 and harness.number_for("count") == 1


def test_synthesize_generics_and_builtins(harness):
    s = harness.synthesize
    assert s(typing.Optional[int], "n") == 1 and s(typing.Union[None, str], "name") == "王小明"
    assert s(typing.Literal["a", "b"]) == "a" and s(typing.Annotated[int, "x"], "qty") == 1
    assert callable(s(collections.abc.Callable)) and s(type[int]) is int and s(type) is not None
    assert s(tuple[int, str], "x") == (1, "測試資料") and s(tuple[int, ...]) == (1,) and s(tuple) == ("測試資料",)
    assert s(dict[str, int], "price") == {"simulated-token": 100}      # 鍵的名稱是 key
    assert s(typing.Mapping[str, str]) == {"simulated-token": "測試資料"}
    assert s(set[int]) == {1} and s(list[str], "tag") == ["測試資料"] and s(frozenset) == frozenset({"測試資料"})
    assert s(bytes) == "模擬的位元組".encode() and s(datetime.datetime).year == 2026 and s(datetime.time).hour == 9
    assert s(datetime.timedelta).days == 1 and s(Color) is Color.RED and s(Empty) is None
    assert isinstance(s(pathlib.Path, "dest_dir"), pathlib.Path) and s(pathlib.Path, "dest_dir").is_dir()
    assert s(None) is None and s(type(None)) is None


def test_synthesize_classes_and_fallbacks(harness):
    s = harness.synthesize
    point = s(Point, "p")
    assert point.x == 1 and point.label == "測試資料" and point.tags == []
    needs = s(Needs)
    assert needs.amount == 100.0 and needs.when == datetime.date(2026, 1, 15)
    assert isinstance(s(Broken), harness.Stub) and isinstance(s(int, depth=5), harness.Stub)
    assert isinstance(s("NotAType"), harness.Stub)
    assert isinstance(s(dict[list, int]), dict)                          # 鍵不能雜湊:改用文字鍵
