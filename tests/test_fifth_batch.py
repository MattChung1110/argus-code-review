"""第五批:略過的註解、自訂規則、轉址、大量指派、越權、分層、依賴矩陣、呼叫鏈。"""
from __future__ import annotations

from codereview.analyzers import deep_checks, more_checks
from codereview.dataflow.taint import analyze_python
from codereview.desktop import charts
from codereview.models import Finding, Severity
from codereview.scan import ScanOptions, run_scan
from codereview.trust import suppress


def finding(rule: str, line: int, path: str = "a.py") -> Finding:
    return Finding(rule_id=rule, source="bandit", category="security", severity=Severity.HIGH, title=rule, message="m",
                   file_path=path, line_start=line, line_end=line)


def test_suppression_needs_a_rule_and_a_reason_and_is_always_listed():
    text = ("x = eval(a)  # argus: ignore[B307] 這裡只會是設定檔裡的常數\n"
            "y = eval(b)  # argus: ignore[B307]\n"
            "z = eval(c)  # argus: ignore 懶得改\n"
            "# argus: ignore[B602] 下一行的指令是固定的\n"
            "run(cmd)\n"
            "ok = 1  # argus: ignore[B999] 這裡其實沒有問題\n")
    found = [finding("B307", 1), finding("B307", 2), finding("B307", 3), finding("B602", 5)]
    kept, suppressed = suppress.apply(found, {"a.py": text})
    assert [(s["rule"], s["line"], s["reason"]) for s in suppressed] == [("B307", 1, "這裡只會是設定檔裡的常數"), ("B602", 5, "下一行的指令是固定的")]
    rules = sorted((f.rule_id, f.line_start) for f in kept)
    assert rules == [("B307", 2), ("B307", 3), ("SUP001", 2), ("SUP001", 3), ("SUP002", 6)]      # 沒理由、沒規則的不生效;沒用到的要報
    assert suppress.apply(found, {"a.py": "x = 1\n"}) == (found, [])


def test_custom_rules_are_parsed_strictly_and_applied():
    rules, problems = more_checks.parse_custom_rules(
        "# 註解\nNO-PRINT | 低 | \\bprint\\( | 不要用 print\nBAD | 超高 | x | y\nBROKEN | 高 | ( | 壞掉的樣式\n只有兩段 | 高\n")
    assert [r["id"] for r in rules] == ["NO-PRINT"] and rules[0]["severity"] == "low" and len(problems) == 3
    found = more_checks.custom_findings(rules, {"a.py": "def f():\n    print('x')\n    log('y')\n"})
    assert [(f.rule_id, f.line_start, f.severity) for f in found] == [("CUSTOM-NO-PRINT", 2, Severity.LOW)]


def test_scan_applies_custom_rules_and_inline_suppressions(tmp_path, store):
    project = tmp_path / "p"
    project.mkdir()
    (project / "a.py").write_text("def f(a):\n    print(a)\n    return eval(a)  # argus: ignore[B307] 測試用的固定字串\n", encoding="utf-8")
    rules, _ = more_checks.parse_custom_rules("NO-PRINT | 中 | \\bprint\\( | 不要用 print")
    result = run_scan(project, store, mode="quick", options=ScanOptions(custom_rules=tuple(rules)))
    found = {row["rule_id"] for row in store.findings_of(result.scan_id)}
    assert "CUSTOM-NO-PRINT" in found and "B307" not in found
    extra = store.scan_info(result.scan_id)["extra"]
    assert extra["suppressedTotal"] >= 1 and extra["suppressed"][0]["reason"] == "測試用的固定字串"
    assert extra["tools"]["custom"] == "ran"


def test_open_redirect_is_traced_from_the_request():
    code = "from flask import redirect, request\n\n\n@app.route('/go')\ndef go():\n    return redirect(request.args.get('next'))\n"
    assert [(f.rule_id, f.line_start) for f in analyze_python("x.py", code, "x")[1]] == [("TAINT-REDIRECT", 6)]
    assert analyze_python("x.py", code.replace("request.args.get('next')", "'/home'"), "x")[1] == []


def test_mass_assignment_and_object_reference_checks():
    mass = "@app.route('/u', methods=['POST'])\ndef create():\n    user = User(**request.json)\n    return save(user)\n"
    assert [f.rule_id for f in more_checks.python_findings("a.py", mass, "a")] == ["MASS001"]
    via_variable = "def create():\n    data = request.get_json()\n    return User(**data)\n"
    assert [f.rule_id for f in more_checks.python_findings("a.py", via_variable, "a")] == ["MASS001"]
    assert more_checks.python_findings("a.py", "def create():\n    d = request.json\n    return User(name=d['name'])\n", "a") == []
    idor = "@app.route('/o/<int:order_id>')\n@login_required\ndef show(order_id):\n    return jsonify(load(order_id))\n"
    assert [f.rule_id for f in more_checks.python_findings("a.py", idor, "a")] == ["AUTH003"]
    owned = idor.replace("return jsonify(load(order_id))", "o = load(order_id)\n    if o.owner_id != current_user.id:\n        abort(403)\n    return jsonify(o)")
    assert more_checks.python_findings("a.py", owned, "a") == []
    assert more_checks.python_findings("a.py", idor.replace("@login_required\n", ""), "a") == []     # 沒登入的是 AUTH001 的事,不重複報


def test_layer_rule_flags_only_lower_importing_upper():
    assert more_checks.layer_of("app/api/orders.py") == (0, "介面層") and more_checks.layer_of("app/models/user.py")[0] == 2
    assert more_checks.layer_of("app/misc/helpers.py") is None
    edges = [("app/api/orders.py", "app/services/billing.py"), ("app/services/billing.py", "app/models/user.py"),
             ("app/models/user.py", "app/api/orders.py"), ("app/misc/x.py", "app/api/orders.py")]
    found = more_checks.layer_findings(edges, {"app/models/user.py": "from app.api import orders\n"})
    assert [(f.rule_id, f.file_path, f.line_start) for f in found] == [("ARCH003", "app/models/user.py", 1)]


def test_dev_only_package_used_in_production_code(tmp_path):
    (tmp_path / "requirements.txt").write_text("flask==3.0.0\n", encoding="utf-8")
    (tmp_path / "requirements-dev.txt").write_text("faker==25.0\n", encoding="utf-8")
    sources = {"app.py": "import flask\nimport faker\n", "tests/test_app.py": "import faker\n"}
    found, _state = deep_checks.dependency_findings(tmp_path, sources)
    assert [(f.rule_id, f.file_path) for f in found] == [("DEP004", "app.py")]


def test_dependency_matrix_puts_reverse_edges_below_the_diagonal():
    blocks = [{"path": f"{name}.py", "label": f"{name}.py"} for name in ("api", "service", "db", "util")]
    edges = [{"a": 0, "b": 1, "kind": "normal"}, {"a": 1, "b": 2, "kind": "normal"}, {"a": 2, "b": 3, "kind": "normal"},
             {"a": 3, "b": 1, "kind": "cycle"}]
    matrix = charts.dependency_matrix(blocks, edges)
    assert matrix["size"] == 4 and matrix["cycles"] == 1
    order = [row["label"] for row in matrix["labels"]]
    assert order.index("api.py") < order.index("service.py")                # 依賴別人的排前面
    plain = charts.dependency_matrix(blocks, [e for e in edges if e["kind"] == "normal"])
    assert plain["back"] == 0 and all(cell["row"] < cell["column"] for cell in plain["cells"])      # 沒有循環時全部在右上方
    reverse = charts.dependency_matrix(blocks, [{"a": 0, "b": 1, "kind": "normal"}, {"a": 1, "b": 2, "kind": "normal"}])
    assert reverse["size"] == 3                                               # 沒有任何依賴的檔案不畫


def test_call_chain_walks_callers_and_callees_by_level():
    symbols = {"a.py": [["entry", "function", 1, 5], ["helper", "function", 7, 9]], "b.py": [["save", "function", 1, 4], ["log", "function", 6, 8]]}
    calls = [["a.py", 0, "a.py", 1], ["a.py", 1, "b.py", 0], ["b.py", 0, "b.py", 1]]
    chain = charts.call_chain(symbols, calls, "a.py", 1)
    assert chain["name"] == "helper"
    assert [(c["name"], c["level"]) for c in chain["callers"]] == [("entry", 1)]
    assert [(c["name"], c["level"]) for c in chain["callees"]] == [("save", 1), ("log", 2)]
    assert charts.call_chain(symbols, calls, "a.py", 9) == {}
