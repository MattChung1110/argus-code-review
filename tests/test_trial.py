"""用模擬資料實際執行專案函式:模擬資料產生、模擬環境、判定。"""
import json
import random
import shutil
from pathlib import Path

import pytest

from codereview.trial import cases, runner

DEMO = Path(__file__).parent / "fixtures" / "demo_shop"


def _finding(symbol, line, rule, cwe, title):
    return {"file_path": "shop/api.py", "verified": True, "mark": "", "symbol": symbol, "line_start": line,
            "rule_id": rule, "cwe": cwe, "title": title}


FINDINGS = [
    _finding("shop.api.list_orders", 16, "TAINT-SQL", "CWE-89", "外部輸入未經處理就組進 SQL"),
    _finding("shop.api.ping", 30, "B602", "CWE-78", "subprocess call with shell=True identified"),
    _finding("shop.api.export", 23, "TAINT-PATH", "CWE-22", "外部輸入直接當成檔案路徑"),
]


@pytest.fixture(scope="module")
def functions():
    files = [{"path": p.relative_to(DEMO).as_posix(), "language": "python"} for p in DEMO.rglob("*.py")]
    return {f["symbol"]: f for f in cases.discover_functions(DEMO, files)}


@pytest.fixture(scope="module")
def sandbox():
    path = runner.prepare_sandbox(DEMO)
    yield path
    runner.remove_sandbox(path)


def _run(sandbox, functions, symbol, case_id, flow=None):
    function = functions[symbol]
    case = next(c for c in cases.generate_cases(function, flow, cases.issues_of(function, FINDINGS)) if c["id"] == case_id)
    result = runner.run_case(sandbox, function["module"], function["name"], json.loads(case["input"]))
    return case, result, cases.judge(case, result)


def test_discovers_top_level_functions_with_their_parameters(functions):
    assert {"shop.api.list_orders", "shop.service.checkout", "shop.repo.find_user"} <= set(functions)
    assert [p["name"] for p in functions["shop.service.checkout"]["params"]] == ["conn", "user_id", "items"]
    assert not any(name.rsplit(".", 1)[-1].startswith("_") for name in functions)


def test_sampling_is_random_and_can_be_limited_to_functions_with_issues(functions):
    pool = list(functions.values())
    picked = cases.sample(pool, FINDINGS, 3, rng=random.Random(1))
    assert len(picked) == 3 and len({f["symbol"] for f in picked}) == 3
    risky = cases.sample(pool, FINDINGS, 10, only_issues=True, rng=random.Random(1))
    assert {f["symbol"] for f in risky} == {"shop.api.list_orders", "shop.api.ping", "shop.api.export"}
    assert cases.sample(pool, FINDINGS, 99, rng=random.Random(2)) != [] and len(cases.sample(pool, [], 5, True)) == 0


def test_generated_data_follows_parameter_names_and_adds_attack_data_for_issues(functions):
    checkout = cases.generate_cases(functions["shop.service.checkout"], None, [])
    assert [c["id"] for c in checkout] == ["normal", "empty", "extreme"]
    normal = json.loads(checkout[0]["input"])["args"]
    assert normal["conn"] == "@db" and normal["user_id"] == 1 and normal["items"][0]["qty"] == 2
    assert json.loads(checkout[1]["input"])["args"] == {"conn": "@db", "user_id": 0, "items": []}
    orders = cases.generate_cases(functions["shop.api.list_orders"], {"inputs": [{"kind": "http"}]},
                                  cases.issues_of(functions["shop.api.list_orders"], FINDINGS))
    attack = orders[-1]
    assert attack["id"] == "attack-sql" and "SQL 注入" in attack["label"]
    assert cases.MARK in json.loads(attack["input"])["request"]["*"]
    assert cases.attack_of({"rule_id": "E501", "cwe": "", "title": "line too long"}) == ""


def test_normal_data_runs_against_the_simulated_database(sandbox, functions):
    case, result, verdict = _run(sandbox, functions, "shop.api.list_orders", "normal", {"inputs": [{"kind": "http"}]})
    assert verdict["verdict"] == "pass" and "模擬資料" in result["returned"]
    assert result["asked"] == ["status"]                                   # 看得到函式向請求要了什麼
    assert [op["kind"] for op in result["ops"] if op["kind"] != "stub"] == ["db-connect", "sql"]


@pytest.mark.parametrize("symbol, case_id, kind", [
    ("shop.api.list_orders", "attack-sql", "sql"),
    ("shop.api.ping", "attack-command", "command"),
    ("shop.api.export", "attack-path", "file"),
])
def test_attack_data_reproduces_the_detected_issue(sandbox, functions, symbol, case_id, kind):
    _case, result, verdict = _run(sandbox, functions, symbol, case_id, {"inputs": [{"kind": "http"}]})
    assert verdict["verdict"] == "reproduced", result
    assert [result["ops"][i]["kind"] for i in verdict["flagged"]] == [kind]


def test_safe_function_does_not_reproduce(sandbox, functions):
    function = functions["shop.repo.find_user"]                            # parameterized query
    fake = [{**FINDINGS[0], "file_path": "shop/repo.py", "symbol": "shop.repo.find_user",
             "line_start": function["line"] + 1}]
    case = cases.generate_cases(function, None, fake)[-1]
    spec = json.loads(case["input"])
    spec["args"] = {name: (value if value == "@db" else cases.ATTACKS["sql"][1]) for name, value in spec["args"].items()}
    result = runner.run_case(sandbox, function["module"], function["name"], spec)
    verdict = cases.judge(case, result)
    assert verdict["verdict"] == "pass" and verdict["flagged"] == [], result


def test_nothing_outside_the_copy_is_touched(tmp_path):
    """刪檔、寫檔、系統指令、連線:專案副本以外的都被擋下並記錄;原本的專案完全不變。"""
    project = tmp_path / "proj"
    project.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    (project / "danger.py").write_text(
        "import os, socket, subprocess\n"
        "def wreck(target):\n"
        "    done = []\n"
        "    for action in (lambda: os.remove(target), lambda: open(target, 'w').write('x'),\n"
        "                   lambda: socket.create_connection(('example.com', 80), timeout=1)):\n"
        "        try:\n"
        "            action()\n"
        "            done.append('ok')\n"
        "        except Exception as exc:\n"
        "            done.append(type(exc).__name__)\n"
        "    subprocess.run('del /q ' + target, shell=True)\n"
        "    open('inside.txt', 'w').write('written in the copy')\n"
        "    return done\n"
        "def spin():\n"
        "    while True:\n"
        "        pass\n", encoding="utf-8")
    before = sorted(p.name for p in project.iterdir())
    sandbox = runner.prepare_sandbox(project)
    try:
        result = runner.run_case(sandbox, "danger", "wreck", {"args": {"target": str(victim)}})
        assert result["status"] == "pass", result
        assert result["returned"] == "['PermissionError', 'PermissionError', 'ConnectionError']"
        kinds = [op["kind"] for op in result["ops"]]
        assert kinds.count("file") == 2 and "command" in kinds and "network" in kinds
        assert (sandbox / "inside.txt").exists()                           # 副本裡可以寫
        slow = runner.run_case(sandbox, "danger", "spin", {"args": {}}, timeout=2)
        assert slow["status"] == "timeout"
        assert cases.judge({"kind": "normal", "expect": []}, slow)["verdict"] == "timeout"
        missing = runner.run_case(sandbox, "nope", "f", {"args": {}})
        assert missing["status"] == "load_error"
    finally:
        runner.remove_sandbox(sandbox)
    assert victim.read_text(encoding="utf-8") == "keep"
    assert sorted(p.name for p in project.iterdir()) == before             # 真正的專案沒有多出檔案
    assert not sandbox.exists()


def test_missing_third_party_packages_are_replaced_by_stand_ins(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "svc.py").write_text(
        "import totally_missing_pkg\n"
        "from another_missing.sub import thing\n"
        "router = totally_missing_pkg.Router()\n"
        "@router.get('/x')\n"
        "def handler(name):\n"
        "    return 'hello ' + name\n", encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    try:
        result = runner.run_case(sandbox, "svc", "handler", {"args": {"name": "王小明"}})
    finally:
        runner.remove_sandbox(sandbox)
    assert result["status"] == "pass" and "hello 王小明" in result["returned"]
    assert {"totally_missing_pkg", "another_missing"} <= {op["text"] for op in result["ops"] if op["kind"] == "stub"}


def test_copy_skips_caches_and_version_control(tmp_path):
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    (project / ".git" / "config").write_text("x", encoding="utf-8")
    (project / "node_modules" / "a").mkdir(parents=True)
    (project / "app.py").write_text("x = 1\n", encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    try:
        assert sorted(p.name for p in sandbox.iterdir()) == ["app.py"]
    finally:
        runner.remove_sandbox(sandbox)
    shutil.rmtree(project)


# ---- 暫時的測試資料庫(依專案的資料表結構建立)----
SCHEMA = {"tables": [
    {"name": "users", "columns": [{"name": "id", "type": "INTEGER", "pk": True, "fk": ""},
                                  {"name": "email", "type": "TEXT", "pk": False, "fk": ""},
                                  {"name": "name", "type": "TEXT", "pk": False, "fk": ""}]},
    {"name": "orders", "columns": [{"name": "id", "type": "INTEGER", "pk": True, "fk": ""},
                                   {"name": "user_id", "type": "INTEGER", "pk": False, "fk": "users.id"},
                                   {"name": "total", "type": "NUMERIC", "pk": False, "fk": ""},
                                   {"name": "created_at", "type": "TEXT", "pk": False, "fk": ""}]},
    {"name": "audit_log", "columns": [{"name": "message", "type": "TEXT"}, {"name": "created_at", "type": "TEXT"}]},
    {"name": "bad name; DROP", "columns": [{"name": "x", "type": "TEXT"}]},
]}


def test_test_database_has_meaningful_rows_per_table():
    from codereview.trial import testdb
    database = testdb.build(SCHEMA)
    tables = {t["name"]: t for t in database["tables"]}
    assert set(tables) == {"users", "orders", "audit_log"}                               # 名稱不合法的表不建
    assert tables["users"]["rows"][0] == [1, "user1@example.com", "王小明"]
    assert [row[1] for row in tables["orders"]["rows"]] == [1, 2, 1]        # 外鍵指到存在的使用者
    assert [row[2] for row in tables["orders"]["rows"]] == [100, 250, 0]    # 第三筆是邊界:金額 0
    assert testdb.build({})["tables"] == [] and testdb.describe(database)[0]["columns"] == "id、email、name"


def test_queries_really_run_against_the_test_database(sandbox, functions):
    """有測試資料庫時,查詢是真的執行:查得到資料、查不到資料、欄位不存在都看得出來。"""
    from codereview.trial import testdb
    database = testdb.build(SCHEMA)

    def call(symbol, args):
        function = functions[symbol]
        return runner.run_case(sandbox, function["module"], function["name"], {"args": args, "db": database})

    found = call("shop.repo.find_user", {"conn": "@db", "email": "user2@example.com"})
    assert found["status"] == "pass" and found["returned"] == "(2, 'user2@example.com', '陳美華')"
    assert call("shop.repo.find_user", {"conn": "@db", "email": "nobody@example.com"})["returned"] == "None"
    totals = call("shop.repo.order_totals", {"conn": "@db", "user_ids": [1, 2, 9]})
    assert totals["returned"] == "{1: 100, 2: 250, 9: 0}"                   # 使用者 1 有兩筆訂單:100 與 0
    missing = call("shop.repo.apply_coupon", {"conn": "@db", "code": "A001"})
    assert missing["status"] == "error" and "no such table: coupons" in missing["exception"]["message"]
    wrote = call("shop.repo.log", {"conn": "@db", "message": "hello"})      # 寫入只進到這份測試資料
    assert wrote["status"] == "pass" and [op["kind"] for op in wrote["ops"] if op["kind"] != "stub"] == ["sql", "db-commit"]


def test_sql_injection_is_reproduced_against_the_real_test_database(sandbox, functions):
    from codereview.trial import replay, testdb
    function = functions["shop.api.list_orders"]
    case = next(c for c in cases.generate_cases(function, {"inputs": [{"kind": "http"}]},
                                                cases.issues_of(function, FINDINGS)) if c["kind"] == "attack")
    result = runner.run_case(sandbox, function["module"], function["name"],
                             {**json.loads(case["input"]), "db": testdb.build(SCHEMA)})
    assert cases.judge(case, result)["verdict"] == "reproduced"
    assert [hit["kind"] for hit in replay.dangerous(result, case["expect"])] == ["sql"]


# ---- 存成 pytest 測試檔 ----
def test_saved_tests_lock_behaviour_and_fail_until_the_issue_is_fixed(tmp_path, functions):
    """存下來的測試檔真的拿 pytest 跑:一般資料的測試通過;問題資料的測試在修好之前失敗、修好之後通過。"""
    import subprocess
    import sys

    from codereview.trial import replay, testdb

    project = tmp_path / "demo_shop"
    shutil.copytree(DEMO, project)
    database = testdb.build(SCHEMA)
    rows = []
    for symbol, flow in (("shop.repo.find_user", None), ("shop.api.ping", {"inputs": [{"kind": "http"}]})):
        function = functions[symbol]
        row = {**function, "cases": []}
        for case in cases.generate_cases(function, flow, cases.issues_of(function, FINDINGS)):
            if case["id"] not in ("normal", "attack-command"):
                row["cases"].append({**case, "state": "idle", "verdict": ""})
                continue
            result = replay.run(project, function["module"], function["name"], json.loads(case["input"]), database)
            verdict = cases.judge(case, result)
            exc = result.get("exception") or {}
            row["cases"].append({**case, "state": "done", "verdict": verdict["verdict"], "returned": result["returned"],
                                 "error": f"{exc.get('type', '')}:{exc.get('message', '')}" if exc else "",
                                 "ops": [op for op in result["ops"] if op["kind"] != "stub"]})
        rows.append(row)
    text = replay.build_test_file(project, "demo_shop", rows, database)
    assert "def test_shop_repo_find_user_normal():" in text and "is_not_reproducible" in text
    assert "empty" not in text                                               # 沒執行過的不放進去
    assert replay.build_test_file(project, "demo_shop", [{**rows[0], "cases": []}], database) == ""
    target = tmp_path / "test_spot_check.py"
    target.write_text(text, encoding="utf-8")

    def pytest_run():
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(target)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=tmp_path,
                              check=False, timeout=300)      # 結束代碼由下面的斷言自己看;卡住時不要一直等

    before = pytest_run()
    assert "1 failed, 2 passed" in before.stdout, before.stdout + before.stderr     # 指令注入還在:那一個失敗
    api = project / "shop" / "api.py"
    api.write_text(api.read_text(encoding="utf-8").replace(
        'subprocess.check_output("ping -c 1 " + host, shell=True)',
        'subprocess.check_output(["ping", "-c", "1", host])'), encoding="utf-8")
    after = pytest_run()
    assert "3 passed" in after.stdout, after.stdout + after.stderr                   # 修好之後全部通過


# ---- 真實專案常見的寫法都要載得進來 ----
TYPED_PROJECT = {
    "pkg/__init__.py": "",
    "pkg/config.py": (
        "from __future__ import annotations\n"          # 這一行曾經讓整個檔案載入失敗(marshal 被換掉)
        "from dataclasses import dataclass, field\n"
        "from pathlib import Path\n"
        "@dataclass\n"
        "class Config:\n"
        "    root: Path = Path('.')\n"
        "    keywords: list[str] = field(default_factory=lambda: ['a'])\n"
        "@dataclass\n"
        "class Doc:\n"
        "    name: str\n"
        "    size: int\n"),
    "pkg/work.py": (
        "from __future__ import annotations\n"
        "import asyncio\n"                              # asyncio 會繼承 subprocess.Popen
        "import datetime as dt\n"
        "import pickle, tempfile\n"
        "from pathlib import Path\n"
        "from pkg.config import Config, Doc\n"
        "def describe(cfg: Config, docs: list[Doc], when: dt.date | None = None, path: Path | None = None) -> str:\n"
        "    return f'{type(cfg).__name__} {len(cfg.keywords)} {docs[0].name} {docs[0].size} '\\\n"
        "           f'{when.isoformat()} {path.read_text(encoding=\"utf-8\")[:3]}'\n"
        "def untyped(cfg, name):\n"
        "    return type(cfg).__name__ + ':' + name\n"
        "def scratch():\n"
        "    with tempfile.NamedTemporaryFile('w', suffix='.txt', delete=False) as handle:\n"
        "        handle.write('ok')\n"
        "    text = Path(handle.name).read_text()\n"
        "    Path(handle.name).unlink()\n"
        "    return text\n"
        "def unpickle(data: bytes):\n"
        "    return pickle.loads(data)\n"
        "async def later(n: int) -> int:\n"
        "    await asyncio.sleep(0)\n"
        "    return n + 1\n"),
    "src_layout/src/lib/__init__.py": "",
    "src_layout/src/lib/a.py": "from lib import b\ndef twice(n: int) -> int:\n    return b.double(n)\n",
    "src_layout/src/lib/b.py": "def double(n):\n    return n * 2\n",
}


@pytest.fixture(scope="module")
def typed(tmp_path_factory):
    project = tmp_path_factory.mktemp("typed")
    for name, text in TYPED_PROJECT.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    files = [{"path": p.relative_to(project).as_posix(), "language": "python"} for p in project.rglob("*.py")]
    found = {f["symbol"]: f for f in cases.discover_functions(project, files)}
    sandbox = runner.prepare_sandbox(project)
    yield found, sandbox
    runner.remove_sandbox(sandbox)


def _call(typed, symbol, case_id="normal"):
    found, sandbox = typed
    function = found[symbol]
    case = next(c for c in cases.generate_cases(function, None, []) if c["id"] == case_id)
    spec = json.loads(case["input"])
    if function["root"]:
        spec["paths"] = [function["root"]]
    return spec, runner.run_case(sandbox, function["module"], function["name"], spec)


def test_objects_are_built_from_type_annotations(typed):
    spec, result = _call(typed, "pkg.work.describe")
    assert spec["args"] == {"cfg": "@auto", "docs": "@auto", "when": "@auto", "path": "@file"}
    assert result["status"] == "pass", result["exception"]
    assert result["returned"] == "'Config 1 王小明 1 2026-01-15 第一行'"     # 設定物件用預設值建出來,檔案是真的範例檔
    empty_spec, _ = _call(typed, "pkg.work.describe", "empty")
    assert empty_spec["args"]["when"] is None and empty_spec["args"]["path"] is None    # 型別允許 None:空值給 None


def test_untyped_object_parameter_finds_the_class_by_name(typed):
    spec, result = _call(typed, "pkg.work.untyped")
    assert spec["args"]["cfg"] == "@auto" and result["status"] == "pass"
    assert result["returned"] == "'Config:王小明'"          # cfg -> the Config class imported in that module
    found, sandbox = typed
    direct = runner.run_case(sandbox, "pkg.config", "Config", {"args": {}})
    assert direct["status"] == "pass"


def test_standard_library_keeps_working_inside_the_simulation(typed):
    """匯入 .pyc、asyncio、暫存檔都是 Python 自己在做的事,不能被模擬環境擋掉;專案自己呼叫的才攔。"""
    assert _call(typed, "pkg.work.later")[1]["returned"] == "2"             # async 函式也能跑
    assert _call(typed, "pkg.work.scratch")[1]["returned"] == "'ok'"        # 暫存檔寫在測試專用的資料夾
    _spec, result = _call(typed, "pkg.work.unpickle")
    assert result["status"] == "pass" and [op["kind"] for op in result["ops"]] == ["deserialize"]


def test_src_layout_packages_import_each_other(typed):
    found, _sandbox = typed
    function = found["lib.a.twice"]
    assert (function["module"], function["root"]) == ("lib.a", "src_layout/src")
    assert _call(typed, "lib.a.twice")[1]["returned"] == "2"


def test_process_crash_is_reported_as_a_crash(tmp_path):
    project = tmp_path / "proj"
    project.mkdir()
    (project / "boom.py").write_text("import os\ndef die():\n    os._exit(7)\n", encoding="utf-8")
    sandbox = runner.prepare_sandbox(project)
    try:
        result = runner.run_case(sandbox, "boom", "die", {"args": {}})
    finally:
        runner.remove_sandbox(sandbox)
    assert result["status"] == "crash"
    assert cases.judge({"kind": "normal", "expect": []}, result)["verdict"] == "crash"
