"""第 12 代:週報和上週比、背景工作完成的回呼、匯入修改回報到套用。"""
from __future__ import annotations

from datetime import datetime


def test_weekly_compares_with_last_week():
    from codereview.reports.weekly import weekly_text

    now = datetime(2026, 11, 30, 12, 0)
    scans = [{"finished_at": "2026-11-17T10:00:00", "health_score": 60.0, "new": 5, "fixed": 1, "reappeared": 0},
             {"finished_at": "2026-11-20T10:00:00", "health_score": 65.0, "new": 2, "fixed": 2, "reappeared": 0},
             {"finished_at": "2026-11-28T10:00:00", "health_score": 70.0, "new": 1, "fixed": 4, "reappeared": 0}]
    text = weekly_text("shop", scans, [], now=now)
    assert "上一週:檢測 2 次、新出現 7 個、修好 3 個;這週修好的比上週多。" in text
    assert "Last week: 2 scans, 7 new, 3 fixed; this week fixed more than last week." in weekly_text("shop", scans, [], "en", now=now)
    fewer = [{**s, "fixed": 0} if s["finished_at"].startswith("2026-11-28") else s for s in scans]
    assert "比上週少" in weekly_text("shop", fewer, [], now=now)
    assert "上一週" not in weekly_text("shop", scans[-1:], [], now=now)            # 上週沒檢測:不比


def _backend(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_background_callbacks(store, tmp_path, monkeypatch):
    from codereview.trust import seeded

    backend, root = _backend(store, tmp_path)
    saved = []
    monkeypatch.setattr(seeded, "save", saved.append)
    result = {"root": str(root), "total": {"planted": 3, "caught": 2, "weak": 0, "missed": 1}}
    backend._on_seeded(result)
    assert saved == [result] and "抓到 2 個,沒抓到 1 個" in backend._notice
    backend._on_seeded_failed("沒有副本")
    assert "植入測試沒有跑完:沒有副本" in backend._notice
    finished = []
    backend._job, backend._job_finish = {"label": "匯出 Excel"}, finished.append
    backend._on_job_done("job", 1, {"error": "磁碟滿了"})
    assert "匯出 Excel失敗:磁碟滿了" in backend._notice and not finished
    backend._job, backend._job_finish = {"label": "匯出"}, finished.append
    backend._on_job_done("job", 1, {"value": "C:/x.xlsx"})
    assert finished == ["C:/x.xlsx"] and backend._job is None


def test_trial_callbacks(store, tmp_path):
    backend, _root = _backend(store, tmp_path)
    case = {"id": "c1", "state": "queued", "kind": "normal", "expect": "", "input": {}}
    backend._trial_rows = [{"symbol": "a.f", "cases": [case, {"id": "c2", "state": "running"}]}]
    backend._on_trial_started("a.f", "c1")
    assert case["state"] == "running"
    backend._on_trial_started("nope", "c1")
    backend._on_trial_result("nope", "c1", {})
    backend._on_trial_failed("找不到資料夾")
    assert all(c["state"] == "done" and c["verdict"] == "load_error" for c in backend._trial_rows[0]["cases"])
    assert "模擬環境準備失敗:找不到資料夾" in backend._notice
    backend._trial_worker = object()
    backend._on_trials_finished()
    assert backend._trial_worker is None


def test_cancel_and_fail_callbacks(store, tmp_path):
    backend, _root = _backend(store, tmp_path)
    backend._run_id = backend._store.start_run(backend._project_path, mode="quick")
    backend._on_cancelled()
    assert backend.state == "results" and "已取消檢測" in backend._notice
    backend._run_id = backend._store.start_run(backend._project_path, mode="quick")
    backend._fail("記憶體不夠")
    assert backend.state == "error" and backend.errorText == "記憶體不夠"
    outcomes = [r["outcome"] for r in backend._store.runs_of(backend._project_path)]
    assert "cancelled" in outcomes and "failed" in outcomes


def test_old_accepted_risks_are_due_for_review(store, tmp_path, monkeypatch):
    from datetime import datetime, timedelta

    from sqlalchemy import update
    from sqlalchemy.orm import Session

    from codereview.storage.db import FindingMark

    backend, root = _backend(store, tmp_path)
    fingerprint = backend._rows[0]["fingerprint"]
    backend.markFinding(fingerprint, "accepted_risk", "內部工具,只有管理員能用")
    with Session(store.engine) as session:                                 # 假裝是 200 天前標的
        session.execute(update(FindingMark).values(created_at=datetime.now() - timedelta(days=200)))
        session.commit()
    assert store.mark_dates(str(root))[fingerprint]
    backend.openProject(str(root))
    row = next(d for d in backend._rows if d["fingerprint"] == fingerprint)
    assert row["reviewDue"] and row["markDays"] >= 199 and backend._changes_view()["reviewCount"] == 1
    backend.setFilter("", "", "review", "")
    assert [r["fingerprint"] for r in backend._findings.rows()] == [fingerprint]


def test_codeowners_ignores_unsupported_lines():
    from codereview import codeowners

    rules = codeowners.parse("* @all\n!secret.py @nobody\n/docs/  # 沒有負責人\n")
    assert [r[0] for r in rules] == ["*", "/docs/"]
    assert codeowners.owners_of(rules, "secret.py") == ["@all"] and codeowners.owners_of(rules, "docs/a.md") == []


def test_weekly_no_longer_ranks_who_fixed_the_most():
    """第 25 代移除了「修好最多的人」:修好的數量不算在人身上排名。"""
    import inspect

    from codereview.reports.weekly import weekly_text

    rows = [{"gone": True, "resolution": "fixed", "owner": "@a", "severity": "high"},
            {"gone": False, "counted": True, "owner": "@z", "severity": "low"}]
    text = weekly_text("shop", [], rows)
    assert "修好最多" not in text and "@a" not in text
    assert "fixers" not in inspect.signature(weekly_text).parameters


def test_codeowners_with_many_rules_stays_fast(tmp_path):
    import time

    from codereview import codeowners

    lines = [f"/module{i}/ @team{i}" for i in range(3500)] + ["*.md @docs"]
    (tmp_path / "CODEOWNERS").write_text("\n".join(lines) + "\n", encoding="utf-8")
    paths = [f"module{i}/a.py" for i in range(0, 3500, 7)] + ["README.md"]
    started = time.perf_counter()
    owners = codeowners.owners_for(tmp_path, paths)
    assert time.perf_counter() - started < 10
    assert owners["README.md"] == "@docs" and owners["module3493/a.py"] == "@team3493"
    assert "module0/a.py" not in owners                                    # 只看最後的 3000 條
