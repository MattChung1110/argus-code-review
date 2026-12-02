"""第 9 輪修改包(批次 ARGUS-R9-202611251744-797380)改掉的問題。"""
from __future__ import annotations

import os
import subprocess
import sys

from codereview.analyzers import ci_checks
from codereview.dbschema import extract

# 在載入防護的行程裡執行。fd 100、101 是假的代號:把 _fd_path 換掉,模擬 Linux 上「代號查得出實際路徑」的情況。
GUARD_PROBE = r'''
import os, shutil, sys, tempfile
import sitecustomize as guard
inside, outside = sys.argv[1], sys.argv[2]
def attempt(label, action):
    try:
        action()
        print(label, "ALLOWED")
    except PermissionError as exc:
        print(label, "REFUSED" if "程式碼檢測" in str(exc) else "ALLOWED-os-error")
    except Exception as exc:
        print(label, "ALLOWED-" + type(exc).__name__)       # 通過了防護,是作業系統自己不支援或代號是假的

tree = os.path.join(inside, "tree", "deep")
os.makedirs(tree)
open(os.path.join(tree, "a.txt"), "w").close()
attempt("rmtree-inside", lambda: shutil.rmtree(os.path.join(inside, "tree")))
print("tree-gone", not os.path.exists(os.path.join(inside, "tree")))
with tempfile.TemporaryDirectory(dir=inside) as scratch:
    open(os.path.join(scratch, "t.txt"), "w").close()
print("tempdir-gone", not os.path.exists(scratch))
attempt("rmtree-outside", lambda: shutil.rmtree(outside))

real = guard._fd_path
guard._fd_path = lambda fd: {100: inside, 101: outside}.get(fd, real(fd))
attempt("dir_fd-inside", lambda: os.unlink("x.txt", dir_fd=100))
attempt("dir_fd-outside", lambda: os.unlink("victim.txt", dir_fd=101))
attempt("dir_fd-unknown", lambda: os.unlink("x.txt", dir_fd=102))
attempt("rename-dst-outside", lambda: os.rename(os.path.join(inside, "none.txt"), "moved.txt", dst_dir_fd=101))
attempt("fd-chmod-inside", lambda: os.chmod(100, 0o644))
attempt("fd-chmod-outside", lambda: os.chmod(101, 0o777))
guard._state.in_rmtree = 1
attempt("dir_fd-during-rmtree", lambda: os.unlink("x.txt", dir_fd=102))
guard._state.in_rmtree = 0
guard._fd_path = real

victim = os.path.join(outside, "victim.txt")
readonly = os.open(victim, os.O_RDONLY)
attempt("readonly-fd-truncate-outside", lambda: os.truncate(readonly, 0))
os.close(readonly)
writable = os.open(os.path.join(inside, "w.txt"), os.O_WRONLY | os.O_CREAT)
attempt("write-fd-truncate-inside", lambda: os.truncate(writable, 0))
os.close(writable)
with open(os.path.join(inside, "o.txt"), "w") as handle:
    attempt("file-object-fd-inside", lambda: os.truncate(handle.fileno(), 0))
reused = os.open(victim, os.O_RDONLY)          # 號碼多半和剛才關掉的一樣:不能沿用它的資格
attempt("reused-number-outside", lambda: os.truncate(reused, 0))
attempt("ftruncate-outside", lambda: os.ftruncate(reused, 0))
os.close(reused)
'''


def test_t001_t015_guard_resolves_dir_fd_and_file_descriptors(tmp_path):
    inside, outside, guard = tmp_path / "in", tmp_path / "out", tmp_path / "guard"
    for folder in (inside, outside, guard):
        folder.mkdir()
    (outside / "victim.txt").write_text("keep", encoding="utf-8")
    (guard / "sitecustomize.py").write_text(ci_checks.GUARD, encoding="utf-8")
    env = {**os.environ, "CODEREVIEW_GUARD_ALLOW": str(inside), "PYTHONPATH": str(guard), "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", GUARD_PROBE, str(inside), str(outside)], capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-1200:]
    result = dict(line.split(" ", 1) for line in done.stdout.strip().splitlines())
    refused = {key for key, value in result.items() if value == "REFUSED"}
    # T001:副本裡的 rmtree 與暫存資料夾的清理不能被擋;dir_fd 指到副本裡的也要放行
    assert result["rmtree-inside"] == "ALLOWED" and result["tree-gone"] == "True" and result["tempdir-gone"] == "True"
    assert result["dir_fd-inside"].startswith("ALLOWED") and result["dir_fd-during-rmtree"].startswith("ALLOWED")
    assert result["fd-chmod-inside"].startswith("ALLOWED") and result["write-fd-truncate-inside"] == "ALLOWED"
    # T015 與原本的保護:指到外面的、查不出來的、只用唯讀開啟的代號,都要擋
    assert refused == {"rmtree-outside", "dir_fd-outside", "dir_fd-unknown", "rename-dst-outside", "fd-chmod-outside",
                       "readonly-fd-truncate-outside", "reused-number-outside", "ftruncate-outside"}, done.stdout
    assert result["file-object-fd-inside"] == "ALLOWED"
    assert (outside / "victim.txt").read_text(encoding="utf-8") == "keep"


def test_t020_backslash_escapes_in_sql_strings():
    # MySQL 的傾印檔(看得出來:反引號、ENGINE=):反斜線是跳脫字元
    dump = ("INSERT INTO `notes` VALUES (1, 'it\\'s (fine), really');\n"
            "CREATE TABLE `users` (\n  id INT PRIMARY KEY,\n  name VARCHAR(40) DEFAULT 'a\\\\',\n  note TEXT\n) ENGINE=InnoDB;\n"
            "INSERT INTO users VALUES (2, 'O''Brien', 'x');\nCREATE TABLE logs (id INT PRIMARY KEY, body TEXT);\n")
    tables = {t.name: [c.name for c in t.columns] for t in extract.parse_sql("dump.sql", dump)}
    assert tables == {"users": ["id", "name", "note"], "logs": ["id", "body"]}
    assert len(extract._mask_sql(dump)) == len(dump)


def test_r10_t015_backslash_is_an_ordinary_character_in_standard_sql():
    # 標準 SQL:以反斜線結尾的字串就在那個引號結束,後面的資料表不能被吃掉
    standard = ("CREATE TABLE paths (id INT PRIMARY KEY, root TEXT DEFAULT 'C:\\');\n"
                "CREATE TABLE logs (id INT PRIMARY KEY, body TEXT);\n")
    assert {t.name: [c.name for c in t.columns] for t in extract.parse_sql("schema.sql", standard)} == {
        "paths": ["id", "root"], "logs": ["id", "body"]}
    assert extract._mask_sql("a 'x\\' b 'y'") == "a 'xx' b 'x'"
    # PostgreSQL 的 E'…' 才把反斜線當跳脫;名稱剛好以 e 結尾的不算
    assert extract._mask_sql("SELECT E'it\\'s', 1") == "SELECT E'xxxxx', 1"
    assert extract._mask_sql("WHERE name'x\\' AND 1") == "WHERE name'xx' AND 1"
    assert extract._sql_string_end("'abc\\", 0, backslash=True) == 5                    # 不會超過文字的長度


def test_r10_t012_migration_clause_with_commas_inside_types():
    from codereview.analyzers import hygiene

    sql = ("ALTER TABLE orders ADD COLUMN amount DECIMAL(10,2) NOT NULL;\n"
           "ALTER TABLE orders ADD COLUMN kind ENUM('a','b') NOT NULL, ADD COLUMN note TEXT;\n"
           "ALTER TABLE orders ADD COLUMN level INT NOT NULL CHECK (level IN (1,2)) DEFAULT 1;\n"
           "ALTER TABLE orders ADD COLUMN IF NOT EXISTS qty NUMERIC(12, 4) NOT NULL, ADD COLUMN ok INT NOT NULL DEFAULT 0;\n")
    assert [(f.rule_id, f.line_start) for f in hygiene.sql_file_findings("m.sql", sql)] == [("DB009", 1), ("DB009", 2), ("DB009", 4)]


def test_r10_t013_loop_else_and_nested_functions_are_not_modifying_while_iterating():
    from codereview.analyzers import logic_checks

    code = ("def f(items):\n    for item in items:\n        print(item)\n    else:\n        items.append(0)\n"          # 走完才執行
            "    for item in items:\n        def later():\n            items.remove(item)\n        cb = lambda: items.clear()\n"
            "    for item in items:\n        if item:\n            pass\n        else:\n            items.remove(item)\n"   # 迴圈裡的 else 仍然算
            "    for item in items:\n        try:\n            pass\n        except ValueError:\n            items.pop()\n")
    found = [(f.rule_id, f.line_start) for f in logic_checks.logic_findings("a.py", code, "a") if f.rule_id == "LGC004"]
    assert found == [("LGC004", 14), ("LGC004", 19)]


def test_r10_t011_dockerfile_secret_pattern_is_linear_and_still_matches():
    import time

    from codereview.analyzers import config_checks

    text = "FROM python:3.12\nCOPY --chown=app:app config/.env /app/\nCOPY .env.example /app/\nCOPY " + "--a=b " * 4000 + "x y\nUSER app\n"
    started = time.monotonic()
    found = [(f.rule_id, f.line_start) for f in config_checks.config_findings("Dockerfile", text, "dockerfile")]
    assert found == [("CFG-DOCKER-COPYSECRET", 2)] and time.monotonic() - started < 2


def test_r10_t016_changing_gate_settings_recomputes_the_live_gate():
    from codereview.desktop.backend import Backend

    calls = []

    class Fake:
        _scan = {"id": 7}
        _loop_rev = 3
        _history = [1, 2]
        policy = {"fail_on": "high", "min_score": 60, "tiers": ["confirmed"]}

        def _project_setting(self, key, default):
            return self.policy

        def _memo(self, name, key, compute):
            calls.append(key)
            return {}

        _compute_live = None

    fake = Fake()
    Backend._live(fake)
    fake.policy = {**fake.policy, "min_score": 90}                 # 只改最低分數,tiers 沒變
    Backend._live(fake)
    assert calls[0] != calls[1]
