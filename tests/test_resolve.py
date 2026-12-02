"""第三輪挑戰留下來的八件事,逐項的驗證(docs/trust/04)。"""
import json
import os
import shutil
import sys

import pytest
from factories import FIXTURES

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from codereview.dataflow import taint  # noqa: E402
from codereview.desktop.settings import Settings  # noqa: E402
from codereview.scan import ScanOptions, run_scan  # noqa: E402
from codereview.storage.db import Scan  # noqa: E402
from codereview.storage.migrate import upgrade  # noqa: E402
from codereview.trust import seeded  # noqa: E402


def _rules(text, module="app.views", external=None):
    return sorted((f.rule_id, f.line_start) for f in taint.analyze_python("app/views.py", text, module, external=external)[1])


# ---------- 資料流:繞一層也追得到 ----------
def test_taint_follows_input_through_another_function():
    code = ("from flask import request\n\n\ndef read(name):\n    return open('/var/files/' + name).read()\n\n\n"
            "def download():\n    return read(request.args.get('name'))\n")
    assert _rules(code) == [("TAINT-PATH", 9)]


def test_taint_follows_input_through_two_calls_and_a_return_value():
    code = ("from urllib.request import urlopen\n\nfrom flask import request\n\n\n"
            "def target():\n    return request.args.get('url')\n\n\n"
            "def fetch(url):\n    return urlopen(url).read()\n\n\n"
            "def relay(url):\n    return fetch(url)\n\n\n"
            "def handle():\n    return relay(target())\n")
    assert ("TAINT-SSRF", 19) in _rules(code)


def test_taint_follows_input_stored_on_the_object_and_passed_to_the_constructor():
    stored = ("from urllib.request import urlopen\n\nfrom flask import request\n\n\nclass Job:\n"
              "    def prepare(self):\n        self.url = request.args.get('url')\n\n"
              "    def run(self):\n        return urlopen(self.url).read()\n")
    assert _rules(stored) == [("TAINT-SSRF", 11)]
    built = ("from urllib.request import urlopen\n\nfrom flask import request\n\n\nclass Job:\n"
             "    def __init__(self, url):\n        self.url = url\n\n"
             "    def run(self):\n        return urlopen(self.url).read()\n\n\n"
             "def start():\n    return Job(request.args.get('url')).run()\n")
    assert _rules(built) == [("TAINT-SSRF", 15)]


def test_taint_follows_input_parked_in_a_module_variable_and_across_files():
    parked = ("from urllib.request import urlopen\n\nfrom flask import request\n\nLAST = {}\n\n\n"
              "def remember():\n    LAST['url'] = request.args.get('url')\n\n\n"
              "def fetch():\n    return urlopen(LAST['url']).read()\n")
    assert _rules(parked) == [("TAINT-SSRF", 13)]
    shared = taint.project_summaries({
        "app/reports.py": ("def read_export(name):\n    return open('/var/exports/' + name).read()\n", "app.reports"),
        "app/views.py": ("x = 1\n", "app.views")})
    caller = "from flask import request\n\nfrom app.reports import read_export\n\n\ndef download():\n    return read_export(request.args.get('name'))\n"
    assert _rules(caller, external=shared) == [("TAINT-PATH", 7)]


def test_safe_helpers_are_not_reported():
    code = ("from flask import request\n\n\ndef read(name):\n    return open('/var/files/' + name).read()\n\n\n"
            "def fixed():\n    return read('README.md')\n\n\n"
            "def checked():\n    return read(str(int(request.args.get('id'))))\n")
    assert _rules(code) == []
    assert taint.numeric_sql_lines(
        "def user(conn, raw):\n    user_id = int(raw)\n    return conn.execute('SELECT * FROM users WHERE id = %d' % user_id)\n") == {3}
    assert taint.numeric_sql_lines(
        "def user(conn, raw):\n    return conn.execute('SELECT * FROM users WHERE id = %s' % raw)\n") == set()


# ---------- 行為基準:沒有測試也能發現邏輯改壞了 ----------
GOOD = ("def shipping_fee(total):\n    if total >= 1000:\n        return 0\n    return 60\n\n\n"
        "def label(count):\n    return 'many' if count > 1 else 'few'\n")


@pytest.fixture
def shop(tmp_path):
    project = tmp_path / "shop"
    project.mkdir()
    (project / "pricing.py").write_text(GOOD, encoding="utf-8")
    return project


def test_behaviour_baseline_catches_a_flipped_condition_and_points_at_unexercised_lines(shop, store):
    options = ScanOptions(behaviour=True)
    first = run_scan(shop, store, mode="quick", options=options)
    state = first.extra["behaviour"]
    assert state["functions"] == 2 and state["ran"] == 6 and state["changed"] == 0
    assert not [f for f in first.findings if f.rule_id.startswith("BEH")]

    (shop / "pricing.py").write_text(GOOD.replace("count > 1", "count < 1"), encoding="utf-8")     # 條件寫反
    plain = run_scan(shop, store, mode="quick")                                                   # 不做行為比對
    assert not [f for f in plain.diff.new if f.file_path == "pricing.py"]                          # 規則看不出來
    assert plain.extra["changes"]["lines"] == {"known": True, "dynamic": False, "changed": 1, "exercised": 0,
                                               "blind": [{"path": "pricing.py", "lines": "8", "count": 1}]}
    assert any("這次沒有執行的檢查" in r["text"] for r in plain.gate["reasons"])                     # 少做了行為比對要講

    (shop / "pricing.py").write_text(GOOD.replace("count > 1", "count <= 1"), encoding="utf-8")
    second = run_scan(shop, store, mode="quick", options=options)
    found = [f for f in second.findings if f.rule_id.startswith("BEH")]
    assert len(found) == 1 and found[0].symbol == "pricing.label" and found[0].status == "new"
    assert "基準是" in found[0].message and second.extra["behaviour"]["ran"] == 6
    assert second.extra["changes"]["lines"]["exercised"] == 1 and second.extra["changes"]["lines"]["blind"] == []

    third = run_scan(shop, store, mode="quick", options=options)                 # 沒改:不重跑,但問題還在
    kept = [f for f in third.findings if f.rule_id.startswith("BEH")]
    assert third.extra["behaviour"]["ran"] == 0 and len(kept) == 1 and kept[0].status == "persisting"

    store.set_mark(shop, kept[0].fingerprint, "accepted_risk", "故意改的")        # 確認是故意的 → 換基準
    fourth = run_scan(shop, store, mode="quick", options=options)
    assert not [f for f in fourth.findings if f.rule_id.startswith("BEH")]
    (shop / "pricing.py").write_text(GOOD, encoding="utf-8")                      # 改回原本的寫法,現在反而和新基準不同
    fifth = run_scan(shop, store, mode="quick", options=options)
    assert [f.symbol for f in fifth.findings if f.rule_id.startswith("BEH")] == ["pricing.label"]


def test_behaviour_check_reports_a_file_that_no_longer_loads_once(shop, store):
    options = ScanOptions(behaviour=True)
    run_scan(shop, store, mode="quick", options=options)
    (shop / "pricing.py").write_text("RATE = undefined_rate\n\n\n" + GOOD, encoding="utf-8")
    second = run_scan(shop, store, mode="quick", options=options)
    found = [f for f in second.findings if f.rule_id.startswith("BEH")]
    assert [f.rule_id for f in found] == ["BEH003"] and "載入就失敗" in found[0].title
    assert not list(shop.rglob("__pycache__"))                                    # 專案沒有被留下任何東西


# ---------- 不在檢測範圍的檔案改了要講 ----------
def test_changes_in_excluded_folders_are_reported_and_the_gate_warns(sample_project, store):
    generated = sample_project / "generated"
    generated.mkdir()
    (generated / "client.py").write_text("VALUE = 1\n", encoding="utf-8")
    options = ScanOptions(excludes=("generated",))
    first = run_scan(sample_project, store, mode="quick", options=options)
    assert "generated/client.py" in first.extra["outsideScope"]
    again = run_scan(sample_project, store, mode="quick", options=options)
    assert again.extra["changes"]["unscanned"] == []
    (generated / "client.py").write_text("VALUE = eval(input())\n", encoding="utf-8")
    third = run_scan(sample_project, store, mode="quick", options=options)
    assert third.extra["changes"]["unscanned"] == ["generated/client.py"] and third.extra["changes"]["changed"] == []
    assert third.gate["result"] != "pass" and any("不在檢測範圍" in r["text"] for r in third.gate["reasons"])


# ---------- 舊紀錄補齊:分數可以比、第幾版出現查得到 ----------
def test_old_scans_are_rescored_and_first_seen_is_rebuilt(sample_project, store):
    first = run_scan(sample_project, store, mode="quick")
    service = sample_project / "app" / "service.py"
    service.write_text(service.read_text(encoding="utf-8") + "\n\ndef broken():\n    return missing_name\n", encoding="utf-8")
    second = run_scan(sample_project, store, mode="quick")
    with Session(store.engine) as session:                         # 弄成加入這些機制之前的樣子
        for scan in session.scalars(select(Scan)):
            extra = json.loads(scan.extra_json)
            for key in ("scoreVersion", "firstSeen", "scoreBreakdown"):
                extra.pop(key, None)
            scan.extra_json, scan.health_score = json.dumps(extra), 0.0
        session.commit()
    assert [h["health_score"] for h in store.scans_of(sample_project)] == [0.0, 0.0]
    assert upgrade(store) == {"scans": 2, "projects": 1} and upgrade(store) == {"scans": 0, "projects": 0}
    scores = [h["health_score"] for h in store.scans_of(sample_project)]
    assert scores == [first.health, second.health] and scores[1] < scores[0]
    rebuilt = store.scan_info(second.scan_id)["extra"]
    new_fp = next(f.fingerprint for f in second.findings if f.rule_id == "F821")
    old_fp = next(f.fingerprint for f in second.findings if f.status == "persisting")
    assert rebuilt["firstSeen"][new_fp] == second.scan_id and rebuilt["firstSeen"][old_fp] == first.scan_id
    assert rebuilt["scoreV1"] == 0.0
    history = store.scans_of(sample_project)
    assert history[0]["first"] and history[1]["new"] >= 1 and not history[1]["first"]


# ---------- 植入測試:可以重現、有信賴區間、繞一層的也測 ----------
def test_seeded_sampling_is_reproducible_and_spreads_over_kinds(tmp_path):
    def planted(seed):
        project = tmp_path / f"copy{seed}" / "demo_shop"
        shutil.copytree(FIXTURES / "demo_shop", project)
        return [(s.operator, s.path, s.line) for s in seeded.plant(project, seed=seed)]

    again = tmp_path / "again" / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", again)
    assert planted(7) == [(s.operator, s.path, s.line) for s in seeded.plant(again, seed=7)]
    kinds = {seeded.OPERATORS[operator][0] for operator, _path, _line in planted(1)}
    assert {"security", "indirect", "other"} <= kinds               # 直接的、繞一層的、其他語言的都有
    low, high = seeded.wilson(6, 23)
    assert 0.12 < low < 0.14 and 0.45 < high < 0.47 and seeded.wilson(0, 0) == (0.0, 1.0)


def test_seeded_run_reports_intervals_and_catches_indirect_flows(tmp_path):
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    result = seeded.run(project, seed=3)
    by_kind = {k["kind"]: k for k in result["kinds"]}
    assert by_kind["security"]["caught"] == by_kind["security"]["planted"] == 5
    assert by_kind["indirect"]["planted"] == 4 and by_kind["indirect"]["caught"] == 4
    assert by_kind["other"]["caught"] >= 2 and "到" in result["total"]["interval"]
    missed = [s for s in result["seeds"] if s["kind"] == "indirect" and s["outcome"] != "caught"]
    assert missed == []
    assert result["seed"] == 3 and result["behaviourState"]["functions"] > 0


# ---------- 執行測試的防護 ----------
def test_project_tests_cannot_write_outside_the_copy_or_reach_the_network(tmp_path, store):
    project = tmp_path / "leaky"
    (project / "tests").mkdir(parents=True)
    outside = tmp_path / "outside.txt"
    (project / "app.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    (project / "tests" / "test_leaky.py").write_text(
        "import socket\n\n\n"
        f"def test_writes_outside():\n    open(r'{outside}', 'w').write('x')\n\n\n"
        "def test_calls_out():\n    socket.create_connection(('93.184.216.34', 80), timeout=2)\n\n\n"
        "def test_tmp_is_fine(tmp_path):\n    (tmp_path / 'a.txt').write_text('ok')\n    assert (tmp_path / 'a.txt').read_text() == 'ok'\n",
        encoding="utf-8")
    result = run_scan(project, store, mode="quick", options=ScanOptions(run_tests=True))
    tests = result.extra["projectTests"]
    assert (tests["passed"], tests["failed"]) == (1, 2) and tests["guarded"] and not outside.exists()
    messages = " ".join(f["message"] for f in tests["failures"])
    assert "PermissionError" in messages and "ConnectionRefusedError" in messages


def test_custom_test_command_and_missing_python_are_handled(tmp_path, store):
    project = tmp_path / "other"
    project.mkdir()
    (project / "app.py").write_text("def one():\n    return 1\n", encoding="utf-8")
    ok = run_scan(project, store, mode="quick", options=ScanOptions(run_tests=True, test_command=f"{sys.executable} -c \"print(1)\""))
    assert ok.extra["projectTests"]["state"] == "passed" and not ok.extra["projectTests"]["guarded"]
    bad = run_scan(project, store, mode="quick",
                   options=ScanOptions(run_tests=True, test_command=f"{sys.executable} -c \"import sys; print('boom'); sys.exit(3)\""))
    failing = [f for f in bad.findings if f.rule_id == "CI002"]
    assert bad.extra["projectTests"]["state"] == "failed" and len(failing) == 1 and "boom" in failing[0].message


# ---------- function-level nodes for the graph ----------
def test_symbols_are_extracted_for_python_and_other_languages():
    from codereview.desktop import symbols

    py = symbols.extract("a.py", "python", "def one():\n    pass\n\n\nclass Box:\n    def open(self):\n        pass\n")
    assert [(name, kind) for name, kind, _s, _e in py] == [("one", "function"), ("Box", "class"), ("Box.open", "method")]
    js = symbols.extract("a.js", "javascript", "function load(x) {\n  return x;\n}\nconst save = (y) => y;\nclass Cart {\n  add(item) {\n  }\n}\n")
    assert [name for name, *_ in js] == ["load", "save", "Cart", "add"] and js[0][3] == 3
    go = symbols.extract("a.go", "go", "package a\n\nfunc (s *Shop) Total(n int) int {\n\treturn n\n}\n\ntype Shop struct {\n}\n")
    assert [name for name, *_ in go] == ["Total", "Shop"]
    assert symbols.extract("a.py", "python", "def broken(:\n") == []


def test_scan_stores_symbols_and_the_graph_gets_function_nodes(qt_app, store, sample_project, tmp_path):
    from codereview.desktop.backend import Backend
    from test_trust import _desktop_scan

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    _desktop_scan(backend, sample_project)
    rows = backend.neuroSymbols
    blocks = backend.neuro.blocks()
    by_path = {blocks[row["i"]]["path"]: row for row in rows}
    assert by_path["app/db.py"]["n"] == 2 and by_path["app/service.py"]["n"] == 1
    assert by_path["app/db.py"]["hot"]                                     # the SQL finding sits inside get_user
    names = {item["name"]: item["issues"] for item in backend.fileSymbols("app/db.py")}
    assert set(names) == {"get_user", "audit"} and names["get_user"] >= 1


# ---------- spending AI tokens on what rules cannot do ----------
BRANCHY = ("def fee(kind, amount):\n    if kind == 'vip-gold':\n        return amount * 0\n"
           "    if kind == 'bulk-order':\n        return amount * 2\n    return amount * 5\n\n\n"
           "def handler():\n    from flask import request\n    return fee(request.args.get('kind'), 3)\n")


def _designer(calls):
    def answer(user):
        calls.append(user)
        if user.startswith("函式:") and "fee(" in user.split("已經在用的輸入", 1)[0]:      # 第 15 代起函式簽名放在標記之間
            return {"cases": [{"label": "金卡", "args_json": json.dumps({"kind": "vip-gold", "amount": 7})},
                              {"label": "壞掉的", "args_json": "not json"},
                              {"label": "多餘的參數", "args_json": json.dumps({"nope": 1})}]}
        return {"findings": [], "cases": []}
    return answer


def test_deep_scan_asks_ai_for_inputs_that_reach_more_branches(tmp_path, store):
    from codereview.ai.providers import FakeProvider

    project = tmp_path / "billing"
    project.mkdir()
    (project / "fees.py").write_text(BRANCHY, encoding="utf-8")
    calls: list[str] = []
    provider = FakeProvider(_designer(calls))
    options = ScanOptions(behaviour=True)
    first = run_scan(project, store, mode="full", provider=provider, options=options)
    state = first.extra["behaviour"]
    assert state["aiCases"]["fees.fee"]["cases"] == [{"label": "金卡", "args": {"kind": "vip-gold", "amount": 7}}]
    assert state["aiAsked"] == 1 and "fees.fee|ai1" in state["baseline"]
    asked = sum(1 for call in calls if call.startswith("函式:"))

    (project / "fees.py").write_text(BRANCHY.replace("amount * 0", "amount * 1"), encoding="utf-8")   # only the gold branch
    second = run_scan(project, store, mode="full", provider=provider, options=options)
    found = [f for f in second.findings if f.rule_id.startswith("BEH")]
    assert [f.symbol for f in found] == ["fees.fee"] and "AI 設計的資料" in found[0].message
    assert sum(1 for call in calls if call.startswith("函式:")) == asked          # not asked again: same parameters
    assert second.extra["changes"]["lines"]["blind"] == []                        # the changed line was executed

    review = next(call for call in reversed(calls) if call.startswith("檔案:fees.py") and "規則引擎" in call)
    assert "改過的是第 3 行" in review and "確認呼叫者的身分" in review              # changed lines + access control
    assert next(row for row in __import__("codereview.trust.coverage", fromlist=["matrix"]).matrix(
        second.extra["tools"], "full") if row["id"] == "A01")["level"] == "partial"

    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "fees.py").write_text(BRANCHY, encoding="utf-8")
    run_scan(plain, store, mode="quick", options=options)
    (plain / "fees.py").write_text(BRANCHY.replace("amount * 0", "amount * 1"), encoding="utf-8")
    without = run_scan(plain, store, mode="quick", options=options)
    assert not [f for f in without.findings if f.rule_id.startswith("BEH")]       # the fixed inputs never reach that branch
    assert without.extra["changes"]["lines"]["blind"] == [{"path": "fees.py", "lines": "3", "count": 1}]


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_function_call_links_connect_functions_across_files():
    from codereview.desktop import symbols

    sources = {
        "shop/prices.py": "def total(items):\n    return sum(items)\n\n\nclass Tax:\n    def rate(self):\n        return 5\n\n    def apply(self, n):\n        return n * self.rate()\n",
        "shop/orders.py": "from shop import prices\n\n\ndef bill(items):\n    return prices.total(items) + helper()\n\n\ndef helper():\n    return 0\n",
    }
    found = symbols.extract_all([{"path": p, "language": "python"} for p in sources], sources)
    links = symbols.call_links(found, sources, {"shop/orders.py": {"shop/prices.py"}})
    names = {(a, found[a][i][0], b, found[b][j][0]) for a, i, b, j in links}
    assert names == {("shop/orders.py", "bill", "shop/prices.py", "total"), ("shop/orders.py", "bill", "shop/orders.py", "helper"),
                     ("shop/prices.py", "Tax.apply", "shop/prices.py", "Tax.rate")}


def test_five_modes_split_the_work(tmp_path, store):
    from codereview.ai.providers import FakeProvider
    from codereview.checks import catalog
    from codereview.scan import AI_MODES, MODES

    assert MODES == ("quick", "dynamic", "standard", "deep", "full") and AI_MODES == MODES[2:]
    project = tmp_path / "billing"
    project.mkdir()
    (project / "fees.py").write_text(BRANCHY, encoding="utf-8")
    calls: list[str] = []
    provider = FakeProvider(_designer(calls))
    deep = run_scan(project, store, mode="deep", provider=provider, options=ScanOptions(behaviour=True))
    assert not any(call.startswith("函式:") for call in calls)                 # designing inputs belongs to "full"
    assert not deep.extra["behaviour"]["aiCases"] and deep.extra["tools"]["ai"] == "ran"
    dynamic = run_scan(project, store, mode="dynamic", options=ScanOptions(behaviour=True))
    assert dynamic.extra["tools"]["ai"] == "skipped" and dynamic.extra["tools"]["behaviour"] == "ran"
    ranks = catalog.MODE_RANK
    assert ranks["quick"] < ranks["dynamic"] < ranks["standard"] < ranks["deep"] < ranks["full"]


def test_functions_can_be_found_by_name_for_the_graph(qt_app, store, sample_project, tmp_path):
    from codereview.desktop.backend import Backend
    from test_trust import _desktop_scan

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    _desktop_scan(backend, sample_project)
    hits = backend.searchSymbols("user")
    assert [h["name"] for h in hits] == ["get_user", "count_users"]           # names starting with the text come first
    blocks = backend.neuro.blocks()
    assert blocks[hits[0]["node"]]["path"] == "app/db.py" and hits[0]["issues"] >= 1
    assert backend.searchSymbols("u") == []
    calls = backend.neuroCalls                                                # service.count_users -> db.get_user and back
    paths = {(blocks[a]["path"], blocks[b]["path"]) for a, _i, b, _j in calls}
    assert ("app/service.py", "app/db.py") in paths and ("app/db.py", "app/service.py") in paths
