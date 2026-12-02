"""第 3 代:參考 Trail of Bits 公開的審查方法(insecure-defaults、sharp-edges、differential-review、variant-analysis)。"""
from __future__ import annotations

SETTINGS = '''
import os, secrets
SECRET_KEY = os.environ.get("SECRET_KEY", "dev-secret-123")
RANDOM = os.environ.get("SESSION_SECRET", secrets.token_hex(16))
DEBUG = os.getenv("DEBUG", "true")
REQUIRE_AUTH = os.getenv("REQUIRE_AUTH", "false")
ORIGINS = os.environ.get("CORS_ORIGINS", "*")
TOK = os.environ.get("TOKENIZER_PATH", "x")
HERE = os.environ.get("PWD", ".")
OK = os.environ["DB_PASSWORD"]
SAFE_DEBUG = os.getenv("DEBUG", "0")
def fetch(url, verify=False): ...
def _inner(url, verify=False): ...
def load(data, validate=False): ...
def verify_token(token, key):
    if not token:
        return True
    return token == key
'''


def test_insecure_defaults_in_python():
    from codereview.analyzers.insecure_defaults import findings

    found = {(f.rule_id, f.line_start) for f in findings("app/settings.py", SETTINGS)}
    assert found == {("DEF001", 3), ("DEF002", 5), ("DEF002", 6), ("DEF002", 7), ("DEF003", 12), ("DEF004", 16)}


def test_insecure_defaults_in_javascript_and_tests_are_skipped():
    from codereview.analyzers.insecure_defaults import findings

    js = "const s = process.env.JWT_SECRET || 'changeme';\nconst d = process.env.DEBUG ?? \"true\";\n" \
         "const port = process.env.PORT || '3000';\nconst k = process.env['API_KEY'] || \"abc123\";\n"
    assert [(f.rule_id, f.line_start) for f in findings("src/server.js", js)] == [("DEF001", 1), ("DEF002", 2), ("DEF001", 4)]
    assert findings("tests/test_settings.py", SETTINGS) == [] and findings("src/a.test.ts", js) == []
    assert findings("README.md", SETTINGS) == [] and findings("bad.py", "def (") == []


def test_insecure_default_titles_have_english():
    from codereview.analyzers.insecure_defaults import findings
    from codereview.desktop.sentences import finding_title

    for f in findings("app/settings.py", SETTINGS):
        assert finding_title(f.title, "en") != f.title, f.title


# ---------- 改動的風險分級(differential-review) ----------

def test_change_risk_triage():
    from codereview.trust.change_risk import reason_text, triage

    before = {"app/auth.py": "def login(u, p):\n    if not u:\n        raise ValueError\n    return check(u, p)\n",
              "app/util.py": "def f(x):\n    return x + 1\n", "app/fmt.py": "x = 1\n"}
    after = {"app/auth.py": "def login(u, p):\n    return check(u, p)\n", "app/util.py": "def f(x):\n    return x + 2\n",
             "app/fmt.py": "# 說明\nx = 1\n", "app/pay.py": "def charge(amount):\n    return amount\n",
             "tests/test_util.py": "def test_f(): ...\n", "docs/a.md": "x"}
    result = triage(["app/auth.py", "app/util.py", "app/fmt.py", "docs/a.md"], ["app/pay.py"], before, after,
                    {"app/util.py": [{"line": 2}]}, sorted(after))
    tiers = {f["path"]: f["tier"] for f in result["files"]}
    assert tiers == {"app/auth.py": "high", "app/pay.py": "high", "app/util.py": "medium", "app/fmt.py": "low",
                     "docs/a.md": "low"}
    assert result["files"][0]["path"] in ("app/auth.py", "app/pay.py") and result["depth"] == "small"
    reasons = {f["path"]: f["reasons"] for f in result["files"]}
    assert ["removed", "2"] in reasons["app/auth.py"] and ["topic", "金額"] in reasons["app/pay.py"]
    assert ["untested", ""] not in reasons["app/util.py"]                       # tests/test_util.py 對得上
    assert reason_text("removed", "2") == "拿掉了 2 個檢查" and reason_text("added", "") == "新增的檔案"
    assert triage([], [], {}, {}, {}, [])["counts"] == {"high": 0, "medium": 0, "low": 0}


def test_change_risk_view_in_backend(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    files = [{"path": "a.py", "kind": "changed"}, {"path": "b.py", "kind": "added"}]
    tiers = {"files": [{"path": "b.py", "tier": "high", "reasons": [["topic", "金額"], ["untested", ""]]},
                       {"path": "a.py", "tier": "low", "reasons": [["cosmetic", ""]]}],
             "counts": {"high": 1, "medium": 0, "low": 1}, "depth": "medium"}
    view = backend._risk_view(tiers, files)
    assert view["known"] and files[0]["path"] == "b.py" and files[0]["tierLabel"] == "高風險"
    assert view["files"][0]["reasons"] == "改到金額;沒有對應的測試" and view["files"][0]["untested"]
    assert view["depthNote"] == "改了 2 個程式檔:先看高風險的 1 個。"
    assert backend._risk_view(None, [])["known"] is False


def test_second_scan_records_risk_tiers(tmp_path, store):
    from codereview.scan import ScanOptions, run_scan

    (tmp_path / "auth.py").write_text("def login(user):\n    if not user:\n        raise ValueError('no user')\n    return user\n",
                                      encoding="utf-8")
    (tmp_path / "util.py").write_text("def add(x):\n    return x + 1\n", encoding="utf-8")
    options = ScanOptions(behaviour=False, run_tests=False)
    run_scan(tmp_path, store, "quick", options=options)
    (tmp_path / "auth.py").write_text("def login(user):\n    return user\n", encoding="utf-8")
    (tmp_path / "util.py").write_text("# 加一\ndef add(x):\n    return x + 1\n", encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=options)
    tiers = store.scan_info(result.scan_id)["extra"]["changes"]["riskTiers"]
    assert {f["path"]: f["tier"] for f in tiers["files"]} == {"auth.py": "high", "util.py": "low"}


# ---------- GUARD001 的 JavaScript、TypeScript 版 ----------

JS_UTIL = "export function escapeHtml(s) {\n  return s.replace(/</g, '&lt;');\n}\n"
JS_VIEW = ("import { escapeHtml } from './util';\nel.innerHTML = escapeHtml(name);\nconst safe = escapeHtml(title);\n"
           "box.innerHTML = safe;\nother.innerHTML = comment;\nbanner.innerHTML = '<b>hi</b>';\n")


def test_js_guard001_and_guarded_rule_findings():
    from codereview.analyzers.own_guards_js import analyze
    from codereview.models import Finding, Severity

    rule = Finding(rule_id="JS002", source="jsbasic", category="security", severity=Severity.MEDIUM, title="t",
                   message="m", file_path="src/view.js", line_start=2, line_end=2)
    found = analyze({"src/util.js": JS_UTIL, "src/view.js": JS_VIEW, "src/view.test.js": "x.innerHTML = y;\n"}, [rule])
    assert [(f.rule_id, f.line_start) for f in found] == [("GUARD001", 5)]          # 寫死的文字(第 6 行)不算
    assert "escapeHtml" in found[0].title and found[0].cwe == "CWE-79"
    assert rule.verified is False and "escapeHtml()" in rule.message
    assert analyze({"src/view.js": "a.innerHTML = b;\n"}, []) == []                  # 專案沒有把關函式


def test_js_guard001_in_a_real_scan(tmp_path, store):
    from codereview.scan import ScanOptions, run_scan

    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "util.js").write_text(JS_UTIL, encoding="utf-8")
    (tmp_path / "src" / "view.js").write_text(JS_VIEW, encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert any(f.rule_id == "GUARD001" and f.file_path == "src/view.js" and f.line_start == 5 for f in result.findings)


# ---------- 審查意見標籤進報表 ----------

def test_review_labels_in_csv_xlsx_and_html(tmp_path, store):
    from codereview.desktop.insights import findings_csv
    from codereview.reports.exports import COLUMNS, _row
    from codereview.reports.export_labels import Localizer
    from codereview.reports.html import build_report_context, render_report
    from codereview.scan import ScanOptions, run_scan

    row = {"severity": "high", "rule_id": "R", "title": "t", "file_path": "a.py", "line_start": 1, "category": "bug",
           "source": "ruff", "status": "new", "mark": "", "message": "m"}
    assert COLUMNS[-4][0] == "審查意見" and _row(row)[-4] == "必須修" and _row(row, Localizer("en"))[-4] == "Must fix"   # 第 9 代後面多了負責人、放了幾天
    csv_text = findings_csv([row])
    assert csv_text.splitlines()[0].endswith(",審查意見,負責人,放了幾天,修改包第幾批") and ",必須修," in csv_text.splitlines()[1]
    assert findings_csv([row], "en").splitlines()[1].endswith(",Must fix,,,")
    (tmp_path / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    chinese = render_report(build_report_context(store, result.scan_id))
    english = render_report(build_report_context(store, result.scan_id, "en"), language="en")
    assert "<small>必須修</small>" in chinese or "<small>應該修</small>" in chinese
    assert "<small>Must fix</small>" in english or "<small>Should fix</small>" in english


# ---------- 舊檢測的預篩預覽(P33) ----------

def test_noise_preview_counts_without_changing_rows():
    from codereview.trust import noise

    rows = [{"rule_id": "AI-security", "source": "ai", "category": "security", "title": "可能造成阻斷服務", "message": "",
             "file_path": "a.py", "line_start": 3, "verified": True, "mark": ""},
            {"rule_id": "AI-security", "source": "ai", "title": "rate limit missing", "file_path": "a.py", "line_start": 4,
             "verified": True, "mark": "false_positive"},                                     # 已標記:不算
            {"rule_id": "TAINT-SQL", "source": "taint", "title": "denial of service", "file_path": "a.py", "line_start": 5,
             "verified": True, "mark": ""}]                                                   # 有證據:不篩
    counts = noise.preview(rows)
    assert counts == {"dos": {"label": noise.RULE_LABELS["dos"], "why": counts["dos"]["why"], "count": 1,
                              "examples": [{"rule": "AI-security", "title": "可能造成阻斷服務", "location": "a.py:3"}]}}
    assert rows[0]["verified"] is True and noise.preview(rows, {"dos"}) == {}


# ---------- 找相似的地方(variant analysis,實驗) ----------

def test_variants_widen_one_step_at_a_time(tmp_path):
    from codereview.trust.variants import find, key_call

    (tmp_path / "a.py").write_text("def f(cur, q):\n    cur.execute(\"SELECT \" + q)\n    print(len(q))\n", encoding="utf-8")
    (tmp_path / "b.py").write_text("def g(cur, q):\n    cur.execute(\"SELECT \" + q)\n    cur.execute(sql, (q,))\n"
                                   "    db.execute(other)\n", encoding="utf-8")
    finding = {"file_path": "a.py", "line_start": 2, "snippet": "    cur.execute(\"SELECT \" + q)", "rule_id": "B608"}
    assert key_call(finding["snippet"]) == "cur.execute"
    result = find(tmp_path, ["a.py", "b.py", "missing.py"], finding, flagged={("b.py", 2)})
    levels = [(i["path"], i["line"], i["level"], i["flagged"]) for i in result["items"]]
    assert levels == [("b.py", 2, 1, True), ("b.py", 3, 2, False), ("b.py", 4, 3, False)]
    assert result["total"] == 3 and [b["level"] for b in result["byLevel"]] == [1, 2, 3]
    assert find(tmp_path, ["a.py"], {"file_path": "a.py", "line_start": 1, "snippet": ""}, set())["total"] == 0


# ---------- 第 9 輪的補強 ----------

def test_hardening_round_nine(store):
    from PySide6.QtWidgets import QApplication

    from codereview.analyzers.insecure_defaults import findings
    from codereview.analyzers.own_guards_js import defined_guards
    from codereview.desktop.backend import Backend
    from codereview.trust.change_risk import triage

    # 改過、但上一版沒有留下內容:中風險,寫明比不出來(不是「新增的檔案」)
    result = triage(["a.py"], [], {}, {"a.py": "x = 1\n"}, {}, ["a.py"])
    assert result["files"] == [{"path": "a.py", "tier": "medium", "reasons": [["unknown", ""], ["untested", ""]]}]   # 沒有測試的原因照樣保留
    # 紀錄裡的分級壞掉的部分略過
    QApplication.instance() or QApplication([])
    view = Backend(store)._risk_view({"files": [{"tier": "weird"}, "x", {"path": "b.py", "tier": "low"}], "counts": {}},
                                     [])
    assert [f["path"] for f in view["files"]] == ["b.py"]
    # 壓縮過的超長行不看
    long_line = "var a=process.env.SECRET_KEY||'x';" + "a" * 3000
    assert findings("dist/app.js", long_line) == []
    assert defined_guards({"a.js": "function escapeHtml(s){return s}" + " " * 3000}) == {}


def test_variants_keep_specific_calls_but_not_generic_methods(tmp_path):
    from codereview.trust.variants import find, key_call

    (tmp_path / "a.py").write_text("import os\nA = os.environ.get('SECRET_KEY', 'x')\nB = os.environ.get('TOKEN', 'y')\n"
                                   "C = data.get('k')\n", encoding="utf-8")
    finding = {"file_path": "a.py", "line_start": 2, "snippet": "A = os.environ.get('SECRET_KEY', 'x')"}
    assert key_call(finding["snippet"]) == "os.environ.get" and key_call("x = get(1)") == ""
    result = find(tmp_path, ["a.py"], finding, set())
    assert [(i["line"], i["level"]) for i in result["items"]] == [(3, 2)]           # data.get 不算


def test_review_practices_are_in_the_knowledge_base(tmp_path):
    from codereview import knowledge
    from codereview.checks.catalog import CATALOG

    items = knowledge.entries(CATALOG, tmp_path / "none.json")
    practices = [e for e in items if e["kind"] == "practice"]
    assert len(practices) == 14 and knowledge.summary(items)["practices"] == 14
    sources = " ".join(p["proposedBy"] for p in practices)
    for name in ("Anthropic", "Google", "awesome-skills", "feiskyer", "Trail of Bits"):
        assert name in sources
    assert all(p["how"] and p["skip"].startswith(("不用 AI", "要用 AI")) and p["review"] for p in practices)


def test_review_practices_show_checks_but_no_internal_file_names(tmp_path):
    from codereview import knowledge
    from codereview.checks.catalog import CATALOG

    practices = {e["id"]: e for e in knowledge.entries(CATALOG, tmp_path / "none.json") if e["kind"] == "practice"}
    assert "缺少速率限制" in practices["KB-P-001"]["items"] and "TypeScript" in practices["KB-P-007"]["items"]
    assert "命名" in practices["KB-P-005"]["items"] and "DEF004" in practices["KB-P-010"]["items"]
    for entry in practices.values():                          # 介面上不露出 Argus 自己的原始檔名
        assert ".py" not in entry["what"] + entry["how"] + entry["skip"] + entry["items"], entry["id"]


# ---------- 補齊四個來源的檢查項 ----------

def test_noise_covers_the_full_findings_filter_and_prompt_exclusions():
    from codereview.models import Severity
    from codereview.trust import noise

    def kind(title, path="a.py", category="security"):
        rule = noise.match(Finding(rule_id="AI-x", source="ai", category=category, severity=Severity.MEDIUM, title=title,
                                   message="", file_path=path, line_start=1, line_end=1))
        return rule.key if rule else None

    from codereview.models import Finding
    assert kind("Unlimited requests to the API") == "rate"
    assert kind("Potential socket leak") == "leak" and kind("Malicious redirect") == "redirect"
    assert kind("Overwhelm the server memory") == "dos" and kind("Regex flooding") == "regex"
    assert kind("Arbitrary memory read") == "memory" and kind("Arbitrary memory read", "a.c") is None
    assert kind("Secrets are stored on disk in plain text") == "disk_secret"
    assert kind("Missing input validation", category="logic") == "validation"
    assert kind("Missing input validation", category="security") is None          # 資安類的不篩


def test_ai_prompt_lists_categories_exclusions_and_project_rules(tmp_path):
    from codereview.ai.guidelines import read
    from codereview.ai.reviewer import PROMPT_VERSION, SYSTEM_PROMPT, AIReviewer, build_user_prompt
    from codereview.ai.providers import FakeProvider

    assert PROMPT_VERSION == "review-v4" and "XXE" in SYSTEM_PROMPT and "linter" in SYSTEM_PROMPT
    assert read(tmp_path) == ""
    (tmp_path / "AGENTS.md").write_text("所有 SQL 必須用參數化查詢。\n" + "x" * 3000, encoding="utf-8")
    guide = read(tmp_path)
    assert guide.startswith("[AGENTS.md]") and len(guide) <= 1500
    prompt = build_user_prompt("a.py", "x = 1", [], guidelines=guide)
    assert "專案自己寫下的規範" in prompt and "所有 SQL 必須用參數化查詢" in prompt
    seen = []
    reviewer = AIReviewer(FakeProvider(lambda user: seen.append(user) or {"findings": [
        {"title": "t", "category": "logic", "severity": "high", "line_start": 1, "line_end": 1, "evidence": "zzz not here",
         "message": "m", "risk": "", "suggestion": "", "cwe": "", "confidence": 0.9, "exploit_scenario": ""},
        {"title": "t2", "category": "logic", "severity": "high", "line_start": 99, "line_end": 99, "evidence": "",
         "message": "", "risk": "", "suggestion": "", "cwe": "", "confidence": 0.9, "exploit_scenario": ""}]}))
    reviewer.guidelines = guide
    reviewer.review_file("a.py", "x = 1\n", [])
    assert "所有 SQL" in seen[0] and reviewer.egress["gates"]["quote"] == 1 and reviewer.egress["gates"]["range"] == 1


def test_google_aspects_labels_and_language_lists():
    from codereview.ai.language_focus import focus_section
    from codereview.reports.review_guide import DIMENSIONS, label_of, label_text
    from codereview.trust.scope_report import review_scope

    keys = [d[0] for d in DIMENSIONS]
    assert {"style", "consistency", "every_line", "context", "good"} <= set(keys) and len(keys) == 13
    assert label_text(label_of({"severity": "medium", "category": "maintainability"})) == "可以考慮"
    assert label_text(label_of({"severity": "low", "verified": False}), "en") == "FYI"
    for path, word in (("a.php", "hash_equals"), ("a.rb", "safe_load"), ("a.c", "snprintf"), ("a.cpp", "weak_ptr"),
                       ("a.tsx", "useEffect"), ("a.jsx", "Hook")):
        assert word in focus_section(path), path
    assert "useEffect" not in focus_section("a.ts")
    scope = review_scope({"aiEgress": {"gates": {"quote": 2, "format": 0}}}, ["a.py"], "deep")
    assert scope["gates"] == [{"key": "quote", "text": "引用的程式碼和那幾行對不上(列為僅供參考)", "count": 2}]


def test_large_changes_are_flagged(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.trust.change_risk import triage

    big = "\n".join(f"x{i} = {i}" for i in range(450))
    result = triage([], ["big.py"], {}, {"big.py": big}, {}, ["big.py"])
    assert result["lines"] == 450
    QApplication.instance() or QApplication([])
    note = Backend(store)._risk_view(result, [])["depthNote"]
    assert "450 行(超過 400 行)" in note


def test_knowledge_practices_cover_the_new_items(tmp_path):
    from codereview import knowledge
    from codereview.checks.catalog import CATALOG

    practices = {e["id"]: e for e in knowledge.entries(CATALOG, tmp_path / "none.json") if e["kind"] == "practice"}
    assert len(practices) == 14 and "AGENTS.md" in practices["KB-P-013"]["items"]
    assert "XXE" in practices["KB-P-002"]["items"] and "一致性" in practices["KB-P-005"]["items"]
    assert "可以考慮" in practices["KB-P-006"]["items"] and "PHP" in practices["KB-P-007"]["items"]


def test_architecture_nodes_show_change_risk_and_blast_radius(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend._scan = {"id": 1, "extra": {"changes": {"riskTiers": {"files": [
        {"path": "a.py", "tier": "high", "reasons": [["removed", "2"]]}, {"path": "b.py", "tier": "low", "reasons": []}]}}}}
    graph = {"nodes": [{"id": "a", "path": "a.py", "impact": ["c", "d"]}, {"id": "b", "path": "b.py", "impact": ["c"]},
                       {"id": "c", "path": "c.py", "impact": []}, {"id": "d", "path": "d.py", "impact": []},
                       {"id": "e", "path": "e.py", "impact": []}]}
    backend._annotate_change_risk(graph)
    by_id = {n["id"]: n for n in graph["nodes"]}
    assert graph["changeKnown"] and graph["changeCounts"]["high"] == 1
    assert by_id["a"]["change"] == "high" and by_id["a"]["changeLabel"] == "高風險"
    assert by_id["c"]["affectedBy"] == 1 and by_id["d"]["affectedBy"] == 1 and by_id["e"]["affectedBy"] == 0
    backend._graph = graph
    assert backend.changeReasons("a") == "拿掉了 2 個檢查" and backend.changeReasons("zzz") == ""
    empty = {"nodes": [{"id": "x", "path": "x.py", "impact": []}]}
    backend._scan = {"id": 2, "extra": {}}
    backend._annotate_change_risk(empty)
    assert empty["changeKnown"] is False and empty["nodes"][0]["change"] == ""


def test_crash_report_includes_the_last_actions(tmp_path, monkeypatch):
    import json

    from codereview import incidents

    monkeypatch.setattr(incidents, "_windows_crash_events", lambda since: "")
    monkeypatch.setattr(incidents, "_MARKER", {"path": str(tmp_path / "running.json"), "data": {"pid": 1, "start": 0}})
    monkeypatch.setattr(incidents, "_TRAIL", [])
    for i in range(20):
        incidents.trail(f"換頁:p{i}")
    saved = json.loads((tmp_path / "running.json").read_text(encoding="utf-8"))
    assert len(saved["trail"]) == incidents.TRAIL_SIZE and saved["trail"][-1].endswith("換頁:p19")
    recorded = []
    monkeypatch.setattr(incidents, "record", lambda kind, title, detail="", source="": recorded.append(detail))
    incidents._check_last_run(saved, b"Windows fatal exception: access violation")
    assert "當掉之前最後幾個動作" in recorded[0] and "p19" in recorded[0]


def test_scan_page_graphs_are_not_destroyed_when_the_scan_ends():
    """檢測完成、檢測畫面被藏起來的那一刻刪掉立體網狀圖會讓 Qt 崩潰(2026-11-30 使用者遇到兩次,從檢測台開始檢測必定重現)。
    建立之後就留著。"""
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "ui" / "CodeReviewContent" / "ScanProgress.qml").read_text(encoding="utf-8")
    assert text.count("active: page.graphsMade") == 2 and "releaseGraphs.restart()" in text and "active: page.visible\n" not in text
