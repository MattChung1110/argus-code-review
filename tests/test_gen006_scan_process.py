"""第 6 代第 7 輪:補測試(在另一個行程裡跑的檢測:取消、失敗、記憶體不夠、錯誤輸出存檔)。

直接在測試行程裡呼叫 child(不另開行程):主行程收到的每一則訊息都檢查。
"""
from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest


class Conn:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(message)

    def close(self):
        self.closed = True


def _db(tmp_path):
    return f"sqlite:///{(tmp_path / 'x.db').as_posix()}"


def _project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    return root


def test_child_runs_a_real_scan_and_sends_progress(tmp_path):
    from codereview.desktop import scan_process

    conn = Conn()
    scan_process.child(conn, str(_project(tmp_path)), "quick", _db(tmp_path), None,
                       {"behaviour": False, "run_tests": False}, SimpleNamespace(is_set=lambda: False))
    assert conn.sent[-1][0] == "done" and conn.sent[-1][1] > 0
    events = [e for kind, batch in conn.sent[:-1] if kind == "batch" for e in batch]
    assert any(kind == "stage" for kind, _ in events)
    assert any(kind == "detail" and payload.get("type") == "note" for kind, payload in events)


def test_child_cancelled_before_the_first_stage(tmp_path):
    from codereview.desktop import scan_process

    conn = Conn()
    scan_process.child(conn, str(_project(tmp_path)), "quick", _db(tmp_path), None, {},
                       SimpleNamespace(is_set=lambda: True))
    assert conn.sent[-1] == ("cancelled", None)


def test_child_reports_failure_with_stage_and_item(tmp_path, monkeypatch):
    from codereview import scan
    from codereview.desktop import scan_process

    def broken(root, store, mode, provider=None, progress=None, options=None, detail=None):
        progress("讀取檔案")
        detail({"type": "item", "path": "app.py"})
        raise RuntimeError("讀不到")

    monkeypatch.setattr(scan, "run_scan", broken)
    conn = Conn()
    scan_process.child(conn, str(tmp_path), "quick", _db(tmp_path), None, {}, SimpleNamespace(is_set=lambda: False))
    kind, detail = conn.sent[-1]
    assert kind == "failed" and detail["message"] == "RuntimeError: 讀不到"
    assert detail["stage"] == "讀取檔案" and detail["item"] == "app.py" and "RuntimeError" in detail["traceback"]


def test_child_memory_error_drops_pending_events(tmp_path, monkeypatch):
    from codereview import scan
    from codereview.desktop import scan_process

    def hungry(root, store, mode, provider=None, progress=None, options=None, detail=None):
        detail({"type": "note", "text": "x"})
        raise MemoryError

    monkeypatch.setattr(scan, "run_scan", hungry)
    monkeypatch.setattr(scan_process.time, "monotonic", lambda: 0.0)   # 時間不走:事件不會因為過了 80 毫秒先送出去
    conn = Conn()
    scan_process.child(conn, str(tmp_path), "quick", _db(tmp_path), None, {}, SimpleNamespace(is_set=lambda: False))
    assert [m[0] for m in conn.sent] == ["failed"]             # 還沒送的事件丟掉,只送結束訊息
    assert conn.sent[0][1]["type"] == "MemoryError" and conn.sent[0][1]["message"]


def test_stderr_is_captured_only_in_a_real_child_process(tmp_path, monkeypatch):
    import faulthandler
    import multiprocessing
    import os
    import time

    from codereview.desktop import scan_process

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))     # 錯誤輸出資料夾放在這個測試自己的暫存區
    before = sys.stderr
    scan_process._capture_stderr()                             # 測試行程本身:不動錯誤輸出
    scan_process._lower_priority()
    assert sys.stderr is before
    old = scan_process.stderr_path(1)
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text("舊的", encoding="utf-8")
    os.utime(old, (time.time() - 8 * 86400,) * 2)
    monkeypatch.setattr(multiprocessing, "parent_process", lambda: object())
    try:
        scan_process._capture_stderr()
        assert sys.stderr is not before and not old.exists()
        assert scan_process.stderr_path(os.getpid()).exists()
    finally:
        handle, sys.stderr = sys.stderr, before
        faulthandler.disable()
        if handle is not before:
            handle.close()
        if faulthandler.is_enabled() is False:
            faulthandler.enable()


@pytest.mark.parametrize("error", [MemoryError(), ValueError("x")])
def test_failure_detail_messages(error):
    from codereview.desktop.scan_process import failure_detail

    detail = failure_detail(error, "stage", "item")
    assert detail["type"] == type(error).__name__ and detail["message"]
