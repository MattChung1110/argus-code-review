"""第 11 代第 3 輪:補測試(修改流程的對帳:代理說修好了、重新檢測之後,消失的算解決、還在的回到需要延伸)。"""
from __future__ import annotations


def test_rescan_reconciles_claimed_fixes(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    bad = "def load(x):\n    return eval(x)\n\n\ndef run(cmd):\n    import os\n    return os.system(cmd)\n"
    (root / "app.py").write_text(bad, encoding="utf-8")
    options = ScanOptions(behaviour=False, run_tests=False)
    first = run_scan(root, store, "quick", options=options)
    backend = Backend(store)
    backend.openProject(str(root))
    # eval 那一行的問題會被換成安全的寫法(一定消失);os.system 那一行不動(一定還在)
    fixed = next(d for d in backend._rows if d["line_start"] == 2)
    kept = next(d for d in backend._rows if d["line_start"] == 7)
    entries = []
    for d in (fixed, kept):
        entries += [{"fingerprint": d["fingerprint"], "round": 1, "role": "task", "kind": "", "text": "派工",
                     "scan_id": first.scan_id, "data": {"batch": "B1"}},
                    {"fingerprint": d["fingerprint"], "round": 1, "role": "decision", "kind": "rescan", "text": "代理說修好了",
                     "scan_id": first.scan_id}]
    store.add_fix_entries(str(root), entries)
    store.add_fix_batch(str(root), "B1", 1, first.scan_id, 2, "工作單.md")
    backend._loop_changed()
    # 代理真的修好了其中一個:把那一行換成安全的寫法
    line = fixed["line_start"]
    lines = bad.splitlines()
    lines[line - 1] = "    return None"
    (root / "app.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
    second = run_scan(root, store, "quick", options=options)
    backend._load_scan(second.scan_id)
    backend._reconcile_loop(second.scan_id)
    assert "重新檢測對帳" in backend._notice
    threads = {}
    for e in store.fix_entries(str(root)):
        threads.setdefault(e["fingerprint"], []).append(e)
    kinds = {fp: [e.get("kind") for e in thread if e["role"] == "rescan"] for fp, thread in threads.items()}
    assert kinds[kept["fingerprint"]] == ["still"]
    assert kinds[fixed["fingerprint"]] == ["gone"]                          # 修好、重新檢測後消失:算解決
    backend._reconcile_loop(second.scan_id)                                  # 同一次檢測再對一次:不重複記
    again = [e for e in store.fix_entries(str(root)) if e["role"] == "rescan"]
    assert len(again) == 2
    batch = store.fix_batches(str(root))[0]
    rescan = batch["summary"].get("rescan", {})
    assert batch["batch"] == "B1" and (rescan.get("gone", 0), rescan.get("still", 0)) == (1, 1)
