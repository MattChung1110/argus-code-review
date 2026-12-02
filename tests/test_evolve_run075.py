"""第 75 輪:切到設定頁的停頓。「關於」的第三方元件清單要讀每個套件的說明檔(約 0.25 秒),
原本放在 aboutInfo 裡,設定頁一建立就在畫面的執行緒上讀。現在改成背景讀,只有打開「關於」時才讀。"""
from __future__ import annotations

import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "ui" / "CodeReviewContent" / "SettingsPage.qml"
MOCK = ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml"


def _backend(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    return Backend(store)


def test_about_texts_do_not_read_package_metadata(store, monkeypatch):
    from codereview import legal

    calls = []
    monkeypatch.setattr(legal, "third_party", lambda: calls.append(1) or [])
    info = _backend(store).property("aboutInfo")
    assert info["license"] and "thirdParty" not in info and calls == []


def test_third_party_list_is_read_in_the_background(store):
    from PySide6.QtCore import QCoreApplication

    backend = _backend(store)
    redraws, background = [], []
    backend.changed.connect(lambda: redraws.append(1))
    backend.backgroundChanged.connect(lambda: background.append(1))
    first = backend.property("thirdParty")
    assert first["loading"] and first["rows"] == []                 # 還沒讀好:先顯示「正在讀取」,不擋住畫面
    deadline = time.monotonic() + 30
    while not background and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    ready = backend.property("thirdParty")
    assert not ready["loading"] and "pyside6" in {row["name"].lower() for row in ready["rows"]}
    assert redraws == []                                            # 讀好只通知用得到它的地方,不讓每一頁重算


def test_settings_page_reads_the_list_only_for_the_about_section():
    text = SETTINGS.read_text(encoding="utf-8")
    assert "aboutInfo.thirdParty" not in text
    assert 'page.section === "about" ? Backend.thirdParty' in text
    assert "property var thirdParty" in MOCK.read_text(encoding="utf-8")
