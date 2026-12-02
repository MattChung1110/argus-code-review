"""另外十位挑戰者提出的問題(docs/trust/03)。核心只有一個:我改壞了程式,這套工具看得出來嗎?"""
import hashlib
import os
import shutil

import pytest
from factories import FIXTURES, make

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from codereview.ai.providers import FakeProvider  # noqa: E402
from codereview.analyzers import ci_checks  # noqa: E402
from codereview.findings.diff import compare  # noqa: E402
from codereview.findings.scoring import health_score  # noqa: E402
from codereview.models import Severity  # noqa: E402
from codereview.scan import ScanOptions, run_scan  # noqa: E402
from codereview.trust import seeded  # noqa: E402


def quiet(user):
    return {"findings": []}


def _reviews(provider):
    return [call.split("\n", 1)[0] for call in provider.calls if call.startswith("檔案:")]


def _tree_hash(root):
    digest = hashlib.sha256()
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


# ---------- 改壞程式之後 ----------
def test_a_bug_added_between_two_scans_is_reported_scored_and_remembered(sample_project, store):
    first = run_scan(sample_project, store, mode="quick")
    service = sample_project / "app" / "service.py"
    service.write_text(service.read_text(encoding="utf-8").replace("db.get_user(conn, 1)", "db.get_user(conn, missing_id)"),
                       encoding="utf-8")
    second = run_scan(sample_project, store, mode="quick")

    fresh = [f for f in second.diff.new if f.rule_id == "F821"]
    assert fresh and fresh[0].file_path == "app/service.py" and fresh[0].severity == Severity.CRITICAL
    assert second.health < first.health                                     # 分數要動
    assert second.gate["result"] == "fail"                                  # 一執行就當掉的錯誤要擋下來
    changes = second.extra["changes"]
    assert (changes["changed"], changes["added"], changes["removed"], changes["unscanned"]) == (["app/service.py"], [], [], [])
    assert changes["lines"]["changed"] == 1 and changes["lines"]["blind"] == [{"path": "app/service.py", "lines": "6", "count": 1}]
    assert second.extra["firstSeen"][fresh[0].fingerprint] == 0             # 0:這一次出現的

    third = run_scan(sample_project, store, mode="quick")                   # 什麼都沒改再測一次
    assert third.diff.summary()["new"] == 0 and third.extra["changes"]["changed"] == []
    assert third.extra["firstSeen"][fresh[0].fingerprint] == second.scan_id  # 「新增」不見了,但查得到它是哪一次出現的
    assert third.gate["result"] != "pass"                                   # 嚴重問題還在,不能說通過


def test_score_moves_when_a_project_already_has_many_problems():
    crowd = [make(severity=Severity.HIGH, rule_id=f"R{i}") for i in range(60)]
    before = health_score(crowd, total_loc=3000, cycles=3, complex_functions=10)
    after = health_score(crowd + [make(severity=Severity.CRITICAL, rule_id="new")], total_loc=3000, cycles=3,
                         complex_functions=10)
    assert 0 < after < before                    # 舊的算法在這裡兩次都是 0 分


# ---------- AI 的新問題不能被舊問題吃掉 ----------
def _ai(title, start, end, snippet, fingerprint_seed):
    return make(source="ai", rule_id="AI-logic", category="logic", title=title, line_start=start, line_end=end,
                snippet=snippet, symbol="", message=fingerprint_seed)


def test_new_ai_finding_next_to_an_old_one_is_new_when_the_code_changed():
    old = _ai("重試次數沒有上限", 10, 14, "while True:\n    retry()", "old").to_dict()
    source_after = "def run():\n    for attempt in range(limit + 1):\n        retry()\n"
    found = _ai("迴圈多跑一圈,會多扣一次款", 11, 13, "for attempt in range(limit + 1):\n    retry()", "new")
    result = compare([found], [old], set(), sources={"app/db.py": source_after}, unchanged=set(),
                     ai_reviewed={"app/db.py"})
    assert [f.title for f in result.new] == ["迴圈多跑一圈,會多扣一次款"] and not result.persisting
    assert result.fixed and result.fixed[0]["title"] == "重試次數沒有上限"   # 舊的那段程式已經不在了


def test_reworded_ai_finding_on_unchanged_code_is_still_the_same_issue():
    code = "while True:\n    retry()"
    old = _ai("重試次數沒有上限", 10, 14, code, "old").to_dict()
    found = _ai("沒有設定最多重試幾次,可能卡死", 9, 15, code, "new")
    result = compare([found], [old], set(), sources={"app/db.py": f"def run():\n    {code}\n"}, unchanged=set(),
                     ai_reviewed={"app/db.py"})
    assert not result.new and len(result.persisting) == 1
    assert result.lineage[found.fingerprint] == old["fingerprint"]


# ---------- 改了 A,匯入 A 的 B 也要重新送 AI ----------
def test_files_importing_a_changed_file_are_reviewed_again(tmp_path, store):
    project = tmp_path / "shop"
    (project / "shop").mkdir(parents=True)
    (project / "shop" / "__init__.py").write_text("", encoding="utf-8")
    (project / "shop" / "prices.py").write_text("def total(items):\n    return sum(items)\n", encoding="utf-8")
    (project / "shop" / "orders.py").write_text(
        "from shop import prices\n\n\ndef bill(items):\n    return prices.total(items)\n", encoding="utf-8")
    (project / "shop" / "notes.py").write_text("def note():\n    return 'ok'\n", encoding="utf-8")
    provider = FakeProvider(quiet)
    run_scan(project, store, provider=provider)
    before = len(_reviews(provider))
    (project / "shop" / "prices.py").write_text("def total(items, tax):\n    return sum(items) * tax\n", encoding="utf-8")
    second = run_scan(project, store, provider=provider)
    again = sorted(_reviews(provider)[before:])
    assert again == ["檔案:shop/orders.py", "檔案:shop/prices.py"]          # notes.py 和這次的修改無關,沿用
    assert second.extra["aiRecheck"] == ["shop/orders.py"]


# ---------- 檢查變少了要講 ----------
def test_gate_warns_when_a_check_that_ran_last_time_did_not_run(sample_project, store):
    run_scan(sample_project, store, provider=FakeProvider(quiet))            # 標準:有 AI
    quick = run_scan(sample_project, store, mode="quick")                    # 快速:沒有 AI
    assert "AI 審查" in quick.extra["lostChecks"]
    assert quick.gate["result"] != "pass"
    assert any("這次沒有執行的檢查" in reason["text"] for reason in quick.gate["reasons"])


# ---------- 植入測試 ----------
@pytest.fixture(scope="module")
def planted(tmp_path_factory):
    project = tmp_path_factory.mktemp("seeded") / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    before = _tree_hash(project)
    result = seeded.run(project)
    return project, before, result


def test_seeded_bugs_are_planted_in_a_copy_and_the_project_is_untouched(planted):
    project, before, result = planted
    assert _tree_hash(project) == before
    assert result["total"]["planted"] >= 5 and result["newFindings"] > 0
    assert result["scoreAfter"] < result["scoreBefore"]


def test_seeded_security_bugs_are_caught_and_misses_are_reported_honestly(planted):
    _project, _before, result = planted
    security = next(k for k in result["kinds"] if k["kind"] == "security")
    assert security["planted"] == 5 and security["caught"] == 5
    assert sum(k["planted"] for k in result["kinds"]) == result["total"]["planted"]
    assert all(seed["outcome"] in ("caught", "weak", "missed") for seed in result["seeds"])
    assert any("副本" in note for note in result["notes"])


def test_seeded_mutations_keep_files_compilable(tmp_path):
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    seeds = seeded.plant(project)
    assert {seeded.OPERATORS[s.operator][0] for s in seeds} >= {"security"}
    for path in project.rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


# ---------- 基本的 CI 檢查 ----------
def _project_with_tests(tmp_path, body):
    project = tmp_path / "calc"
    (project / "tests").mkdir(parents=True)
    (project / "calc.py").write_text(body, encoding="utf-8")
    (project / "tests" / "test_calc.py").write_text(
        "import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))\n"
        "from calc import is_adult\n\n\ndef test_adult():\n    assert is_adult(18)\n\n\n"
        "def test_child():\n    assert not is_adult(17)\n", encoding="utf-8")
    return project


def test_project_tests_catch_a_logic_bug_that_rules_cannot_see(tmp_path, store):
    project = _project_with_tests(tmp_path, "def is_adult(age):\n    return age >= 18\n")
    good = run_scan(project, store, mode="quick", options=ScanOptions(run_tests=True))
    assert good.extra["projectTests"]["state"] == "passed" and good.extra["projectTests"]["passed"] == 2
    before = _tree_hash(project)

    (project / "calc.py").write_text("def is_adult(age):\n    return age > 18\n", encoding="utf-8")   # 邊界寫錯
    plain = run_scan(project, store, mode="quick")
    assert not [f for f in plain.diff.new if f.file_path == "calc.py"]         # 規則看不出來
    tested = run_scan(project, store, mode="quick", options=ScanOptions(run_tests=True))
    failing = [f for f in tested.findings if f.rule_id == "CI002"]
    assert len(failing) == 1 and failing[0].file_path == "tests/test_calc.py" and "test_adult" in failing[0].title
    assert failing[0].status == "new" and tested.extra["projectTests"]["failed"] == 1
    assert tested.extra["trust"][failing[0].fingerprint]["tier"] == "confirmed"   # 測試失敗是觀察到的事實
    assert not list(project.rglob("__pycache__")) and not (project / ".pytest_cache").exists()
    (project / "calc.py").write_text("def is_adult(age):\n    return age >= 18\n", encoding="utf-8")
    assert _tree_hash(project) == before                                        # 專案沒有被留下任何東西


def test_tests_are_not_run_unless_the_project_asks(tmp_path, store):
    project = _project_with_tests(tmp_path, "def is_adult(age):\n    return age >= 18\n")
    result = run_scan(project, store, mode="quick")
    assert result.extra["projectTests"]["state"] == "off" and result.extra["tools"]["tests"] == "skipped"


def test_missing_ci_configuration_is_reported_for_real_projects(tmp_path):
    paths = [f"app/m{i}.py" for i in range(6)]
    assert [f.rule_id for f in ci_checks.pipeline_findings(tmp_path, paths)] == ["CI001"]
    (tmp_path / ".github" / "workflows").mkdir(parents=True)
    (tmp_path / ".github" / "workflows" / "ci.yml").write_text("on: push\n", encoding="utf-8")
    assert ci_checks.pipeline_findings(tmp_path, paths) == []
    assert ci_checks.pipeline_findings(tmp_path / "small", paths[:2]) == []
