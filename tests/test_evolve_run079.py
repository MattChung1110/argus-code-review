"""第 79 輪:比較任意兩次檢測(能力地圖 L1)。歷史頁選兩個版本,列出這兩版之間新出現、修好與兩次都在的問題。"""
from __future__ import annotations

import time
from datetime import datetime, timezone
from pathlib import Path

from factories import make

from codereview.ai.providers import Usage
from codereview.models import SourceFile
from codereview.scan_compare import compare

ROOT = Path(__file__).resolve().parents[1]


def _row(fp: str, severity: str = "medium", verified: bool = True, line: int = 1) -> dict:
    return {"fingerprint": fp, "rule_id": "R" + fp, "title": "問題 " + fp, "severity": severity,
            "file_path": "app/x.py", "line_start": line, "verified": verified}


def test_compare_counts_new_fixed_and_both_and_orders_by_severity():
    before = [_row("a"), _row("b", "high"), _row("ref", verified=False)]
    after = [_row("b", "high"), _row("c", "low", line=9), _row("d", "critical", line=3), _row("ref2", verified=False)]
    result = compare(before, after)
    assert (result["newCount"], result["fixedCount"], result["bothCount"]) == (2, 1, 1)      # 僅供參考的不算
    assert [r["fingerprint"] for r in result["new"]] == ["d", "c"]                          # 嚴重的在前
    assert result["fixed"][0]["location"] == "app/x.py:1" and result["newBySeverity"]["critical"] == 1


def test_compare_lists_at_most_the_limit_but_counts_everything():
    result = compare([], [_row(str(i), line=i) for i in range(30)], limit=5)
    assert result["newCount"] == 30 and len(result["new"]) == 5


def _save(store, root, findings):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("app/x.py", "python", "x" * 64, 10)], findings=findings, health=90.0,
        readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []}, diff_summary=None, fixed=[],
        started_at=datetime.now(timezone.utc))


def test_history_page_compares_any_two_versions_in_the_background(store, tmp_path):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    root = tmp_path / "proj"
    root.mkdir()
    first = _save(store, root, [make(rule_id="A"), make(rule_id="B")])
    _save(store, root, [make(rule_id="B")])
    third = _save(store, root, [make(rule_id="B"), make(rule_id="C"), make(rule_id="D")])
    backend = Backend(store)
    backend.openProject(str(root))
    settle = time.monotonic() + 1.5                           # 開專案之後別的背景統計先做完
    while time.monotonic() < settle:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    redraws = []
    backend.changed.connect(lambda: redraws.append(1))
    assert backend.property("scanComparison") == {"active": False}
    backend.compareScans(third, first)                         # 先選新的也一樣:從舊的比到新的
    deadline = time.monotonic() + 20
    while backend.property("scanComparison").get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    result = backend.property("scanComparison")
    assert (result["fromVersion"], result["toVersion"]) == (1, 3)
    assert (result["newCount"], result["fixedCount"], result["bothCount"]) == (2, 1, 1)
    assert redraws == []                                       # 只通知用得到的地方,不讓每一頁重算
    backend.compareScans(first, first)                         # 同一版不能比:維持原本的比較
    assert backend.property("scanComparison")["toVersion"] == 3
    backend.clearComparison()
    assert backend.property("scanComparison") == {"active": False}


def test_history_page_and_mock_offer_the_comparison():
    page = (ROOT / "ui" / "CodeReviewContent" / "HistoryPage.qml").read_text(encoding="utf-8")
    assert "Backend.compareScans(fromPicker.currentValue, toPicker.currentValue)" in page
    assert 'page.comparing ? page.comparison["new"] : Backend.newList' in page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function compareScans" in mock and "property var scanComparison" in mock
