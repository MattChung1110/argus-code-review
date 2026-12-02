"""第 16 代:git 不執行專案指定的程式、快速檢查也跑用到改過模組的測試。"""
from __future__ import annotations

import shutil
import subprocess
import sys

import pytest


def test_every_git_command_turns_off_project_programs():
    from codereview import gitinfo

    seen = []

    def runner(cmd, cwd):
        seen.append(cmd)
        return "true" if "rev-parse" in cmd and "--is-inside-work-tree" in cmd else ""

    gitinfo.read_history("r", runner)
    gitinfo.line_blame("r", "a.py", 3, runner)
    gitinfo.file_history("r", "a.py", 2, runner)
    assert len(seen) >= 5
    for cmd in seen:
        assert cmd[:len(gitinfo.SAFE_GIT)] == gitinfo.SAFE_GIT, cmd
        assert "core.fsmonitor=false" in cmd and "--no-pager" in cmd


@pytest.mark.skipif(shutil.which("git") is None, reason="沒有安裝 git")
def test_project_fsmonitor_is_not_run(tmp_path):
    from codereview import gitinfo

    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "a.py").write_text("x = 1\n", encoding="utf-8")
    git("add", "a.py")
    git("-c", "user.name=T", "-c", "user.email=t@example.invalid", "commit", "-qm", "first")
    marker = tmp_path / "ran.txt"
    hook = tmp_path / "hook.py"
    hook.write_text(f"open({str(marker)!r}, 'w').write('x')\n", encoding="utf-8")
    git("config", "core.fsmonitor", f'"{sys.executable}" "{hook}"')       # 專案自己設定的「執行一個指令」
    assert gitinfo.read_history(tmp_path)["available"] is True
    assert gitinfo.line_blame(tmp_path, "a.py", 1)["author"] == "T"
    assert gitinfo.file_history(tmp_path, "a.py")[0]["summary"] == "first"
    assert not marker.exists()


def test_quick_check_finds_tests_that_use_changed_modules():
    import importlib.util
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("quick_check_g16", root / "scripts" / "evolve" / "quick_check.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    found = module._tests_using(["codereview.ai.extras", "codereview.scan"])
    assert "tests/test_analysis_extras.py" in found and "tests/test_evolve_run042.py" in found   # 第 15 代壞掉沒被跑到的
    # 第 14 輪:不設上限,用到 scan 的測試全部都要跑(之前只取前幾個,其他壞掉的測試會漏掉)
    assert module._tests_using([]) == [] and len(module._tests_using(["codereview.scan"])) > 3
    assert all(m == "codereview" or m.startswith("codereview.") for m in module._changed_modules())   # 改了套件本身的 __init__.py 時是 codereview


def test_export_button_tooltip_knows_the_first_batch(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    for i in range(4):
        (root / f"m{i}.py").write_text(f"def f{i}(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    info = backend.exportBatches
    assert info["firstFiles"] >= 1 and info["firstWorst"] in ("嚴重", "高", "中", "低")
    backend.setBatchLimit(1)
    assert backend.exportBatches["firstFiles"] == 1


def test_export_dialogs_remember_the_last_folder(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    backend = Backend(store)
    backend._project_path = str(root)
    store.add_project(str(root))
    assert backend._export_folder().name == "Documents"
    out = tmp_path / "exports"
    out.mkdir()
    asked = []

    def save(_parent, _title, default, pattern):
        asked.append(default)
        return str(out / "x.md"), pattern

    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(save))
    assert backend._ask_target("t", "md", "Markdown (*.md)") == str(out / "x.md")
    assert backend._export_folder() == out
    backend._ask_target("t", "md", "Markdown (*.md)")
    assert asked[-1].startswith(str(out))                                  # 第二次從上次的資料夾開始
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a: (str(root / "in.md"), "")))
    backend._ask_target("t", "md", "Markdown (*.md)")
    assert backend._export_folder() == out                                 # 專案裡面不記
    out.rmdir() if not any(out.iterdir()) else None
    store.set_project_settings(str(root), export_folder=str(tmp_path / "gone"))
    assert backend._export_folder().name == "Documents"                    # 資料夾不在了:回到文件


def test_worksheet_suggests_a_branch_and_commit_messages():
    from codereview.reports import fixreport

    rows = [{"fingerprint": str(i), "severity": "high", "file_path": "a.py", "line_start": i, "verified": True, "mark": ""}
            for i in range(1, 4)]
    text = fixreport.git_section("ARGUS-R3-202611301200-ab12cd", rows, 3)
    assert "git switch -c argus/fix-r3-ab12cd" in text and "fix(ARGUS-R3-202611301200-ab12cd/T001)" in text
    assert "T001, T002, T003" in text and "…" not in text


def test_worksheet_always_has_the_git_section(store, tmp_path):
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
    rows = backend._exportable(backend._plan_rows())
    assert "git switch -c argus/fix-r1-abc" in backend.fix_plan_text(1, rows, "ARGUS-R1-x-abc")   # 第 25 代轉正
    assert "建議的分支與提交" not in backend.fix_plan_text(1, rows, "")                           # 沒有批次編號時不寫


def test_reports_of_an_older_round_are_still_flagged(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    for i in range(3):
        (root / f"m{i}.py").write_text(f"def f{i}(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    first = tmp_path / "r1.md"
    backend.write_fix_plan(str(first), backend._exportable(backend._plan_rows()), round_no=1)
    later = tmp_path / "r2.md"
    backend.write_fix_plan(str(later), backend._exportable(backend._plan_rows()), round_no=2)
    old_template = first.with_name(first.stem + "_回報範本.md")
    report = backend.load_fix_report(str(old_template))
    assert any("不是最新一批" in p for p in report["problems"])              # 舊的一輪:照樣提醒
    new_template = later.with_name(later.stem + "_回報範本.md")
    assert not any("不是最新一批" in p for p in backend.load_fix_report(str(new_template))["problems"])


def test_code_history_waits_until_the_selection_settles(store, monkeypatch):
    import time

    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from codereview import gitinfo
    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    calls = []
    monkeypatch.setattr(gitinfo, "line_blame", lambda root, path, line: calls.append((path, line)) or {"author": "A"})
    backend = Backend(store)
    backend._project_path = "C:/proj"
    for line in range(1, 6):                                                # 用方向鍵快速往下:每一列只看一下
        backend._selected = {"filePath": "a.py", "line": line}
        assert backend._line_blame_view()["author"] == ""
    time.sleep(backend.HISTORY_SETTLE + 0.05)
    deadline = time.monotonic() + 10
    while backend._line_blame_view()["author"] != "A" and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.02)
    assert calls == [("a.py", 5)]                                           # 只查停下來的那一列
