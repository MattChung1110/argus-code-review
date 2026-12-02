"""第 11 代第 4 輪:補測試(檢測台的範圍建議、檢測中的時間、改過的行有沒有被執行到、QML 元件的範圍)。"""
from __future__ import annotations

import time


def test_launch_advice_cases(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    root = tmp_path / "proj"
    root.mkdir()
    for i in range(10):
        (root / f"m{i}.py").write_text(f"X{i} = {i}\n", encoding="utf-8")
    backend._project_path = str(root)
    assert backend._launch_advice()["kind"] == "full" and "還沒有檢測過" in backend._launch_advice()["text"]
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend.openProject(str(root))
    base = {"known": True, "changed": [], "added": [], "deleted": [], "related": []}
    monkeypatch.setattr(Backend, "_changes", lambda self: {**base, "known": False})
    monkeypatch.setattr("codereview.scan.rules_signature", lambda mode: (backend._scan.get("extra") or {}).get("rulesSignature"))
    backend._cache.clear()
    assert "正在比對" in backend._launch_advice()["text"]
    monkeypatch.setattr(Backend, "_changes", lambda self: dict(base))
    assert "沒有異動" in backend._launch_advice()["text"]
    monkeypatch.setattr(Backend, "_changes", lambda self: {**base, "changed": ["m1.py"]})
    assert backend._launch_advice()["kind"] == "changed"
    monkeypatch.setattr(Backend, "_changes", lambda self: {**base, "changed": [f"m{i}.py" for i in range(6)]})
    assert backend._launch_advice()["kind"] == "full" and "改了 6 個檔案" in backend._launch_advice()["text"]
    monkeypatch.setattr("codereview.scan.rules_signature", lambda mode: "不一樣")
    backend._cache.clear()
    assert "規則或知識庫和上一次不同" in backend._launch_advice()["text"]


def test_scan_clock_texts(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import backend as module

    QApplication.instance() or QApplication([])
    backend = module.Backend(store)
    assert backend._scan_clock()["running"] is False
    backend._state, backend._scan_started, backend._scan_estimate = "scanning", time.monotonic() - 100, (60, "上一次")
    backend._stages = [{"name": "rules", "state": "running"}]
    backend._stage_started = time.monotonic() - 10
    monkeypatch.setattr(module.timing, "remaining", lambda *a: (None, ""))
    assert backend._scan_clock()["remaining"] == "還在估算"
    monkeypatch.setattr(module.timing, "remaining", lambda *a: (2, "依這次的速度"))
    clock = backend._scan_clock()
    assert clock["remaining"] == "比預估的久,快好了" and clock["basis"] == "依這次的速度"
    monkeypatch.setattr(module.timing, "remaining", lambda *a: (120, ""))
    clock = backend._scan_clock()
    assert clock["remaining"].startswith("大約還要") and clock["basis"] == "上一次" and clock["total"] >= 220


def test_lines_note_and_qml_span():
    from codereview.desktop.backend import _lines_note, _qml_span

    assert _lines_note({"known": False}, False) == ""
    assert "沒有做行為比對" in _lines_note({"known": True, "changed": 4, "dynamic": False}, True)
    assert _lines_note({"known": True, "changed": 4, "dynamic": True, "exercised": 4, "blind": []}, False).endswith("4 行。")
    blind = [{"path": f"f{i}.py", "lines": "3-4"} for i in range(5)]
    note = _lines_note({"known": True, "changed": 9, "dynamic": True, "exercised": 4, "blind": blind}, True)
    assert "另外 5 行沒有被執行到,只經過規則與 AI的檢查" in note and note.endswith("…。")
    rows = ["Item {", "  Button {", "    text: 'x'", "  }", "}"]
    assert _qml_span(rows, 2) == (2, 4) and _qml_span(rows, 1) == (1, 5) and _qml_span(rows, 3) == (3, 5)


def test_weekly_reminder_once_a_week(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend, _this_week
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "a.py").write_text("x = eval('1')\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    assert backend.weeklyDue is True and _this_week().count("-W") == 1
    backend.copyWeeklyReport()
    assert backend.weeklyDue is False and store.project_settings(str(root))["weekly_seen"] == _this_week()
