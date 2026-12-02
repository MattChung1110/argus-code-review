"""第 12 代第 5 輪:補測試(打包後 Argus.exe 當成 python 用:-m 模組、-c 程式、腳本、Ruff)。

不打包,直接呼叫同一個函式;sys.argv 與 sys.path 測完放回去。
"""
from __future__ import annotations

import sys

import pytest


@pytest.fixture
def restore_sys(monkeypatch):
    monkeypatch.setattr(sys, "argv", list(sys.argv))
    monkeypatch.setattr(sys, "path", list(sys.path))


def test_run_module_code_and_script(tmp_path, capsys, restore_sys, monkeypatch):
    from codereview.desktop import frozen_python

    (tmp_path / "hello_mod.py").write_text("import sys\nprint('module', sys.argv[1:])\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert frozen_python.run(["argus", "-I", "-X", "utf8", "-m", "hello_mod", "z"]) == 0
    assert "module ['z']" in capsys.readouterr().out
    assert frozen_python.run(["argus", "-c", "import sys; print('code', sys.argv[1:])", "x"]) == 0
    assert "code ['x']" in capsys.readouterr().out
    script = tmp_path / "s.py"
    script.write_text("import sys\nprint('script', sys.argv[1:])\nraise SystemExit(3)\n", encoding="utf-8")
    assert frozen_python.run(["argus", "-B", str(script), "y"]) == 3 and "script ['y']" in capsys.readouterr().out
    quits = tmp_path / "q.py"
    quits.write_text("raise SystemExit('bad')\n", encoding="utf-8")
    assert frozen_python.run(["argus", str(quits)]) == 1


def test_run_module_exit_codes(tmp_path, restore_sys, monkeypatch):
    from codereview.desktop import frozen_python

    (tmp_path / "exits_mod.py").write_text("raise SystemExit(None)\n", encoding="utf-8")
    (tmp_path / "exits_bad.py").write_text("raise SystemExit('x')\n", encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    assert frozen_python.run(["argus", "-m", "exits_mod"]) == 0
    assert frozen_python.run(["argus", "-m", "exits_bad"]) == 1


def test_bundled_ruff(tmp_path, restore_sys, monkeypatch, capfd):
    from codereview.desktop import frozen_python

    monkeypatch.setattr(frozen_python, "_bundled_ruff", lambda: None)
    assert frozen_python.run(["argus", "-m", "ruff", "check", "."]) == 2
    monkeypatch.setattr(frozen_python, "_bundled_ruff", lambda: sys.executable)     # 拿 python 假裝是 ruff
    code = frozen_python.run(["argus", "-m", "ruff", "-c", "import sys; print('fake ruff'); sys.exit(4)"])
    assert code == 4 and "fake ruff" in capfd.readouterr().out
