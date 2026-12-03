"""第 82 輪:記憶體。
1. PySide6 匯入每個模組時會讀它的原始碼(檢查 from __feature__),全部留在 linecache:開完程式約 800 個檔案、30 MB。
   背景匯入做完之後清掉。
2. 資料庫頁的立體圖原本一開頁就建(看不到也建),改成第一次切到立體才建立,建好之後留著(淡入淡出照舊)。"""
from __future__ import annotations

import linecache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_source_cache_is_released_after_the_warm_up_imports(monkeypatch):
    from codereview.desktop import app

    linecache.getlines(str(ROOT / "src" / "codereview" / "lazy.py"))
    assert linecache.cache
    started = []

    class _Thread:                                    # 不真的開執行緒:直接在這裡跑完
        def __init__(self, target, **_kwargs):
            self.target = target

        def start(self):
            started.append(1)
            self.target()

    monkeypatch.setattr("threading.Thread", _Thread)
    monkeypatch.setattr(app, "WARM_MODULES", ())
    app.warm_imports()
    assert started == [1] and linecache.cache == {}


def test_database_3d_view_is_built_on_switch_and_released_after_leaving():
    # 第 38 代 R5-1 改規格:換到立體才建立(照舊),換回平面或離開這一頁、淡出之後拿掉(原本建過就一直留著)
    text = (ROOT / "ui" / "CodeReviewContent" / "DatabasePage.qml").read_text(encoding="utf-8")
    start = text.index('objectName: "schemaSolid"')
    block = text[start - 200:start + 1100]
    assert "onShownChanged: if (shown) { dropSolid.stop(); wanted = true } else dropSolid.restart()" in block
    assert "onTriggered: if (!solidSlot.shown) solidSlot.wanted = false" in block
    assert "active: wanted && page.visible" in block
    assert "sourceComponent: SchemaGraph3D {" in block
    assert "\n        SchemaGraph3D {" not in text                   # 不再直接放在頁面上(一開頁就建)
