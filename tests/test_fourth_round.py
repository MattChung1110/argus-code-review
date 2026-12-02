"""改之前與改之後的比對、資料流向圖、植入測試分欄、執行時才決定呼叫誰的資料流、另外三種邏輯檢查。"""
from __future__ import annotations

from codereview.analyzers.change_checks import risky_changes, unified
from codereview.analyzers.logic_checks import logic_findings
from codereview.dataflow.taint import analyze_python
from codereview.desktop import flowmap
from codereview.scan import run_scan
from codereview.storage import snapshots
from codereview.trust import seeded


def kinds(old: str, new: str) -> list[str]:
    return [r["kind"] for r in risky_changes("def f(a, b):\n    " + old + "\n", "def f(a, b):\n    " + new + "\n")]


def test_changes_to_logic_are_flagged_and_cosmetic_changes_are_not():
    assert kinds("if total > n:", "if total >= n:") == ["boundary"]
    assert kinds("raise MoveError('x') from e", "pass") == ["swallowed"]
    assert kinds("if ready:", "if not (ready):") == ["inverted"]
    assert kinds("return a and b", "return a or b") == ["inverted"]
    assert kinds("return a + b", "return a - b") == ["arithmetic"]
    assert kinds("for i in range(4):", "for i in range(4 + 1):") == ["arithmetic"]
    assert kinds("name = 'old'", "name = 'new'") == []
    assert kinds("log.info('saved')", "log.info('stored')") == []
    assert kinds("total = compute(a)", "total = compute(b)") == []
    found = risky_changes("def f():\n    try:\n        g()\n    except E:\n        log()\n        raise\n",
                          "def f():\n    try:\n        g()\n    except E:\n        log()\n")
    assert [r["kind"] for r in found] == ["swallowed"]


def test_unified_diff_shows_both_sides_and_is_capped():
    text = unified("a = 1\nb = 2\n", "a = 1\nb = 3\n", "m.py")
    assert "-b = 2" in text and "+b = 3" in text
    long_old = "\n".join(f"x{i} = {i}" for i in range(400))
    long_new = "\n".join(f"x{i} = {i + 1}" for i in range(400))
    assert "沒有列出" in unified(long_old, long_new, "m.py")


def test_snapshot_round_trip_and_forget(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    project = tmp_path / "p"
    project.mkdir()
    snapshots.save(project, {"a.py": "x = 1\n", "big.py": "y" * 500_000})
    assert snapshots.load(project) == {"a.py": "x = 1\n"}            # 太大的檔案不存
    snapshots.forget(project)
    assert snapshots.load(project) == {}


def test_second_scan_lists_the_lines_whose_logic_changed(tmp_path, store, monkeypatch):
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    project = tmp_path / "p"
    project.mkdir()
    target = project / "limits.py"
    target.write_text("def over(total, n):\n    if total > n:\n        return True\n    return False\n", encoding="utf-8")
    run_scan(project, store, mode="quick")
    target.write_text("def over(total, n):\n    if total >= n:\n        return True\n    return False\n", encoding="utf-8")
    second = run_scan(project, store, mode="quick")
    changes = store.scan_info(second.scan_id)["extra"]["changes"]
    assert changes["riskyTotal"] == 1 and changes["compared"] == 1
    assert changes["risky"][0]["path"] == "limits.py" and changes["risky"][0]["line"] == 2
    assert changes["risky"][0]["before"] == "if total > n:" and changes["risky"][0]["after"] == "if total >= n:"
    assert not any((project / name).exists() for name in (".codereview", "snapshots"))      # 沒有寫進專案


def test_ai_is_shown_the_before_and_after(tmp_path, store, monkeypatch):
    from codereview.ai.providers import FakeProvider

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    project = tmp_path / "p"
    project.mkdir()
    target = project / "limits.py"
    target.write_text("def over(total, n):\n    if total > n:\n        return True\n    return False\n", encoding="utf-8")
    seen: list[str] = []

    def reply(user: str) -> dict:
        seen.append(user)
        return {"findings": []}

    run_scan(project, store, mode="standard", provider=FakeProvider(reply))
    target.write_text("def over(total, n):\n    if total >= n:\n        return True\n    return False\n", encoding="utf-8")
    seen.clear()
    run_scan(project, store, mode="standard", provider=FakeProvider(reply))
    prompt = "\n".join(seen)
    assert "-    if total > n:" in prompt and "+    if total >= n:" in prompt
    assert "比較的邊界變了" in prompt


def test_dynamic_dispatch_and_module_level_queue_are_followed():
    dispatch = ("from flask import request\n\n\ndef read_file(name):\n    return open('/var/files/' + name).read()\n\n\n"
                "ACTIONS = {'read': read_file}\n\n\ndef handle():\n"
                "    return ACTIONS[request.args.get('action')](request.args.get('name'))\n")
    assert [(f.rule_id, f.line_start) for f in analyze_python("x.py", dispatch, "x")[1]] == [("TAINT-PATH", 12)]
    safe = dispatch.replace("(request.args.get('name'))", "('readme.txt')")
    assert analyze_python("x.py", safe, "x")[1] == []
    queue = ("import queue\n\nfrom flask import request\n\nJOBS = queue.Queue()\n\n\ndef submit():\n"
             "    JOBS.put(request.args.get('name'))\n\n\ndef work():\n    name = JOBS.get()\n"
             "    return open('/var/files/' + name).read()\n")
    assert [(f.rule_id, f.line_start) for f in analyze_python("x.py", queue, "x")[1]] == [("TAINT-PATH", 14)]
    assert analyze_python("x.py", queue.replace("request.args.get('name')", "'daily.csv'"), "x")[1] == []
    via_getattr = ("from flask import request\n\n\nclass Files:\n    def read(self, name):\n"
                   "        return open('/var/files/' + name).read()\n\n\ndef handle():\n"
                   "    return getattr(Files(), request.args.get('action'))(request.args.get('name'))\n")
    assert [(f.rule_id, f.line_start) for f in analyze_python("x.py", via_getattr, "x")[1]] == [("TAINT-PATH", 10)]


def rules(code: str) -> list[str]:
    return [f.rule_id for f in logic_findings("m.py", code, "m")]


def test_three_more_logic_checks():
    assert rules("def f(rows):\n    for row in rows:\n        if not row:\n            rows.remove(row)\n") == ["LGC004"]
    assert rules("def f(rows):\n    for row in list(rows):\n        if not row:\n            rows.remove(row)\n") == []
    assert rules("def f(rows, k):\n    for row in rows:\n        if row == k:\n            rows.remove(row)\n            break\n") == []
    assert rules("def f(paid, due):\n    return paid * 1.1 == due * 1.1\n") == ["LGC005"]
    assert rules("def f(paid, due):\n    return paid * 2 == due * 2\n") == []
    missing = "async def price(i):\n    return 1\n\n\nasync def total(items):\n    p = price(items[0])\n    return p + 1\n"
    assert rules(missing) == ["LGC006"]
    fine = ("import asyncio\n\n\nasync def price(i):\n    return 1\n\n\nasync def total(items):\n    a = await price(1)\n"
            "    t = asyncio.create_task(price(2))\n    p = price(3)\n    return a + await t + await p\n")
    assert rules(fine) == []


def test_seeded_columns_split_program_and_ai():
    assert seeded.split_sources(["BEH001", "AI-logic"]) == (True, True)
    assert seeded.split_sources(["AI-logic"]) == (False, True)
    assert seeded.split_sources(["F821"]) == (True, False)
    rows = [{"program": True, "ai": True, "outcome": "caught"}, {"program": False, "ai": True, "outcome": "caught"},
            {"program": True, "ai": False, "outcome": "caught"}, {"program": False, "ai": False, "outcome": "missed", "hint": True}]
    assert seeded.columns(rows) == {"program": 2, "ai": 2, "both": 1, "programOnly": 1, "aiOnly": 1, "hintOnly": 1}


def test_seeded_progress_reports_numbered_steps(tmp_path, monkeypatch):
    import shutil
    from pathlib import Path

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    project = tmp_path / "demo_shop"
    shutil.copytree(Path(__file__).parent / "fixtures" / "demo_shop", project)
    said: list[str] = []
    result = seeded.run(project, seed=3, progress=said.append, behaviour=False)
    assert said[0].startswith("步驟 1/5:") and any(text.startswith("步驟 5/5:") for text in said)
    assert any(" — " in text for text in said)                       # 檢測自己的進度有接在後面
    assert all("program" in row and "ai" in row for row in result["seeds"])
    assert result["total"]["ai"] == 0 and result["total"]["program"] == result["total"]["caught"]


def test_flow_map_connects_sources_files_tables_and_sinks():
    flows = [
        {"symbol": "shop.api.list_orders", "path": "shop/api.py", "line": 12, "tainted": True, "steps": [],
         "inputs": [{"label": "request.args.get", "kind": "http", "tainted": True}],
         "outputs": [{"label": "回傳值", "kind": "return", "tainted": False, "line": 17}]},
        {"symbol": "shop.repo.log", "path": "shop/repo.py", "line": 25, "tainted": False, "steps": [],
         "inputs": [{"label": "message", "kind": "param", "tainted": False}],
         "outputs": [{"label": "cur.execute", "kind": "db", "tainted": False, "line": 27}]},
        {"symbol": "shop.util.join", "path": "shop/util.py", "line": 1, "tainted": False, "steps": [], "inputs": [], "outputs": []},
    ]
    schema = {"tables": [{"name": "orders", "columns": [1, 2], "readers": ["shop.api.list_orders"], "writers": []},
                         {"name": "audit_log", "columns": [1], "readers": [], "writers": ["shop.repo.log"]},
                         {"name": "unused", "columns": [], "readers": [], "writers": []}]}
    symbols = {"shop/api.py": [["list_orders", "function", 12, 17]], "shop/repo.py": [["log", "function", 25, 28]]}
    calls = [["shop/api.py", 0, "shop/repo.py", 0]]
    rows = flowmap.enrich(flows, schema, symbols, calls)
    assert rows[0]["tablesRead"] == ["orders"] and rows[0]["callsOut"] == ["repo.py 的 log"]
    assert rows[1]["tablesWritten"] == ["audit_log"] and rows[1]["calledBy"] == ["api.py 的 list_orders"]
    graph = flowmap.build(rows, schema, calls)
    ids = {n["id"] for n in graph["nodes"]}
    assert {"s:http", "m:shop/api.py", "m:shop/repo.py", "t:orders", "t:audit_log", "t:unused"} <= ids
    assert "m:shop/util.py" not in ids                                # 不碰資料的檔案不畫
    assert "o:db" not in ids                                          # 知道是哪張表,就不畫「看不出哪張表」
    kinds_seen = {(e["from"], e["to"], e["kind"]) for e in graph["edges"]}
    assert ("s:http", "m:shop/api.py", "input") in kinds_seen and ("t:orders", "m:shop/api.py", "read") in kinds_seen
    assert ("m:shop/repo.py", "t:audit_log", "write") in kinds_seen and ("m:shop/api.py", "m:shop/repo.py", "call") in kinds_seen
    assert graph["tables"] == 2 and graph["tablesTotal"] == 3
    detail = flowmap.describe_node(graph, "m:shop/repo.py")
    assert [h["label"] for h in detail["incoming"]] == ["api.py"] and [h["label"] for h in detail["outgoing"]] == ["audit_log"]


def test_sarif_export_has_rules_locations_and_fingerprints(sample_project, store):
    from codereview.reports import exports

    result = run_scan(sample_project, store, mode="quick")
    doc = exports.scan_sarif(store, result.scan_id)
    run = doc["runs"][0]
    assert doc["version"] == "2.1.0" and run["tool"]["driver"]["name"] == "CodeReviewApp"
    assert len(run["results"]) == len(result.findings) > 0
    first = run["results"][0]
    assert first["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1
    assert first["partialFingerprints"]["codereview/v1"]
    assert {r["ruleId"] for r in run["results"]} == {rule["id"] for rule in run["tool"]["driver"]["rules"]}
    marked = store.findings_of(result.scan_id)[0]
    store.set_mark(sample_project, marked["fingerprint"], "false_positive", "測試")
    assert len(exports.scan_sarif(store, result.scan_id)["runs"][0]["results"]) == len(result.findings) - 1



def test_duration_is_recorded_and_estimates_prefer_real_history(sample_project, store):
    from codereview.desktop.backend import estimate_seconds
    from codereview.storage.db import duration_text

    assert duration_text(45) == "45 \u79d2" and duration_text(185) == "3 \u5206 05 \u79d2" and duration_text(4320) == "1 \u5c0f\u6642 12 \u5206"
    run_scan(sample_project, store, mode="quick")
    rows = store.scans_of(sample_project)
    assert rows[-1]["seconds"] >= 0 and rows[-1]["mode"] == "quick"
    rough, basis = estimate_seconds("standard", 40, 6000, [])
    assert rough > 40 * 15 and "\u7c97\u4f30" in basis
    measured, basis = estimate_seconds("standard", 40, 6000, [{"mode": "quick", "seconds": 9}, {"mode": "standard", "seconds": 222}])
    assert measured == 222 and "\u5be6\u969b\u82b1\u7684\u6642\u9593" in basis


def test_charts_place_every_file_and_flow_edges_have_direction():
    from codereview.desktop import charts

    blocks = [{"path": f"pkg{i % 3}/f{i}.py", "label": f"f{i}.py", "district": f"pkg{i % 3}", "loc": 40 + i * 30, "issues": i % 4,
               "severity": ["", "low", "medium", "critical"][i % 4], "risk": float((i % 4) * 3), "usedBy": i % 5, "dependsOn": 1}
              for i in range(12)]
    matrix = charts.risk_matrix(blocks)
    assert len(matrix["points"]) == 12 and sum(matrix["counts"].values()) == 12
    assert all(p["quadrant"] == "fix" for p in matrix["points"] if p["risk"] >= matrix["splitY"] > 0 and p["usedBy"] >= matrix["splitX"] > 0)
    tree = charts.treemap(blocks, aspect=1.7)
    assert len(tree["tiles"]) == 12 and len(tree["groups"]) == 3
    total = sum(b["loc"] for b in blocks)
    for tile in tree["tiles"]:                                   # area is proportional to lines, and nothing leaves the canvas
        assert abs(tile["w"] * tile["h"] - tile["loc"] / total * 1.7) < 1e-6
        assert -1e-9 <= tile["x"] and tile["x"] + tile["w"] <= 1.7 + 1e-9 and -1e-9 <= tile["y"] and tile["y"] + tile["h"] <= 1 + 1e-9
    flows = [{"symbol": "a.f", "path": "a.py", "line": 1, "tainted": False, "steps": [], "tablesRead": ["t"], "tablesWritten": ["t"],
              "inputs": [], "outputs": [], "callsOut": [], "calledBy": []},
             {"symbol": "b.g", "path": "b.py", "line": 1, "tainted": False, "steps": [], "tablesRead": ["t"], "tablesWritten": [],
              "inputs": [], "outputs": [], "callsOut": [], "calledBy": []}]
    graph = flowmap.build(flows, {"tables": [{"name": "t", "columns": []}]}, [["a.py", 0, "b.py", 0]])
    by_pair = {(e["from"], e["to"], e["kind"]): e["twoWay"] for e in graph["edges"]}
    assert by_pair[("m:a.py", "t:t", "write")] and by_pair[("t:t", "m:a.py", "read")]      # reads and writes the same table: both ways
    assert by_pair[("t:t", "m:b.py", "read")] is False                                    # only reads: one way
    assert by_pair[("m:a.py", "m:b.py", "call")] is True                                  # a call passes data down and back
