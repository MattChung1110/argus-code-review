"""上線之後才會出事的寫法(PRD001–PRD012):每一項有問題的寫法會報、建議的寫法不報。"""
from __future__ import annotations

import textwrap

from codereview.analyzers import prod_checks


def _rules(text: str, path: str = "app/service.py") -> set[str]:
    return {f.rule_id for f in prod_checks.python_findings(path, textwrap.dedent(text), "app.service")}


def test_timeouts():
    assert "PRD001" in _rules('''
        import subprocess
        from urllib.request import urlopen
        def a(cmd):
            return subprocess.run(cmd, capture_output=True)
        def b(url):
            return urlopen(url).read()
    ''')
    assert "PRD001" not in _rules('''
        import subprocess
        from urllib.request import urlopen
        def a(cmd):
            subprocess.run(cmd, check=True)             # 只是啟動並等它做完:不報
            return subprocess.run(cmd, capture_output=True, timeout=60)
        def b(url):
            return urlopen(url, timeout=10).read()
    ''')


def test_encoding():
    assert "PRD002" in _rules('''
        def a(path):
            return open(path).read()
    ''')
    assert "PRD002" not in _rules('''
        from pathlib import Path
        def a(path):
            open(path, "rb").read()
            Path(path).read_text("utf-8")
            Path(path).write_text("x", "utf-8")
            return open(path, encoding="utf-8").read()
    ''')


def test_relative_paths():
    assert "PRD003" in _rules('''
        import json
        def load():
            return json.load(open("config.json", encoding="utf-8"))
    ''')
    assert "PRD003" not in _rules('''
        from pathlib import Path
        HERE = Path(__file__).resolve().parent
        def load():
            return (HERE / "config.json").read_text(encoding="utf-8")
    ''')


def test_growing_caches():
    assert "PRD004" in _rules('''
        _seen = {}
        def remember(key, value):
            _seen[key] = value
    ''')
    assert "PRD004" not in _rules('''
        _seen = {}
        def remember(key, value):
            _seen[key] = value
            if len(_seen) > 100:
                _seen.clear()
    ''')
    assert "PRD004" in _rules('''
        import functools
        @functools.lru_cache(maxsize=None)
        def load(name):
            return name
    ''')


def test_unbounded_queries():
    assert "PRD005" in _rules('''
        def everything(db):
            return db.execute("SELECT id, data FROM files").fetchall()
    ''')
    assert "PRD005" not in _rules('''
        def some(db, owner):
            db.execute("SELECT * FROM pragma_table_info(?)", ["x"]).fetchall()
            return db.execute("SELECT id FROM files WHERE owner = ? LIMIT 50", [owner]).fetchall()
    ''')


def test_hot_retry_and_threads():
    assert {"PRD006", "PRD007"} <= _rules('''
        import threading
        def forever(fetch):
            while True:
                try:
                    return fetch()
                except OSError:
                    continue
        def fan_out(items, work):
            for item in items:
                threading.Thread(target=work, args=(item,)).start()
    ''')
    assert not {"PRD006", "PRD007"} & _rules('''
        import threading, time
        def polite(fetch):
            while True:
                try:
                    return fetch()
                except OSError:
                    time.sleep(2)
                    continue
        def few(work):
            for i in range(4):
                threading.Thread(target=work).start()
    ''')


def test_sqlite_ui_home_temp():
    found = _rules('''
        import sqlite3, subprocess, tempfile
        from PySide6.QtCore import Slot
        BASE = "C:\\\\Users\\\\alice\\\\Desktop\\\\data"
        def connect(path):
            return sqlite3.connect(path, check_same_thread=False)
        class Page:
            @Slot()
            def refresh(self):
                subprocess.run(["git", "status"], capture_output=True, timeout=5)
        def scratch():
            return tempfile.mkdtemp()
    ''')
    assert {"PRD009", "PRD010", "PRD011", "PRD012"} <= found


def test_log_rotation_is_project_wide():
    plain = {"app/log.py": "import logging\nlogging.basicConfig(filename='app.log')\n"}
    assert [f.rule_id for f in prod_checks.log_rotation_findings(plain)] == ["PRD008"]
    rotating = dict(plain, **{"app/setup_log.py": "from logging.handlers import RotatingFileHandler\n"})
    assert prod_checks.log_rotation_findings(rotating) == []


def test_tests_and_scratch_scripts_are_not_production():
    bad = "def a(path):\n    return open(path).read()\n"
    for path in ("tests/test_a.py", ".work/try.py", "build_release.py", "qa/check.py", "gen_data.py"):
        assert prod_checks.python_findings(path, bad, "x") == [], path
