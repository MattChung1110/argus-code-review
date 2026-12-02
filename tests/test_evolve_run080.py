"""第 80 輪:所有專案的清單算分數時,不再整份讀每個專案的問題與紀錄。
只讀算分數要的欄位(score_rows)、門檻(scan_brief)與每一次的分數(score_trend);scoring.live 直接用 dict 算。
大型專案:清單 2.85 → 0.49 秒,Python 一瞬間的用量 237 → 16 MB。"""
from __future__ import annotations

import random
from datetime import datetime, timezone

from factories import make
from sqlalchemy import text

from codereview.ai.providers import Usage
from codereview.findings import scoring
from codereview.models import Finding, Severity, SourceFile


def _save(store, root, findings, extra=None, health=90.0):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("app/x.py", "python", "x" * 64, 1200)], findings=findings, health=health,
        readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []}, diff_summary=None, fixed=[],
        started_at=datetime.now(timezone.utc), extra=extra)


def _reference_live(rows, loc, skip=None):
    """第 79 輪以前的算法:轉成 Finding 再算。新的寫法要和它一模一樣。"""
    skip = skip or set()
    rows = [d for d in rows if d["fingerprint"] not in skip]
    findings = [Finding.from_dict(d) for d in rows
                if d.get("verified", True) and d.get("confidence", 1.0) >= scoring.MIN_CONFIDENCE and not d.get("mark")]
    cycles = sum(1 for d in rows if d["rule_id"] == "ARCH001" and not d.get("mark") and d.get("verified", True))
    complex_functions = sum(1 for d in rows if d["rule_id"] == "CPLX002" and not d.get("mark") and d.get("verified", True))
    breakdown = scoring.score_breakdown(findings, loc, cycles, complex_functions)
    scored = scoring.counted(findings)
    critical = sum(1 for f in scored if f.severity.value == "critical")
    high = sum(1 for f in scored if f.severity.value == "high")
    return {**breakdown, "grade": scoring.grade(breakdown["score"], critical, high), "openCritical": critical, "openHigh": high}


def test_live_scores_dicts_exactly_like_the_finding_based_version():
    rng = random.Random(80)
    for _ in range(40):
        rows = []
        for i in range(rng.randint(0, 60)):
            d = make(rule_id=rng.choice(["A", "B", "ARCH001", "CPLX002"]), line_start=i + 1, line_end=i + 1,
                     severity=Severity(rng.choice(["critical", "high", "medium", "low"]))).to_dict()
            d.update(verified=rng.random() > 0.2, confidence=rng.choice([0.3, 0.6, 0.9]),
                     mark=rng.choice(["", "", "false_positive"]))
            rows.append(d)
        skip = {d["fingerprint"] for d in rows if rng.random() < 0.1}
        loc = rng.choice([0, 500, 5000, 80000])
        assert scoring.live(rows, loc, skip) == _reference_live(rows, loc, skip)


def test_light_reads_return_only_what_the_score_needs(store, tmp_path):
    first = _save(store, tmp_path, [make(rule_id="A")], extra={"gate": {"result": "fail", "label": "不通過"}}, health=40.0)
    second = _save(store, tmp_path, [make(rule_id="A"), make(rule_id="B")], health=55.5)
    assert set(store.score_rows(second)[0]) == set(store.SCORE_COLUMNS)
    assert len(store.score_rows(second)) == 2
    assert store.scan_brief(first)["gate"] == {"result": "fail", "label": "不通過"}
    assert store.scan_brief(second)["gate"] == {} and store.scan_brief(second)["loc"] == 1200
    assert store.score_trend(tmp_path) == [40.0, 55.5]
    with store.engine.begin() as connection:                  # 舊紀錄不是合法的 JSON:照原本的方式讀
        connection.execute(text("UPDATE scans SET extra_json = '' WHERE id = :id"), {"id": first})
    assert store.scan_brief(first)["gate"] == {}


def test_project_list_does_not_read_whole_findings_or_records(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    root = tmp_path / "proj"
    root.mkdir()
    _save(store, root, [make(rule_id="A", severity=Severity.HIGH), make(rule_id="B", severity=Severity.LOW)],
          extra={"gate": {"result": "warn", "label": "注意"}})
    backend = Backend(store)

    def refuse(*_args, **_kwargs):
        raise AssertionError("清單不應該整份讀")

    for name in ("findings_of", "scan_info", "scans_of", "current_findings"):
        monkeypatch.setattr(store, name, refuse)
    row = next(r for r in backend._project_rows() if r["rootPath"].endswith("proj"))
    assert row["gate"] == "warn" and row["total"] == 2 and row["counts"]["high"] == 1 and row["trend"] == [90.0]
