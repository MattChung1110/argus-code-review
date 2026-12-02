"""發布補齊:維護功能(診斷包、備份還原、檢查新版本、AI 測試連線)、授權文字、打包後當成 python 用、導覽。"""
import json
import sqlite3
import zipfile
from contextlib import closing

import pytest

from codereview import legal
from codereview.desktop import frozen_python, maintenance


def test_diagnostics_never_contain_keys(tmp_path):
    key, token = "sk-ant-" + "diagnostics-test", "tok-" + "diagnostics-test"     # 執行時才組起來的假值
    out = maintenance.export_diagnostics(tmp_path / "d.zip", {"provider": "claude", "api_key": key,
                                                              "token_x": token, "language": "en"},
                                         [{"root_path": r"C:\secret\path\MyProj", "scans": 3}])
    with zipfile.ZipFile(out) as z:
        blob = b"".join(z.read(n) for n in z.namelist())
        settings = json.loads(z.read("settings.json"))
        projects = json.loads(z.read("projects.json"))
    assert key.encode() not in blob and token.encode() not in blob and "api_key" not in settings and "token_x" not in settings
    assert projects == [{"name": "MyProj", "scans": 3}]                 # 只有資料夾名稱,沒有完整路徑


def test_backup_and_restore_round_trip(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("CODEREVIEW_HOME", str(home))
    with closing(sqlite3.connect(home / "codereview.db")) as db, db:
        db.execute("CREATE TABLE t (v TEXT)")
        db.execute("CREATE TABLE projects (id INTEGER)")     # 還原時會確認是 Argus 的資料庫(有這兩張表)
        db.execute("CREATE TABLE scans (id INTEGER)")
        db.execute("INSERT INTO t VALUES ('before')")
    (home / "settings.json").write_text('{"language": "en"}', encoding="utf-8")
    (home / "keystore.bin").write_bytes(b"secret")
    archive = maintenance.backup(tmp_path / "b.zip")
    with zipfile.ZipFile(archive) as z:
        assert "codereview.db" in z.namelist() and "keystore.bin" not in z.namelist()
    with closing(sqlite3.connect(home / "codereview.db")) as db, db:      # 離開時要真的關掉:還原要換掉這個檔案
        db.execute("UPDATE t SET v = 'after' WHERE v = 'before'")
    maintenance.stage_restore(archive)
    note = maintenance.apply_pending_restore()
    assert "已從備份還原" in note
    with closing(sqlite3.connect(home / "codereview.db")) as db:
        assert db.execute("SELECT v FROM t").fetchone()[0] == "before"
    assert list(home.glob("codereview.before_restore_*.db"))             # 原本的資料另存一份
    assert maintenance.apply_pending_restore() == ""


def test_restore_rejects_other_zip(tmp_path):
    other = tmp_path / "x.zip"
    with zipfile.ZipFile(other, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(ValueError):
        maintenance.stage_restore(other)


def test_update_check_offline_and_unset():
    assert maintenance.check_update("", 19)["state"] == "error"                  # 空的網址讀 GitHub;離線不連
    assert maintenance.check_update("https://example.com/v.json", 19)["state"] == "error"   # 測試是離線模式


def test_ai_test_costs_nothing_offline():
    assert maintenance.test_ai("claude", "x", "")["ok"] is False                 # 離線:不連 Anthropic
    assert maintenance.test_ai("none", "", "")["ok"] is False


@pytest.mark.parametrize("language,needle", [("en", "MIT License"), ("zh_TW", "以 MIT 授權釋出"), ("zh_CN", "以 MIT 授权发布")])   # MIT 授權
def test_legal_texts_follow_language(language, needle):
    assert needle in legal.texts(language)["license"]


def test_third_party_lists_pyside():
    names = {row["name"].lower() for row in legal.third_party()}
    assert "pyside6" in names


@pytest.mark.parametrize("argv,expected", [
    (["Argus.exe"], False),
    (["Argus.exe", "-m", "ruff", "check"], True),
    (["Argus.exe", "-I", "-X", "utf8", "-B", "harness.py", "spec.json"], True),
    (["Argus.exe", "-c", "print(1)"], True),
    (["Argus.exe", "--argus-splash", "1"], False),
    (["Argus.exe", "--multiprocessing-fork"], False),
])
def test_frozen_python_detection(argv, expected):
    assert frozen_python.looks_like_python(argv) is expected


def test_frozen_python_runs_module_and_script(tmp_path, capsys):
    script = tmp_path / "s.py"
    script.write_text("import sys\nprint('ran', sys.argv[1:])\n", encoding="utf-8")
    assert frozen_python.run(["Argus.exe", "-I", "-B", str(script), "a"]) == 0
    assert "ran ['a']" in capsys.readouterr().out
    assert frozen_python.run(["Argus.exe", "-m", "json.tool", "--help"]) == 0


def test_tour_flag(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])   # 留住參照,測試期間都要有應用程式物件
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store

    monkeypatch.delenv("CODEREVIEW_NO_TOUR", raising=False)
    backend = Backend(Store(f"sqlite:///{(tmp_path / 't.db').as_posix()}"), settings=Settings(tmp_path / "s.json"))
    assert backend.tourDone is False                                      # 第一次使用:要看導覽
    backend.setTourDone(True)
    assert backend.tourDone is True
    backend.setTourDone(False)                                            # 設定裡按「重新看導覽」
    assert backend.tourDone is False
