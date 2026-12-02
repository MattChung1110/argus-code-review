"""功能地圖的快取與行程之間的資料用受限的 pickle:被改過的檔案不能叫出任何函式。"""
import os
import pickle

import pytest

from codereview import safe_pickle


class _Evil:
    def __reduce__(self):
        return (os.system, ("echo should-never-run",))


CALLED = []


def _record_call(*args):
    """反序列化時如果真的被叫到,就記下來(不做任何事)。"""
    CALLED.append(args)


class _Probe:
    """和 _Evil 一樣是「叫一個函式」的資料,但叫的是 _record_call:沒被擋下來的話一定看得到。
    os.system 在 pickle 裡記成 nt.system(或 posix.system),替換 os.system 攔不到。"""

    def __reduce__(self):
        return (_record_call, ("should-never-run",))


def test_plain_data_round_trips():
    value = {"nodes": [{"id": 1, "tags": {"a", "b"}, "pos": (1.5, 2)}], "frozen": frozenset({3}), "none": None,
             "nested": [[b"x", True, 2 ** 70]]}
    assert safe_pickle.loads(safe_pickle.dumps(value)) == value


def test_crafted_payload_that_calls_a_function_is_refused():
    payload = pickle.dumps(_Evil())
    with pytest.raises(pickle.UnpicklingError):
        safe_pickle.loads(payload)


def test_objects_of_other_classes_are_refused():
    import collections

    with pytest.raises(pickle.UnpicklingError):
        safe_pickle.loads(pickle.dumps(collections.OrderedDict(a=1)))


def test_feature_map_cache_uses_the_safe_reader(tmp_path):
    from codereview.desktop import featurejob

    cache = tmp_path / "map.pickle"
    cache.write_bytes(pickle.dumps(_Probe()))                # 有人把快取換成會叫函式的資料
    CALLED.clear()
    graph = featurejob.build(tmp_path, [], {}, [], [], [], cache, in_process=True)
    assert CALLED == [] and isinstance(graph, dict)           # 沒有被叫到;壞掉的快取被丟掉、重算
