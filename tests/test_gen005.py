"""第 5 代。"""
from __future__ import annotations

from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui" / "CodeReviewContent"


def test_heavy_pages_are_released_a_while_after_leaving():
    slot = (UI / "PageSlot.qml").read_text(encoding="utf-8")
    assert "property bool release: false" in slot and "interval: 15000" in slot
    assert "if (!slot.shown && !slot.preload) slot.visited = false" in slot       # 不拿掉正在看的、先建好的頁
    screen = (UI / "Screen01.ui.qml").read_text(encoding="utf-8")
    assert screen.count("release: true") >= 10
    for core in ("overviewPage", "findingsPage", "launchPage", "askPage"):                 # 主要的頁一直留著
        block = screen.split(f"id: {core}\n", 1)[1].split("PageSlot {", 1)[0]
        assert "release: true" not in block, core


def test_answer_notes_are_saved_per_project_and_shown_per_file(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.models import SourceFile

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    store.save_scan(root, mode="quick", files=[SourceFile("app/db.py", "python", "x" * 64, 10)], findings=[make()],
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    backend._answers = [{"question": "db.py 哪裡危險?", "answer": "第 5 行組 SQL。", "references": [{"file": "app/db.py", "line": 5}],
                         "error": "", "pending": False},
                        {"question": "還在問", "answer": "", "references": [], "error": "", "pending": True}]
    backend.saveAnswerNote(1)                                    # 還沒回答完:不存
    backend.saveAnswerNote(9)                                    # 不存在
    assert backend.answerNotes == []
    backend.saveAnswerNote(0)
    backend.saveAnswerNote(0)                                    # 同一個問題只留一則
    assert len(backend.answerNotes) == 1 and backend._answers[0]["saved"] is True
    assert backend.notesForFile("app/db.py")[0]["answer"] == "第 5 行組 SQL。" and backend.notesForFile("other.py") == []
    backend.deleteAnswerNote("db.py 哪裡危險?")
    assert backend.answerNotes == []


def test_fix_plans_are_split_into_batches():
    from codereview.reports.batching import plan, summary

    rows = ([{"file_path": "a.py", "severity": "low", "line_start": i} for i in range(30)]
            + [{"file_path": "b.py", "severity": "critical", "line_start": 1}, {"file_path": "b.py", "severity": "low", "line_start": 2}]
            + [{"file_path": "c.py", "severity": "high", "line_start": 3}])
    batches = plan(rows, limit=25)
    assert [r["file_path"] for r in batches[0]][:2] == ["b.py", "b.py"]            # 最嚴重的檔案先,同一個檔案在一起
    assert all(len(b) <= 25 for b in batches) and sum(len(b) for b in batches) == len(rows)
    files_per_batch = [{r["file_path"] for r in b} for b in batches]
    assert any(f == {"a.py"} for f in files_per_batch)                              # a.py 的 30 個超過上限才拆開
    assert summary(batches)[0]["worst"] == "critical" and plan([], 5) == []


def test_dataflow_can_show_only_unvalidated_flows():
    page = (UI / "DataflowPage.qml").read_text(encoding="utf-8")
    flow = (UI / "FlowMap.qml").read_text(encoding="utf-8")
    assert "FlowMap { onlyTainted: page.onlyTainted }" in page and 'objectName: "onlyTainted"' in page
    assert "map.onlyTainted && !modelData.tainted ? 0.12" in flow and "(!map.onlyTainted || e.tainted)" in flow


def test_search_box_understands_simple_phrases(store, tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.desktop.query import parse
    from codereview.models import Severity, SourceFile

    blank = {"file": "", "symbol": ""}
    assert parse("嚴重 新的 資安 login") == {"severity": "critical", "status": "new", "category": "security", "text": "login", **blank}
    assert parse("高 高") == {"severity": "high", "status": "", "category": "", "text": "高", **blank}
    assert parse("") == {"severity": "", "status": "", "category": "", "text": "", **blank}
    assert parse("高 app/db.py 函式 get_user 其他") == {"severity": "high", "status": "", "category": "", "file": "app/db.py",
                                                      "symbol": "get_user", "text": "其他"}
    assert parse("main.go")["file"] == "main.go" and parse("函式")["text"] == "函式"
    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    store.save_scan(root, mode="quick", files=[SourceFile("a.py", "python", "x" * 64, 10)],
                    findings=[make(severity=Severity.CRITICAL, category="security", snippet="a"),
                              make(severity=Severity.CRITICAL, category="bug", snippet="b"),
                              make(severity=Severity.LOW, category="security", snippet="c")],
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    backend.setFilter("", "嚴重 資安", "", "")
    assert backend._findings.rowCount() == 1                     # 第 10 代轉正:實驗功能沒開也看得懂
    backend.setFilter("low", "嚴重 資安", "", "")
    assert backend._findings.rowCount() == 1                     # 下拉選單選了的優先(低、資安)


def test_export_button_shows_the_batches(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.models import Severity, SourceFile

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    findings = [make(rule_id="R1", severity=Severity.LOW, file_path=f"f{i}.py", line_start=i, snippet=f"x{i}")
                for i in range(30)]
    store.save_scan(root, mode="quick", files=[SourceFile("f0.py", "python", "x" * 64, 10)], findings=findings,
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    batches = backend.property("exportBatches")
    assert {k: batches[k] for k in ("total", "count", "first", "limit")} == {"total": 30, "count": 2, "first": 25, "limit": 25}
    store.set_project_settings(str(root), batch_limit="oops")       # 設定壞掉:用預設
    assert backend._batch_limit() == 25
