"""第 10 輪:門檻只轉需要的問題(結果不變);保留記憶體可以設定;複雜的函式繼續減少。"""
from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))


def test_live_gate_matches_the_full_evaluation(store, sample_project):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.findings import gate
    from codereview.models import Finding
    from codereview.scan import run_scan

    run_scan(sample_project, store=store, mode="quick")
    backend = Backend(store)
    backend.openProject(str(sample_project))
    rows = backend._rows
    rows[0]["severity"] = "critical"                                           # 至少一個嚴重的,門檻才有東西判斷
    full = [Finding.from_dict(d) for d in rows]
    diff = SimpleNamespace(new=[f for f, d in zip(full, rows, strict=True) if d.get("status") == "new"],
                           reappeared=[f for f, d in zip(full, rows, strict=True) if d.get("status") == "reappeared"])
    backend._scan["diff"] = {"summary": {}}
    expected = gate.evaluate(full, diff, 70.0, None, policy=backend._project_setting("gate_policy", {}),
                             self_check_ok=True, lost_checks=[])
    got = backend._live_gate(70.0, set())
    assert got["result"] == expected["result"] and got["reasons"] == expected["reasons"]


def test_memory_reserve_can_be_set(monkeypatch):
    from codereview import memory

    assert memory.reserve_bytes(16 * memory.GB) >= memory.RESERVE_MIN
    monkeypatch.setenv("CODEREVIEW_MEMORY_RESERVE_MB", "512")
    assert memory.reserve_bytes(16 * memory.GB) == 512 * memory.MB
    monkeypatch.setenv("CODEREVIEW_MEMORY_RESERVE_MB", "很多")                  # 看不懂的值:照預設
    assert memory.reserve_bytes(16 * memory.GB) >= memory.RESERVE_MIN


def test_complex_functions_keep_going_down():
    import static_metrics

    assert static_metrics.maintain_metrics()["cc_over_20"] <= 43


def test_live_score_only_converts_counted_findings(store, sample_project):
    from codereview.findings import scoring
    from codereview.models import Finding
    from codereview.scan import run_scan

    scan_id = run_scan(sample_project, store=store, mode="quick").scan_id
    rows = store.findings_of(scan_id)
    rows[0]["mark"], rows[1]["verified"], rows[2]["confidence"] = "false_positive", False, 0.3
    full = [Finding.from_dict(d) for d in rows]
    cycles = sum(1 for d in rows if d["rule_id"] == "ARCH001" and not d.get("mark") and d.get("verified", True))
    complex_count = sum(1 for d in rows if d["rule_id"] == "CPLX002" and not d.get("mark") and d.get("verified", True))
    expected = scoring.score_breakdown(full, 4000, cycles, complex_count)
    got = scoring.live(rows, 4000)
    assert {k: got[k] for k in expected} == expected


def test_hidden_graphs_are_not_rebuilt_when_a_project_opens():
    ui = ROOT / "ui" / "CodeReviewContent"
    scan = (ui / "ScanProgress.qml").read_text(encoding="utf-8")
    assert scan.count("active: page.graphsMade") == 2 and "releaseGraphs" in scan   # 第 3 代修正崩潰後的寫法
    # 舊的寫法直接放 NeuroGraph { id: graph … };現在每一個都要放在 Loader 的 sourceComponent 裡,看得到才建
    assert scan.count("NeuroGraph {") == scan.count("sourceComponent: NeuroGraph {") > 0
    overview = (ui / "OverviewPage.qml").read_text(encoding="utf-8")
    assert 'objectName: "overviewNeuro"' in overview and "active: parent.seen" in overview
