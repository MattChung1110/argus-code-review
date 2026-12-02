"""發布前檢驗(docs/release)找到並修好的問題。"""
from __future__ import annotations

import re
import time
import warnings
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_version_matches_the_package_metadata():
    import codereview

    import importlib.metadata as md

    # 版本號只寫在 __version__,pyproject 從那裡讀(dynamic);安裝後的套件資訊也是同一個版本
    assert 'dynamic = ["version"]' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert md.version("codereview") == codereview.__version__


def test_background_threads_are_waited_for_before_the_program_ends():
    """關程式時還在跑的背景執行緒:先請它停、等它結束,不能在還在跑的時候被收掉(Qt 會讓程式當掉)。"""
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import _RUNNING_THREADS, SafeThread, wait_for_threads

    QApplication.instance() or QApplication([])

    class Slow(SafeThread):
        def run(self):
            for _ in range(200):
                if self.isInterruptionRequested():
                    return
                time.sleep(0.01)

    thread = Slow()
    thread.start()
    assert thread in _RUNNING_THREADS
    assert wait_for_threads(3.0) is True and not thread.isRunning()


def test_missing_folder_is_a_clear_error_not_a_traceback(tmp_path, capsys):
    from codereview import cli

    assert cli.main(["scan", str(tmp_path / "nope"), "--db", str(tmp_path / "x.db")]) == 1
    assert "找不到要檢測的資料夾" in capsys.readouterr().err


def test_parsing_other_peoples_code_does_not_print_syntax_warnings():
    import ast

    import codereview  # noqa: F401 - 匯入時設定好過濾

    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("default")
        import importlib

        importlib.reload(codereview)
        ast.parse('x = "\\s"\n')
    assert not [w for w in caught if issubclass(w.category, SyntaxWarning)]


def test_ui_folder_can_be_pointed_to_with_an_environment_variable(tmp_path, monkeypatch):
    from codereview.desktop import app

    (tmp_path / "CodeReviewContent").mkdir()
    (tmp_path / "CodeReviewContent" / "App.qml").write_text("import QtQuick\nItem {}\n", encoding="utf-8")
    monkeypatch.setenv("CODEREVIEW_UI_DIR", str(tmp_path))
    assert app._find_ui() == tmp_path
    monkeypatch.delenv("CODEREVIEW_UI_DIR")
    assert (app._find_ui() / "CodeReviewContent" / "App.qml").is_file()


def test_clipboard_retry_messages_are_not_recorded(tmp_path):
    from PySide6.QtCore import QtMsgType

    from codereview import incidents

    incidents.clear()

    class Context:
        file = ""
        line = 0

    incidents._qt_handler(QtMsgType.QtWarningMsg, Context(), "Retrying to obtain clipboard.")
    assert incidents.read() == []


def test_release_notes_and_version_label():
    import codereview
    from codereview import release_notes

    builds = [b["build"] for b in release_notes.BUILDS]
    assert builds == list(range(1, len(builds) + 1))                      # 版次連號,新的在最後
    assert release_notes.CURRENT["version"] == codereview.__version__     # 目前的版次就是目前的版本
    assert all(b["title"] and b["items"] and re.fullmatch(r"\d{4}-\d{2}-\d{2}", b["date"]) for b in release_notes.BUILDS)


def test_system_map_is_read_from_argus_itself():
    from codereview.desktop import system_map

    shape = system_map.build()
    assert shape["total"] > 80 and shape["edges"]
    groups = {n["group"] for n in shape["nodes"]}
    assert {"desktop", "core", "analyzers", "ai", "storage"} <= groups
    assert max(n["layer"] for n in shape["nodes"]) >= 3


def test_system_map_never_shows_file_names(tmp_path):
    """發布版不附原始碼:架構圖的名稱、說明、代號都不能出現 Argus 自己的檔名或路徑;快照也一樣。"""
    import re

    from codereview.desktop import system_map

    shape = system_map.build()
    own = {p.stem for p in system_map.PACKAGE.rglob("*.py") if p.stem not in ("__init__",)}
    blob = " ".join(f'{n["path"]} {n["key"]} {n["name"]} {n["tip"]}' for n in shape["nodes"])
    assert not re.search(r"\w\.py\b|codereview[./]|desktop/|analyzers/", blob)
    words = set(re.findall(r"[A-Za-z_]\w+", blob))
    assert not {w for w in words if "_" in w} & own                     # 像 injection_checks 這種模組名稱也不能出現
    target = system_map.snapshot(tmp_path / "map.json")
    assert ".py" not in target.read_text(encoding="utf-8")


@pytest.mark.real_trust
def test_running_project_code_asks_for_trust_first(store, sample_project):
    """實測模式、測試頁、功能地圖的介面會執行專案的程式:還沒信任時先問,信任之後才做,而且記住。"""
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.openProject(str(sample_project))
    started = []
    assert backend.projectTrusted is False
    backend.startScan("dynamic")
    assert backend.trustRequest["kind"] == "scan" and backend._worker is None          # 沒有開始
    backend.declineTrust()
    assert backend.trustRequest == {} and backend._worker is None
    backend.startLiveUi("")
    assert backend.trustRequest["kind"] == "ui"
    backend._trust_retry = lambda: started.append("ui")
    backend.trustProject()
    assert started == ["ui"] and backend.projectTrusted is True and backend.trustRequest == {}
    assert store.project_settings(str(sample_project))["trusted"] is True
