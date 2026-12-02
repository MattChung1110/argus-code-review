"""按模組檢測、略過沒問題的檔案、每一次檢測的紀錄、失敗的細節、記憶體的安全值、AI 建議模組。"""
from __future__ import annotations

import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from codereview import memory, modules
from codereview.ai import extras
from codereview.ai.providers import FakeProvider
from codereview.scan import ScanOptions, rules_signature, run_scan

FAST = dict(behaviour=False, run_tests=False)


def _write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(body), encoding="utf-8")


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    _write(root, "core/__init__.py", "")
    _write(root, "core/util.py", '''
        def run(cmd):
            return eval(cmd)
    ''')
    _write(root, "api/__init__.py", "")
    _write(root, "api/views.py", '''
        from core.util import run


        def handle(text):
            return run(text)
    ''')
    _write(root, "tools/__init__.py", "")
    _write(root, "tools/clean.py", '''
        def add(a, b):
            return a + b
    ''')
    _write(root, "tools/risky.py", '''
        import pickle


        def load(blob):
            return pickle.loads(blob)
    ''')
    return root


def _open(result):
    return {(f.file_path, f.rule_id) for f in result.findings}


def test_module_scan_keeps_everything_outside_the_scope(project, store):
    full = run_scan(project, store, "quick", options=ScanOptions(**FAST))
    assert any(f.file_path == "core/util.py" for f in full.findings)
    scoped = run_scan(project, store, "quick", options=ScanOptions(scope_paths=("tools/risky.py", "tools/clean.py"), **FAST))
    # 範圍外的問題沿用,沒有一個被當成已修好
    assert scoped.diff.fixed == []
    assert _open(scoped) == _open(full)
    assert scoped.extra["scope"]["kind"] == "modules" and scoped.extra["scope"]["targets"] == 2
    assert scoped.extra["rulesSignature"] == rules_signature("quick")


def test_module_scan_finds_new_problems_inside_and_warns_about_changes_outside(project, store):
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "tools/clean.py", '''
        import subprocess


        def add(a, b):
            return subprocess.call(a, shell=True)
    ''')
    _write(project, "core/util.py", '''
        def run(cmd):
            return eval(cmd)


        def again(cmd):
            return exec(cmd)
    ''')
    scoped = run_scan(project, store, "quick", options=ScanOptions(scope_paths=("tools/clean.py",), **FAST))
    assert any(f.file_path == "tools/clean.py" for f in scoped.diff.new)
    assert not any(f.file_path == "core/util.py" for f in scoped.diff.new)         # 範圍外的這次沒檢查
    assert scoped.diff.fixed == []
    texts = " ".join(r["text"] for r in scoped.gate["reasons"])
    assert "不在這次的範圍" in texts and "core/util.py" in texts
    assert scoped.gate["result"] != "pass"


def test_module_scan_without_a_previous_scan_falls_back_to_the_whole_project(project, store):
    result = run_scan(project, store, "quick", options=ScanOptions(scope_paths=("tools/clean.py",), **FAST))
    assert result.extra["scope"]["kind"] == "full"
    assert any(f.file_path == "core/util.py" for f in result.findings)


def test_skip_clean_skips_only_files_that_are_clean_and_unchanged(project, store):
    first = run_scan(project, store, "quick", options=ScanOptions(**FAST))
    again = run_scan(project, store, "quick", options=ScanOptions(skip_clean=True, **FAST))
    skipped = set(again.extra["scope"]["skippedList"])
    with_problems = {f.file_path for f in first.findings}
    every = {p.relative_to(project).as_posix() for p in project.rglob("*.py")}
    assert skipped == every - with_problems                 # 沒有問題、沒改過的才略過
    assert "core/util.py" not in skipped and "tools/clean.py" not in skipped   # 有還沒處理的問題(含沒人用的函式)
    assert _open(again) == _open(first) and again.diff.fixed == []


def test_skip_clean_rechecks_a_clean_file_whose_import_changed(project, store):
    _write(project, "api/views.py", '''
        from core.util import run


        def handle(text):
            return text
    ''')
    _write(project, "core/util.py", '''
        def run(cmd):
            return cmd
    ''')
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "core/util.py", '''
        def run(cmd):
            return cmd.strip()
    ''')
    again = run_scan(project, store, "quick", options=ScanOptions(skip_clean=True, **FAST))
    skipped = set(again.extra["scope"]["skippedList"])
    assert "core/util.py" not in skipped and "api/views.py" not in skipped      # 改過的,以及匯入它的
    assert "tools/__init__.py" in skipped


def test_skip_clean_is_refused_when_the_rules_changed(project, store, monkeypatch):
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    monkeypatch.setattr("codereview.scan.rules_signature", lambda mode: "different")
    again = run_scan(project, store, "quick", options=ScanOptions(skip_clean=True, **FAST))
    assert again.extra["scope"]["skippedClean"] == 0
    assert any("規則" in n for n in again.extra["scope"]["notes"])


def test_module_overview_priority_and_related_modules(project, store):
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    sid = store.latest_scan_id(project)
    info = store.scan_info(sid)
    links = modules.file_links(info["graph"])
    assert ("api/views.py", "core/util.py") in links
    rows = [{"file_path": f["file_path"], "severity": f["severity"]} for f in store.findings_of(sid)]
    files = [{"path": f["path"], "loc": f["loc"]} for f in store.files_of(sid)]
    overview = modules.build(files, links, rows, changed={"api/views.py"}, added=set())
    keys = [m["key"] for m in overview]
    assert set(keys) == {"core", "api", "tools"}
    api = next(m for m in overview if m["key"] == "api")
    assert api["dependsOn"] == ["core"] and "改過" in api["why"]
    assert modules.related({"api"}, overview) == {"api", "core"}
    assert modules.related({"tools"}, overview) == {"tools"}
    assert modules.files_in({"tools"}, overview) == ["tools/__init__.py", "tools/clean.py", "tools/risky.py"]
    assert modules.module_of("main.py") == modules.ROOT_MODULE


def test_ai_module_ranking_sends_only_stats_and_drops_unknown_names():
    sent = []

    def handler(user):
        sent.append(user)
        return {"ranking": [{"module": "api", "reason": "改過的檔案最多"}, {"module": "nope", "reason": "x"},
                            {"module": "api", "reason": "重複"}, {"module": "core", "reason": "被依賴"}]}

    overview = modules.build([{"path": "api/a.py", "loc": 5}, {"path": "core/b.py", "loc": 3}],
                             [("api/a.py", "core/b.py")], [], {"api/a.py"}, set())
    ranking, _ = extras.rank_modules(FakeProvider(handler), overview)
    assert [r["module"] for r in ranking] == ["api", "core"]
    assert "def " not in sent[0] and "api" in sent[0]


def test_run_records_cover_every_outcome(project, store):
    run_id = store.start_run(project, mode="quick", scope="modules", modules=["tools"], files=3, skip_clean=True)
    store.finish_run(run_id, "succeeded", scan_id=None)
    failed = store.start_run(project, mode="standard")
    store.finish_run(failed, "failed", error="ValueError: x", detail="Traceback...", stage="規則引擎檢測")
    store.start_run(project, mode="deep")                      # 程式被關掉:沒有結束
    assert store.close_interrupted_runs() == 1
    runs = store.runs_of(project)
    assert [r["outcome"] for r in runs] == ["interrupted", "failed", "succeeded"]
    assert runs[2]["modules"] == ["tools"] and runs[2]["scope"] == "modules" and runs[2]["skip_clean"]
    assert runs[1]["stage"] == "規則引擎檢測" and "Traceback" in runs[1]["detail"]


def test_failure_detail_keeps_stage_item_and_traceback():
    from codereview.desktop.scan_process import failure_detail

    try:
        raise ValueError("壞掉了")
    except ValueError as exc:
        detail = failure_detail(exc, "資料流與資料庫分析", "app/db.py")
    assert detail["stage"] == "資料流與資料庫分析" and detail["item"] == "app/db.py"
    assert "ValueError: 壞掉了" in detail["message"] and "raise ValueError" in detail["traceback"]
    low = failure_detail(memory.MemoryLow(1 * memory.GB, 3 * memory.GB, 2 * memory.GB), "x", "")
    assert "記憶體不足" in low["message"] and "按模組" in low["message"]


def test_memory_reserve_and_graceful_stop(monkeypatch):
    assert memory.reserve_bytes(16 * memory.GB) == int(16 * memory.GB * 0.2)
    assert memory.reserve_bytes(4 * memory.GB) == memory.RESERVE_MIN
    assert memory.reserve_bytes(2 * memory.GB) == memory.GB                     # 不超過總量的一半
    fake = {"total": 16 * memory.GB, "available": 2 * memory.GB, "used": memory.GB, "reserve": 3 * memory.GB}
    monkeypatch.setattr(memory, "status", lambda: dict(fake))
    memory._last.update(at=0.0, low=False)
    memory.check()                                     # 低於保留值但還沒到一半:不停,只是少跑幾個
    assert memory.low() and memory.safe_workers(8, 300 * memory.MB) == 1
    fake["available"] = 1 * memory.GB                  # 低於保留值的一半:乾淨地停下來
    memory._last.update(at=0.0, low=False)
    with pytest.raises(memory.MemoryLow):
        memory.check()
    fake["available"] = 8 * memory.GB
    memory._last.update(at=0.0, low=False)
    memory.check()
    assert memory.safe_workers(8, memory.GB) == 5


@pytest.mark.skipif(sys.platform != "win32", reason="工作物件只有 Windows 有")
def test_job_object_caps_the_whole_process_tree(tmp_path):
    script = tmp_path / "hog.py"
    script.write_text(textwrap.dedent('''
        import sys
        from codereview import memory
        assert memory.limit_process_tree(300 * memory.MB)
        try:
            blob = bytearray(600 * memory.MB)
            print("allocated")
        except MemoryError:
            print("refused")
    '''), encoding="utf-8")
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60,
                         cwd=str(Path(__file__).resolve().parents[1]), check=False)
    assert "refused" in out.stdout, out.stdout + out.stderr


def test_plan_scope_reports_its_reasons(project, store):
    """只檢查一部分時,紀錄要寫出這次檢查了幾個檔案,以及其他的為什麼沿用上一次。"""
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    result = run_scan(project, store, "quick", options=ScanOptions(scope_paths=("core/util.py",), **FAST))
    scope = result.extra["scope"]
    assert scope["kind"] != "full" and scope["targets"] == 1
    assert scope["notes"] and any("沿用" in note or "範圍" in note for note in scope["notes"]), scope["notes"]


def test_src_layout_imports_are_linked_in_the_module_graph():
    from codereview.graph.architecture import build_module_graph
    from codereview.parsing.python_parser import parse_python

    parsed = [parse_python("src/pkg/__init__.py", ""),
              parse_python("src/pkg/a.py", "from pkg import b\nimport pkg.c\n"),
              parse_python("src/pkg/b.py", "x = 1\n"),
              parse_python("src/pkg/c.py", "y = 2\n")]
    graph = build_module_graph(parsed)
    assert graph.has_edge("src.pkg.a", "src.pkg.b") and graph.has_edge("src.pkg.a", "src.pkg.c")


def test_architecture_diagram_is_capped_for_huge_projects():
    from codereview.desktop import insights

    nodes = [{"data": {"id": f"m{i}", "label": f"m{i}", "path": f"p/m{i}.py", "risk": 0.0}} for i in range(1000)]
    edges = [{"data": {"source": f"m{i}", "target": f"m{i + 1}", "weight": 1}} for i in range(999)]
    out = insights.layout_graph({"nodes": nodes, "edges": edges}, [], [])
    assert len(out["nodes"]) == insights.MAX_DIAGRAM_NODES and out["total"] == 1000 and out["hidden"] == 600
    assert all(e["source"] < len(out["nodes"]) and e["target"] < len(out["nodes"]) for e in out["edges"])


def test_scope_view_does_not_recompute_module_overview_on_every_read(store, project, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    _app = QApplication.instance() or QApplication([])   # 背景算好的結果要靠事件迴圈送回來;留住參照,不能被回收

    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    backend = Backend(store)
    backend._project_path = str(project)
    calls = []
    real = modules.build
    monkeypatch.setattr(modules, "build", lambda *a, **k: calls.append(1) or real(*a, **k))
    for _ in range(5):
        backend._scope_view()
    assert calls == []                              # 全專案時不算模組統計
    backend.setScanScopeKind("modules")
    import time

    from PySide6.QtCore import QCoreApplication

    for _ in range(5):
        backend._scope_view()
        backend._module_rows()
    def settle():                                   # 畫圖用的統計在背景算(大型專案不擋畫面);重讀匯入算好後會再算一次
        end = time.monotonic() + 20
        while time.monotonic() < end:
            backend._scope_view()
            backend._module_rows()
            QCoreApplication.processEvents()
            if not backend._bg_workers:
                break
            time.sleep(0.01)

    settle()
    settle()
    assert not backend._bg_workers                   # 背景工作都做完了,後面的斷言才不會和它搶
    assert 1 <= len(calls) <= 2                     # 第一次算;舊檢測的匯入在背景重讀好之後再算一次
    calls.clear()
    for _ in range(5):
        backend._scope_view()
        backend._module_rows()
        backend._overview()
    assert calls == []                              # 之後每次讀都不重算
    assert backend._module_rows()                   # 算好之後畫面拿得到


def test_keep_related_modules_are_not_skipped(project, store):
    run_scan(project, store, "quick", options=ScanOptions(**FAST))
    _write(project, "core/util.py", '''
        def run(cmd):
            return eval(cmd)


        def more():
            return 1
    ''')
    kept = run_scan(project, store, "quick", options=ScanOptions(skip_clean=True, **FAST))
    skipped = set(kept.extra["scope"]["skippedList"])
    assert "core/__init__.py" not in skipped and "api/__init__.py" not in skipped     # 改過的模組與匯入它的模組
    assert "tools/__init__.py" in skipped                                             # 不相關的照樣略過
    loose = run_scan(project, store, "quick", options=ScanOptions(skip_clean=True, keep_related=False, **FAST))
    assert "core/__init__.py" in set(loose.extra["scope"]["skippedList"])


def test_module_map_layout_has_positions_for_every_module():
    overview = modules.build([{"path": f"m{i}/a.py", "loc": 1} for i in range(6)],
                             [("m0/a.py", "m1/a.py"), ("m1/a.py", "m2/a.py")], [], set(), set())
    shape = modules.layout(overview)
    assert len(shape["nodes"]) == 6 and shape["hidden"] == 0
    assert all(0 <= n["x"] <= 1 and 0 <= n["y"] <= 1 and type(n["x"]) is float for n in shape["nodes"])
    assert len(shape["edges"]) == 2


def test_trial_issue_index_matches_the_plain_scan():
    from codereview.trial import cases

    rows = [{"file_path": "a.py", "verified": True, "mark": "", "symbol": "a.f", "line_start": 3},
            {"file_path": "a.py", "verified": True, "mark": "false_positive", "symbol": "a.f", "line_start": 4},
            {"file_path": "b.py", "verified": True, "mark": "", "symbol": "b.g", "line_start": 9}]
    function = {"path": "a.py", "symbol": "a.f", "line": 1, "endLine": 5}
    assert cases.issues_of(function, rows) == cases.issues_of(function, cases.open_by_file(rows)) == [rows[0]]


def test_backup_folders_are_skipped_and_reported(tmp_path):
    from codereview.discovery import discover_report, is_backup_dir

    root = tmp_path / "p"
    _write(root, "app/main.py", "x = 1\n")
    _write(root, ".ui_backups/ui-1/app/main.py", "x = 1\n")
    _write(root, "backup_2024/main.py", "x = 1\n")
    _write(root, "src_old/main.py", "x = 1\n")
    found, skipped = discover_report(root)
    assert [f.path for f in found] == ["app/main.py"]
    assert {s["path"] for s in skipped} >= {".ui_backups", "backup_2024", "src_old"}
    assert not is_backup_dir("backend") and not is_backup_dir("app")


def test_memory_stops_only_when_argus_itself_is_big_or_the_system_is_critical(monkeypatch):
    fake = {"total": 16 * memory.GB, "available": int(1.4 * memory.GB), "used": int(0.6 * memory.GB), "reserve": int(3.2 * memory.GB)}
    monkeypatch.setattr(memory, "status", lambda: dict(fake))
    memory._last.update(at=0.0, low=False)
    memory.check()                                   # 記憶體是別的程式吃掉的:降級繼續,不停
    fake["used"] = int(1.5 * memory.GB)
    memory._last.update(at=0.0, low=False)
    with pytest.raises(memory.MemoryLow):            # Argus 自己吃掉很多:停
        memory.check()
    fake.update(used=int(0.2 * memory.GB), available=300 * memory.MB)
    memory._last.update(at=0.0, low=False)
    with pytest.raises(memory.MemoryLow):            # 系統真的快沒有了:不管是誰都停
        memory.check()


@pytest.mark.skipif(sys.platform != "win32", reason="工作物件只有 Windows 有")
def test_children_end_when_the_main_program_is_killed(tmp_path):
    import psutil

    script = tmp_path / "parent.py"
    script.write_text(textwrap.dedent('''
        import os, subprocess, sys, time
        from codereview import memory
        assert memory.end_children_with_me()
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        print(child.pid, flush=True)
        time.sleep(0.5)
        os._exit(0)                                   # 像工作管理員直接結束:沒有任何收尾
    '''), encoding="utf-8")
    out = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60,
                         cwd=str(Path(__file__).resolve().parents[1]), check=False)
    pid = int(out.stdout.split()[0])
    import time

    deadline = time.monotonic() + 5
    while psutil.pid_exists(pid) and time.monotonic() < deadline:
        time.sleep(0.1)
    alive = psutil.pid_exists(pid) and psutil.Process(pid).status() != psutil.STATUS_ZOMBIE
    assert not alive, "主程式結束了,子行程還留著"
