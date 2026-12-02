"""三輪審查後補上的檢查:多語言、危險寫法、部署設定、衛生檢查、外部工具、分段 AI 審查、透明度。"""
import json
import shutil

import networkx as nx
import pytest
from factories import FIXTURES, make

from codereview.ai.providers import FakeProvider
from codereview.ai.reviewer import SECTION_LINES, SECTION_OVERLAP, AIReviewer
from codereview.analyzers import config_checks, hygiene, more_tools, patterns
from codereview.checks import catalog
from codereview.discovery import discover_report
from codereview.models import Severity
from codereview.scan import run_scan


def offline_runner(cmd, cwd):
    if "ruff" in cmd:
        return "[]"
    if "bandit" in cmd:
        return json.dumps({"results": [
            {"test_id": "B101", "test_name": "assert_used", "issue_severity": "LOW", "issue_confidence": "HIGH",
             "issue_text": "Use of assert detected.", "filename": "tests/test_x.py", "line_number": 1, "line_range": [1]},
            {"test_id": "B101", "test_name": "assert_used", "issue_severity": "LOW", "issue_confidence": "HIGH",
             "issue_text": "Use of assert detected.", "filename": "py/notes.py", "line_number": 1, "line_range": [1]}]})
    return None


@pytest.fixture(scope="module")
def polyglot_scan(tmp_path_factory):
    from codereview.storage.db import Store

    base = tmp_path_factory.mktemp("poly")
    project = base / "polyglot"
    shutil.copytree(FIXTURES / "polyglot", project)
    (project / "tests").mkdir()
    (project / "tests" / "test_x.py").write_text("assert True\n", encoding="utf-8")
    store = Store(f"sqlite:///{(base / 'p.db').as_posix()}")
    events = []
    result = run_scan(project, store, mode="quick", runner=offline_runner, detail=events.append)
    return project, store, result, events


def test_every_language_and_config_kind_is_checked(polyglot_scan):
    _project, _store, result, _events = polyglot_scan
    found = {(f.rule_id, f.file_path) for f in result.findings}
    expected = {
        ("PX-SQL-JAVA", "java/src/shop/OrderDao.java"), ("PX-CMD-JAVA", "java/src/shop/OrderDao.java"),
        ("PX-CRYPTO-JAVA", "java/src/shop/util/Hasher.java"), ("PX-DEBUG-JAVA", "java/src/shop/OrderDao.java"),
        ("PX-DESER-CS", "csharp/Api.cs"), ("PX-TLS-CS", "csharp/Api.cs"),
        ("PX-TLS-GO", "go/cmd/main.go"), ("PX-SQL-GO", "go/cmd/main.go"),
        ("PX-MEM-CPP", "cpp/src/main.cpp"), ("PX-CMD-CPP", "cpp/src/main.cpp"),
        ("PX-SQL-PHP", "php/index.php"), ("PX-EVAL-PHP", "php/index.php"), ("PX-DESER-PHP", "php/index.php"),
        ("PX-CMD-PHP", "php/index.php"), ("PX-WEB-PHP", "php/index.php"),
        ("PX-DESER-RB", "ruby/app.rb"), ("PX-CMD-RB", "ruby/app.rb"), ("PX-CRYPTO-RB", "ruby/app.rb"),
        ("PX-RAND-RB", "ruby/app.rb"),
        ("PX-WEB-TS", "web/app.ts"), ("PX-LOG-TS", "web/app.ts"), ("PX-RAND-TS", "web/app.ts"),
        ("CFG-DOCKER-ROOT", "deploy/Dockerfile"), ("CFG-DOCKER-LATEST", "deploy/Dockerfile"),
        ("CFG-DOCKER-SECRET", "deploy/Dockerfile"), ("CFG-DOCKER-PIPE", "deploy/Dockerfile"),
        ("CFG-COMPOSE-PRIV", "deploy/docker-compose.yml"), ("CFG-COMPOSE-SOCK", "deploy/docker-compose.yml"),
        ("CFG-K8S-PRIV", "deploy/k8s/deployment.yaml"), ("CFG-K8S-HOST", "deploy/k8s/deployment.yaml"),
        ("CFG-K8S-LIMITS", "deploy/k8s/deployment.yaml"), ("CFG-K8S-LATEST", "deploy/k8s/deployment.yaml"),
        ("CFG-TF-OPEN", "deploy/main.tf"), ("CFG-TF-PUBLIC", "deploy/main.tf"),
        ("CFG-GHA-UNPINNED", ".github/workflows/ci.yml"), ("CFG-GHA-INJECT", ".github/workflows/ci.yml"),
        ("CFG-GHA-PERM", ".github/workflows/ci.yml"), ("CFG-GHA-PRTARGET", ".github/workflows/ci.yml"),
        ("CFG-ENV-FILE", ".env"),
        ("DB006", "db/cleanup.sql"), ("DB007", "db/cleanup.sql"),
        ("HYG001", "py/conflict.py"), ("HYG002", "py/notes.py"), ("HYG003", "py/dup_b.py"),
    }
    assert expected <= found, sorted(expected - found)
    assert not any(rule == "HYG004" for rule, _ in found)                     # 有 tests/test_x.py
    text = " ".join(f.snippet for f in result.findings)
    assert "hunter2hunter2" not in text and "abcd1234efgh5678" not in text    # 設定檔裡的密碼被遮罩
    by_rule = {f.rule_id: f for f in result.findings}
    assert by_rule["PX-EVAL-PHP"].severity == Severity.CRITICAL and by_rule["HYG001"].severity == Severity.CRITICAL
    assert sum(1 for f in result.findings if f.rule_id == "DB006") == 1       # 有 WHERE 的那一句不算


def test_assert_in_tests_is_not_reported_but_elsewhere_is(polyglot_scan):
    _project, _store, result, _events = polyglot_scan
    b101 = [f.file_path for f in result.findings if f.rule_id == "B101"]
    assert b101 == ["py/notes.py"]


def test_dependency_graph_covers_all_languages(polyglot_scan):
    _project, store, result, _events = polyglot_scan
    edges = {(e["data"]["source"], e["data"]["target"]) for e in store.scan_info(result.scan_id)["graph"]["edges"]}
    assert {("java.src.shop.OrderDao", "java.src.shop.util.Hasher"), ("csharp.Api", "csharp.Db"),
            ("go.cmd.main", "go.internal.store.store"), ("cpp.src.main", "cpp.src.util"),
            ("php.index", "php.lib.Mailer"), ("ruby.app", "ruby.lib.report"), ("web.app", "web.api")} <= edges


def test_skipped_files_and_progress_events_are_reported(polyglot_scan):
    project, _store, result, events = polyglot_scan
    assert result.extra["skipped"] == [{"path": "web/vendor.min.js", "reason": "看起來是壓縮或工具產生的檔案"}]
    assert any(e["type"] == "note" and "略過 web/vendor.min.js" in e["text"] for e in events)
    files_event = next(e for e in events if e["type"] == "files")
    assert {"path": "php/index.php", "loc": 10, "language": "php"} in files_event["files"]
    assert any(e["type"] == "item" and e.get("path") == "py/notes.py" for e in events)
    big = project.parent / "big"
    big.mkdir()
    (big / "huge.py").write_bytes(b"x = 1\n" * 400_000)
    files, skipped = discover_report(big)
    assert files == [] and skipped[0]["path"] == "huge.py" and "2 MB" in skipped[0]["reason"]


def test_catalog_states_for_a_polyglot_project(polyglot_scan):
    _project, store, result, _events = polyglot_scan
    context = store.scan_info(result.scan_id)["extra"]["context"]
    unavailable = {"cppcheck": catalog.INSTALL_HINTS["cppcheck"], "gosec": catalog.INSTALL_HINTS["gosec"]}
    rows = {r["id"]: r for r in catalog.evaluate({**context, "unavailable": unavailable}, store.findings_of(result.scan_id))}
    assert len(rows) == len(catalog.CATALOG) >= 95
    for check_id in ("px-sql", "px-mem", "px-tls", "px-web", "cfg-docker", "cfg-compose", "cfg-k8s", "cfg-gha",
                     "cfg-tf", "cfg-env", "conflict", "todo", "duplicate", "sql-where", "sql-drop"):
        assert rows[check_id]["state"] == "found", check_id
    assert rows["px-mem"]["languages"] == "C、C++" and rows["px-mem"]["count"] == 2
    assert rows["no-tests"]["state"] == "clean"
    assert rows["hub"]["state"] == "clean"
    assert rows["brakeman"]["state"] == "na" and "Rails" in rows["brakeman"]["reason"]
    assert rows["osv"]["state"] == "na" and "鎖定檔" in rows["osv"]["reason"]
    assert all(r["reason"] for r in rows.values() if r["state"] in ("na", "notrun"))
    if context["tools"]["cppcheck"] == "skipped":
        assert rows["cppcheck"]["state"] == "notrun" and "cppcheck" in rows["cppcheck"]["reason"]

    depth = {d["language"]: d for d in catalog.language_depth(context["counts"], unavailable)}
    assert set(depth) == {"python", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby"}
    assert depth["python"]["dataflow"] and not depth["go"]["dataflow"] and depth["php"]["builtin"]
    assert {"name": "gosec", "installed": False} in depth["go"]["tools"]
    assert depth["go"]["suggest"] and "gosec" in depth["go"]["suggest"][0]


def test_pattern_rules_skip_comments_and_safe_code():
    safe = ('// strcpy(a, b) in a comment\nstrncpy(a, b, sizeof(a));\n'
            'snprintf(buf, sizeof buf, "%s", name);\n')
    assert patterns.pattern_findings("a.c", safe, "c") == []
    java = 'PreparedStatement p = c.prepareStatement("SELECT * FROM t WHERE id = ?");\nlogger.info("user logged in");\n'
    assert patterns.pattern_findings("A.java", java, "java") == []
    python = 'logger.info("token=%s", token)\nlogger.info("masked token %s", mask(token))\n# print(password)\n'
    found = patterns.pattern_findings("a.py", python, "python")
    assert [(f.rule_id, f.line_start) for f in found] == [("PX-LOG-PY", 1)]
    assert patterns.pattern_findings("a.txt", "strcpy(a,b)", "text") == []
    assert set(patterns.languages_for("MEM")) == {"c", "cpp"}


def test_config_kind_detection_and_clean_files():
    assert config_checks.kind_of("deploy/Dockerfile", "dockerfile", "") == "dockerfile"
    assert config_checks.kind_of(".github/workflows/ci.yml", "yaml", "on: push") == "actions"
    assert config_checks.kind_of("x.yml", "yaml", "services:\n  web:\n") == "compose"
    assert config_checks.kind_of("x.yaml", "yaml", "apiVersion: v1\nkind: Pod\n") == "kubernetes"
    assert config_checks.kind_of("settings.yaml", "yaml", "debug: true\n") == ""
    good = "FROM python:3.12-slim\nRUN useradd app\nUSER app\nCMD [\"python\"]\n"
    assert config_checks.config_findings("Dockerfile", good, "dockerfile") == []
    assert config_checks.config_findings(".env", "API_TOKEN=your_token_here\nDEBUG=1\n", "env") == []


def test_hygiene_helpers():
    assert hygiene.is_test_path("tests/test_a.py") and hygiene.is_test_path("src/foo.spec.ts")
    assert hygiene.is_test_path("pkg/store_test.go") and not hygiene.is_test_path("src/contest.py")
    assert hygiene.missing_tests([f"src/m{i}.py" for i in range(6)])[0].rule_id == "HYG004"
    assert hygiene.missing_tests(["a.py", "b.py"]) == []                      # 太小的專案不報
    assert hygiene.conflict_markers("a.py", "x = '<<<<<<< not a marker'\n") == []
    graph = nx.DiGraph()
    for i in range(25):
        graph.add_node(f"m{i}", path=f"m{i}.py")
    for i in range(1, 12):
        graph.add_edge(f"m{i}", "m0")
    (hub,) = hygiene.hub_findings(graph)
    assert hub.rule_id == "ARCH002" and hub.symbol == "m0" and "被 11 個模組依賴" in hub.title
    small = nx.DiGraph([("a", "b")])
    nx.set_node_attributes(small, {"a": "a.py", "b": "b.py"}, "path")
    assert hygiene.hub_findings(small) == []


def test_long_files_are_reviewed_in_sections():
    lines = [f"x{i} = {i}" for i in range(1, 2501)]
    lines[1999] = "password_check = user_input == stored  # compare"
    source = "\n".join(lines) + "\n"

    def handler(user):
        if " 2000| " in user:
            return {"findings": [{
                "title": "用 == 比對密碼", "category": "security", "severity": "medium", "line_start": 2000,
                "line_end": 2000, "evidence": "password_check = user_input == stored", "message": "m", "risk": "r",
                "suggestion": "s", "cwe": "CWE-208", "confidence": 0.9}]}
        return {"findings": []}

    provider = FakeProvider(handler)
    findings, usage = AIReviewer(provider).review_file("big.py", source, [])
    expected_sections = 1 + -(-(2500 - SECTION_LINES) // (SECTION_LINES - SECTION_OVERLAP))
    assert len(provider.calls) == expected_sections == 3
    assert "這個檔案共 2500 行,這次只審查第 1 到 1200 行" in provider.calls[0]
    assert f"{SECTION_LINES - SECTION_OVERLAP + 1:>5}| " in provider.calls[1]              # 用真實行號,而且有重疊
    assert [(f.line_start, f.title) for f in findings] == [(2000, "用 == 比對密碼")]       # 沒有 AI-SKIP,也沒有重複
    assert usage.input_tokens == 30
    short, _ = AIReviewer(FakeProvider(lambda u: {"findings": []})).review_file("s.py", "x = 1\n", [])
    assert short == []


def test_more_tool_parsers(tmp_path):
    osv = json.dumps({"results": [{"source": {"path": str(tmp_path / "web" / "package-lock.json")}, "packages": [{
        "package": {"name": "lodash", "version": "4.17.20", "ecosystem": "npm"},
        "vulnerabilities": [{"id": "GHSA-xxxx", "summary": "Prototype pollution"}],
        "groups": [{"ids": ["GHSA-xxxx"], "max_severity": "9.1"}]}]}]})
    (o,) = more_tools.parse_osv(osv, tmp_path)
    assert (o.rule_id, o.file_path, o.severity) == ("OSV-GHSA-xxxx", "web/package-lock.json", Severity.CRITICAL)
    cpp = f"{tmp_path / 'a.c'}|12|error|nullPointer|Null pointer dereference: p\nnofile|x|y\n{tmp_path / 'a.c'}|1|information|missingInclude|x\n"
    (c,) = more_tools.parse_cppcheck(cpp, tmp_path)
    assert (c.rule_id, c.line_start, c.severity) == ("CPPCHECK-nullPointer", 12, Severity.HIGH)
    gosec = json.dumps({"Issues": [{"severity": "HIGH", "rule_id": "G201", "details": "SQL string formatting",
                                    "file": str(tmp_path / "main.go"), "line": "11-12", "cwe": {"id": "89"}}]})
    (g,) = more_tools.parse_gosec(gosec, tmp_path)
    assert (g.rule_id, g.line_start, g.cwe) == ("GOSEC-G201", 11, "CWE-89")
    brakeman = json.dumps({"warnings": [{"warning_type": "SQL Injection", "check_name": "SQL", "message": "Possible SQL injection",
                                         "file": "app/models/user.rb", "line": 7, "confidence": "High", "cwe_id": [89]}]})
    (b,) = more_tools.parse_brakeman(brakeman)
    assert (b.rule_id, b.file_path, b.severity, b.cwe) == ("BRAKEMAN-SQL", "app/models/user.rb", Severity.HIGH, "CWE-89")
    mypy = 'app/a.py:5: error: Incompatible return value type (got "None", expected "int")  [return-value]\napp/a.py:1: error: Cannot find implementation or library stub  [import-not-found]\nnoise\n'
    (m,) = more_tools.parse_mypy(mypy, tmp_path)
    assert (m.rule_id, m.line_start) == ("MYPY-return-value", 5)
    assert more_tools.parse_osv("x", tmp_path) == [] and more_tools.parse_gosec(None, tmp_path) == []


def test_catalog_has_no_orphan_rules_from_new_analyzers():
    samples = ["PX-SQL-JAVA", "PX-MEM-C", "PX-LOG-PY", "CFG-DOCKER-ROOT", "CFG-K8S-LIMITS", "CFG-GHA-INJECT",
               "CFG-TF-OPEN", "CFG-ENV-FILE", "HYG001", "HYG002", "HYG003", "HYG004", "DB006", "DB007", "ARCH002",
               "OSV-GHSA-1", "CPPCHECK-x", "GOSEC-G101", "BRAKEMAN-SQL", "MYPY-arg-type", "LEN001", "JS002"]
    sources = {"PX": "patterns", "CFG": "config", "HYG": "hygiene", "DB0": "hygiene", "ARC": "architecture"}
    for rule in samples:
        row = make(rule_id=rule, source=sources.get(rule[:3], "x")).to_dict()
        assert catalog.check_for(row), rule


# ---- 立體網狀圖用的資料 ----
def _graph_inputs():
    files = [{"path": "app/a.py", "loc": 400, "language": "python"}, {"path": "app/b.py", "loc": 100, "language": "python"},
             {"path": "web/c.js", "loc": 50, "language": "javascript"}, {"path": "empty.py", "loc": 0, "language": "python"}]
    links = [{"source": "app/b.py", "target": "app/a.py", "cycle": False},
             {"source": "web/c.js", "target": "app/b.py", "cycle": True},
             {"source": "app/b.py", "target": "missing.py", "cycle": False}]
    findings = [{"verified": True, "mark": "", "file_path": "app/a.py", "severity": "high", "category": "security"},
                {"verified": True, "mark": "", "file_path": "app/a.py", "severity": "low", "category": "style"},
                {"verified": True, "mark": "false_positive", "file_path": "app/b.py", "severity": "critical",
                 "category": "security"}]
    return files, links, findings


def test_brain_layout_nodes_edges_and_groups():
    from codereview.desktop.neuro import brain_layout
    files, links, findings = _graph_inputs()
    layout = brain_layout(files, links, findings, {"security": "資安"})
    nodes = {n["path"]: n for n in layout["nodes"]}
    assert set(nodes) == {"app/a.py", "app/b.py", "web/c.js"}                  # 空檔案不畫
    assert nodes["app/a.py"]["size"] > nodes["app/b.py"]["size"] > nodes["web/c.js"]["size"]   # 行數多的比較大
    top = nodes["app/a.py"]
    assert (top["issues"], top["severity"], top["category"]) == (2, "high", "security")
    assert nodes["app/b.py"]["issues"] == 0                                    # 標記成誤報的不算
    order = [n["path"] for n in layout["nodes"]]
    kinds = {(order[e["a"]], order[e["b"]]): e["kind"] for e in layout["edges"]}
    # 依賴到有高風險問題的檔案 → risk;循環依賴 → cycle;指到不存在的檔案的連線不畫
    assert kinds == {("app/b.py", "app/a.py"): "risk", ("web/c.js", "app/b.py"): "cycle"}
    assert {g["label"] for g in layout["groups"]["structure"]} == {"app", "web"}
    assert {g["label"]: g["count"] for g in layout["groups"]["category"]} == {"資安": 1, "沒有問題": 2}
    assert {g["label"]: g["count"] for g in layout["groups"]["severity"]} == {"高": 1, "沒有問題": 2}
    for prefix in "skv":                                                       # 三種排法都有位置,而且節點不重疊
        spots = [(n[prefix + "x"], n[prefix + "y"], n[prefix + "z"]) for n in layout["nodes"]]
        assert len(set(spots)) == len(spots)


def test_sphere_layout_pulls_depended_on_files_to_the_centre():
    """球狀排法:沒有人匯入的在最外層,有人匯入的在中層,很多檔案匯入的核心在中心;球面有細線網格。"""
    import math

    from codereview.desktop.neuro import brain_layout
    files = [{"path": f"pkg/m{i}.py", "loc": 20, "language": "python"} for i in range(12)]
    links = [{"source": f"pkg/m{i}.py", "target": "pkg/m0.py", "cycle": False} for i in range(1, 7)]
    links.append({"source": "pkg/m7.py", "target": "pkg/m8.py", "cycle": False})

    def distance(node):
        return math.sqrt(node["sx"] ** 2 + node["sy"] ** 2 + node["sz"] ** 2)

    before = brain_layout(files)
    assert len({round(distance(n), 2) for n in before["nodes"]}) == 1          # 還不知道連線:全部在同一個球面上
    assert before["hasCore"] is False and 12 <= len(before["mesh"]["outer"]) <= 36 and before["mesh"]["inner"] == []
    after = brain_layout(files, links)
    nodes = {n["path"]: n for n in after["nodes"]}
    assert (nodes["pkg/m0.py"]["tier"], nodes["pkg/m8.py"]["tier"], nodes["pkg/m1.py"]["tier"]) == (0, 1, 2)
    assert distance(nodes["pkg/m0.py"]) < distance(nodes["pkg/m8.py"]) < distance(nodes["pkg/m1.py"])
    assert after["hasCore"] and after["coreRadius"] > 0
    # 網格線只連真的節點:每條線的兩端都是某個檔案的位置,沒有另外補的點
    spots = {(n["sx"], n["sy"], n["sz"]) for n in after["nodes"]}
    lines = after["mesh"]["outer"] + after["mesh"]["inner"]
    assert lines and all((x1, y1, z1) in spots and (x2, y2, z2) in spots for x1, y1, z1, x2, y2, z2 in lines)
    assert len({tuple(line) for line in lines}) == len(lines)
    label = after["groups"]["structure"][0]
    assert label["label"] == "pkg" and label["count"] == 12


def test_core_files_are_marked():
    from codereview.desktop.neuro import brain_layout
    files = [{"path": f"m{i}.py", "loc": 20, "language": "python"} for i in range(6)]
    links = [{"source": f"m{i}.py", "target": "m0.py", "cycle": False} for i in range(1, 6)]
    nodes = {n["path"]: n for n in brain_layout(files, links)["nodes"]}
    assert nodes["m0.py"]["core"] and nodes["m0.py"]["usedBy"] == 5 and not nodes["m1.py"]["core"]
    assert nodes["m0.py"]["size"] > nodes["m1.py"]["size"]


def test_neuro_svg_draws_nodes_and_coloured_links():
    from codereview.desktop.neuro import brain_layout
    from codereview.reports.exports import neuro_svg
    files, links, findings = _graph_inputs()
    svg = neuro_svg(brain_layout(files, links, findings))
    assert svg.startswith("<svg") and svg.count("<title>") == 3
    assert "app/a.py:400 行,2 個問題" in svg and "#FF4FB6" in svg and "#A98BFF" in svg
    assert neuro_svg({"nodes": []}).startswith("<p>")


# ---- 給 AI 代理的修改指令 ----
def test_fix_prompt_has_problem_rules_and_checks():
    from codereview.reports.fixprompt import fix_plan, fix_prompt
    finding = {"fingerprint": "f1", "rule_id": "B608", "severity": "critical", "category": "security", "cwe": "CWE-89",
               "title": "以字串組合 SQL", "message": "user_id 直接組進 SQL。", "risk": "可以讀出整張表。",
               "suggestion": "改用參數化查詢。", "file_path": "app/db.py", "line_start": 6, "line_end": 7,
               "symbol": "app.db.get_user", "snippet": "cur.execute(sql % user_id)", "verified": True, "mark": ""}
    context = {"usedBy": ["app.service"], "impact": ["app.main"], "dependsOn": [], "tables": ["users"],
               "flows": [{"symbol": "app.db.get_user", "inputs": [{"label": "user_id", "tainted": True}],
                          "outputs": [{"label": "cur.execute", "tainted": True}]}],
               "sameFile": ["裸 except(第 20 行)"]}
    text = fix_prompt(finding, context, "Shop")
    for expected in ("`app/db.py` 第 6 行", "CWE-89", "`app.service`", "`app.main`", "`users`", "未驗證的外部輸入",
                     "cur.execute(sql % user_id)", "python -m pytest", "' OR '1'='1", "不要用關掉檢查的方式",
                     "修改前會失敗、修改後會通過", "逐一檢查呼叫端", "回報格式", "裸 except"):
        assert expected in text, expected
    # 依語言換測試指令;依問題類型換查核
    other = fix_prompt({**finding, "file_path": "web/app.ts", "category": "performance"})
    assert "npx tsc --noEmit" in other and "修改前後各量一次" in other and "' OR '1'='1" not in other
    plan = fix_plan([finding, {**finding, "fingerprint": "f2", "severity": "low", "title": "小問題"},
                     {**finding, "fingerprint": "f3", "mark": "false_positive"}], {"f1": context}, "Shop")
    assert "共 2 個問題" in plan and plan.index("以字串組合 SQL") < plan.index("小問題") and "一次只處理一個" in plan


# ---- 資料流的功能分組與中文說明 ----
def test_flow_labels_group_by_feature_and_describe_functions():
    from codereview.desktop.flowlabels import describe, feature_of, title_of
    assert title_of("app.api.orders.list_orders") == "列出訂單"
    assert title_of("x.get_user_by_id") == "取得使用者 id"
    assert title_of("x.exportCsv") == "匯出 CSV"
    assert title_of("x.frobnicate") == ""                       # 看不懂的名稱不硬翻
    assert feature_of("app/api/orders.py") == ("orders", "訂單(orders)")
    assert feature_of("app/billing/views.py")[0] == "billing"   # 檔名太通用時用上一層資料夾
    rows = describe([{"symbol": "app.api.orders.list_orders", "path": "app/api/orders.py"}])
    assert rows[0]["featureLabel"] == "訂單(orders)" and rows[0]["title"] == "列出訂單"
