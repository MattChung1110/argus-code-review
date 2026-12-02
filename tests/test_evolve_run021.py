"""第 21 輪:開專案時畫面不停住。問題清單只重排一次、整理的工作在背景、看不到的網狀圖不重建。"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _finding(fp: str, severity: str = "high") -> dict:
    return {"fingerprint": fp, "severity": severity, "rule_id": "R1", "title": "t", "message": "m", "file_path": "a.py",
            "line_start": 1, "source": "ruff", "mark": "", "verified": True, "category": "bug"}


def test_clearing_filters_and_new_rows_reset_the_list_once():
    _app()
    from codereview.desktop.findings_model import FindingsModel, build_rows

    model = FindingsModel()
    model.set_findings([_finding("a"), _finding("b", "low")])
    model.set_filter("high", "zzz")
    assert model.rowCount() == 0
    resets = []
    model.modelReset.connect(lambda: resets.append(1))
    model.clear_filters()
    assert resets == []                          # 清掉篩選時還不重排
    model.set_rows(build_rows([_finding("a"), _finding("b", "low"), _finding("c", "critical")]))
    assert resets == [1] and model.rowCount() == 3
    assert [model.data(model.index(i), 0x0101 + 1) for i in range(3)] == ["critical", "high", "low"]


def test_rows_key_follows_marks_without_scanning_every_row(store):
    _app()
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._rows = [_finding("a"), _finding("b")]
    before = backend._rows_key()
    backend._rows[0]["mark"] = "false_positive"
    backend._mark_rev += 1
    assert backend._rows_key() != before
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    assert source.count("self._mark_rev += 1") >= 3


def test_loop_counts_are_computed_once_per_state(store, monkeypatch):
    _app()
    from codereview.desktop import backend as module

    backend = module.Backend(store)
    backend._loop = {"states": {"a": {"phase": "plan"}}, "round": 0}
    calls = []
    real = module.fixloop.counts
    monkeypatch.setattr(module.fixloop, "counts", lambda states: calls.append(1) or real(states))
    first = backend._loop_counts()
    first["plan"] = 99                           # 拿到的是複本,改了不影響記住的結果
    assert backend._loop_counts()["plan"] == 1 and backend.property("loopCounts")["plan"] == 1
    assert len(calls) == 1
    backend._loop = {"states": {"a": {"phase": "act", "resolution": "fixed"}}, "round": 1}
    assert backend._loop_counts()["act"] == 1 and len(calls) == 2


def test_background_reads_return_the_value_and_restore_the_switch_interval():
    from codereview.desktop.backend import Backend

    before = sys.getswitchinterval()
    steps = Backend._read_aside(0.5, "讀取", lambda: sum(range(200000)))
    value = None
    try:
        while True:
            assert next(steps) == (0.5, "讀取")
    except StopIteration as done:
        value = done.value
    assert value == sum(range(200000)) and sys.getswitchinterval() == before


def test_overview_graph_waits_for_results_and_load_runs_heavy_work_aside():
    overview = (ROOT / "ui" / "CodeReviewContent" / "OverviewPage.qml").read_text(encoding="utf-8")
    assert 'Backend.state === "results" && Backend.opening === ""' in overview and "id: settle" in overview
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    load = source[source.index("    def _load_steps"):source.index("    def backToSetup")]
    assert 'self._read_aside(0.66, "整理問題清單", self._finding_rows)' in load
    assert "self._findings.clear_filters()" in load and "self._findings.set_filter" not in load
    assert "notify=False" in load and load.count("self._read_aside(") >= 5


def test_quick_handoff_restores_only_after_the_last_worker():
    from codereview.desktop.backend import quick_handoff

    before = sys.getswitchinterval()
    with quick_handoff():
        assert sys.getswitchinterval() <= 0.0002
        with quick_handoff():
            pass
        assert sys.getswitchinterval() <= 0.0002       # 另一個還在算:不能先還原
    assert sys.getswitchinterval() == before
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    worker = source[source.index("class CallWorker"):source.index("class TrialPoolWorker")]
    assert "with quick_handoff():" in worker
