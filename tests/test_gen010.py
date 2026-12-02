"""第 10 代:HTML 報告的負責人與天數、放了幾天的算法共用、摘要的放太久。"""
from __future__ import annotations

from datetime import datetime, timedelta


def test_aging_is_shared():
    from codereview import aging

    now = datetime(2026, 11, 30, 12)
    finished = {1: "2026-11-01T10:00:00", 2: "2026-11-29T10:00:00", 3: "不是時間"}
    days = aging.days_open(["a", "b", "c", "d"], {"a": 1, "b": 2, "c": 3}, finished, 2, now=now)
    assert days == {"a": 29, "b": 1, "c": 1, "d": 1}
    assert aging.days_open(["x"], {}, {}, 9, now=now) == {"x": 0}
    assert aging.is_overdue({"severity": "critical"}, 8) and not aging.is_overdue({"severity": "critical"}, 7)
    assert aging.is_overdue({"severity": "high"}, 31) and not aging.is_overdue({"severity": "medium"}, 999)
    assert not aging.is_overdue({"severity": "high", "verified": False}, 99)
    assert not aging.is_overdue({"severity": "high", "mark": "accepted_risk"}, 99)
    assert not aging.is_overdue({"severity": "high", "snoozedUntil": "2099-01-01"}, 99)


def test_html_report_shows_owner_and_days(store, tmp_path):
    from codereview.reports.html import build_report_context, render_report
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    (root / "CODEOWNERS").write_text("*.py @core\n", encoding="utf-8")
    result = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    context = build_report_context(store, result.scan_id)
    assert context["people"] and all(p["owner"] == "@core" for p in context["people"].values())
    html = render_report(context)
    assert "負責人:@core" in html
    english = render_report(build_report_context(store, result.scan_id, "en"), language="en")
    assert "Owner: @core" in english
    old = (datetime.now() - timedelta(days=12)).isoformat(timespec="seconds")
    fp = next(iter(context["people"]))
    from codereview import aging

    assert aging.days_open([fp], {fp: 1}, {1: old}, 2)[fp] == 12


def test_markdown_summary_mentions_overdue():
    from codereview.reports.summary_md import markdown_summary

    info = {"id": 3, "root_path": "C:/p/shop", "mode": "quick", "health_score": 80.0, "extra": {}, "diff": {}}
    rows = [{"severity": "critical", "verified": True, "mark": "", "title": "t", "file_path": "a.py", "line_start": 1,
             "rule_id": "R", "status": "persisting", "category": "bug", "source": "ruff"}]
    assert "放太久沒處理的有 2 個" in markdown_summary(info, rows, overdue=2)
    assert "放太久" not in markdown_summary(info, rows)
    assert "2 are overdue" in markdown_summary(info, rows, "en", overdue=2)


def test_file_history_parses_git_log(tmp_path):
    import shutil
    import subprocess

    from codereview import gitinfo

    text = "a1b2c3d\x1f王小明\x1f2026-11-20\x1f修正登入\nbroken line\n\x1f\x1f\x1f\n"
    assert gitinfo.file_history("r", "a.py", runner=lambda c, w: text) == [
        {"commit": "a1b2c3d", "author": "王小明", "date": "2026-11-20", "summary": "修正登入"}]
    assert gitinfo.file_history("r", "", runner=lambda c, w: text) == []
    assert gitinfo.file_history("r", "a.py", runner=lambda c, w: None) == []
    if shutil.which("git"):
        def git(*args):
            subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

        git("init", "-q")
        for i in range(3):
            (tmp_path / "a.py").write_text(f"x = {i}\n", encoding="utf-8")
            git("add", "a.py")
            git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", f"第 {i} 次")
        history = gitinfo.file_history(tmp_path, "a.py", limit=2)
        assert [h["summary"] for h in history] == ["第 2 次", "第 1 次"] and history[0]["author"] == "T"


def test_backend_file_history(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    assert backend.property("fileHistory") == []
    backend._project_path = "C:/proj"
    backend._selected = {"filePath": "a.py"}
    from pathlib import Path

    backend._cache["fileHistory"] = ((str(Path("C:/proj")), "a.py"), {"items": [{"commit": "c"}]})
    assert backend._file_history_view() == [{"commit": "c"}] and "fileHistory" in Backend.QUIET_BACKGROUND


def test_quoted_words_are_searched_literally():
    from codereview.desktop.query import parse

    got = parse('"bug" 高 「新的 寫法」')
    assert got["category"] == "" and got["status"] == "" and got["severity"] == "high"
    assert got["text"] == "bug 新的 寫法"
    assert parse("bug 高")["category"] == "bug"                           # 沒有引號:照舊當成篩選
