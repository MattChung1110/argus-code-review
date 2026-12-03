"""R8-1:記憶體偏低時 gc.collect 有限速;Qt 的翻譯檔(.ts 的 XML)不當成 TypeScript。"""
from __future__ import annotations

import pytest

from codereview import discovery, memory

GB, MB = memory.GB, memory.MB


@pytest.fixture
def clock(monkeypatch):
    """假的時鐘與計數的 gc.collect;每個測試從乾淨的限速狀態開始。"""
    state = {"now": 1000.0, "collects": 0, "used": 200 * MB, "available": 3 * GB}
    monkeypatch.setattr(memory.time, "monotonic", lambda: state["now"])
    monkeypatch.setattr(memory.gc, "collect", lambda *a, **k: state.__setitem__("collects", state["collects"] + 1) or 0)
    monkeypatch.setattr(memory, "status", lambda: {"total": 16 * GB, "available": state["available"],
                                                   "used": state["used"], "reserve": 4 * GB})
    monkeypatch.setattr(memory, "_gc", {"at": float("-inf"), "used": 0, "collects": 0})
    memory._last.update(at=0.0, low=False)
    return state


def test_low_memory_collects_at_most_once_per_interval(clock):
    # 記憶體偏低(別的程式吃掉的):10 秒裡 2,000 個檢查點,以前每個都整理一次
    for _ in range(2000):
        memory.check()
        clock["now"] += 0.005
    assert memory.low()
    assert 1 <= clock["collects"] <= int(10 / memory.GC_INTERVAL) + 1


def test_collects_again_when_our_memory_grew(clock):
    memory.check()
    assert clock["collects"] == 1
    clock["now"] += 0.1
    memory.check()
    assert clock["collects"] == 1                         # 時間還沒到、記憶體沒長:不整理
    clock["used"] += memory.GC_GROWTH + 10 * MB
    clock["now"] += 0.1
    memory.check()
    assert clock["collects"] == 2                         # 長了 GC_GROWTH 以上:馬上整理


def test_stop_thresholds_unchanged_and_collect_first(clock):
    memory.check()
    collects = clock["collects"]
    clock["now"] += 0.1
    clock.update(available=int(1.5 * GB), used=2 * GB)    # 低於保留值的一半,而且是 Argus 用掉的
    with pytest.raises(memory.MemoryLow):
        memory.check()
    assert clock["collects"] == collects + 1              # 限速期間也要先整理一次才停
    clock["now"] += 0.1
    clock.update(available=300 * MB, used=0)              # 系統快用完:不管是誰吃掉的都停
    with pytest.raises(memory.MemoryLow):
        memory.check()
    clock["now"] += 0.1
    clock.update(available=int(2.5 * GB), used=2 * GB)    # 偏低但高於保留值的一半:繼續
    memory.check()


def test_ample_memory_never_collects(clock):
    clock["available"] = 10 * GB
    for _ in range(100):
        memory.check()
        clock["now"] += 1
    assert clock["collects"] == 0


QT_TS = """<?xml version='1.0' encoding='utf-8'?>
<TS version="2.1" language="en" sourcelanguage="zh_TW">
<context>
    <name>Main</name>
    <message><source>開始</source><translation>Start</translation></message>
</context>
</TS>
"""


def test_qt_translation_files_are_not_typescript(tmp_path):
    (tmp_path / "i18n").mkdir()
    (tmp_path / "i18n" / "app_en.ts").write_text(QT_TS, encoding="utf-8")
    (tmp_path / "i18n" / "app_de.ts").write_text('\ufeff<!DOCTYPE TS>\n<TS version="2.0" language="de">\n</TS>\n',
                                                 encoding="utf-8")
    (tmp_path / "i18n" / "app_fr.ts").write_text('<TS version="2.1" language="fr">\n</TS>\n', encoding="utf-8")
    (tmp_path / "i18n" / "app_ja.ts").write_text(QT_TS, encoding="utf-16")
    (tmp_path / "app.ts").write_text("export const greet = (name: string): string => `hi ${name}`;\n", encoding="utf-8")
    (tmp_path / "cast.ts").write_text("<any>window;\nexport type TSX = number;\n", encoding="utf-8")
    (tmp_path / "view.tsx").write_text("export const V = () => <div/>;\n", encoding="utf-8")
    found, skipped = discovery.discover_report(tmp_path)
    assert sorted((f.path, f.language) for f in found) == [
        ("app.ts", "typescript"), ("cast.ts", "typescript"), ("view.tsx", "typescript")]
    assert not skipped                                     # 和其他不是程式的檔案一樣:直接不檢測,不算「略過」
    assert discovery.is_qt_translation(tmp_path / "i18n" / "app_en.ts")
    assert not discovery.is_qt_translation(tmp_path / "app.ts")
    assert discovery.source_language(tmp_path / "i18n" / "app_de.ts") is None
    assert discovery.source_language(tmp_path / "app.ts") == "typescript"
    # 被專案設定排除的資料夾裡的翻譯檔,也不算「沒有檢測的程式檔」
    outside = discovery.outside_scope(tmp_path, ("i18n",), [])
    assert outside == {}
