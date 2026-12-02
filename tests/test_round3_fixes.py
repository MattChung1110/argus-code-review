"""修改包第 3 輪(ARGUS-R3-202611250021-b9a0a0)修掉的問題。測試名稱裡的編號是第 3 輪的任務編號。"""
from __future__ import annotations

from pathlib import Path

import pytest

from codereview.analyzers import change_checks, more_checks
from codereview.trial import runner, testdb


def test_t141_ellipsis_is_one_token():
    assert change_checks._tokens("...") == ["..."]
    assert change_checks._tokens("a.b") == ["a", ".", "b"]


def test_t143_only_real_raise_statements_count_as_swallowed():
    def kinds(old, new):
        return [c["kind"] for c in change_checks.risky_changes(old, new)]
    keep = "def f(x):\n    y = 1\n    return y\n"
    assert "swallowed" in kinds("def f(x):\n    y = 1\n    raise ValueError(x)\n    return y\n", keep)
    assert "swallowed" not in kinds("def f(x):\n    y = 1\n    raised = True\n    return y\n", keep)
    assert "swallowed" not in kinds("def f(x):\n    y = 1\n    raise_error(x)\n    return y\n", keep)


def test_t159_copyleft_matches_versioned_names():
    for text in ("GNU General Public License v3 (GPLv3)", "LGPLv2+", "GPL-3.0", "AGPL", "GPL"):
        assert more_checks.COPYLEFT.search(text), text
    for text in ("MIT", "Apache-2.0", "BSD", "GPLike"):
        assert not more_checks.COPYLEFT.search(text), text


def test_t243_sbom_project_name_for_relative_root(tmp_path, monkeypatch):
    from codereview.reports import sbom

    monkeypatch.chdir(tmp_path)
    component = sbom.build(Path("."))["metadata"]["component"]
    assert component["name"] == tmp_path.name and component["bom-ref"] == f"project:{tmp_path.name}"


def test_t113_column_names_match_whole_words():
    def value(name, kind="text"):
        return testdb._value("t", {"name": name, "type": kind}, 0)
    for name in ("message", "image", "language", "country", "account", "feedback"):
        assert isinstance(value(name), str), name
    assert str(value("phone_number")).startswith("09") and str(value("generated_at")).startswith("2026")
    assert isinstance(value("age", "integer"), int) and isinstance(value("item_count"), int) and isinstance(value("unit_price"), (int, float))


@pytest.fixture()
def box(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "db.py").write_text(
        "import os\n\n"
        "def rows(conn):\n"
        "    cur = conn.cursor()\n"
        "    cur.arraysize = 7\n"
        "    return cur.arraysize\n\n"
        "def ask():\n"
        "    return input('name? ')\n\n"
        "def touch():\n"
        "    with open(os.fsencode('note.txt'), 'w') as handle:\n"
        "        handle.write('x')\n"
        "    return os.path.exists('note.txt')\n", encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    yield sandbox
    runner.remove_sandbox(sandbox)


TABLE = {"tables": [{"name": "t", "columns": [{"name": "a", "type": "INTEGER"}], "rows": []}]}


def test_t254_cursor_settings_reach_the_real_cursor(box):
    result = runner.run_case(box, "db", "rows", {"args": {"conn": "@db"}, "db": TABLE})
    assert result["status"] == "pass" and result["returned"] == "7", result["exception"]


def test_t259_null_request_does_not_break_input(box):
    result = runner.run_case(box, "db", "ask", {"args": {}, "request": None})
    assert result["status"] == "pass", result["exception"]


def test_t253_bytes_paths_are_accepted(box):
    result = runner.run_case(box, "db", "touch", {"args": {}})
    assert result["status"] == "pass" and result["returned"] == "True", result["exception"]


def test_t268_failed_copy_leaves_no_temp_folder(tmp_path, monkeypatch):
    import tempfile

    made = []
    real = tempfile.mkdtemp
    monkeypatch.setattr(runner.tempfile, "mkdtemp", lambda *a, **k: made.append(real(*a, **k)) or made[-1])
    monkeypatch.setattr(runner.shutil, "copytree", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    with pytest.raises(OSError):
        runner.prepare_sandbox(tmp_path)
    assert made and not Path(made[0]).exists()


def test_t124_directives_inside_strings_are_not_suppressions():
    from codereview.trust import suppress

    text = ('"""說明:x = eval(a)  # argus: ignore[B307] 範例"""\n'
            'SAMPLE = "y = eval(b)  # argus: ignore[B307] 測試資料"\n'
            'z = eval(c)  # argus: ignore[B307] 這裡只會是常數\n'
            '# argus: ignore[B602] 下一行的指令是固定的\n'
            'run(cmd)\n')
    found = suppress.directives(text, "a.py")
    assert [(d["line"], d["target"], d["rules"]) for d in found] == [(3, 3, ["B307"]), (4, 5, ["B602"])]
    # 不知道是什麼語言時逐行比對;第 11 輪起寫在同一行引號字串裡的也不算(以前這裡是 4)
    assert len(suppress.directives(text)) == 2
    assert len(suppress.directives("x = (\n# argus: ignore[B1] 理由\n", "broken.py")) == 1      # 解析不了也照舊
