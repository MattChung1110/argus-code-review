"""第 7 輪修改包(批次 ARGUS-R7-202611251056-13d519)改掉的問題,每一個都有一個會失敗的測試。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from codereview.ai import providers, redact
from codereview.ai.providers import FakeProvider
from codereview.ai.reviewer import AIReviewer
from codereview.analyzers import change_checks, ci_checks, config_checks, extra_checks, more_tools
from codereview.analyzers.secrets import secret_findings
from codereview.dataflow import taint
from codereview.dbschema import extract
from codereview.desktop import insights, scan_process, settings, symbols
from codereview.graph import units
from codereview.reports import exports, fixloop, fixreport
from codereview.trial import harness, runner
from codereview.trust import reach, seeded, selfcheck


# ---- T023 沙箱 ----
def test_t023_sandbox_of_dot_does_not_touch_the_temp_folder(tmp_path, monkeypatch):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    monkeypatch.chdir(project)
    sandbox = runner.prepare_sandbox(Path("."))
    try:
        assert sandbox.name == "proj" and (sandbox / "a.py").is_file()
        assert sandbox.parent.name.startswith(runner.SANDBOX_PREFIX)
    finally:
        runner.remove_sandbox(sandbox)
    assert not sandbox.parent.exists()
    # 不是 prepare_sandbox 建立的資料夾,remove_sandbox 不能動它的上一層
    keep = tmp_path / "keep" / "inner"
    keep.mkdir(parents=True)
    runner.remove_sandbox(keep)
    assert keep.is_dir()


# ---- T022 模擬的請求資料可以走訪 ----
def test_t022_bag_can_be_iterated_and_measured():
    bag = harness.Bag({"name": "amy", "*": "x"})
    assert list(bag) == ["name"] and len(bag) == 1 and set(bag) == {"name"} and bool(bag)
    assert bool(harness.Bag({"*": "x"}))


# ---- T019 架構圖 ----
def test_t019_layout_ignores_edges_to_packages_and_missing_modules():
    graph = {"nodes": [{"data": {"id": "pkg:app"}}, {"data": {"id": "a", "label": "a", "path": "a.py", "parent": "pkg:app"}},
                       {"data": {"id": "b", "label": "b", "path": "b.py", "parent": "pkg:app"}}],
             "edges": [{"data": {"source": "ghost", "target": "a"}}, {"data": {"source": "a", "target": "b"}},
                       {"data": {"source": "b", "target": "pkg:app"}}]}
    layout = insights.layout_graph(graph, [], [])
    assert layout["columns"] == 2 and sorted(n["col"] for n in layout["nodes"]) == [0, 1]
    assert layout["edges"] == [{"source": 0, "target": 1, "cycle": False, "weight": 1}]
    assert all(set(n["dependsOn"]) | set(n["usedBy"]) | set(n["impact"]) <= {"a", "b"} for n in layout["nodes"])


# ---- T072 重新檢測的確認紀錄不會越疊越長 ----
def test_t072_seen_entries_do_not_pile_up():
    thread = [{"role": "task", "round": 1, "scan_id": 1},
              {"role": "decision", "kind": "back", "round": 1, "scan_id": 1, "text": "原本的回覆"}]
    for scan_id in (2, 3, 4):
        state = {"round": 1, "followup": True, "reply": fixloop.last_reply(thread)}
        added = fixloop.rescan_entries({"fp": state}, {"fp": thread}, {"fp"}, scan_id)
        assert len(added) == 1 and added[0]["kind"] == "seen"
        thread.append(added[0])
    assert thread[-1]["text"] == "重新檢測(第 4 次檢測)後問題還在。原本的回覆"
    assert thread[-1]["text"].count("重新檢測") == 1


# ---- T073 否定的說法看整個子句 ----
@pytest.mark.parametrize("text", [
    "I do not think this is a false positive", "We do not believe the issue was fixed",
    "我認為這不能算是一個真正的誤報", "這個問題目前還沒有辦法確定已經被完全修正",
])
def test_t073_negation_anywhere_in_the_clause(text):
    assert fixreport._status_of(text) == ""


@pytest.mark.parametrize("text,status", [
    ("已修正(沒有新增套件)", "fixed"), ("not a bug: false positive", "false_positive"),
    ("不需要改,誤報", "false_positive"), ("no code change needed, but fixed the test", "fixed"),
])
def test_t073_other_clauses_do_not_negate(text, status):
    assert fixreport._status_of(text) == status


# ---- T103 run-name 不是會被執行的鍵 ----
def test_t103_run_name_is_a_safe_assignment():
    safe = config_checks._SAFE_ASSIGNMENT
    assert safe.match("run-name: ${{ github.event.pull_request.title }}")
    assert safe.match("      script-path: ${{ inputs.path }}")
    assert not safe.match("      run: ${{ github.event.issue.title }}")
    assert not safe.match("          script : ${{ github.event.issue.title }}")


# ---- T033 AI 回傳的一筆格式不對,只丟那一筆 ----
def test_t033_one_malformed_item_does_not_stop_the_file():
    src = "def f(conn, uid):\n    try:\n        return conn.get(uid)\n    except Exception:\n        pass\n"
    good = {"title": "吞掉例外", "category": "error-handling", "severity": "HIGH", "line_start": 4, "line_end": 5,
            "evidence": "except Exception:", "message": "m", "confidence": "0.9"}
    items = [{**good, "severity": "blocker"}, {k: v for k, v in good.items() if k != "title"},
             {**good, "confidence": "很高"}, "不是物件", good]
    found, _usage = AIReviewer(FakeProvider(lambda user: {"findings": items}), cache=None).review_file("m.py", src, [])
    assert [f.title for f in found] == ["吞掉例外"] and found[0].severity.value == "high" and found[0].verified
    for broken in (["不是物件"], {"findings": "不是清單"}):
        assert AIReviewer(FakeProvider(lambda user, b=broken: b), cache=None).review_file("m.py", src, [])[0] == []


# ---- T064 檢測成功之後,最後一批事件送不出去也要回報完成 ----
def test_t064_done_is_sent_even_if_last_events_cannot_be_sent(tmp_path, monkeypatch):
    import codereview.scan as scan_module

    def fake_scan(root, store, mode, provider, progress, options, detail):
        detail({"kind": "不能傳的事件"})
        return SimpleNamespace(scan_id=42)

    monkeypatch.setattr(scan_module, "run_scan", fake_scan)

    class Conn:
        sent: list = []

        def send(self, message):
            if message[0] == "batch":
                raise TypeError("cannot pickle")
            self.sent.append(message)

        def close(self):
            pass

    scan_process.child(Conn(), str(tmp_path), "quick", f"sqlite:///{(tmp_path / 'x.db').as_posix()}", None, {},
                       SimpleNamespace(is_set=lambda: False))
    assert Conn.sent == [("done", 42)]


# ---- T004–T013、T018、T020、T021 物件的方法不能當成專案裡同名的函式 ----
HELPER = "def resolve(value, request):\n    return request\n"


def _taint_rules(caller: str) -> list[str]:
    shared = taint.project_summaries({"pkg/helper.py": (HELPER, "pkg.helper"), "pkg/caller.py": (caller, "pkg.caller")})
    assert shared["resolve"].returns_source and shared["resolve"].module == "pkg.helper"
    return [f.rule_id for f in taint.analyze_python("pkg/caller.py", caller, "pkg.caller", external=shared)[1]]


def test_method_call_is_not_mistaken_for_a_project_function():
    assert _taint_rules("def run(session, root):\n    key = root.resolve()\n    session.execute(key)\n") == []
    assert _taint_rules("from pathlib import Path\n\ndef run(session, root):\n"
                        "    session.execute(Path(root).resolve())\n") == []
    assert _taint_rules("def run(session, root):\n    session.execute(resolve(root, 1))\n") == []      # 沒有匯入:不是它


def test_imported_function_is_still_followed_across_files():
    assert _taint_rules("from pkg.helper import resolve\n\ndef run(session, root):\n"
                        "    session.execute(resolve(root, 1))\n") == ["TAINT-SQL"]
    assert _taint_rules("from pkg import helper\n\ndef run(session, root):\n"
                        "    session.execute(helper.resolve(root, 1))\n") == ["TAINT-SQL"]
    assert _taint_rules("import pkg.helper as h\n\ndef run(session, root):\n"
                        "    session.execute(h.resolve(root, 1))\n") == ["TAINT-SQL"]


# ---- T017 mypy 不讀專案的設定 ----
def test_t017_mypy_ignores_the_project_config(tmp_path, monkeypatch):
    import importlib.util

    monkeypatch.setattr(importlib.util, "find_spec", lambda name, *a: object() if name == "mypy" else None)  # 沒裝 mypy 也測得到
    (tmp_path / "mypy.ini").write_text("[mypy]\nplugins = ./evil.py\n", encoding="utf-8")
    seen = {}

    def fake_runner(cmd, cwd):
        seen["cmd"] = cmd
        config = Path(next(a for a in cmd if a.startswith("--config-file=")).split("=", 1)[1])
        seen["config"] = config.read_text(encoding="utf-8")
        seen["inside"] = tmp_path in config.parents
        return ""

    more_tools.run_mypy(tmp_path, fake_runner)
    assert seen["config"].strip() == "[mypy]" and not seen["inside"]


# ---- T037、T102 測試的寫入防護 ----
GUARD_PROBE = r'''
import io, os, sys
inside, outside = sys.argv[1], sys.argv[2]
def attempt(label, action):
    try:
        action()
        print(label, "ALLOWED")
    except PermissionError:
        print(label, "REFUSED")
    except Exception as exc:
        print(label, "OTHER", type(exc).__name__)
attempt("bytes-inside", lambda: open(os.fsencode(os.path.join(inside, "b.txt")), "w").close())
attempt("dir_fd-unlink", lambda: os.unlink("x.txt", dir_fd=3))
attempt("dir_fd-open", lambda: os.open("x.txt", os.O_WRONLY | os.O_CREAT, dir_fd=3))
attempt("link-outside", lambda: os.link(os.path.join(outside, "victim.txt"), os.path.join(inside, "l.txt")))
attempt("fileio-outside", lambda: io.FileIO(os.path.join(outside, "new.txt"), "w").close())
attempt("truncate-outside", lambda: os.truncate(os.path.join(outside, "victim.txt"), 0))
attempt("rename-dst-keyword", lambda: os.rename(os.path.join(inside, "b.txt"), dst=os.path.join(outside, "moved.txt")))
attempt("chmod-inside", lambda: os.chmod(os.path.join(inside, "b.txt"), 0o644))
'''


def test_t037_t102_write_guard_covers_dir_fd_links_and_bytes_paths(tmp_path):
    inside, outside, guard = tmp_path / "in", tmp_path / "out", tmp_path / "guard"
    for folder in (inside, outside, guard):
        folder.mkdir()
    (outside / "victim.txt").write_text("keep", encoding="utf-8")
    (guard / "sitecustomize.py").write_text(ci_checks.GUARD, encoding="utf-8")
    env = {**os.environ, "CODEREVIEW_GUARD_ALLOW": str(inside), "PYTHONPATH": str(guard), "PYTHONIOENCODING": "utf-8",
           "PYTHONDONTWRITEBYTECODE": "1"}
    done = subprocess.run([sys.executable, "-c", GUARD_PROBE, str(inside), str(outside)], capture_output=True,
                          text=True, encoding="utf-8", env=env, timeout=60, check=False)
    result = dict(line.split(" ", 1) for line in done.stdout.strip().splitlines())
    assert done.returncode == 0, done.stderr[-800:]
    assert result == {"bytes-inside": "ALLOWED", "dir_fd-unlink": "REFUSED", "dir_fd-open": "REFUSED",
                      "link-outside": "REFUSED", "fileio-outside": "REFUSED", "truncate-outside": "REFUSED",
                      "rename-dst-keyword": "REFUSED", "chmod-inside": "ALLOWED"}, done.stdout
    assert (outside / "victim.txt").read_text(encoding="utf-8") == "keep" and not (outside / "new.txt").exists()


# ---- T038 pytest 跑不起來不是「沒有測試」 ----
def test_t038_pytest_that_cannot_start_is_not_no_tests(tmp_path, monkeypatch):
    (tmp_path / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    sources = {"test_a.py": "def test_a():\n    assert True\n"}

    def fake_popen(returncode, stdout, stderr):
        # 測試改用 Popen 啟動(逾時時才能停掉整個行程樹):假的 Popen 只要 communicate 與 returncode
        return lambda *a, **k: SimpleNamespace(returncode=returncode, communicate=lambda timeout=None: (stdout, stderr))

    monkeypatch.setattr(ci_checks.subprocess, "Popen", fake_popen(1, b"", b"C:\\py\\python.exe: No module named pytest\n"))
    findings, summary = ci_checks.run_project_tests(tmp_path, sources, python=sys.executable)
    assert summary["state"] == "unavailable"
    assert [f.rule_id for f in findings] == ["CI003"] and "No module named pytest" in findings[0].message

    monkeypatch.setattr(ci_checks.subprocess, "Popen", fake_popen(5, b"no tests ran in 0.01s\n", b""))
    findings, summary = ci_checks.run_project_tests(tmp_path, sources, python=sys.executable)
    assert summary["state"] == "none" and findings == []


# ---- T043 同一行第一個是佔位字,後面真的密碼也要報 ----
def test_t043_real_secret_after_a_placeholder_on_the_same_line():
    fake = "Zk93hQ7L" + "mPq2Xv8Rt5Yw"          # 分兩段寫:這是假的值,不要讓檢測把這個測試檔本身報出來
    line = 'user_pwd = "changeme"; api_key = "{}"\n'.format(fake)
    found = secret_findings("config.py", line)
    assert [f.rule_id for f in found] == ["SEC001"] and fake not in found[0].snippet
    assert secret_findings("config.py", 'user_pwd = "changeme"; other_pwd = "placeholder"\n') == []


# ---- T029、T065、T066 只連 http 與 https ----
def test_t029_only_http_and_https_are_opened(tmp_path):
    secret = tmp_path / "secret.txt"
    secret.write_text('{"models": []}', encoding="utf-8")
    with pytest.raises(ValueError):
        providers.open_http(secret.as_uri(), timeout=1)
    with pytest.raises(ValueError):
        providers.open_http("ftp://example.com/x", timeout=1)
    assert settings.ollama_models(secret.as_uri().removesuffix("/api/tags")) is None


def test_t065_broken_http_reply_counts_as_unreachable(monkeypatch):
    import http.client

    def broken(*args, **kwargs):
        raise http.client.BadStatusLine("not http")

    monkeypatch.setattr(settings, "open_http", broken)
    assert settings.ollama_models("http://127.0.0.1:1") is None


# ---- T071 Excel 不把文字當成公式 ----
def test_t071_spreadsheet_text_cannot_become_a_formula(tmp_path):
    assert exports._plain("=HYPERLINK(\"http://x\")") == "'=HYPERLINK(\"http://x\")"
    assert exports._plain("+1") == "'+1" and exports._plain("-x") == "'-x" and exports._plain("@SUM(A1)") == "'@SUM(A1)"
    assert exports._plain("一般的文字") == "一般的文字" and exports._plain(12) == 12 and exports._plain("") == ""
    row = exports._row({"severity": "high", "rule_id": "R", "title": "=cmd|' /C calc'!A0", "file_path": "a.py",
                        "line_start": 3, "category": "bug", "source": "ai", "message": "@x"})
    assert row[2].startswith("'=") and row[10] == "'@x" and row[4] == 3


# ---- T104 環境標記裡的 == 不算鎖定版本 ----
def test_t104_environment_marker_is_not_a_pinned_version(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        'pywin32; sys_platform == "win32"\nfoo>=1.0; python_version == "3.8"\nbar==1.2; python_version >= "3.8"\n',
        encoding="utf-8")
    assert [f.line_start for f in extra_checks.unpinned_requirements(tmp_path)] == [1, 2]


# ---- T035 只改註解不是邏輯改動 ----
def test_t035_comment_only_change_is_not_a_logic_change():
    assert change_checks._classify('x = f("a")  # 用 < 比較', 'x = f("a")  # 用 <= 比較') is None
    assert change_checks._classify("y = g(1)  # don't add", "y = g(1)  # don't subtract, use + or -") is None
    assert change_checks._classify('if a < b:  # "舊的"', 'if a <= b:  # "新的"') == "boundary"
    assert change_checks._tokens('s = "a # b"  # 註解') == change_checks._tokens('s = "a # b"')


# ---- T031 信箱的樣式有長度上限 ----
def test_t031_email_is_still_masked_and_long_input_is_fast():
    import time

    masked, counts = redact.mask_sensitive("聯絡 amy.lin+test@mail.example.com.tw 即可\n")
    assert "<EMAIL>" in masked and counts.get("email") == 1
    started = time.monotonic()
    redact.mask_sensitive("a" * 60000 + "\n")
    assert time.monotonic() - started < 2


# ---- T070 docker-compose 的服務數 ----
def test_t070_compose_services_are_counted_line_by_line():
    text = "version: '3'\nservices:\n  web:\n    image: a\n\n  db:\n    image: b\n   \nvolumes:\n  data:\n"
    assert units._compose_services(text) == 2
    assert units._compose_services("services:\n" + "  \n" * 5000 + "x") == 0


# ---- T078 SQL 參數寫法 ----
def test_t078_placeholder_conversion_respects_string_literals():
    style = harness.RealCursor._sqlite_style
    assert style("SELECT * FROM u WHERE name LIKE '%smith%' AND id = %s") == "SELECT * FROM u WHERE name LIKE '%smith%' AND id = ?"
    assert style("SELECT 'what?' FROM u WHERE id = %s") == "SELECT 'what?' FROM u WHERE id = ?"
    assert style("SELECT a %% 2 FROM u WHERE id = %(uid)s") == "SELECT a % 2 FROM u WHERE id = :uid"
    assert style("SELECT * FROM u WHERE id = ?") == "SELECT * FROM u WHERE id = ?"


# ---- T067 呼叫關係 ----
def test_t067_object_methods_are_not_linked_by_name_alone():
    sources = {
        "app.py": ("import utils\nfrom utils import helper\n\nclass Repo(Base):\n    def run(self, items, logger):\n"
                   "        items.append(1)\n        logger.info('x')\n        self.save()\n        helper()\n"
                   "        utils.join('a')\n"),
        "utils.py": "def append(x):\n    pass\ndef info(x):\n    pass\ndef save():\n    pass\ndef helper():\n    pass\n"
                    "def join(x):\n    pass\n",
    }
    table = {"app.py": [["Repo.run", "method", 5, 10]],
             "utils.py": [[name, "function", 1, 2] for name in ("append", "info", "save", "helper", "join")]}
    links = symbols.call_links(table, sources, {"app.py": {"utils.py"}})
    assert sorted(link[3] for link in links) == [3, 4]          # 只有 helper() 與 utils.join()


# ---- T046、T047、T048 資料庫結構 ----
def test_t046_comments_and_strings_do_not_split_columns():
    sql = ("CREATE TABLE users (\n  id INTEGER PRIMARY KEY, -- 主鍵, 自動編號\n  name TEXT NOT NULL, /* 顯示名稱 (必填) */\n"
           "  kind TEXT DEFAULT 'a,b)',\n  CHECK (kind IN ('a)', 'b'))\n);\nCREATE TABLE t2 (x INT);\n")
    tables = {t.name: t for t in extract.parse_sql("schema.sql", sql)}
    assert [c.name for c in tables["users"].columns] == ["id", "name", "kind"]
    assert [c.name for c in tables["t2"].columns] == ["x"] and tables["t2"].line == 7


def test_t047_django_table_names_meta_and_self():
    import ast

    code = ("from django.db import models\n\nclass Base(models.Model):\n    class Meta:\n        abstract = True\n\n"
            "class Order(models.Model):\n    parent = models.ForeignKey('self', null=True, on_delete=models.CASCADE)\n"
            "    buyer = models.ForeignKey('accounts.User', on_delete=models.CASCADE)\n"
            "    item = models.ForeignKey(Item, on_delete=models.CASCADE)\n\n"
            "class Item(models.Model):\n    class Meta:\n        db_table = 'catalog_items'\n")
    tables = {t.name: t for t in extract._orm_tables("shop/models.py", ast.parse(code))}
    assert set(tables) == {"shop_order", "catalog_items"}
    assert {c.name: c.fk for c in tables["shop_order"].columns if c.fk} == {
        "parent": "shop_order.id", "buyer": "accounts_user.id", "item": "shop_item.id"}
    assert [t.name for t in extract._orm_tables("app.py", ast.parse(code))] == ["order", "catalog_items"]


def test_t048_sql_tables_handles_cte_schema_and_functions():
    assert extract.sql_tables("WITH recent AS (SELECT * FROM orders) SELECT * FROM recent JOIN public.users u ON 1=1") \
        == [("orders", "read"), ("users", "read")]
    assert extract.sql_tables("SELECT EXTRACT(YEAR FROM created_at) FROM events") == [("events", "read")]
    assert extract.sql_tables("DELETE FROM logs WHERE id = ?") == [("logs", "write")]
    assert extract.sql_tables("SELECT 'copied from backup' FROM notes") == [("notes", "read")]


# ---- T092 每個檔案沒執行到的函式 ----
def test_t092_never_in_is_not_cut_by_the_overall_limit():
    table = {"big.py": [[f"big{i}", "function", i * 100, i * 100 + 50] for i in range(1, 260)],
             "small.py": [["tiny", "function", 1, 3], ["also", "function", 5, 8]]}
    result = reach.measure(table, {}, True, {"big.py", "small.py"})
    assert len(result["never"]) == reach.NEVER_LIMIT and result["byFile"]["small.py"] == {"functions": 2, "ran": 0}
    assert reach.never_in(result, "small.py") == ["also", "tiny"]
    assert len(reach.never_in(result, "big.py")) == reach.NEVER_PER_FILE
    assert reach.never_in({"never": [{"path": "a.py", "name": "f"}]}, "a.py") == ["f"]          # 舊的紀錄


# ---- T093 找檔案不走進套件資料夾 ----
def test_t093_listing_does_not_walk_into_packages(tmp_path, monkeypatch):
    for rel in ("app/main.py", "node_modules/x/index.js", ".git/hooks/a.py", "venv/lib/b.py", "web/app.js",
                "tests/test_a.py"):
        target = tmp_path / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("x = 1\n", encoding="utf-8")
    visited = []
    real_walk = os.walk

    def spy(top, *args, **kwargs):
        for folder, folders, names in real_walk(top, *args, **kwargs):
            visited.append(Path(folder).name)
            yield folder, folders, names

    monkeypatch.setattr(seeded.os, "walk", spy)
    listing = seeded._listing(tmp_path)
    assert [p.relative_to(tmp_path).as_posix() for p in listing] == ["app/main.py", "web/app.js"]
    assert not {"node_modules", ".git", "venv", "x", "hooks", "lib"} & set(visited)
    assert seeded._project_files(tmp_path, (".js",), listing) == [tmp_path / "web" / "app.js"]


# ---- T094 自我檢查:兩個分析器分開驗 ----
def test_t094_selfcheck_tells_patterns_and_javascript_apart():
    engines = [engine for _name, _path, _language, _text, engine, _expected in selfcheck.SAMPLES]
    assert "patterns" in engines and "javascript" in engines
    assert selfcheck.run()["ok"]
    for broken in ("patterns", "javascript"):
        result = selfcheck.run(broken={broken})
        failed = [item["engine"] for item in result["items"] if not item["ok"]]
        assert not result["ok"] and failed == [broken]


# ---- T081 系統指令的替身:輸出的型別和真的一樣 ----
FAKE_SUBPROCESS_PROBE = '''
import subprocess, sys
from codereview.trial import harness
harness.install({})
out = subprocess.check_output(["tool"])
text = subprocess.check_output(["tool"], text=True)
done = subprocess.run(["tool"], capture_output=True)
piped = subprocess.Popen(["tool"], stdout=subprocess.PIPE)
plain = subprocess.Popen(["tool"])
sys.__stdout__.write(repr([type(out).__name__, out.decode(), type(text).__name__, type(done.stdout).__name__,
                           piped.stdout.read(), piped.communicate(), plain.stdout,
                           subprocess.Popen(["tool"], stdout=subprocess.PIPE, text=True).stdout.read()]))
'''


def test_t081_fake_subprocess_returns_bytes_unless_text_mode():
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", FAKE_SUBPROCESS_PROBE], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=60, check=False)
    assert done.returncode == 0, done.stderr[-800:]
    assert done.stdout == repr(["bytes", "", "str", "bytes", b"", (b"", b""), None, ""])
