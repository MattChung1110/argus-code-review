"""第四批檢查:每一種都要抓得到該抓的,而且放過安全的寫法。"""
from __future__ import annotations

import ast
import json

from codereview.analyzers import deep_checks
from codereview.reports import sbom
from codereview.scan import run_scan
from codereview.trust import benchmark, coverage


def rules(code: str, path: str = "m.py") -> list[str]:
    return [f.rule_id for f in deep_checks.python_findings(path, code, "m")[0]]


def test_cognitive_complexity_follows_the_published_increments():
    simple = ast.parse("def f(a):\n    if a:\n        return 1\n    return 2\n").body[0]
    assert deep_checks.cognitive_complexity(simple) == (1, 1)
    nested = ast.parse("def f(a, b):\n    for x in a:\n        if x:\n            while b:\n                b -= 1\n").body[0]
    assert deep_checks.cognitive_complexity(nested) == (1 + 2 + 3, 3)            # 每多一層,多加一層的數字
    chain = ast.parse("def f(a):\n    if a == 1:\n        return 1\n    elif a == 2:\n        return 2\n    else:\n        return 3\n").body[0]
    assert deep_checks.cognitive_complexity(chain)[0] == 3                        # if、elif、else 各 1,不加巢狀
    logic = ast.parse("def f(a, b, c):\n    return a and b and c\n").body[0]
    assert deep_checks.cognitive_complexity(logic)[0] == 1                        # 一串 and 只算一次


def test_hard_to_read_function_is_reported_and_a_flat_one_is_not():
    deep = "def f(a, b, c, d):\n" + "".join(
        f"{'    ' * (i + 1)}if a > {i}:\n" for i in range(8)) + "    " * 9 + "return 1\n"
    assert "CPX001" in rules(deep)
    assert rules("def f(a):\n    if a:\n        return 1\n    return 2\n") == []
    assert rules("def f(a, b, c, d, e, f, g, h):\n    return a\n") == ["CPX002"]


def test_unreachable_code():
    assert rules("def f(o):\n    return o.total\n    o.save()\n") == ["DEAD002"]
    assert rules("def f(o):\n    if o.closed:\n        return 1\n    o.save()\n    return 2\n") == []


def test_nested_quantifier_detection():
    for bad in (r"^(\w+\s?)+$", r"(a+)+", r"(x*)*y", r"([a-z]+)*$", r"(ab+){2,}"):
        assert deep_checks.nested_quantifier(bad), bad
    for good in (r"^(\d{3})-(\d+)$", r"(ab)+", r"\w+@\w+\.com", r"[a-z+*]+", r"(a|b)+", r"\(\w+\)+"):
        assert not deep_checks.nested_quantifier(good), good
    assert rules("import re\n\n\ndef f(t):\n    return re.match(r'(a+)+$', t)\n") == ["REDOS001"]


def test_fail_open_and_error_leak():
    assert rules("def is_allowed(u):\n    try:\n        return look(u)\n    except Exception:\n        return True\n") == ["EXC001"]
    assert rules("def is_allowed(u):\n    try:\n        return look(u)\n    except Exception:\n        return False\n") == []
    assert rules("def load(u):\n    try:\n        return look(u)\n    except Exception:\n        return True\n") == []     # 不是做檢查的函式
    leak = "@app.route('/r')\ndef r():\n    try:\n        return build()\n    except Exception as e:\n        return {'error': str(e)}, 500\n"
    assert rules(leak) == ["EXC002"]
    assert rules(leak.replace("str(e)", "'internal error'")) == []


def test_upload_and_check_then_act():
    upload = "def up(request):\n    f = request.files['file']\n    f.save('/srv/' + f.filename)\n"
    assert rules(upload) == ["UPL001"]
    assert rules("from werkzeug.utils import secure_filename\n\n\ndef up(request):\n    f = request.files['file']\n"
                 "    f.save('/srv/' + secure_filename(f.filename))\n") == []
    race = "def withdraw(a, n):\n    if a.balance >= n:\n        a.balance = a.balance - n\n        a.save()\n"
    assert rules(race) == ["RACE002"]
    assert rules("def withdraw(a, n):\n    with lock:\n        if a.balance >= n:\n            a.balance = a.balance - n\n            a.save()\n") == []
    assert rules("def bump(a, n):\n    if a.count >= n:\n        a.count = a.count - n\n") == []      # 沒有存回去:只是記憶體裡的物件


def test_tests_without_checks():
    assert rules("def test_runs():\n    total = sum([1, 2])\n    print(total)\n", "tests/test_a.py") == ["TST001"]
    assert rules("def test_ok():\n    assert sum([1, 2]) == 3\n", "tests/test_a.py") == []
    assert rules("import pytest\n\n\ndef test_raises():\n    with pytest.raises(ValueError):\n        int('x')\n", "tests/test_a.py") == []


def test_missing_auth_uses_the_projects_own_routes_as_the_baseline():
    code = ("@app.route('/a', methods=['POST'])\n@login_required\ndef create():\n    return 1\n\n\n"
            "@app.route('/b', methods=['DELETE'])\ndef remove():\n    return 1\n\n\n"
            "@app.route('/login', methods=['POST'])\ndef login():\n    return 1\n\n\n"
            "@app.route('/list')\ndef listing():\n    return 1\n")
    routes = deep_checks.python_findings("api.py", code, "api")[1]
    assert [(r["name"], r["mutating"], r["auth"]) for r in routes] == [
        ("create", True, True), ("remove", True, False), ("login", True, False), ("listing", False, False)]
    found = deep_checks.auth_findings(routes)
    assert [(f.rule_id, f.symbol) for f in found] == [("AUTH001", "api.remove")]           # login 本來就公開;GET 不報
    nobody = [r for r in routes if not r["auth"]]
    assert [f.rule_id for f in deep_checks.auth_findings(nobody)] == ["AUTH002"]            # 整個專案都沒有:只提醒一次


def test_dead_code_is_reported_only_when_nothing_mentions_the_name():
    sources = {"a.py": "def used():\n    return 1\n\n\ndef orphan():\n    return 2\n\n\ndef named_in_config():\n    return 3\n\n\n"
                       "@app.route('/x')\ndef routed():\n    return 4\n\n\nclass Model(Base):\n    pass\n",
               "b.py": "from a import used\n\nprint(used())\n"}
    found = deep_checks.dead_code_findings(sources, "entry = a:named_in_config")
    assert [f.title.rsplit(":", 1)[-1] for f in found] == ["orphan"]


def test_dependency_declarations_are_compared_with_imports(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests==2.31.0\nPyYAML>=6\nleftpad==1.0\npytest==8.0\n", encoding="utf-8")
    sources = {"app.py": "import os\nimport requests\nimport yaml\nimport numpy\nfrom . import helper\n\ntry:\n    import ujson\nexcept ImportError:\n    ujson = None\n",
               "helper.py": "import app\n", "tests/test_app.py": "import hypothesis\n"}
    found, state = deep_checks.dependency_findings(tmp_path, sources)
    assert state == "ran"
    assert sorted((f.rule_id, f.title.rsplit(":", 1)[-1]) for f in found) == [("DEP001", "numpy"), ("DEP002", "leftpad")]
    assert deep_checks.dependency_findings(tmp_path / "nowhere", sources) == ([], "skipped")      # 沒有宣告的檔案:不檢查


def test_workflow_supply_chain_rules(tmp_path):
    folder = tmp_path / ".github" / "workflows"
    folder.mkdir(parents=True)
    (folder / "ci.yml").write_text(
        "on: push\njobs:\n  build:\n    runs-on: ubuntu-latest\n    steps:\n      - uses: actions/checkout@v4\n"
        "      - uses: someone/deploy-action@v2\n      - uses: other/tool@0123456789abcdef0123456789abcdef01234567\n", encoding="utf-8")
    assert sorted(f.rule_id for f in deep_checks.workflow_findings(tmp_path)) == ["CFG-GHA-NOPERM", "CFG-GHA-TAG"]
    (folder / "ci.yml").write_text("on: push\npermissions:\n  contents: read\njobs:\n  build:\n    steps:\n      - uses: actions/checkout@v4\n",
                                   encoding="utf-8")
    assert deep_checks.workflow_findings(tmp_path) == []


def test_sbom_lists_declared_packages_in_cyclonedx(tmp_path):
    (tmp_path / "requirements.txt").write_text("requests==2.31.0\nflask\n", encoding="utf-8")
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {"react": "^18.2.0"}, "devDependencies": {"@types/node": "20.1.0"}}),
                                           encoding="utf-8")
    document = sbom.build(tmp_path)
    assert document["bomFormat"] == "CycloneDX" and document["specVersion"] == "1.6"
    by_name = {c["name"]: c for c in document["components"]}
    assert by_name["requests"]["purl"] == "pkg:pypi/requests@2.31.0" and by_name["requests"]["version"] == "2.31.0"
    assert "version" not in by_name["flask"] and by_name["flask"]["purl"] == "pkg:pypi/flask"      # 沒鎖版本:不編一個版本出來
    # ^18.2.0 是範圍,不是一個確定的版本:和上面的 flask 一樣不編版本;寫死的 20.1.0 才有
    assert by_name["react"]["purl"] == "pkg:npm/react" and "version" not in by_name["react"]
    assert by_name["@types/node"]["scope"] == "optional" and by_name["@types/node"]["purl"] == "pkg:npm/%40types/node@20.1.0"
    assert sbom.write(tmp_path, tmp_path / "out.json") == 4


def test_cwe_top25_table_counts_this_scans_findings():
    rows = coverage.cwe_matrix([{"cwe": "CWE-89", "verified": True, "mark": ""}, {"cwe": "CWE-89", "verified": True, "mark": "false_positive"}])
    assert len(rows) == 25 and rows[0]["id"] == "CWE-79" and rows[1]["id"] == "CWE-89"
    assert rows[1]["found"] == 1 and all(row["level"] in ("covered", "partial", "none") for row in rows)
    assert all(row["gap"] for row in rows)                                # 每一種都要寫出做不到的部分


def test_scan_runs_the_new_checks_and_records_metrics(tmp_path, store):
    project = tmp_path / "p"
    project.mkdir()
    (project / "requirements.txt").write_text("flask==3.0.0\n", encoding="utf-8")
    (project / "app.py").write_text(
        "import re\n\nimport numpy\nfrom flask import Flask\n\napp = Flask(__name__)\n\n\n"
        "def is_allowed(user):\n    try:\n        return check(user)\n    except Exception:\n        return True\n\n\n"
        "def valid(text):\n    \"\"\"檢查格式。\"\"\"\n    return re.match(r'^(\\w+\\s?)+$', text)\n\n\n"
        "def never_called():\n    return 1\n    print('x')\n", encoding="utf-8")
    result = run_scan(project, store, mode="quick")
    found = {row["rule_id"] for row in store.findings_of(result.scan_id)}
    assert {"EXC001", "REDOS001", "DEAD001", "DEAD002", "DEP001"} <= found
    extra = store.scan_info(result.scan_id)["extra"]
    assert extra["tools"]["deep"] == "ran" and extra["tools"]["supply"] == "ran"
    assert extra["metrics"]["functions"] == 3 and extra["metrics"]["documented"] == 1
    tiers = {row["rule_id"]: extra["trust"][row["fingerprint"]]["tier"] for row in store.findings_of(result.scan_id)}
    assert tiers["DEAD001"] == "review" and tiers["DEAD002"] in ("likely", "confirmed")      # 推測的要人看,結構上確定的不用


def test_corpus_still_above_the_floor_with_the_new_families():
    result = benchmark.run()
    assert result["overall"]["recall"] >= 0.95 and result["overall"]["precision"] == 1.0
    assert sorted(m["name"][:4] for m in result["missed"]) == ["折扣被套", "退款的金"]         # 做不到的題目一直列著
