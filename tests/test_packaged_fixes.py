"""0.2.0 安裝版的問題:啟動畫面的水晶不見、文字亂碼;檢測與按按鈕時一直閃出 cmd 視窗。"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_splash_finds_its_images_in_the_packaged_folder(monkeypatch, tmp_path):
    import importlib

    from codereview.desktop import splash

    assert splash.assets_ok()                                        # 從原始碼執行
    bundle = tmp_path / "_internal"
    (bundle / "ui" / "CodeReviewContent" / "images" / "splash").mkdir(parents=True)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    reloaded = importlib.reload(splash)
    try:
        assert reloaded.IMAGES == bundle / "ui" / "CodeReviewContent" / "images"   # 打包後:_internal 底下的 ui
    finally:
        monkeypatch.undo()
        importlib.reload(splash)


def test_splash_reads_its_text_as_utf8_whatever_the_system_encoding(tmp_path):
    echo = tmp_path / "echo.txt"
    code = ("import io, os, sys\n"
            "sys.stdin = io.TextIOWrapper(sys.stdin.buffer, encoding='cp950', errors='replace')\n"   # 繁中 Windows 的預設
            "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
            "from codereview.desktop import splash\n"
            "sys.exit(splash.serve('0.0'))\n")
    env = {**__import__("os").environ, "ARGUS_SPLASH_ECHO": str(echo), "PYTHONPATH": str(ROOT / "src"),
           "QT_QPA_PLATFORM": "offscreen"}
    process = subprocess.Popen([sys.executable, "-c", code], stdin=subprocess.PIPE, env=env)
    process.stdin.write("step|0.500|載入檢測引擎\nquit\n".encode("utf-8"))
    process.stdin.close()
    process.wait(timeout=60)
    assert "step|0.500|載入檢測引擎" in echo.read_text(encoding="utf-8")


def test_tools_open_no_console_window_when_argus_has_none(monkeypatch):
    from codereview.desktop import no_console

    seen = []
    original = subprocess.Popen.__init__
    monkeypatch.setattr(subprocess.Popen, "__init__", lambda self, *a, **k: seen.append(k.get("creationflags", 0)))
    monkeypatch.setattr(no_console, "_installed", False)
    monkeypatch.setattr(no_console.sys, "platform", "win32")
    monkeypatch.setattr(no_console, "has_console", lambda: False)
    monkeypatch.setattr(no_console.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(no_console.subprocess, "CREATE_NEW_CONSOLE", 0x10, raising=False)
    monkeypatch.setattr(no_console.subprocess, "DETACHED_PROCESS", 0x08, raising=False)
    monkeypatch.setattr(no_console.subprocess, "CREATE_NEW_PROCESS_GROUP", 0x200, raising=False)
    try:
        assert no_console.install() is True and no_console.active()
        subprocess.Popen.__init__(object(), ["git", "status"])
        subprocess.Popen.__init__(object(), ["tool"], creationflags=0x200)             # 自己的行程群組:照樣加上不開視窗
        subprocess.Popen.__init__(object(), ["cmd"], creationflags=0x10)               # 明確要新視窗:不動
        assert seen == [0x08000000, 0x08000200, 0x10]
        assert no_console.install() is False                                          # 只裝一次
    finally:
        subprocess.Popen.__init__ = original


def test_nothing_changes_when_argus_has_a_console(monkeypatch):
    from codereview.desktop import no_console

    monkeypatch.setattr(no_console, "_installed", False)
    monkeypatch.setattr(no_console, "has_console", lambda: True)
    original = subprocess.Popen.__init__
    assert no_console.install() is False and subprocess.Popen.__init__ is original    # 在終端機用命令列:工具的輸出照常


def test_app_installs_it_first_and_the_package_is_a_window_program():
    app = (ROOT / "src" / "codereview" / "desktop" / "app.py").read_text(encoding="utf-8")
    main = app[app.index("def main() -> None:"):]
    assert main.index("no_console.install()") < main.index("frozen_python")          # 被當成 python 呼叫的子行程也一樣
    spec = (ROOT / "packaging" / "argus.spec").read_text(encoding="utf-8")
    assert "console=False" in spec


@pytest.mark.skipif(sys.platform != "win32", reason="只有 Windows 會開 cmd 視窗")
def test_smoke_checks_the_packaged_only_problems():
    smoke = (ROOT / "src" / "codereview" / "desktop" / "smoke.py").read_text(encoding="utf-8")
    for check in ("splashAssets", "splashText", "noConsoleWindows"):
        assert check in smoke


def test_3d_card_and_group_labels_follow_the_interface_language(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend._rows = [{"file_path": "a.py", "verified": True, "mark": "", "severity": "medium", "line_start": 3,
                      "fingerprint": "f1", "title": "型別錯誤:\"type[Qt]\" has no attribute \"X\""}]
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    assert backend.fileIssues("a.py")[0]["title"].startswith("Type error:")      # 以前網狀圖的卡片顯示中文原句
    graph = (ROOT / "ui" / "CodeReviewContent" / "NeuroGraph.qml").read_text(encoding="utf-8")
    assert 'graph.layoutMode === "structure" ? tag.modelData.label : Constants.tx(tag.modelData.label)' in graph
    assert "width: Math.max(30, implicitWidth)" in graph                           # 英文的 Medium 不會壓到標題
    english = __import__("json").loads((ROOT / "ui" / "i18n" / "backend_en.json").read_text(encoding="utf-8"))
    for label in ("高", "中", "低", "沒有問題"):
        assert label in english, label
