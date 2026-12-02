"""第 3 輪:問題清單的右鍵選單、所有專案頁的數字欄不重疊、使用說明涵蓋修改流程與匯出。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from codereview.desktop.backend import Backend

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))

import static_metrics  # noqa: E402


def test_finding_rows_have_a_right_click_menu_with_real_actions():
    text = (UI / "FindingRow.qml").read_text(encoding="utf-8")
    assert "acceptedButtons: Qt.RightButton" in text and "rowMenu.popup()" in text
    actions = re.findall(r"Backend\.(\w+)\(\)", text.split("ActionMenu {", 1)[1])
    assert len(actions) == 4 and all(callable(getattr(Backend, name, None)) for name in actions), actions
    assert static_metrics.interaction_metrics()["items"]["右鍵選單"]


def test_menu_items_have_icons_and_names():
    menu = (UI / "ActionMenu.qml").read_text(encoding="utf-8")
    assert "Icon {" in menu and "Accessible.name" in menu
    rows = (UI / "FindingRow.qml").read_text(encoding="utf-8")
    assert rows.count('"glyph": Constants.ico') == 4


def test_project_list_moves_the_trend_column_when_counts_are_wide():
    text = (UI / "ProjectsPage.qml").read_text(encoding="utf-8")
    assert "colCounts + Math.ceil(countsWidth)" in text and "sheet.countsWidth = Math.max" in text


def test_user_guide_covers_the_fix_workflow_and_exports():
    guide = (ROOT / "docs" / "使用說明.md").read_text(encoding="utf-8")
    for term in ("匯出修改包", "匯入回報", "確認修改的檢測", "延伸修改包", "修改結果報告", "SBOM", "稽核紀錄", "存成測試檔",
                 "移除專案", "快選", "框選", "每一次執行", "右鍵"):
        assert term in guide, term
