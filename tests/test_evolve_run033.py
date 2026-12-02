"""第 33 輪:技術債時間估計(C10);重複程式碼偵測(C11)驗收。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _row(rule: str, severity: str, mark: str = "", verified: bool = True) -> dict:
    return {"rule_id": rule, "severity": severity, "mark": mark, "verified": verified}


def test_debt_estimate_counts_open_confirmed_findings():
    from codereview.desktop.insights import debt_estimate

    rows = [_row("B608", "critical"), _row("B608", "high"), _row("X", "low"), _row("ARCH001", "medium"),
            _row("B101", "high", mark="false_positive"), _row("AI", "high", verified=False)]
    debt = debt_estimate(rows)
    assert debt["count"] == 4 and debt["minutes"] == 60 + 30 + 5 + 120
    assert debt["hours"] == 3.6 and debt["days"] == 0.4
    assert debt["rules"][0] == {"rule": "ARCH001", "hours": 2.0} and debt["rules"][1]["rule"] == "B608"
    assert debt_estimate([]) == {"minutes": 0, "hours": 0.0, "days": 0.0, "count": 0, "rules": []}


def test_overview_shows_the_estimate_and_it_is_warmed_while_opening():
    page = (ROOT / "ui" / "CodeReviewContent" / "OverviewPage.qml").read_text(encoding="utf-8")
    assert "Backend.debtEstimate.hours" in page and "debtHover" in page
    backend = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    warm = backend[backend.index("OVERVIEW_PROPERTIES = "):backend.index("def _warm")]
    assert '"debtEstimate"' in warm
    assert "property var debtEstimate" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")


def test_duplicate_code_is_found_once_per_pair_of_files():
    from codereview.analyzers.hygiene import duplicate_findings

    block = "\n".join(f"    total_{i} = compute_value(source_{i}, factor={i}) + offset_{i} * weight" for i in range(14))
    sources = {"a.py": "def a():\n" + block + "\n", "b.py": "def b():\n" + block + "\n", "c.py": "x = 1\n"}
    found = duplicate_findings(sources)
    assert [f.rule_id for f in found] == ["HYG003"]
