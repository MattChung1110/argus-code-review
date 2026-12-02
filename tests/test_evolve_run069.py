"""第 69 輪:總覽頁不在開程式時建立,第一個畫面出來之後才在背景建好(開專案之前通常已經建好)。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCREEN = ROOT / "ui" / "CodeReviewContent" / "Screen01.ui.qml"


def test_overview_is_a_page_slot_preloaded_when_idle():
    text = SCREEN.read_text(encoding="utf-8")
    block = text[text.index("id: overviewPage") - 200:text.index("id: overviewPage") + 400]
    assert "PageSlot {" in block and "preload: screen.idleReady" in block and "Component { OverviewPage {} }" in block
    assert "property bool idleReady: false" in text
    timer = re.search(r"Timer \{ interval: (\d+); running: true; onTriggered: screen\.idleReady = true \}", text)
    assert timer and 100 <= int(timer.group(1)) <= 1500
    # 其他頁也都是用到才建:直接寫在畫面上的頁只剩所有專案與歡迎頁
    eager = re.findall(r"^        ([A-Z][A-Za-z]+Page) \{", text, re.M)
    assert sorted(eager) == ["ErrorPage", "ProjectEmptyPage", "ProjectsPage"]
