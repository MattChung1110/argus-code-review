"""第 14 代:修改包可以一次匯出全部,或自己設每批幾個(使用者:一次 25 個太少)。"""
from __future__ import annotations

from pathlib import Path


def _project(store, tmp_path, count=60):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    for i in range(count):
        (root / f"m{i}.py").write_text(f"def f{i}(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend, root


def test_batch_size_can_be_changed_or_turned_off(store, tmp_path):
    backend, root = _project(store, tmp_path)
    total = backend.exportBatches["total"]
    assert total >= 60 and backend.batchLimit == 25 and backend.exportBatches["count"] >= 3
    backend.setBatchLimit(total)
    assert backend.batchLimit == total and backend.exportBatches["count"] == 1 and backend.exportBatches["first"] == total
    assert f"每批最多 {total} 個" in backend._notice
    backend.setBatchLimit(30)
    assert backend.exportBatches["first"] <= 30 and backend.exportBatches["count"] >= 2
    backend.setBatchLimit(0)                                               # 全部一次
    assert backend.batchLimit == 0 and backend.exportBatches["count"] == 1 and backend.exportBatches["first"] == total
    assert "一次全部匯出" in backend._notice and f"目前 {total} 個" in backend._notice
    rows, later = backend._first_batch(backend._plan_rows())
    assert len(rows) == total and later == 0
    assert store.project_settings(str(root))["batch_limit"] == 0
    backend.setBatchLimit(10 ** 9)
    assert backend.batchLimit == 100_000                                   # 上限
    backend.setBatchLimit(-5)
    assert backend.batchLimit == 0


def test_bad_or_missing_settings_fall_back_to_25(store, tmp_path):
    backend, root = _project(store, tmp_path, count=2)
    store.set_project_settings(str(root), batch_limit="很多")
    assert backend.batchLimit == 25 and backend._batch_limit() == 25
    store.set_project_settings(str(root), batch_limit=None)
    assert backend.batchLimit == 25
    store.set_project_settings(str(root), batch_limit=-3)
    assert backend.batchLimit == 1


def test_batches_count_only_findings_that_will_be_exported(store, tmp_path):
    backend, _root = _project(store, tmp_path, count=10)
    rows = backend._plan_rows()
    total = backend.exportBatches["total"]
    for d in rows[:3]:
        backend.markFinding(d["fingerprint"], "false_positive", "測試")
    assert backend.exportBatches["total"] == total - 3                   # 已標記的不算進要交的數量
    mixed = [{"fingerprint": "a", "verified": True, "mark": ""}, {"fingerprint": "b", "verified": False, "mark": ""},
             {"fingerprint": "c", "verified": True, "mark": "accepted_risk"}]
    assert [d["fingerprint"] for d in backend._exportable(mixed)] == ["a"]


def test_export_all_batches_one_file_each(store, tmp_path):
    from codereview.reports import fixreport

    backend, root = _project(store, tmp_path, count=12)
    backend.setBatchLimit(5)
    count = backend.exportBatches["count"]
    assert count >= 2
    assert backend.export_all_batches(str(root)) == [] and "不能存在" in backend._notice
    out = tmp_path / "packs"
    out.mkdir()
    written = backend.export_all_batches(str(out))
    assert len(written) == count and all(p.endswith(".md") for p in written)
    assert len(list(out.glob("*_回報範本.md"))) == count and f"已匯出 {count} 批修改包" in backend._notice
    batches = store.fix_batches(str(root))
    assert len(batches) == count and len({b["batch"] for b in batches}) == count and len({b["round"] for b in batches}) == 1
    first = fixreport.parse_report((out / (written[0].rsplit("\\", 1)[-1].rsplit("/", 1)[-1].replace(".md", "_回報範本.md")))
                                   .read_text(encoding="utf-8"))
    report = backend.load_fix_report(str(out / Path(written[0]).name.replace(".md", "_回報範本.md")))
    assert not any("不是最新一批" in p for p in report["problems"]) and first["batch"] == batches[0]["batch"]


def test_export_all_batches_with_nothing_to_export(store, tmp_path):
    backend, _root = _project(store, tmp_path, count=1)
    for d in backend._plan_rows():
        backend.markFinding(d["fingerprint"], "accepted_risk", "測試")
    out = tmp_path / "packs"
    out.mkdir()
    assert backend.export_all_batches(str(out)) == [] and "目前沒有要匯出的問題" in backend._notice


def test_export_all_batches_slot_asks_for_a_folder(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    backend, _root = _project(store, tmp_path, count=4)
    backend.setBatchLimit(2)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: ""))
    backend.exportAllBatches()                                             # 取消:什麼都不寫
    assert not backend._store.fix_batches(backend._project_path)
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(out)))
    backend.exportAllBatches()                                             # 第 38 代起在背景做
    import time

    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + 30
    while backend._job is not None and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert len(list(out.glob("*_回報範本.md"))) == backend._store.fix_batches(backend._project_path).__len__() >= 2


def test_excel_and_csv_show_the_batch_number(store, tmp_path):
    import csv

    backend, _root = _project(store, tmp_path, count=6)
    backend.setBatchLimit(2)
    numbers = backend._batch_numbers()
    assert numbers and set(numbers.values()) == set(range(1, backend.exportBatches["count"] + 1))
    out = tmp_path / "x.csv"
    assert backend.write_csv(str(out))
    rows = list(csv.reader(out.read_text(encoding="utf-8-sig").splitlines()))
    assert rows[0][-1] == "修改包第幾批" and {r[-1] for r in rows[1:] if r[-1]} >= {"1", "2"}


def test_batches_by_owner():
    from codereview.reports.batching import plan

    rows = [{"fingerprint": str(i), "file_path": f"{'a' if i % 2 else 'b'}.py", "severity": "high" if i < 2 else "low",
             "line_start": i} for i in range(9)]
    owner = {"a.py": "@web", "b.py": "@db"}
    batches = plan(rows, 3, owner_of=lambda d: owner[d["file_path"]])
    assert all(len({owner[d["file_path"]] for d in b}) == 1 for b in batches)
    assert all(len(b) <= 3 for b in batches) and sum(map(len, batches)) == 9
    assert plan([{"fingerprint": "x", "file_path": "z.py", "severity": "low", "line_start": 1}], 3, owner_of=lambda d: "") == \
        [[{"fingerprint": "x", "file_path": "z.py", "severity": "low", "line_start": 1}]]


def test_backend_batches_by_owner_when_the_project_chooses_it(store, tmp_path):
    backend, root = _project(store, tmp_path, count=6)
    (root / "CODEOWNERS").write_text("".join(f"m{i}.py {'@a' if i < 3 else '@b'}\n" for i in range(6)), encoding="utf-8")
    backend.openProject(str(root))
    assert backend.byOwnerBatches is False                                 # 預設關閉:照原本分
    backend.setBatchByOwner(True)                                          # 第 25 代轉正:不用打開實驗功能
    backend._cache.clear()
    assert backend.byOwnerBatches is True
    owners = backend._owners()
    assert set(owners.values()) == {"@a", "@b"}
    for batch in backend._plan_batches(backend._exportable(backend._plan_rows())):
        assert len({owners.get(d["file_path"], "") for d in batch}) == 1
    backend.setBatchByOwner(False)
    assert backend.byOwnerBatches is False


def test_fix_plan_with_everything_at_once(store, tmp_path, monkeypatch):
    import time

    from PySide6.QtCore import QCoreApplication

    from codereview.desktop.backend import Backend

    backend, _root = _project(store, tmp_path, count=8)
    total = len(backend._exportable(backend._plan_rows()))
    backend.setBatchLimit(0)
    target = tmp_path / "out" / "plan.md"
    target.parent.mkdir()
    monkeypatch.setattr(Backend, "_ask_target", lambda self, *a, **k: str(target))
    backend.exportFixPlan()
    deadline = time.monotonic() + 30
    while backend._job is not None and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    batch = store.fix_batches(backend._project_path)[-1]
    assert batch["tasks"] == total and "還有" not in backend._notice
    assert target.read_text(encoding="utf-8").count("T0") >= total


def test_too_many_batch_files_are_refused(store, tmp_path, monkeypatch):
    from codereview.desktop.backend import Backend

    backend, _root = _project(store, tmp_path, count=5)
    backend.setBatchLimit(1)
    monkeypatch.setattr(Backend, "MAX_BATCH_FILES", 2)
    out = tmp_path / "packs"
    out.mkdir()
    assert backend.export_all_batches(str(out)) == [] and "一次寫太多檔案了" in backend._notice
    assert not list(out.iterdir()) and not store.fix_batches(backend._project_path)
