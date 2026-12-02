"""第 13 代第 7 輪:補測試(上線前的檢查:開檔沒指定編碼的各種寫法、相對路徑)。"""
from __future__ import annotations

import pytest


def _rules(code: str, path: str = "app/x.py") -> list[str]:
    from codereview.analyzers import prod_checks

    return [f.rule_id for f in prod_checks.python_findings(path, code, "app.x")]


@pytest.mark.parametrize(("code", "flagged"), [
    ("open('a.txt')\n", True),
    ("open('a.txt', 'rb')\n", False),
    ("open('a.txt', 'r', -1, 'utf-8')\n", False),
    ("open('a.txt', encoding='utf-8')\n", False),
    ("open('a.txt', mode)\n", False),
    ("open('a.txt', **opts)\n", False),
    ("import io\nio.open('a.txt', 'w')\n", True),
    ("import codecs\ncodecs.open('a.txt', 'r', 'utf-8')\n", False),
    ("from pathlib import Path\nPath('a.txt').read_text()\n", True),
    ("from pathlib import Path\nPath('a.txt').read_text('utf-8')\n", False),
    ("from pathlib import Path\nPath('a.txt').write_text('x')\n", True),
    ("from pathlib import Path\nPath('a.txt').write_text('x', 'utf-8')\n", False),
    ("from pathlib import Path\nPath('a.txt').open('r', -1, 'utf-8')\n", False),
    ("from pathlib import Path\nPath('a.txt').open()\n", True),
    ("config_file.read_text()\n", True),
    ("thing.read_text()\n", False),
    ("import os\nos.open('a', 0)\n", False),
])
def test_text_open_without_encoding(code, flagged):
    assert ("PRD002" in _rules(code)) is flagged, code


@pytest.mark.parametrize(("code", "flagged"), [
    ("open('config/settings.json', encoding='utf-8')\n", True),
    ("open('/etc/app.json', encoding='utf-8')\n", False),
    ("open('C:/data/app.json', encoding='utf-8')\n", False),
    ("open('~/app.json', encoding='utf-8')\n", True),             # open 不會展開 ~:其實是工作目錄底下的 ~ 資料夾
    ("import sqlite3\nsqlite3.connect(':memory:')\n", False),
    ("import sqlite3\nsqlite3.connect('app.db')\n", True),
    ("open('README', encoding='utf-8')\n", False),
    ("from pathlib import Path\nPath('data.csv')\n", True),
    ("from pathlib import Path\nBASE = Path(__file__).parent\nPath('data.csv')\n", False),
    ("from pathlib import Path\nx = Path('a') / 'data.csv'\n", False),
])
def test_relative_paths_depend_on_the_working_folder(code, flagged):
    assert ("PRD003" in _rules(code)) is flagged, code
