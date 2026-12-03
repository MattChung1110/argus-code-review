"""第 38 代 R2-1:預設不檢測代理的工作資料夾(.claude/worktrees)、草稿(.work)、第三方套件(site-packages、plotdeps)
與巢狀的 git worktree;「原始碼未被修改」不看這些資料夾;每個走訪專案的地方用同一套範圍。"""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from codereview.discovery import (AGENT_REASON, SCRATCH_REASON, VENDORED_REASON, WORKTREE_REASON, Scope,
                                  discover_report, excluded_folders, outside_scope)

EXCLUDED = {".claude": AGENT_REASON, ".work": SCRATCH_REASON, "lib/site-packages": VENDORED_REASON,
            "plotdeps": VENDORED_REASON, "tools/other_checkout": WORKTREE_REASON}


def _write(root: Path, rel: str, body: str = "import os\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "proj"
    _write(root, "app.py", "def main():\n    return 1\n")
    _write(root, "lib/util.py", "def helper():\n    return 2\n")
    # 代理的 git worktree:整個專案的複本,裡面有 .git 檔
    _write(root, ".claude/worktrees/x/.git", "gitdir: ../../../.git/worktrees/x\n")
    _write(root, ".claude/worktrees/x/app.py", "def main():\n    return 1\n")
    _write(root, ".claude/worktrees/x/requirements.txt", "requests==2.0.0\n")
    _write(root, ".claude/worktrees/x/Dockerfile", "FROM python:3.12\n")
    _write(root, ".claude/hooks/hook.py")
    _write(root, ".work/scratch.py", "import subprocess\nsubprocess.call(input(), shell=True)\n")
    _write(root, ".work/package.json", "{}\n")
    _write(root, "lib/site-packages/requests/api.py")
    _write(root, "plotdeps/matplotlib/pyplot.py")
    _write(root, "plotdeps/package.json", "{}\n")
    # 別的地方的巢狀 worktree(或子模組)
    _write(root, "tools/other_checkout/.git", "gitdir: C:/elsewhere/.git/worktrees/o\n")
    _write(root, "tools/other_checkout/main.py")
    _write(root, "tools/other_checkout/id_rsa", "-----BEGIN OPENSSH PRIVATE KEY-----\n")
    return root


def test_default_excluded_folders_are_not_scanned_and_are_listed(project):
    found, skipped = discover_report(project)
    assert sorted(f.path for f in found) == ["app.py", "lib/util.py"]
    listed = {d["path"]: d["reason"] for d in excluded_folders(skipped)}
    assert listed == EXCLUDED
    # 資料夾不算「略過的檔案」,也不算「不在檢測範圍、改了要講」的檔案
    assert outside_scope(project, (), skipped) == {}


def test_project_root_that_is_itself_a_worktree_is_still_scanned(project):
    _write(project, ".git", "gitdir: C:/main/.git/worktrees/proj\n")     # 這個 Argus 自己的 worktree 就是這樣
    found, _skipped = discover_report(project)
    assert sorted(f.path for f in found) == ["app.py", "lib/util.py"]


def test_argus_toml_include_brings_a_folder_back(project):
    from codereview import project_file, project_options

    _write(project, ".argus.toml", '[scan]\ninclude = [".work", ".claude/worktrees/x"]\nexclude = ["lib"]\n')
    assert project_file.load(project)["include"] == [".work", ".claude/worktrees/x"]
    fields = project_options.project_fields(SimpleNamespace(project_settings=lambda root: {}), project)
    assert fields["excludes"] == ("lib", "!.work", "!.claude/worktrees/x")
    found, skipped = discover_report(project, fields["excludes"])
    # .work 整個加回來;.claude 只走到 worktrees/x,.claude/hooks 照樣不檢測;lib 被專案設定排除(連 site-packages)
    assert sorted(f.path for f in found) == [".claude/worktrees/x/Dockerfile", ".claude/worktrees/x/app.py",
                                             ".work/scratch.py", "app.py"]
    listed = {d["path"] for d in excluded_folders(skipped)}
    assert listed == {"plotdeps", "tools/other_checkout"}
    scope = Scope(fields["excludes"])
    assert not scope.path_excluded(project, ".claude/worktrees/x/app.py")
    assert scope.path_excluded(project, ".claude/hooks/hook.py") and scope.path_excluded(project, "lib/util.py")
    # 專案設定明寫排除的優先;版本控制的資料夾不能加回來
    assert "lib/util.py" not in {f.path for f in discover_report(project, ("lib", "!lib"))[0]}
    _write(project, ".git/hooks/x.py")
    assert not any(f.path.startswith(".git/") for f in discover_report(project, ("!.git",))[0])


def test_include_by_name_brings_back_nested_worktrees_and_site_packages(project):
    found = {f.path for f in discover_report(project, ("!site-packages", "!other_checkout"))[0]}
    assert {"lib/site-packages/requests/api.py", "tools/other_checkout/main.py"} <= found
    assert not any(p.startswith((".claude/", ".work/", "plotdeps/")) for p in found)


def _fake_runner(cmd, cwd):
    return "[]" if "ruff" in cmd else '{"results": []}'


def test_files_changed_in_excluded_folders_during_a_scan_do_not_flip_read_only(project, store):
    from codereview.scan import ScanOptions, run_scan

    touched = []

    def progress(stage):
        if stage != "探索檔案" and not touched:        # 檔案找好之後,代理在 worktree 裡改檔案、草稿被改寫
            touched.append(stage)
            _write(project, ".claude/worktrees/x/app.py", "def main():\n    return 2\n")
            _write(project, ".work/scratch.py", "print('changed')\n")
            _write(project, "plotdeps/matplotlib/pyplot.py", "x = 1\n")

    options = ScanOptions(behaviour=False, run_tests=False)
    result = run_scan(project, store, mode="quick", runner=_fake_runner, progress=progress, options=options)
    assert touched and result.changed_files == []
    assert not any(f.file_path.startswith((".claude/", ".work/", "plotdeps/", "lib/site-packages/", "tools/"))
                   for f in result.findings)

    # 對照:被檢測的檔案在檢測中被改了,照樣會被抓到
    touched.clear()

    def change_scanned(stage):
        if stage != "探索檔案" and not touched:
            touched.append(stage)
            _write(project, "app.py", "def main():\n    return 3\n")

    result = run_scan(project, store, mode="quick", runner=_fake_runner, progress=change_scanned, options=options)
    assert result.changed_files == ["app.py"]


def test_every_walker_uses_the_same_default_exclusions(project, tmp_path):
    from codereview.analyzers import credential_files, package_checks
    from codereview.analyzers.base import tree_state
    from codereview.graph import units
    from codereview.models import Finding, Severity
    from codereview.scan import _in_project

    _write(project, "requirements.txt", "flask==3.0.0\n")
    _write(project, "package.json", "{}\n")
    # 套件宣告:只有專案自己的
    assert {p.relative_to(project).as_posix() for p in package_checks.manifests(project)} == {"package.json"}
    # 憑證檔:巢狀 worktree 裡的金鑰不算這個專案的
    assert credential_files._candidates(project) == []
    # 架構圖的部署單位:複本裡的 Dockerfile、requirements.txt 不算
    assert {folder for folder, _kind in units._marker_folders(project)} == {""}
    # 工具輸出的快取指紋:複本改了不會變
    before = tree_state(project)
    _write(project, ".claude/worktrees/x/app.py", "def main():\n    return 9\n")
    _write(project, "tools/other_checkout/main.py", "y = 1\n")
    assert tree_state(project) == before
    _write(project, "app.py", "def main():\n    return 9\n")
    assert tree_state(project) != before
    # 外部工具報在複本裡的相依清單,不算這個專案的問題
    def finding(path):
        return Finding(rule_id="PKG", source="supply", category="security", severity=Severity.HIGH, title="t",
                       message="m", file_path=path, line_start=1, line_end=1)

    kept = _in_project([finding("requirements.txt"), finding(".claude/worktrees/x/requirements.txt")], {}, project)
    assert [f.file_path for f in kept] == ["requirements.txt"]


def test_outside_scope_walks_user_excluded_folders_but_not_default_ones(project):
    _write(project, "legacy/old.py")
    _write(project, ".claude/worktrees/x/legacy/old.py")       # 複本裡同名的資料夾:不算
    found, skipped = discover_report(project, ("legacy",))
    assert "legacy/old.py" not in {f.path for f in found}
    assert set(outside_scope(project, ("legacy",), skipped)) == {"legacy/old.py"}


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_preview_lists_the_default_excluded_folders(qt_app, project):
    from codereview.desktop.backend import PreviewWorker

    worker = PreviewWorker(str(project), ())
    got = {}
    worker.done.connect(lambda root, info: got.update(info))
    worker.run()
    assert got["files"] == 2 and got["skipped"] == 0
    assert {d["path"]: d["reason"] for d in got["excludedDirs"]} == EXCLUDED


def test_launch_checks_list_the_default_excluded_folders(monkeypatch):
    from codereview import memory
    from codereview.desktop import sentences
    from codereview.desktop.backend import Backend

    monkeypatch.setattr(memory, "status", lambda: {"available": 0})
    dirs = [{"path": p, "reason": r} for p, r in EXCLUDED.items()]
    fake = SimpleNamespace(_ai_launch_row=lambda: {"level": "ok", "text": "AI"}, _mode_plans=lambda: {},
                           _excludes=lambda: ["tests", "!.work"], _preview={"excludedDirs": dirs})
    texts = [row["text"] for row in Backend._launch_check_rows(fake, "quick")]
    assert "排除的資料夾 1 個:tests" in texts                       # 加回來的(!.work)不算排除
    row = next(t for t in texts if t.startswith("預設不檢測的資料夾"))
    assert row.startswith("預設不檢測的資料夾 5 個:.claude、.work、lib/site-packages、plotdeps…") and ".argus.toml" in row
    english = sentences.to_english(row, "SCAN")
    assert english.startswith("5 folder(s) skipped by default: .claude") and "include" in english
    # 預覽還沒好(或舊的預覽資料)時不列
    fake = SimpleNamespace(_ai_launch_row=lambda: {"level": "ok", "text": "AI"}, _mode_plans=lambda: {},
                           _excludes=lambda: [])
    assert not any(t.startswith("預設不檢測") for t in (r["text"] for r in Backend._launch_check_rows(fake, "quick")))
