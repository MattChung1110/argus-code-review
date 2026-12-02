"""第 13 輪:圖上的節點、清單與標籤也有可及性名稱(9 成以上);資料庫結構與稽核紀錄可以用鍵盤操作。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_nine_in_ten_clickable_things_have_a_name():
    import static_metrics

    assert static_metrics.ux_metrics()["a11y_pct"] >= 90


def test_database_cards_and_audit_page_work_with_the_keyboard():
    database = (UI / "DatabasePage.qml").read_text(encoding="utf-8")
    start = database.index("id: card")
    assert "card.visualFocus" in database and "Accessible.name: card.modelData.name" in database[max(0, start - 400):start + 400]
    trust = (UI / "TrustPage.qml").read_text(encoding="utf-8")
    assert "MouseArea" not in trust and "TapHandler" not in trust
    # 這一頁的按鈕後來都換成 ActionButton(它自己有 visualFocus 外框);自己寫的 AbstractButton 也要有。
    # 兩種都數:一個按鈕都找不到時不能算通過
    buttons = list(re.finditer(r"AbstractButton \{\s*id: (\w+)", trust))
    assert buttons or "ActionButton {" in trust
    assert "visible: control.visualFocus" in (UI / "ActionButton.qml").read_text(encoding="utf-8")
    for match in buttons:
        assert f"{match.group(1)}.visualFocus" in trust
