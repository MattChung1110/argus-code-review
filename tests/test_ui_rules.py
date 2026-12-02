"""介面的規則:圖示不重複;費用頁、專案管制表、側邊欄收合的資料正確。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from codereview.desktop import control
from codereview.desktop.backend import Backend

UI = Path(__file__).resolve().parents[1] / "ui"


def test_every_icon_is_one_glyph_for_one_function():
    text = (UI / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    glyphs = {}
    for name, value in re.findall(r'readonly property string (ico[A-Z]\w*): "(.+?)"', text):
        code = value[2:].upper() if value.startswith(chr(92) + "u") else f"{ord(value):04X}"
        assert code not in glyphs, f"{name} 和 {glyphs[code]} 用了同一個圖示 {code}"
        glyphs[code] = name
    header = (UI / "CodeReviewContent" / "ProjectHeader.qml").read_text(encoding="utf-8")
    tabs = re.findall(r'"glyph": Constants\.(ico\w+)', header)
    assert len(tabs) == 14 and len(set(tabs)) == 14                     # 十三個分頁各有一個不同的圖示
    settings = (UI / "CodeReviewContent" / "SettingsPage.qml").read_text(encoding="utf-8")
    subtabs = re.findall(r'"glyph": Constants\.(ico\w+)', settings)
    assert len(subtabs) == 8 and not set(subtabs) & set(tabs)            # 設定的子分頁也不和分頁重複


def _settled(backend, name: str) -> dict:
    """這兩個統計改在背景算(大型資料庫不擋住畫面):等它算好再讀。"""
    import time

    deadline = time.monotonic() + 20
    value = getattr(backend, name)
    while value.get("loading") and time.monotonic() < deadline:
        QApplication.processEvents()
        time.sleep(0.01)
        value = getattr(backend, name)
    assert not value.get("loading")
    return value


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_usage_page_data_adds_up(qt_app, store, sample_project):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    use = _settled(backend, "usage")
    assert use["scanCount"] == 1 and use["tokens"] == use["inputTokens"] + use["outputTokens"]
    assert use["cost"] == round(use["scanCost"] + use["reviewCost"], 4) and [f["mode"] for f in use["forecast"]] == ["standard", "deep", "full"]
    rows = [{"id": 1, "mode": "standard", "loc": 6000, "files": 40, "aiRan": True, "aiReviewed": 40, "reusedAi": 0, "inputTokens": 200000,
             "outputTokens": 40000, "cost": 2.4, "seconds": 900, "finishedAt": "2026-11-24T10:00:00"},
            {"id": 2, "mode": "standard", "loc": 6000, "files": 40, "aiRan": True, "aiReviewed": 40, "reusedAi": 39, "inputTokens": 5000,
             "outputTokens": 900, "cost": 0.06, "seconds": 60, "finishedAt": "2026-11-24T11:00:00"}]
    labels = {"standard": "標準檢測", "deep": "深度檢測", "full": "完整檢測"}
    data = control.usage(rows, rows, [{"summary": {"results": {"aiCost": 0.5}}}], labels, {"standard": {"fresh": 3000, "reason": "改了一半"}},
                         cost_cap=1.0, resolved=4)
    assert data["tokens"] == 245900 and data["scanCost"] == 2.46 and data["reviewCost"] == 0.5 and data["cost"] == 2.96
    standard = data["forecast"][0]
    assert standard["cost"] == 1.2 and standard["overCap"] and standard["perKloc"] == 0.4   # 每行 0.0004 × 3,000 行
    assert data["forecast"][1]["cost"] == -1.0                           # 深度檢測沒有紀錄:不亂估
    assert data["perResolved"] == 0.74 and data["scans"][0]["version"] == 2 and data["scans"][1]["freshLines"] == 6000


def test_control_table_lists_every_project_with_totals(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    empty = tmp_path / "empty_project"
    empty.mkdir()
    store.add_project(empty)
    backend.showControl()
    table = _settled(backend, "controlTable")
    assert backend.page == "control" and table["totals"]["projects"] == 2 and table["totals"]["scanned"] == 1
    row = next(r for r in table["rows"] if r["scanned"])
    counts = backend.loopCounts
    assert row["open"] == counts["open"] == row["critical"] + row["high"] + row["medium"] + row["low"]
    assert row["resolved"] == counts["act"] and row["reference"] == counts["reference"] and row["grade"] == backend.grade["letter"]
    assert row["scanCount"] == 1 and row["lastScanAt"] and row["createdAt"] and row["lastAction"]
    blank = next(r for r in table["rows"] if not r["scanned"])
    assert blank["grade"] == "" and blank["scanCount"] == 0
    csv_text = control.table_csv(table)
    assert csv_text.startswith(chr(0xFEFF) + "專案,評級,分數,未解決") and csv_text.count("\n") == 3
    # 側邊欄收合會記住
    assert backend.sidebarCollapsed is False
    backend.setSidebarCollapsed(True)
    assert backend.sidebarCollapsed is True
    assert backend.scanPurpose["modeName"].endswith("檢測") and backend.scanPurpose["scope"] in ("全專案", "確認修改")
