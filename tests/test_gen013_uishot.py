"""第 13 代第 4 輪:補測試(把專案的畫面畫成圖:資料夾太大、沒被複製、逾時、沒有輸出、成功,以及真的畫一次)。"""
from __future__ import annotations

import json
import subprocess
from types import SimpleNamespace


def _ui(tmp_path):
    ui = tmp_path / "proj" / "ui"
    (ui / "tests").mkdir(parents=True)
    (ui / "Main.qml").write_text("import QtQuick\nRectangle {\n    width: 400; height: 300; color: 'black'\n"
                                 "    Rectangle { x: 10; y: 20; width: 100; height: 40; color: 'white' }\n}\n", encoding="utf-8")
    (ui / "tests" / "Hidden.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    return tmp_path / "proj"


def test_render_error_paths(tmp_path, monkeypatch):
    from codereview.desktop import uishot

    root = _ui(tmp_path)
    out = tmp_path / "shots" / "a.png"
    monkeypatch.setattr(uishot, "COPY_LIMIT", 1)
    assert "太大" in uishot.render(root, "ui/Main.qml", [], [], out)["reason"]
    monkeypatch.undo()
    assert "不會被複製出來畫" in uishot.render(root, "ui/tests/Hidden.qml", [], [], out)["reason"]

    def slow(*a, **k):
        raise subprocess.TimeoutExpired(a[0], 1)

    monkeypatch.setattr(uishot.subprocess, "run", slow)
    assert "超過 1 秒" in uishot.render(root, "ui/Main.qml", [], [], out, timeout=1)["reason"]
    monkeypatch.setattr(uishot.subprocess, "run", lambda *a, **k: SimpleNamespace(stdout="", stderr="QML 錯誤\n第二行"))
    assert "畫面載入失敗" in uishot.render(root, "ui/Main.qml", [], [], out)["reason"]
    good = {"ok": True, "width": 400, "height": 300, "hotspots": []}
    monkeypatch.setattr(uishot.subprocess, "run",
                        lambda *a, **k: SimpleNamespace(stdout="雜訊\nARGUS-UI " + json.dumps(good) + "\n", stderr=""))
    assert uishot.render(root, "ui/Main.qml", [3], ["Backend"], out) == good


def test_render_a_real_screen(tmp_path):
    from codereview.desktop import uishot

    root = _ui(tmp_path)
    out = tmp_path / "shots" / "main.png"
    result = uishot.render(root, "ui/Main.qml", [4], [["Backend", None]], out, timeout=90)
    assert result.get("ok"), result
    assert out.is_file() and out.stat().st_size > 0 and result["width"] > 0
