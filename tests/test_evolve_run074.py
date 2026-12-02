"""第 74 輪:開專案的停頓。背景讀檢測紀錄時,原本整段 json.loads 將近 30 MB 的紀錄(一次 0.2 秒不放 GIL),
畫面的執行緒等不到 GIL 就停住。現在由 SQLite 拿掉用不到的行雜湊、一個欄位一個欄位解;預估時間只挑幾個欄位。"""
from __future__ import annotations

import json
import sys
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import text

from codereview.ai.providers import Usage
from codereview.models import SourceFile

EXTRA = {
    "lineHashes": {"app/db.py": ["a1", "b2"]},
    "trust": {"fp1": {"tier": "confirmed", "label": "確認", "basis": ["規則"], "sources": []}},
    "context": {"tools": {"ai": "ran"}, "mode": "quick"},
    "stageSeconds": {"rules": 1.5, "ai": 3},
    "aiReviewed": ["app/db.py"], "reusedAi": 2, "aiModel": "local",
    "gitAvailable": True, "costCapped": False, "mttrDays": None, "purpose": "內部系統", "dataflowTotal": 7,
    "ratio": 0.125, "stale": [],
}


def _save(store, root, extra):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("app/db.py", "python", "x" * 64, 10)],
        findings=[], health=90.0, readonly_changed=[], usage=Usage(1, 2, 0.5),
        graph={"nodes": [], "edges": []}, diff_summary=None, fixed=[],
        started_at=datetime.now(timezone.utc), extra=extra,
    )


def test_scan_record_leaves_out_line_hashes_unless_asked(store, tmp_path):
    scan_id = _save(store, tmp_path, EXTRA)
    without = dict(EXTRA)
    without.pop("lineHashes")
    assert store.scan_info(scan_id)["extra"] == without              # 每一種值(布林、空值、小數、中文)都和原本一樣
    assert store.scan_info(scan_id, line_hashes=True)["extra"] == EXTRA


def test_old_records_that_are_not_json_still_open(store, tmp_path):
    scan_id = _save(store, tmp_path, EXTRA)
    with store.engine.begin() as connection:
        connection.execute(text("UPDATE scans SET extra_json = '' WHERE id = :id"), {"id": scan_id})
    assert store.scan_info(scan_id)["extra"] == {}
    assert store.timing_history()[0]["stages"] == {}


def test_timing_history_picks_the_fields_it_needs(store, tmp_path):
    _save(store, tmp_path, EXTRA)
    _save(store, tmp_path, {})
    first, second = store.timing_history()
    assert first["stages"] == {"rules": 1.5, "ai": 3} and first["aiRan"] and first["aiReviewed"] == 1
    assert first["aiPaths"] == ["app/db.py"] and first["reusedAi"] == 2 and first["aiModel"] == "local"
    assert second["stages"] == {} and not second["aiRan"] and second["aiReviewed"] == 0 and second["aiModel"] == ""


def test_the_next_scan_still_gets_the_line_hashes(store, tmp_path):
    from codereview.scan import _previous_scan

    _save(store, tmp_path, EXTRA)
    _, _, info = _previous_scan(store, tmp_path)
    assert info["extra"]["lineHashes"] == EXTRA["lineHashes"]


def test_reading_a_large_record_lets_the_ui_thread_run(store, tmp_path):
    """背景讀一份大的紀錄(行雜湊很多)時,另一個執行緒等 GIL 不會超過讀整段所需的時間的一半。"""
    big = dict(EXTRA, lineHashes={f"f{i}.py": [f"{j:08x}" for j in range(200)] for i in range(4000)})
    scan_id = _save(store, tmp_path, big)
    start = time.perf_counter()
    json.loads(json.dumps(big))
    whole = time.perf_counter() - start
    previous = sys.getswitchinterval()
    sys.setswitchinterval(0.0002)
    done, worst, last = threading.Event(), 0.0, time.perf_counter()
    worker = threading.Thread(target=lambda: (store.scan_info(scan_id), done.set()))
    try:
        worker.start()
        while not done.is_set():
            time.sleep(0.0005)
            now = time.perf_counter()
            worst, last = max(worst, now - last), now
        worker.join()
    finally:
        sys.setswitchinterval(previous)
    assert worst < max(whole / 2, 0.02)
