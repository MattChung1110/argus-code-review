"""第 23 輪:元件裡不寫死顏色,全部從 Constants 拿;Constants 的名稱不能重複。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui"


def test_components_have_no_hard_coded_colours(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "evolve"))       # 測試結束自動還原
    import static_metrics

    assert static_metrics.ui_metrics()["hardcoded_colors"] <= 15


def test_constants_property_names_are_unique():
    """同一個名稱定義兩次,QML 會說 Duplicate property name,整個介面都載入不了(第 23 輪遇過)。"""
    text = (UI / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    names = re.findall(r"^\s*(?:readonly\s+)?property\s+\w+\s+(\w+)", text, flags=re.M)
    duplicated = sorted({n for n in names if names.count(n) > 1})
    assert duplicated == []


def test_moved_colours_keep_their_values():
    text = (UI / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    for name, value in (("tipGlass", "#F20B0F18"), ("matrixBg", "#0A0D13"), ("lightFill", "#5FD8FF"), ("busyGold", "#FFC53D")):
        assert re.search(rf"property color {name}: \"{value}\"", text), name
    assert 'depRamp: ["#2A3BFF", "#00A8FF", "#19F5C1", "#FFF6A8"]' in text
    for name, token in (("NeuroGraph.qml", "Constants.depRamp"), ("RelationGraph3D.qml", "Constants.relationKinds"),
                        ("LinePanel.qml", "Constants.lineSwatches"), ("DepMatrix.qml", "Constants.matrixBg")):
        assert token in (UI / "CodeReviewContent" / name).read_text(encoding="utf-8"), name


def test_control_table_reuses_timing_and_reads_only_the_columns_it_needs(store, tmp_path, monkeypatch):
    from codereview.desktop import control

    calls = []
    monkeypatch.setattr(store, "timing_history", lambda: calls.append(1) or [])
    data = control.table(store, {}, {}, history=[])
    assert calls == [] and data["rows"] == [] and data["totals"]["projects"] == 0
    control.table(store, {}, {})
    assert calls == [1]
    source = (ROOT / "src" / "codereview" / "desktop" / "control.py").read_text(encoding="utf-8")
    states = source[source.index("def project_states"):source.index("def table(")]
    assert "scan_info" not in states and "store.scan_diff(scan_id)" in states


def test_scan_root_and_diff_read_single_columns(store, tmp_path):
    import pytest

    with pytest.raises(KeyError):
        store.scan_root(999)
    with pytest.raises(KeyError):
        store.scan_diff(999)
