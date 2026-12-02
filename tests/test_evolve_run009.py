"""第 9 輪:半透明的顏色也用設計代號;費用、可信度、測試、檢查項目頁都能只用鍵盤操作。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_hard_coded_colours_reach_level_four():
    import static_metrics

    assert static_metrics.ui_metrics()["hardcoded_colors"] <= 60


def test_alpha_helper_keeps_the_token_colour():
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    assert re.search(r"function alpha\(base, amount\)\s*\{\s*return Qt\.rgba\(base\.r, base\.g, base\.b, amount\)", constants)
    used = sum(text.count("Constants.alpha(Constants.") for text in (p.read_text(encoding="utf-8") for p in UI.glob("*.qml")))
    assert used >= 40


def test_user_saved_line_colours_stay_text():
    # 第 23 輪起清單搬到 Constants.lineSwatches(元件裡不寫死顏色);仍然是文字,不是顏色代號
    panel = (UI / "LinePanel.qml").read_text(encoding="utf-8")
    assert "readonly property var swatches: Constants.lineSwatches" in panel
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    swatches = constants.split("lineSwatches:")[1].split("\n")[0]
    assert '"#2F9BFF"' in swatches and "linkNormal" not in swatches


def test_pages_without_mouse_only_controls():
    for name in ("UsagePage.qml", "TrustPage.qml", "TrialPage.qml", "ChecksPage.qml"):
        text = (UI / name).read_text(encoding="utf-8")
        assert "MouseArea" not in text and "TapHandler" not in text, name
        for match in re.finditer(r"AbstractButton \{\s*id: (\w+)", text):
            assert f"{match.group(1)}.visualFocus" in text, (name, match.group(1))     # 鍵盤焦點看得到
