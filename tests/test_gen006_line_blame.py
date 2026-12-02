"""第 6 代第 6 輪(突變):問題那一行最後是誰改的(git blame,實驗功能)。"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

PORCELAIN = """3f2a9c1d0e4b5a6978877665544332211aabbccd 12 12 1
author 王小明
author-mail <x@example.com>
author-time 1764460800
author-tz +0800
summary 修正登入檢查
filename app.py
\treturn eval(name)
"""


def test_line_blame_parses_porcelain():
    from codereview import gitinfo

    calls = []

    def runner(cmd, cwd):
        calls.append(cmd)
        return PORCELAIN

    blame = gitinfo.line_blame("root", "app.py", 12, runner)
    assert blame == {"author": "王小明", "date": "2025-11-30", "summary": "修正登入檢查", "commit": "3f2a9c1d"}
    assert "12,12" in calls[0] and calls[0][-2:] == ["--", "app.py"]


def test_line_blame_empty_cases():
    from codereview import gitinfo

    assert gitinfo.line_blame("root", "", 3, lambda c, w: PORCELAIN) == {}
    assert gitinfo.line_blame("root", "a.py", 0, lambda c, w: PORCELAIN) == {}
    assert gitinfo.line_blame("root", "a.py", 3, lambda c, w: None) == {}
    uncommitted = "0" * 40 + " 3 3 1\nauthor Not Committed Yet\n"
    assert gitinfo.line_blame("root", "a.py", 3, lambda c, w: uncommitted) == {}
    broken = PORCELAIN.replace("author-time 1764460800", "author-time soon")
    assert gitinfo.line_blame("root", "app.py", 12, lambda c, w: broken)["date"] == ""


@pytest.mark.skipif(shutil.which("git") is None, reason="沒有安裝 git")
def test_line_blame_on_a_real_repository(tmp_path):
    from codereview import gitinfo

    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")
    git("add", "a.py")
    git("-c", "user.name=Tester", "-c", "user.email=t@example.invalid", "commit", "-qm", "first")
    blame = gitinfo.line_blame(tmp_path, "a.py", 2)
    assert blame["author"] == "Tester" and blame["summary"] == "first" and len(blame["date"]) == 10
    assert gitinfo.line_blame(tmp_path, "missing.py", 1) == {}


def test_backend_line_blame(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    empty = {"author": "", "date": "", "summary": "", "commit": ""}
    assert backend.property("lineBlame") == empty
    assert backend._line_blame_view() == empty                 # 沒打開專案、沒選問題
    backend._project_path = "C:/proj"
    backend._selected = {"filePath": "app.py", "line": 4}
    backend._cache["lineBlame"] = ((str(Path("C:/proj")), "app.py", 4),
                                   {"author": "A", "date": "2026-01-01", "summary": "s", "commit": "c"})
    assert backend._line_blame_view()["author"] == "A"
    assert "lineBlame" in Backend.QUIET_BACKGROUND
