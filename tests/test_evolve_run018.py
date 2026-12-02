"""第 18 輪:範圍圖、快選、架構圖、進程圖的節點與列可以用鍵盤操作,焦點看得到。"""
from __future__ import annotations

from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui" / "CodeReviewContent"


def _block(name: str, marker: str, size: int = 4000) -> str:
    text = (UI / name).read_text(encoding="utf-8")
    start = text.index(marker)
    return text[start:start + size]


def test_scope_graph_nodes_work_with_the_keyboard():
    layers = _block("FileLayers.qml", "                id: box\n")
    assert "Constants.rowKeys(event, box" in layers and "box.visualFocus" in layers and "layers.hoverIndex = index" in layers
    modules = _block("ModuleMap.qml", "id: dot")
    assert "Constants.rowKeys(event, dot" in modules and "dot.visualFocus" in modules


def test_architecture_nodes_select_with_enter_and_clear_with_escape():
    node = _block("ArchitecturePage.qml", "id: node")
    assert "Qt.Key_Escape" in node and 'Backend.selectNode("")' in node and "Constants.rowKeys(event, node" in node


def test_quick_picks_show_keyboard_focus_and_progress_rows_open_with_enter():
    assert "chip.visualFocus" in _block("LaunchPage.qml", 'objectName: "quickPick_"')
    strip = _block("ProgressChart.qml", 'objectName: "progressStrip"')
    assert 'activeFocusOnTab: strip.modelData.kind === "issue"' in strip and "popup.show(strip.modelData.fingerprint)" in strip
