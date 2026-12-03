"""第 17 代:接受風險要複查轉正、舊版回報、系統通知、從 git 提交看出改了哪些任務。"""
from __future__ import annotations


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


def test_review_reminder_reads_mark_dates_only_when_something_is_accepted(store, tmp_path, monkeypatch):
    """轉正之後每個人開專案都會跑:沒有接受風險的問題時,不去讀標記的時間。"""
    backend, root = _backend(store, tmp_path)
    calls = []
    original = store.mark_dates
    monkeypatch.setattr(store, "mark_dates", lambda r: calls.append(r) or original(r))
    backend.openProject(str(root))
    assert calls == []
    assert all(not d.get("reviewDue") for d in backend._rows)
    fingerprint = backend._rows[0]["fingerprint"]
    backend.markFinding(fingerprint, "accepted_risk", "內部工具,只有管理員能用")
    backend.openProject(str(root))
    assert calls                                                              # 有接受風險:要讀
    row = next(d for d in backend._rows if d["fingerprint"] == fingerprint)
    assert row["markDays"] == 0 and not row["reviewDue"]                     # 剛標的:不用複查


def test_review_reminder_is_no_longer_an_experiment():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    overview = (root / "ui/CodeReviewContent/OverviewPage.qml").read_text(encoding="utf-8")
    settings = (root / "ui/CodeReviewContent/SettingsPage.qml").read_text(encoding="utf-8")
    assert "Backend.experiments && (changesBlock.c.reviewCount" not in overview
    assert "接受風險超過半年的提醒複查" not in settings                    # 實驗功能一覽不再列


# ---- 第 2 輪:舊版與比較新的回報格式 ----
def test_old_version_report_is_read_with_a_note():
    from codereview.reports import fixreport

    text = ("<!-- argus-report version=1 batch=- -->\n\n## T001\n\n- 指紋:abcdef0123456789\n- 結論:誤報\n"
            "- 說明:這個參數只會是內部常數,不會來自使用者\n")
    result = fixreport.parse_report(text)
    item, = result["items"]
    assert result["version"] == 1
    assert item["status"] == "false_positive" and item["reason"].startswith("這個參數") and item["problem"] == ""
    assert any("舊版(第 1 版)" in p for p in result["problems"])


def test_newer_version_report_is_not_rejected():
    from codereview.reports import fixreport

    newer = fixreport.FORMAT_VERSION + 1
    text = (f"<!-- argus-report version={newer} batch=- -->\n\n## T001\n\n- 指紋:abcdef0123456789\n- 結論:已修正\n"
            "- 未來的欄位:看不懂也沒關係\n- 怎麼改:改成參數化查詢\n")
    result = fixreport.parse_report(text)
    item, = result["items"]
    assert item["status"] == "fixed" and item["change"] == "改成參數化查詢"
    assert any(f"第 {newer} 版" in p and "略過" in p for p in result["problems"])


def test_current_and_unversioned_reports_have_no_version_note():
    from codereview.reports import fixreport

    assert fixreport.version_note(fixreport.FORMAT_VERSION) == "" and fixreport.version_note(0) == ""


# ---- 第 3 輪:離開時做完的檢測,回來時說結果 ----
def test_scan_finished_while_away_is_told_once_on_return(store, tmp_path):
    from PySide6.QtCore import Qt

    backend, root = _backend(store, tmp_path)
    scan_id = backend._scan["id"]
    backend._remember_away_result(scan_id, away=False)                     # 人在畫面前:不用說
    assert backend._away_result is None
    backend._remember_away_result(scan_id, away=True)
    backend._on_app_state(Qt.ApplicationState.ApplicationInactive)          # 還沒回來
    assert "離開時" not in backend._notice
    backend._on_app_state(Qt.ApplicationState.ApplicationActive)
    assert backend._notice.startswith("你離開時檢測做完了:新出現 ") and "評級" in backend._notice
    backend._notice = ""
    backend._on_app_state(Qt.ApplicationState.ApplicationActive)          # 只說一次
    assert backend._notice == ""


# ---- 第 4 輪(突變,實驗功能):照建議的提交訊息找出每個任務的提交 ----
def test_batch_commits_reads_the_suggested_commit_messages():
    from codereview import gitinfo

    seen = []

    def runner(cmd, cwd):
        seen.append(cmd)
        return ("abc1234\x1f小明\x1f2026-11-30\x1ffix(ARGUS-R3-1/T001): 改成參數化查詢\n"
                "def5678\x1f小明\x1f2026-11-30\x1ffix(ARGUS-R3-1/T002) (ARGUS-R3-1/T003): 兩個一起\n"
                "9999999\x1f小華\x1f2026-11-29\x1ffix(ARGUS-R3-10/T001): 別的批次\n")

    found = gitinfo.batch_commits("r", "ARGUS-R3-1", runner)
    assert [c["commit"] for c in found["T001"]] == ["abc1234"]               # R3-10 是別的批次,不算
    assert found["T002"][0]["commit"] == found["T003"][0]["commit"] == "def5678"
    assert seen[0][:len(gitinfo.SAFE_GIT)] == gitinfo.SAFE_GIT and "--all" in seen[0]
    assert gitinfo.batch_commits("r", "bad batch;rm", runner) == {}          # 批次編號只能是字母、數字、底線、連字號


def test_import_shows_commits_and_flags_fixed_tasks_without_one(store, tmp_path, monkeypatch):
    from codereview import gitinfo

    backend, root = _backend(store, tmp_path)
    results = [{"task": "T001", "claimed": "fixed"}, {"task": "T002", "claimed": "fixed"},
               {"task": "T003", "claimed": "false_positive"}]
    monkeypatch.setattr(gitinfo, "batch_commits", lambda r, b, *runner: {})
    assert backend._match_batch_commits("B1", results) == []                 # 沒有任何提交:代理可能沒用 git,不說
    assert all(r["commits"] == [] for r in results)
    commit = {"commit": "abc1234", "author": "a", "date": "2026-11-30", "summary": "fix(B1/T001): x"}
    monkeypatch.setattr(gitinfo, "batch_commits", lambda r, b, *runner: {"T001": [commit]})
    problems = backend._match_batch_commits("B1", results)
    assert results[0]["commits"] == [commit]
    assert len(problems) == 1 and problems[0].startswith("1 個說「已修正」的任務") and "T002" in problems[0]
    assert "T003" not in problems[0]                                         # 標誤報的不用有提交


# ---- 第 5 輪:匯入大份回報時,同一個檔案只讀一次 ----
def test_verify_reads_each_file_once(tmp_path, monkeypatch):
    import hashlib
    from pathlib import Path

    from codereview.reports import fixreport

    (tmp_path / "a.py").write_text("x = eval(y)\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("z = 1\n", encoding="utf-8")
    scanned = {p: hashlib.sha256((tmp_path / p).read_bytes()).hexdigest() for p in ("a.py", "b.py")}
    (tmp_path / "a.py").write_text("x = int(y)\n", encoding="utf-8")
    findings = [{"fingerprint": f"{n:016x}", "file_path": "a.py", "line_start": 1, "title": "t",
                 "snippet": "x = eval(y)", "severity": "medium", "category": "security"} for n in range(50)]
    items = [{"task": f"T{n + 1:03d}", "fingerprint": f"{n:016x}", "status": "fixed", "statusText": "已修正",
              "changes": "a.py、b.py", "problem": ""} for n in range(50)]
    reads = []
    original_bytes, original_text = Path.read_bytes, Path.read_text
    monkeypatch.setattr(Path, "read_bytes", lambda self: reads.append(self.name) or original_bytes(self))
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: reads.append(self.name) or original_text(self, *a, **k))
    results = fixreport.verify({"items": items}, findings, tmp_path, scanned)
    assert {r["verdict"] for r in results} == {"recheck"} and len(results) == 50
    assert reads.count("a.py") == 2                                           # 一次內容、一次雜湊,不是 50 次
    assert fixreport._FILE_MEMO.get() is None                                 # 確認完就清掉,下次讀新的內容


# ---- 第 6 輪:代理存成 UTF-16 或 Big5 的回報 ----
REPORT = "<!-- argus-report version=2 batch=- -->\n\n## T001\n\n- 指紋:abcdef0123456789\n- 結論:誤報\n- 理由:只會是內部常數\n"


def test_reports_saved_in_other_encodings_are_read():
    from codereview.reports import fixreport

    for data, noted in ((REPORT.encode("utf-8"), False), (b"\xef\xbb\xbf" + REPORT.encode("utf-8"), False),
                        (REPORT.encode("utf-16"), False), (REPORT.encode("cp950"), True)):
        text, note = fixreport.decode_report(data)
        item, = fixreport.parse_report(text)["items"]
        assert item["status"] == "false_positive" and item["reason"] == "只會是內部常數"
        assert bool(note) == noted
    text, note = fixreport.decode_report(b"\x81\xff" + REPORT.encode("utf-8"))   # 兩種都不是:替代字元,並說明
    assert "UTF-8" in note and "T001" in text


def test_backend_imports_a_utf16_report_with_the_note(store, tmp_path):
    backend, root = _backend(store, tmp_path)
    path = tmp_path / "report.md"
    path.write_bytes(REPORT.replace("abcdef0123456789", backend._rows[0]["fingerprint"]).encode("utf-16"))
    result = backend.load_fix_report(str(path))
    assert len(result["items"]) == 1 and result["items"][0]["claimed"] == "false_positive"
    path.write_bytes(REPORT.encode("cp950"))
    assert backend.load_fix_report(str(path))["problems"][0].startswith("回報檔不是 UTF-8")


# ---- 第 7 輪:補測試 ----
import shutil  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402


@pytest.mark.skipif(shutil.which("git") is None, reason="沒有安裝 git")
def test_batch_commits_with_a_real_repository_and_another_branch(tmp_path):
    import subprocess

    from codereview import gitinfo

    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false",
                        *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("add", ".")
    git("commit", "-q", "-m", "init")
    git("switch", "-q", "-c", "argus/fix-r1-abc")                           # 代理在自己的分支上改,還沒合併
    (tmp_path / "a.py").write_text("x = 2\n", encoding="utf-8")
    git("commit", "-q", "-am", "fix(ARGUS-R1-x-abc/T002): 改成 2")
    git("switch", "-q", "main")
    found = gitinfo.batch_commits(tmp_path, "ARGUS-R1-x-abc")
    assert list(found) == ["T002"] and found["T002"][0]["summary"] == "fix(ARGUS-R1-x-abc/T002): 改成 2"
    assert gitinfo.batch_commits(tmp_path, "ARGUS-R9-none") == {}


def test_old_report_through_backend_has_no_start_confirmation_warning(store, tmp_path):
    backend, root = _backend(store, tmp_path)
    path = tmp_path / "old.md"
    path.write_text("<!-- argus-report version=1 batch=- -->\n\n## T001\n\n- 指紋:" + backend._rows[0]["fingerprint"]
                    + "\n- 結論:誤報\n- 說明:這個參數只會是內部常數,不會來自使用者\n", encoding="utf-8")
    result = backend.load_fix_report(str(path))
    assert result["items"][0]["claimed"] == "false_positive"
    assert not any("開工確認" in p and "沒有填" in p for p in result["problems"])   # 第 1 版沒有這個欄位,不怪代理
    assert any("舊版" in p for p in result["problems"])


def test_new_qml_text_has_english():
    import json
    from pathlib import Path

    en = json.loads((Path(__file__).resolve().parents[1] / "ui/i18n/en.json").read_text(encoding="utf-8"))
    for text in ("提交 %1  %2  %3", "(還有 %1 個)", "匯入回報時,照建議的提交訊息找出每個任務的 git 提交"):
        assert en.get(text)


# ---- 第 9 輪:補強 ----
def test_utf8_report_with_one_bad_byte_is_not_read_as_big5():
    from codereview.reports import fixreport

    data = (REPORT * 3).encode("utf-8")
    data = data[:40] + b"\xff" + data[40:]
    text, note = fixreport.decode_report(data)
    assert "只會是內部常數" in text and "1 個位元組" in note


def test_commit_lookup_gives_git_a_short_time_limit(store, tmp_path, monkeypatch):
    from codereview import gitinfo
    from codereview.analyzers import base

    backend, root = _backend(store, tmp_path)
    limits = []
    monkeypatch.setattr(base, "run_tool", lambda cmd, cwd, timeout=300: limits.append(timeout))
    monkeypatch.setattr(gitinfo, "batch_commits", lambda r, b, runner: runner(["git"], r) or {})
    backend._match_batch_commits("B1", [{"task": "T001", "claimed": "fixed"}])
    assert limits == [5]


# ---- 第 10 輪:第 13、14 輪修改包新加、還沒有測試跑到的地方(覆蓋率 94.7% → 回到 95% 以上) ----
def test_scan_process_exit_without_result_is_explained(tmp_path):
    from types import SimpleNamespace

    from codereview.desktop.backend import ScanWorker
    from codereview.desktop.scan_process import stderr_path

    worker = ScanWorker(str(tmp_path), None, "quick", None, None)
    worker._last_stage = "AI 審查"
    seen = []
    worker.failed.connect(seen.append)
    log = stderr_path(424242)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("Traceback ...\nMemoryError\n", encoding="utf-8")
    worker._report_exit(SimpleNamespace(exitcode=1, pid=424242))
    assert "原因是記憶體不足" in seen[-1] and worker.failure["stage"] == "AI 審查" and "MemoryError" in worker.failure["traceback"]
    worker._report_exit(SimpleNamespace(exitcode=3221225495, pid=424243))      # Windows 的記憶體不足代碼、沒有留下輸出
    assert "可能是記憶體不足" in seen[-1] and "通常是行程被系統直接終止" in worker.failure["traceback"]


def test_stop_tree_and_run_tool_timeout_end_the_child():
    import subprocess
    import sys

    from codereview.analyzers.base import own_group, run_tool, stop_tree

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, **own_group())
    stop_tree(proc, wait=10)
    assert proc.poll() is not None
    assert stop_tree(proc) == (b"", b"") or proc.poll() is not None              # 已經結束的:不再停一次
    assert run_tool([sys.executable, "-c", "import time; time.sleep(60)"], Path.cwd(), timeout=1) is None


def test_feature_map_kill_tree_stops_grandchildren():
    import subprocess
    import sys

    from codereview.desktop.featurejob import _kill_tree

    code = "import subprocess,sys,time; subprocess.Popen([sys.executable,'-c','import time; time.sleep(60)']); time.sleep(60)"
    parent = subprocess.Popen([sys.executable, "-c", code])
    try:
        import psutil
        import time

        deadline = time.monotonic() + 15
        while not psutil.Process(parent.pid).children() and time.monotonic() < deadline:
            time.sleep(0.1)
        children = psutil.Process(parent.pid).children(recursive=True)
        _kill_tree(parent.pid)
        assert children and all(not c.is_running() or c.status() == psutil.STATUS_ZOMBIE for c in psutil.wait_procs(children, 10)[0] + children)
    finally:
        parent.kill()
        parent.wait(10)
    _kill_tree(parent.pid)                                                        # 已經結束:不丟錯


def test_restore_refuses_broken_backups(tmp_path):
    import zipfile

    from codereview.desktop import maintenance
    from codereview.storage.db import data_dir

    data_dir().mkdir(parents=True, exist_ok=True)
    no_db = tmp_path / "a.zip"
    with zipfile.ZipFile(no_db, "w") as z:
        z.writestr("settings.json", "{}")
    with pytest.raises(ValueError, match="沒有 codereview.db"):
        maintenance.stage_restore(no_db)
    broken = tmp_path / "b.zip"
    with zipfile.ZipFile(broken, "w") as z:
        z.writestr("codereview.db", b"not a database at all" * 50)
    with pytest.raises(ValueError):
        maintenance.stage_restore(broken)
    assert not (data_dir() / (maintenance.PENDING + ".tmp")).exists()             # 檢查失敗:暫存檔清掉
    assert not (data_dir() / maintenance.PENDING).exists()


def test_exports_explain_when_the_file_cannot_be_written(store, tmp_path, monkeypatch):
    backend, root = _backend(store, tmp_path)
    folder = tmp_path / "out"
    locked = folder / "locked.md"
    locked.mkdir(parents=True)                                                    # 寫進一個資料夾:一定寫不進去
    monkeypatch.setattr(backend, "_ask_target", lambda *a, **k: str(locked))
    backend.exportLoopReport("progress")
    assert backend._notice.startswith("存不了 locked.md")
    backend._notice = ""
    backend.exportTrials()
    assert backend._notice.startswith("存不了 locked.md")


def test_export_all_batches_stops_at_the_first_unwritable_batch(store, tmp_path, monkeypatch):
    backend, root = _backend(store, tmp_path)
    folder = tmp_path / "out"
    folder.mkdir()

    def refuse(*a, **k):
        raise PermissionError("locked")

    monkeypatch.setattr(backend, "_write_plan_files", refuse)        # 第 38 代起全部批次不經過 write_fix_plan
    assert backend.export_all_batches(str(folder)) == []
    assert not backend._store.fix_batches(backend._project_path)       # 寫不了的那一批沒有記錄
    assert backend._notice.startswith("存不了第 1 批(PermissionError)")


def test_background_failure_is_recorded_and_cools_down(store, tmp_path):
    backend, root = _backend(store, tmp_path)
    backend._on_background("demo", "k1", {"error": "boom"})
    assert backend._bg_failed["demo"][0] == "k1" and backend._bg_failed["demo"][2] == "boom"
    backend._on_background("demo", "k1", {"ok": 1})
    assert "demo" not in backend._bg_failed and backend._cache["demo"] == ("k1", {"ok": 1})


def test_feature_map_comment_and_import_helpers():
    import ast

    from codereview.desktop.featuremap import _note_import, _without_comment

    assert _without_comment('text: "a // b" // 說明') == 'text: "a // b" '
    assert _without_comment(r"x: 'it\'s // here' // c") == r"x: 'it\'s // here' "
    assert _without_comment("y: `t` + 1") == "y: `t` + 1"
    table = {}
    for code in ("import os.path", "import numpy as np", "from . import sib", "from ..core import util as u",
                 "from .. import top"):
        _note_import(ast.parse(code).body[0], "pkg.sub.leaf", table)
    assert table["os"] == "os" and table["np"] == "numpy"
    assert table["sib"].startswith("pkg.sub.leaf") or table["sib"].endswith("sib")
    assert table["u"].endswith("util") and "core" in table["u"]


def test_counter_compare_helper():
    import ast

    from codereview.analyzers.prod_checks import _compares_counter

    def test(code):
        return ast.parse(code, mode="eval").body

    assert _compares_counter(test("tries > 3"), {"tries"})
    assert _compares_counter(test("MAX_TRIES <= tries"), {"tries"})
    assert not _compares_counter(test("tries > limit"), {"tries"})
    assert not _compares_counter(test("tries is True"), {"tries"})
    assert not _compares_counter(test("other > 3"), {"tries"})


def test_nested_shell_fallbacks_use_the_innermost_default():
    from codereview.analyzers.insecure_defaults import _config_findings

    text = ("JWT_SECRET: ${JWT_SECRET:-${APP_SECRET:-changeme}}\n"
            "OTHER: ${OTHER_SECRET:-${FALLBACK}}\n"
            "DEEP: ${A_SECRET:-${B_SECRET:-${C_SECRET:-changeme}}}\n")
    found = _config_findings("docker-compose.yml", text)
    lines = {f.line_start for f in found}
    assert 1 in lines and 2 not in lines                                     # 第 2 行只是改讀另一個變數


def test_file_checks_work_outside_a_report_check(tmp_path):
    import hashlib

    from codereview.reports import fixreport

    (tmp_path / "a.py").write_text("x = eval(y)\n", encoding="utf-8")
    scanned = {"a.py": hashlib.sha256(b"old").hexdigest(), "b.py": "x"}
    assert fixreport._FILE_MEMO.get() is None
    assert fixreport.file_state(tmp_path, "a.py", scanned) == "touched"
    assert fixreport.code_state(tmp_path, {"file_path": "a.py", "line_start": 1, "snippet": "x = eval(y)"}) == "same"
    assert fixreport.touched_elsewhere(tmp_path, "改了 a.py", scanned, "b.py") == ["a.py"]


def test_live_ui_hover_click_and_leave(monkeypatch):
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtWidgets import QApplication

    from codereview.desktop import uilive

    QApplication.instance() or QApplication([])
    live = object.__new__(uilive._Live)
    window, hover_box, item = object(), _Box(), _Box()
    live.cur, live.state = {"window": window}, {"hover": None}
    placed, said = [], []
    monkeypatch.setattr(live, "boxes_for", lambda w: (hover_box, None), raising=False)
    monkeypatch.setattr(live, "marked_at", lambda pos: item, raising=False)
    monkeypatch.setattr(live, "place", lambda box, it, label: placed.append(it), raising=False)
    monkeypatch.setattr(live, "refresh_chosen", lambda: None, raising=False)
    monkeypatch.setattr(uilive, "_label_of", lambda it: "按鈕")
    monkeypatch.setattr(uilive, "_say", lambda *a: said.append(a))

    class Event:
        def __init__(self, kind, button=Qt.MouseButton.NoButton):
            self.kind, self.btn = kind, button

        def type(self):
            return self.kind

        def position(self):
            return QPointF(1, 1)

        def button(self):
            return self.btn

    assert live.on_event(object(), Event(QEvent.Type.MouseMove)) is False       # 別的視窗:不管
    live.on_event(window, Event(QEvent.Type.MouseMove))
    live.on_event(window, Event(QEvent.Type.MouseMove))                         # 同一個:不重畫
    assert placed == [item] and live.state["hover"] is item
    live.on_event(window, Event(QEvent.Type.MouseButtonPress, Qt.MouseButton.LeftButton))
    assert said and said[0][0] == "CLICK"
    live.on_event(window, Event(QEvent.Type.Leave))
    assert live.state["hover"] is None and hover_box.props["visible"] is False


class _Box:
    def __init__(self):
        self.props = {}

    def setProperty(self, name, value):  # noqa: N802 - 和 Qt 的名稱一樣
        self.props[name] = value

    def property(self, name):
        return self.props.get(name, "mark")


def test_more_exports_explain_unwritable_files(store, tmp_path, monkeypatch):
    backend, root = _backend(store, tmp_path)
    locked = tmp_path / "out" / "test_locked.py"
    locked.mkdir(parents=True)
    monkeypatch.setattr(backend, "_ask_target", lambda *a, **k: str(locked))
    monkeypatch.setattr(backend, "trial_tests", lambda: "def test_x():\n    pass\n")
    backend.exportTrialTests()
    assert backend._notice.startswith("存不了 test_locked.py")
    backend._notice = ""
    monkeypatch.setattr(backend, "batch_report_text", lambda batch: "# 報告\n")
    backend.exportBatchReport("B1")
    assert backend._notice.startswith("存不了 test_locked.py")


def test_knowledge_file_that_is_broken_is_not_overwritten(store, tmp_path, monkeypatch):
    from codereview import knowledge

    backend, root = _backend(store, tmp_path)

    def broken(*a, **k):
        raise ValueError("知識庫檔案壞了")

    monkeypatch.setattr(knowledge, "save_user_methods", broken)
    assert backend.addKnowledgeMethod("檢查日誌", "找出把密碼寫進日誌的地方", "看 logger 的參數有沒有密碼", "") == "知識庫檔案壞了"
    monkeypatch.setattr(knowledge, "user_methods", lambda path: [{"id": "m1", "status": "candidate"}])
    backend.setKnowledgeStatus("m1", "adopted")
    assert backend._notice == "知識庫檔案壞了"


def test_ai_review_of_claims_is_dropped_when_the_report_changed(store, tmp_path):
    backend, root = _backend(store, tmp_path)
    old = {"open": True, "items": [], "aiBusy": True}
    backend._claim_target, backend._import_report = old, {"open": True, "items": []}
    backend._on_claims_reviewed([], 0.0)
    assert old["aiBusy"] is False and backend._notice.startswith("AI 複核完成時,回報已經換過或套用了")
