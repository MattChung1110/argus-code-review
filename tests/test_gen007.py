"""第 7 代:CODEOWNERS 的負責人、問題放多久了、暫緩。"""
from __future__ import annotations

OWNERS = """# 全部預設給平台組
*       @org/platform
*.js    @web-dev  # 前端
/docs/  docs@example.invalid
apps/   @apps-team
docs/*  @writers
/build/logs/
src/**/db.py @data
[Section]
"""


def test_codeowners_last_matching_rule_wins():
    from codereview import codeowners

    rules = codeowners.parse(OWNERS)
    of = lambda p: codeowners.owners_of(rules, p)  # noqa: E731
    assert of("README.md") == ["@org/platform"]
    assert of("ui/app.js") == ["@web-dev"]
    assert of("docs/guide.md") == ["@writers"] and of("docs/deep/x.md") == ["docs@example.invalid"]
    assert of("x/apps/a.py") == ["@apps-team"]                         # 沒有開頭的 / :任何一層都算
    assert of("build/logs/a.txt") == []                                 # 沒寫負責人:沒有人負責
    assert of("src/a/b/db.py") == ["@data"] and of("src/db.py") == ["@data"]
    assert of(r"\apps\x.py") == ["@apps-team"]


def test_codeowners_for_a_project(tmp_path):
    from codereview import codeowners

    assert codeowners.owners_for(tmp_path, ["a.py"]) == {}
    (tmp_path / ".github").mkdir()
    (tmp_path / ".github" / "CODEOWNERS").write_text(OWNERS, encoding="utf-8")
    (tmp_path / "CODEOWNERS").write_text("* @root-file\n", encoding="utf-8")
    assert codeowners.find(tmp_path) == tmp_path / ".github" / "CODEOWNERS"
    assert codeowners.owners_for(tmp_path, ["a.py", "build/logs/x", "w.js"]) == {"a.py": "@org/platform", "w.js": "@web-dev"}
    (tmp_path / ".github" / "CODEOWNERS").write_text("* @a\n" * 120_000, encoding="utf-8")
    assert codeowners.owners_for(tmp_path, ["a.py"]) == {}             # 太大的檔案不讀


def test_owner_in_rows_and_filter():
    from codereview.desktop.findings_model import FindingsModel, build_rows

    base = {"severity": "high", "rule_id": "R", "title": "t", "message": "m", "file_path": "a.py", "line_start": 1,
            "source": "ruff", "mark": "", "verified": True, "category": "bug"}
    rows = build_rows([{**base, "fingerprint": "1"}, {**base, "fingerprint": "2", "file_path": "b.py"}],
                      authors={"a.py": "Ken"}, owners={"a.py": "@team @lead"})
    assert rows[0]["owner"] == "@team @lead" and rows[1]["owner"] == ""
    model = FindingsModel()
    model.set_rows(rows)
    assert {o["value"] for o in model.authors()} == {"", "Ken", "@team", "@lead"}
    model.set_filter("", "", author="@lead")
    assert [r["fingerprint"] for r in model.rows()] == ["1"]


def test_age_and_overdue():
    from datetime import datetime, timedelta

    from codereview.desktop.backend import _mark_age
    from codereview.desktop.findings_model import FindingsModel, build_rows

    now = datetime.now()
    finished = {1: (now - timedelta(days=40)).isoformat(timespec="seconds"),
                2: (now - timedelta(days=10)).isoformat(timespec="seconds"), 3: now.isoformat(timespec="seconds")}
    rows = [{"fingerprint": "a", "severity": "critical", "mark": ""}, {"fingerprint": "b", "severity": "high", "mark": ""},
            {"fingerprint": "c", "severity": "high", "mark": ""}, {"fingerprint": "d", "severity": "medium", "mark": ""},
            {"fingerprint": "e", "severity": "critical", "mark": "false_positive"}, {"fingerprint": "f", "severity": "critical", "mark": ""}]
    _mark_age(rows, {"a": 2, "b": 1, "c": 2, "d": 1, "e": 1, "f": 99}, finished, 3)
    got = {r["fingerprint"]: (r["ageDays"], r["overdue"]) for r in rows}
    assert got == {"a": (10, True), "b": (40, True), "c": (10, False), "d": (40, False), "e": (40, False), "f": (0, False)}
    _mark_age(rows, {}, {}, 3)                                            # 查不到時間:都是 0 天
    assert all(r["ageDays"] == 0 and not r["overdue"] for r in rows)

    base = {"rule_id": "R", "title": "t", "message": "m", "file_path": "a.py", "line_start": 1, "source": "ruff",
            "mark": "", "verified": True, "category": "bug", "severity": "high"}
    model = FindingsModel()
    model.set_rows(build_rows([{**base, "fingerprint": "1", "ageDays": 31, "overdue": True}, {**base, "fingerprint": "2"}]))
    model.set_filter("", "", "overdue")
    assert [r["fingerprint"] for r in model.rows()] == ["1"] and model.rows()[0]["ageDays"] == 31


def test_query_knows_overdue():
    from codereview.desktop.query import parse

    assert parse("放太久 資安")["status"] == "overdue"


def test_snoozed_rows_and_filter():
    from datetime import date, timedelta

    from codereview.desktop.backend import _apply_snoozes
    from codereview.desktop.findings_model import FindingsModel, build_rows

    later = (date.today() + timedelta(days=3)).isoformat()
    past = (date.today() - timedelta(days=1)).isoformat()
    rows = [{"fingerprint": "a"}, {"fingerprint": "b"}, {"fingerprint": "c"}]
    _apply_snoozes(rows, {"a": later, "b": past, "c": 5})
    assert [r["snoozedUntil"] for r in rows] == [later, "", ""]      # 過期的自動回來;壞掉的值不算
    _apply_snoozes(rows, ["not", "a", "dict"])
    assert all(r["snoozedUntil"] == "" for r in rows)

    base = {"rule_id": "R", "title": "t", "message": "m", "file_path": "a.py", "line_start": 1, "source": "ruff",
            "mark": "", "verified": True, "category": "bug", "severity": "high"}
    model = FindingsModel()
    model.set_rows(build_rows([{**base, "fingerprint": "1", "snoozedUntil": later}, {**base, "fingerprint": "2"}]))
    model.set_filter("", "")
    assert [r["fingerprint"] for r in model.rows()] == ["2"]
    model.set_filter("", "", "snoozed")
    assert [r["fingerprint"] for r in model.rows()] == ["1"]


def test_backend_snooze_round_trip(store, tmp_path):
    from datetime import date, timedelta

    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    fingerprint = backend._rows[0]["fingerprint"]
    before = backend._findings.rowCount()
    backend.snoozeFinding(fingerprint, 7)
    until = (date.today() + timedelta(days=7)).isoformat()
    assert store.project_settings(str(root))["snoozed"] == {fingerprint: until}
    assert backend._findings.rowCount() == before - 1
    backend.snoozeFinding(fingerprint, 9999)                              # 最多一年
    assert store.project_settings(str(root))["snoozed"][fingerprint] == (date.today() + timedelta(days=365)).isoformat()
    backend.snoozeFinding("missing", 7)
    backend.snoozeFinding(fingerprint, 0)
    assert store.project_settings(str(root))["snoozed"] == {} and backend._findings.rowCount() == before
    reopened = Backend(store)
    reopened.openProject(str(root))
    reopened.snoozeFinding(fingerprint, 7)
    again = Backend(store)
    again.openProject(str(root))
    assert any(d.get("snoozedUntil") == until for d in again._rows)       # 重新打開也記得


TIMING = r"""
import random, time
from codereview.reports import batching
rng = random.Random(1)
rows = [{"file_path": f"f{rng.randrange(6000)}.py", "severity": rng.choice(["critical", "high", "medium", "low"]),
         "line_start": i} for i in range(20000)]
started = time.perf_counter(); batches = batching.plan(rows, 25); spent = time.perf_counter() - started
print("SPENT", spent, sum(map(len, batches)), max(map(len, batches)))
"""


def test_batching_is_fast_on_a_large_project():
    """第 6 代量測抓到:兩萬個問題分批要 0.35 秒,打開問題頁就停頓。改成依空位分堆之後要很快。
    第 16 代:在另一個行程裡量。和其他測試一起跑時,前面的測試留下的背景工作會搶走 Python 的執行時間,量不準。"""
    import subprocess
    import sys

    from codereview.reports import batching

    import os
    from pathlib import Path

    src = str(Path(__file__).resolve().parents[1] / "src")        # 子行程不會繼承 pytest 改過的 sys.path
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(filter(None, [src, os.environ.get("PYTHONPATH", "")]))}
    done = subprocess.run([sys.executable, "-c", TIMING], capture_output=True, text=True, timeout=120, env=env, check=False)
    assert done.returncode == 0 and "SPENT" in done.stdout, done.stdout + done.stderr   # 失敗時先看得到原因
    spent, total, biggest = done.stdout.split("SPENT", 1)[1].split()
    assert float(spent) < 0.2 and int(total) == 20000 and int(biggest) <= 25, done.stdout + done.stderr
    small = [{"file_path": "a", "severity": "high", "line_start": 1}] * 3 + [{"file_path": "b", "severity": "high", "line_start": 1}] * 2
    assert [len(b) for b in batching.plan(small, 4)] == [3, 2]
    assert [len(b) for b in batching.plan(small, 5)] == [5]


def test_harness_restores_originals_only_under_coverage(monkeypatch):
    import importlib.util
    import sqlite3
    import sys
    from pathlib import Path

    import codereview.trial.runner as runner

    spec = importlib.util.spec_from_file_location("argus_harness_copy", Path(runner.HARNESS))
    harness = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(harness)
    real = sqlite3.connect
    originals = harness._originals()
    try:
        sqlite3.connect = lambda *a, **k: None
        monkeypatch.delitem(sys.modules, "coverage", raising=False)
        harness.restore_for_coverage(originals)
        assert sqlite3.connect is not real                               # 平常不放回去
        monkeypatch.setitem(sys.modules, "coverage", object())
        harness.restore_for_coverage(originals)
        assert sqlite3.connect is real
    finally:
        sqlite3.connect = real


def test_imported_rows_are_checked_before_use():
    from codereview.desktop.backend import _usable_import

    good = {"fingerprint": "sarif:1", "severity": "high", "rule_id": "T:r", "title": "t", "message": "m",
            "file_path": "a.py", "line_start": 3, "source": "import", "category": "bug"}
    assert _usable_import(good)
    assert not _usable_import({**good, "severity": "fatal"}) and not _usable_import({**good, "line_start": "3"})
    assert not _usable_import({**good, "title": ""}) and not _usable_import({**good, "source": "ruff"})
    assert not _usable_import("x") and not _usable_import({})


def test_codeowners_is_memoised_per_scan(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview import codeowners
    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    (root / "CODEOWNERS").write_text("* @core\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    calls = []
    real = codeowners.owners_for
    monkeypatch.setattr(codeowners, "owners_for", lambda *a: calls.append(1) or real(*a))
    backend = Backend(store)
    backend.openProject(str(root))
    assert backend._rows and all(r["owner"] == "@core" for r in backend._findings._all)
    first = len(calls)
    backend.markFinding(backend._rows[0]["fingerprint"], "accepted_risk", "測試")
    assert len(calls) == first                                              # 標記之後重排清單:不再讀一次
