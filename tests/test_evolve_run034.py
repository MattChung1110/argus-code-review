"""第 34 輪:每一頁的「這一頁是什麼」(X8)。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"


def test_every_page_has_an_explanation():
    from codereview.desktop.backend import PAGES

    text = (UI / "ShortcutHelp.qml").read_text(encoding="utf-8")
    described = set(re.findall(r'^\s+"([\w-]+)": \{ "title": qsTr\(', text, flags=re.M))
    missing = [page for page in PAGES if page != "process" and page not in described]
    assert missing == [] and "pages[Backend.page]" in text


def test_help_opens_from_the_header_and_f1():
    header = (UI / "ProjectHeader.qml").read_text(encoding="utf-8")
    assert "signal helpRequested()" in header and "onClicked: header.helpRequested()" in header
    screen = (UI / "Screen01.ui.qml").read_text(encoding="utf-8")
    assert "function onHelpRequested() { shortcutHelp.open() }" in screen and "onHelpRequested: shortcutHelp.open()" in screen
