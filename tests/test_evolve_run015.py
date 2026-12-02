"""第 15 輪:設定頁打開時才建立;三種狀態的量測規則(不適用的「載入中」);知識庫與專案設定的狀態。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_settings_page_is_created_when_first_opened():
    screen = (UI / "Screen01.ui.qml").read_text(encoding="utf-8")
    start = screen.index("id: settingsPage")
    assert "page: Component { SettingsPage {} }" in screen[start:start + 300]
    settings = (UI / "SettingsPage.qml").read_text(encoding="utf-8")
    assert "Component.onCompleted: takeRequest()" in settings          # 建立前就要求的子分頁也會切過去


def test_not_applicable_loading_states_are_listed_and_narrow():
    import static_metrics

    assert set(static_metrics.STATE_NOT_APPLICABLE) == {"checks", "database", "history", "project-settings", "knowledge"}
    assert all(states == {"loading"} for states in static_metrics.STATE_NOT_APPLICABLE.values())   # 只有「載入中」
    ux = static_metrics.ux_metrics()
    assert ux["states_pct"] == 100.0 and not ux["pages_missing_states"]


def test_knowledge_and_project_settings_say_what_is_going_on():
    assert "讀不到自己新增的檢測方法" in (UI / "KnowledgePage.qml").read_text(encoding="utf-8")
    assert "目前沒有排除任何資料夾" in (UI / "ProjectSettingsPage.qml").read_text(encoding="utf-8")
