"""第 81 輪:總覽最下面的立體網狀圖,真的捲到看得見才建立。
原本「靠近」(差 160 像素)就建,開大型專案時第一個畫面就符合,沒捲下去也先建好,佔兩百多 MB,
而且建過就不會還給系統。改了之後,開大型專案逛完每一頁 1550 → 1296 MB。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OVERVIEW = ROOT / "ui" / "CodeReviewContent" / "OverviewPage.qml"


def _near_rule() -> str:
    text = OVERVIEW.read_text(encoding="utf-8")
    found = re.search(r"readonly property bool near: (.+)", text)
    assert found, "找不到 near"
    return found.group(1).strip()


def _near(content_y: float, height: float, viz_y: float) -> bool:
    """照 QML 的式子算(page.contentY、page.height、vizRow.y)。"""
    expression = _near_rule().replace("page.contentY", str(content_y)).replace("page.height", str(height)) \
        .replace("vizRow.y", str(viz_y))
    return bool(eval(expression, {"__builtins__": {}}))  # noqa: S307 - 只有數字與比較


def test_graph_waits_until_it_actually_shows_on_screen():
    # 視窗 900 高,網狀圖從 1000 開始:沒捲(還差 100)、捲了一點但只露出 20 像素,都不建
    assert not _near(0, 900, 1000)
    assert not _near(120, 900, 1000)
    # 露出 80 像素以上才建
    assert _near(180, 900, 1000) and _near(600, 900, 1000)


def test_graph_is_still_built_lazily_by_the_loader():
    text = OVERVIEW.read_text(encoding="utf-8")
    assert 'objectName: "overviewNeuro"' in text and "active: parent.seen" in text and "asynchronous: true" in text
