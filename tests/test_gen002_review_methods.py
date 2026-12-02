"""第 2 代:參考 GitHub 上的程式碼審查 skill 實作的方法。

常見誤報預篩(Anthropic claude-code-security-review,MIT)、AI 資安問題必附攻擊情境、專案自己的把關函式(GUARD001)、
審查範圍揭露與審查面向(Google eng-practices)、審查意見標籤與依語言載入的重點(awesome-skills/code-review-skill,MIT)。
"""
from __future__ import annotations

from codereview.models import Finding, Severity


def _finding(rule="AI-security", source="ai", title="可能造成阻斷服務", message="", path="app/api.py", line=3,
             verified=True, category="security", severity=Severity.MEDIUM):
    return Finding(rule_id=rule, source=source, category=category, severity=severity, title=title, message=message,
                   file_path=path, line_start=line, line_end=line, verified=verified)


# ---------- 常見誤報預篩 ----------

def test_noise_only_touches_guesses_and_keeps_a_reason():
    from codereview.trust import noise

    guess = _finding(title="Possible denial of service through an unbounded loop")
    evidence = _finding(rule="TAINT-SQL", source="taint", title="denial of service")      # 有證據的不篩
    counts = noise.apply([guess, evidence])
    assert guess.verified is False and "常見的誤報類別" in guess.message
    assert evidence.verified is True
    assert counts["dos"]["count"] == 1 and counts["dos"]["examples"][0]["location"] == "app/api.py:3"


def test_noise_respects_file_types_and_switches():
    from codereview.trust import noise

    c_code = _finding(title="buffer overflow", path="src/x.c")
    py_code = _finding(title="buffer overflow", path="src/x.py")
    assert noise.match(c_code) is None and noise.match(py_code).key == "memory"
    assert noise.match(_finding(title="anything", path="README.md")).key == "docs"
    assert noise.match(_finding(title="ssrf", path="page.html")).key == "ssrf_html"
    assert noise.match(py_code, disabled={"memory"}) is None
    off = _finding(title="rate limit is missing")
    assert noise.apply([off], enabled=False) == {} and off.verified is True


# ---------- AI 資安問題要有攻擊情境 ----------

def _ai_item(**extra):
    item = {"line_start": 1, "line_end": 1, "category": "security", "severity": "high", "title": "SQL 注入",
            "message": "m", "risk": "r", "suggestion": "s", "cwe": "CWE-89", "confidence": 0.95,
            "evidence": "cur.execute(q)"}
    item.update(extra)
    return item


def test_security_finding_needs_a_real_exploit_scenario():
    from codereview.ai.reviewer import AIReviewer

    reviewer = AIReviewer(provider=None)
    lines = ["cur.execute(q)"]
    ok = reviewer._finding(_ai_item(exploit_scenario="攻擊者在 name 參數送 ' OR 1=1 --,讀出整張使用者表"), "a.py", lines)
    assert ok.verified and ok.risk.startswith("攻擊情境:")
    for empty in ("", "無", "N/A", "不適用。", "none"):
        weak = reviewer._finding(_ai_item(exploit_scenario=empty), "a.py", lines)
        assert weak.verified is False and "攻擊情境" in weak.message
    other = reviewer._finding(_ai_item(category="logic"), "a.py", lines)          # 不是資安問題不需要
    assert other.verified


def test_prompt_loads_only_the_files_language():
    from codereview.ai.language_focus import focus_section
    from codereview.ai.reviewer import build_user_prompt

    go = build_user_prompt("svc/main.go", "x := 1", [])
    assert "goroutine" in go and "except" not in go
    assert "except" in focus_section("a/b.py") and focus_section("README.md") == ""


# ---------- 專案自己的把關函式 ----------

GUARDS = '''
import os
def safe_path(p):
    return os.path.basename(p)
def a(request):
    return open(safe_path(request.args["f"]))
def b(request):
    name = safe_path(request.args["g"])
    return open(name)
def c(request):
    return open(request.args["h"])
'''


def test_guard001_points_at_the_projects_own_helper():
    from codereview.analyzers import own_guards
    from codereview.dataflow.taint import analyze_python

    sources = {"app/files.py": GUARDS}
    taint = [f for f in analyze_python("app/files.py", GUARDS, "app.files")[1] if f.rule_id == "TAINT-PATH"]
    found = own_guards.analyze(sources, taint)
    assert [f.line_start for f in found] == [11]
    assert "safe_path" in found[0].title and found[0].rule_id == "GUARD001"
    guarded = [f for f in taint if f.line_start in (6, 9)]
    assert guarded and all(not f.verified and "safe_path" in f.message for f in guarded)


def test_test_files_do_not_define_guards():
    from codereview.analyzers import own_guards
    import ast

    trees = {"tests/test_x.py": ast.parse("def safe_name(x):\n    return x\n"),
             "app/t.py": ast.parse("def test_validate(x):\n    return x\n")}
    assert own_guards.defined_guards(trees) == {}


# ---------- 審查範圍 ----------

def test_review_scope_explains_unseen_files():
    from codereview.trust.scope_report import review_scope

    extra = {"aiReviewed": ["a.py"], "aiEgress": {"withheld": ["b.py"], "reused": 1}, "costCapped": True}
    scope = review_scope(extra, ["a.py", "b.py", "c.py", "d.py"], "deep", failed={"c.py"})
    reasons = {u["path"]: u["reason"] for u in scope["unseen"]}
    assert scope["aiSeen"] == 1 and scope["unseenTotal"] == 3 and scope["reused"] == 1
    assert reasons == {"b.py": "withheld", "c.py": "failed", "d.py": "capped"}
    quick = review_scope({}, ["a.py"], "quick")
    assert not quick["aiUsed"] and quick["unseen"][0]["reason"] == "mode"


def test_review_scope_survives_broken_records():
    from codereview.trust.scope_report import review_scope

    scope = review_scope({"aiReviewed": None, "aiEgress": "x", "skipped": "y", "skippedTotal": "z"}, ["a.py"], "deep")
    assert scope["aiSeen"] == 0 and scope["skippedTotal"] == 0 and scope["unseen"][0]["reason"] == "other"
    assert review_scope(None, [], "deep")["total"] == 0


# ---------- 審查意見標籤、請人看的地方、做得好的地方 ----------

def test_review_labels():
    from codereview.reports.review_guide import label_of

    assert label_of({"severity": "high", "category": "bug"}) == "must"
    assert label_of({"severity": "medium", "category": "security"}) == "must"
    assert label_of({"severity": "medium", "category": "bug"}) == "should"
    assert label_of({"severity": "medium", "category": "maintainability"}) == "consider"      # 第 3 代:Google 的 Optional
    assert label_of({"severity": "high", "category": "bug", "verified": False}) == "fyi"          # 僅供參考:FYI
    assert label_of({"severity": "low", "category": "security"}) == "nit"


def _row(severity, category="bug", status="persisting", line=1):
    return {"severity": severity, "category": category, "title": f"t{line}", "file_path": "a.py", "line_start": line,
            "status": status, "verified": True, "mark": ""}


def test_summary_groups_by_label_and_adds_the_checklist():
    from codereview.reports.summary_md import markdown_summary

    info = {"id": 1, "root_path": "/p/shop", "mode": "quick", "health_score": 80,
            "diff": {"summary": {"new": 0, "persisting": 2, "reappeared": 0, "fixed": 4}}, "extra": {}}
    rows = [_row("critical", line=1), _row("medium", line=2), _row("low", "maintainability", line=3),
            _row("info", line=4)]                                     # 不認得的嚴重度也不能讓摘要失敗
    text = markdown_summary(info, rows, praise=False)
    assert text.index("**必須修**") < text.index("**應該修**") < text.index("**小地方**")
    assert "- [ ] **設計**" in text and "- [ ] **測試**" in text
    assert "做得好的地方" not in text
    praised = markdown_summary(info, rows[1:])                         # 第 25 代轉正:預設就有
    assert "上次以來修好了 4 個問題" in praised and "沒有嚴重或高風險的問題還沒處理" in praised
    english = markdown_summary(info, rows, "en")
    assert "**Must fix**" in english and "For the human reviewer" in english


def test_fix_worksheet_shows_the_label():
    from codereview.reports.fixreport import worksheet

    row = {"fingerprint": "f" * 32, "severity": "medium", "category": "maintainability", "rule_id": "R1",
           "title": "函式太長", "message": "m", "file_path": "a.py", "line_start": 3, "line_end": 3,
           "snippet": "x = 1", "source": "radon", "verified": True, "mark": ""}
    text = worksheet([row], project="shop")
    assert "| 審查意見 |" in text and "| 可以考慮 |" in text
