"""第 9 代第 7 輪:補測試(命令列:植入測試與門檻、提問的錯誤、找不到資料夾、稽核紀錄)。"""
from __future__ import annotations

import json

import pytest

APP = ("import sqlite3\n\n\ndef find(db, name):\n    if not name:\n        return None\n"
       "    return db.execute('SELECT * FROM t WHERE n = ?', (name,))\n")


def _project(tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text(APP, encoding="utf-8")
    return root


def test_cli_seedtest_writes_json_and_applies_the_gate(tmp_path, capsys):
    from codereview import cli

    root, db, out = _project(tmp_path), tmp_path / "x.db", tmp_path / "seed.json"
    code = cli.main(["seedtest", str(root), "--json", str(out), "--db", str(db), "--per-operator", "1"])
    result = json.loads(out.read_text(encoding="utf-8"))
    assert code == 0 and result["total"]["planted"] >= 1 and "植入測試" in capsys.readouterr().out
    strict = cli.main(["seedtest", str(root), "--db", str(db), "--per-operator", "1", "--require", "1.01"])
    assert strict == cli.GATE_FAILED


def test_cli_rejects_missing_folders_and_bad_ask(tmp_path, capsys):
    from codereview import cli

    assert cli.main(["scan", str(tmp_path / "nope"), "--db", str(tmp_path / "x.db")]) == 1
    assert "找不到要檢測的資料夾" in capsys.readouterr().err
    root = _project(tmp_path)
    with pytest.raises(SystemExit):
        cli.main(["ask", str(root), "這是什麼", "--db", str(tmp_path / "x.db")])        # 還沒檢測過
    assert "還沒有檢測紀錄" in capsys.readouterr().err
    assert cli.main(["scan", str(root), "--db", str(tmp_path / "x.db"), "--out", str(tmp_path / "r.html")]) in (0, cli.GATE_FAILED)
    with pytest.raises(SystemExit):
        cli.main(["ask", str(root), "這是什麼", "--db", str(tmp_path / "x.db"), "--provider", "none"])
    assert "提問需要 AI" in capsys.readouterr().err
