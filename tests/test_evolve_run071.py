"""第 71 輪:pre-commit 的設定、檢測台的「複製命令列」;複製出來的命令真的能跑。"""
from __future__ import annotations

import shlex
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_pre_commit_hook_runs_a_valid_command():
    import yaml

    from codereview import cli

    hooks = yaml.safe_load((ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8"))
    hook = next(h for h in hooks if h["id"] == "argus-changed")
    assert hook["language"] == "system" and hook["pass_filenames"] is False
    words = shlex.split(hook["entry"])
    assert words[0] == "codereview" and "--changed" in words and "--gate" in words
    args = cli._parser().parse_args(words[1:])                   # 命令列真的接受這些參數
    assert args.changed and args.gate and args.mode == "quick" and args.path == "."


def test_copy_scan_command_follows_mode_scope_and_language(store, tmp_path):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("x = 1\n", encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    backend.copyScanCommand("deep")
    command = QGuiApplication.clipboard().text()
    assert command == f'codereview scan "{backend._project_path}" --mode deep'
    assert "--gate" in backend.property("notice")
    backend.setScanScopeKind("changed")
    backend.setLanguage("en")
    backend.copyScanCommand("quick")
    command = QGuiApplication.clipboard().text()
    assert command.endswith("--mode quick --changed --lang en")
    words = shlex.split(command)
    assert words[:2] == ["codereview", "scan"] and Path(words[2]) == Path(backend._project_path)


def test_ui_and_mock_have_the_button():
    launch = (ROOT / "ui" / "CodeReviewContent" / "LaunchPage.qml").read_text(encoding="utf-8")
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "Backend.copyScanCommand(page.mode)" in launch and "function copyScanCommand(mode)" in mock
