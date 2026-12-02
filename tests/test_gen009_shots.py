"""第 9 代第 4 輪:補測試(功能地圖的畫面縮圖與畫面截圖:排隊畫、失敗不重畫、沒信任不畫、畫過的直接用)。

不真的畫畫面:把畫圖的那一步換成寫一張假的圖。
"""
from __future__ import annotations

import time

import pytest


@pytest.fixture
def backend(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    (root / "ui").mkdir(parents=True)
    (root / "ui" / "Main.qml").write_text("Item {}\n", encoding="utf-8")
    (root / "ui" / "Bad.qml").write_text("Item {\n", encoding="utf-8")
    graph = {"hasUi": True, "context": ["Backend"], "nodes": {
        "screen:ui/Main.qml": {"kind": "screen", "path": "ui/Main.qml"},
        "screen:ui/Bad.qml": {"kind": "screen", "path": "ui/Bad.qml"},
        "screen:ui/Gone.qml": {"kind": "screen", "path": "ui/Gone.qml"}}}
    b = Backend(store)
    b._project_path = str(root)
    monkeypatch.setattr(Backend, "_feature_graph_data", lambda self: graph)
    monkeypatch.setattr(Backend, "_trusted", lambda self: True)
    return b


def _fake_render(calls):
    def render(root, rel, lines, context, png, timeout=60):
        calls.append(rel)
        if "Bad" in rel:
            return {"ok": False, "reason": "載入失敗"}
        png.parent.mkdir(parents=True, exist_ok=True)
        png.write_bytes(b"\x89PNG fake")
        return {"ok": True, "hotspots": [{"line": 2, "x": 1, "y": 2, "w": 3, "h": 4}, {"line": 99, "x": 0, "y": 0, "w": 1, "h": 1}],
                "width": 100, "height": 50}
    return render


def _wait(until, timeout=20):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert until()


def test_screen_thumbnails_are_queued_once_and_failures_not_retried(backend, monkeypatch):
    from codereview.desktop import uishot

    calls = []
    monkeypatch.setattr(uishot, "render", _fake_render(calls))
    assert backend.screenThumb("screen:nope") == "" and backend.screenThumb("screen:ui/Gone.qml") == ""
    assert backend.screenThumb("screen:ui/Main.qml") == ""                 # 還沒畫:先排隊
    _wait(lambda: backend._thumb_thread is None)
    url = backend.screenThumb("screen:ui/Main.qml")
    assert url.startswith("file:") and url.endswith(".png") and calls == ["ui/Main.qml"]
    backend.screenThumb("screen:ui/Bad.qml")
    _wait(lambda: backend._thumb_thread is None)
    backend.screenThumb("screen:ui/Bad.qml")
    _wait(lambda: backend._thumb_thread is None)
    assert calls.count("ui/Bad.qml") == 1                                   # 畫失敗的不再重畫


def test_untrusted_projects_get_no_thumbnails_or_shots(backend, monkeypatch):
    from codereview.desktop.backend import Backend

    monkeypatch.setattr(Backend, "_trusted", lambda self: False)
    assert backend.screenThumb("screen:ui/Main.qml") == ""
    backend._feature["screen"] = "screen:ui/Main.qml"
    shot = backend._feature_shot()
    assert shot["untrusted"] is True and "還沒信任" in shot["reason"]


def test_feature_shot_draws_once_and_maps_hotspots(backend, monkeypatch):
    from codereview.desktop import featuremap, uishot

    calls = []
    monkeypatch.setattr(uishot, "render", _fake_render(calls))
    monkeypatch.setattr(featuremap, "screen_actions", lambda graph, sid: [{"line": 2, "label": "儲存"}, {"line": 7, "label": "刪除"}])
    backend._feature["screen"] = "screen:ui/Main.qml"
    _wait(lambda: backend._feature_shot()["ready"])
    shot = backend._feature_shot()
    assert shot["hotspots"] == [{"id": "action:ui/Main.qml:2", "label": "儲存", "x": 1, "y": 2, "w": 3, "h": 4}]
    assert shot["hidden"] == 1 and shot["width"] == 100 and calls == ["ui/Main.qml"]
    backend._cache.pop("featureShot", None)                                # 畫過的:從存起來的檔案讀,不再畫
    _wait(lambda: backend._feature_shot()["ready"])
    assert calls == ["ui/Main.qml"]
    backend._feature["screen"] = "action:x"
    assert backend._feature_shot()["ready"] is False
