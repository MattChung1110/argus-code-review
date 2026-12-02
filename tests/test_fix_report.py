"""修改工作單與修改回報:Markdown 合乎語法、回報讀得懂、逐一確認的結果正確、AI 複核、套用到問題清單。"""
from __future__ import annotations

import re
from pathlib import Path

import markdown_it
import pytest
from PySide6.QtWidgets import QApplication

from codereview.ai.providers import FakeProvider
from codereview.desktop.backend import Backend
from codereview.reports import fixreport
from codereview.reports.fixprompt import code, escape, fence

FINDING = {"fingerprint": "f1aa0000bbbb1111", "rule_id": "B608", "severity": "critical", "category": "security", "cwe": "CWE-89",
           "title": "以字串組合 SQL *危險* <script>", "message": "user_id 直接組進 SQL。", "risk": "可以讀出整張表。",
           "suggestion": "改用參數化查詢。", "file_path": "app/db.py", "line_start": 2, "line_end": 2, "symbol": "app.db.get_user",
           "snippet": "    cur.execute(\"SELECT * FROM users WHERE id = %s\" % user_id)\n    # ``` 這行有三個反引號", "verified": True, "mark": ""}


def headings(text: str) -> list[tuple[str, str]]:
    tokens = markdown_it.MarkdownIt("commonmark").enable("table").parse(text)
    return [(tokens[i].tag, tokens[i + 1].content) for i, token in enumerate(tokens) if token.type == "heading_open"]


def test_markdown_helpers_escape_and_fence_safely():
    assert escape("a*b_c <x>") == "a\\*b\\_c \\<x\\>"
    assert code("x`y") == "``x`y``"
    assert fence("a\n```\nb", "python") == ["````python", "a\n```\nb", "````"]


def test_worksheet_is_valid_markdown_with_one_title_and_ids():
    second = {**FINDING, "fingerprint": "f2bb", "severity": "low", "title": "小問題", "snippet": "x = 1"}
    text = fixreport.worksheet([FINDING, second, {**FINDING, "fingerprint": "f3", "mark": "false_positive"}], {}, "Shop", 7)
    found = headings(text)
    assert [h for h in found if h[0] == "h1"] == [("h1", "修改計畫:Shop(共 2 個問題)")]              # 只有一個最上層標題
    assert ("h2", "任務 1 / 2:T001 以字串組合 SQL \\*危險\\* \\<script\\>") in found                 # 符號被跳脫
    rendered = markdown_it.MarkdownIt("commonmark").render(text)
    assert "<em>危險</em>" not in rendered and "<script>" not in rendered                         # 沒有變成格式或 HTML
    tokens = markdown_it.MarkdownIt("commonmark").parse(text)
    fences = [t for t in tokens if t.type == "fence"]
    assert any("``` 這行有三個反引號" in t.content for t in fences)                        # 程式碼裡的 ``` 沒有把區塊提早關掉
    assert "<!-- argus-task batch=- id=T001 fp=f1aa0000bbbb1111 -->" in text and "<!-- argus-task batch=- id=T002 fp=f2bb -->" in text
    assert "## 修改回報的格式" in text and "f3" not in re.findall(r"fp=(\w+)", text)


def test_report_template_parses_back_to_the_same_tasks():
    template = fixreport.report_template([FINDING, {**FINDING, "fingerprint": "f2bb", "title": "小問題"}], "Shop", 7)
    parsed = fixreport.parse_report(template)
    assert [(i["task"], i["fingerprint"], i["status"]) for i in parsed["items"]] == [("T001", "f1aa0000bbbb1111", "open"),
                                                                                      ("T002", "f2bb", "open")]
    assert parsed["version"] == fixreport.FORMAT_VERSION and parsed["problems"] == []


def test_parser_is_lenient_about_wording_and_layout():
    text = ("# 回報\n\n## T001\n- 指紋: `f1aa0000bbbb1111`\n- **結論**:已修好(順便補了測試)\n- 理由:改用參數化查詢,\n  並加上型別檢查\n\n"
            "### task two\nfingerprint: f2bb\nstatus: false positive\nreason: the value is masked before logging on line 18\n\n"
            "## T003\n- 指紋:f3cc\n- 結論:看心情\n\n## T004\n- 結論:誤報\n")
    items = fixreport.parse_report(text)["items"]
    assert [(i["fingerprint"], i["status"]) for i in items] == [("f1aa0000bbbb1111", "fixed"), ("f2bb", "false_positive"), ("f3cc", ""), ("", "false_positive")]
    assert items[0]["reason"] == "改用參數化查詢,\n並加上型別檢查"                         # 值可以接續好幾行
    assert items[2]["problem"].startswith("看不懂結論") and items[3]["problem"].startswith("沒有指紋")
    assert fixreport.parse_report("隨便一段文字")["problems"]


def test_verify_checks_the_code_and_the_reasons(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "db.py").write_text("def get_user(cur, user_id):\n    cur.execute(\"SELECT * FROM users WHERE id = ?\", (user_id,))\n", encoding="utf-8")
    (tmp_path / "app" / "same.py").write_text("def f(cur, user_id):\n    cur.execute(\"SELECT * FROM users WHERE id = %s\" % user_id)\n", encoding="utf-8")
    findings = [FINDING,
                {**FINDING, "fingerprint": "f2", "file_path": "app/same.py"},
                {**FINDING, "fingerprint": "f3", "file_path": "app/gone.py"},
                {**FINDING, "fingerprint": "f4"}, {**FINDING, "fingerprint": "f5"}, {**FINDING, "fingerprint": "f6", "mark": "accepted_risk"}]
    report = ("## T001\n- 指紋:f1aa0000bbbb1111\n- 結論:已修正\n\n## T002\n- 指紋:f2\n- 結論:已修正\n\n## T003\n- 指紋:f3\n- 結論:已修正\n\n"
              "## T004\n- 指紋:f4\n- 結論:誤報\n- 理由:這裡的 user_id 在第 1 行已經轉成 int,不會是字串\n\n"
              "## T005\n- 指紋:f5\n- 結論:接受風險\n- 理由:不修\n\n## T006\n- 指紋:f6\n- 結論:誤報\n- 理由:已經標記過的問題不會被改掉\n\n"
              "## T007\n- 指紋:ffff\n- 結論:未處理\n")
    results = {r["task"]: r for r in fixreport.verify(fixreport.parse_report(report), findings, tmp_path)}
    assert results["T001"]["verdict"] == "recheck" and "已經改了" in results["T001"]["note"]           # 程式改了:要重新檢測
    assert results["T002"]["verdict"] == "rejected" and "沒有改變" in results["T002"]["note"]          # 說改了,其實沒改
    assert results["T003"]["verdict"] == "recheck" and "不在" in results["T003"]["note"]
    assert results["T004"]["verdict"] == "confirmed" and results["T004"]["action"] == "mark_false_positive"
    assert results["T005"]["verdict"] == "rejected" and results["T005"]["action"] == "none"            # 理由太短
    assert results["T006"]["verdict"] == "skip" and results["T007"]["verdict"] == "skip"
    counts = fixreport.summarize(list(results.values()))
    assert counts["marks"] == 1 and counts["claimedFixed"] == 3


def test_ai_review_can_overrule_a_weak_reason(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "db.py").write_text("x = 1\n", encoding="utf-8")
    results = [{"task": "T001", "fingerprint": FINDING["fingerprint"], "claimedLabel": "誤報", "reason": "我覺得這不是問題,真的不是",
                "verdict": "confirmed", "action": "mark_false_positive", "note": "", "ai": ""},
               {"task": "T002", "fingerprint": "f2", "claimedLabel": "誤報", "reason": "第 1 行已經轉成整數,這裡不會有字串",
                "verdict": "confirmed", "action": "mark_false_positive", "note": "", "ai": ""}]
    seen = []

    def judge(user: str) -> dict:
        seen.append(user)
        return {"agree": "轉成整數" in user, "explanation": "看程式判斷的結果"}

    updated, cost = fixreport.review_claims(FakeProvider(judge), results, [FINDING, {**FINDING, "fingerprint": "f2"}], tmp_path)
    assert updated[0]["verdict"] == "rejected" and updated[0]["action"] == "none" and updated[0]["ai"].startswith("AI 不同意")
    assert updated[1]["action"] == "mark_false_positive" and updated[1]["ai"].startswith("AI 同意")
    assert len(seen) == 2 and "代理的回報" in seen[0] and "理由:" in seen[0] and cost == 0.0


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_round_trip_through_the_app(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    target = tmp_path / "out" / "plan.md"
    target.parent.mkdir()
    template_path = backend.write_fix_plan(str(target))
    plan, template = target.read_text(encoding="utf-8"), Path(template_path).read_text(encoding="utf-8")
    assert plan.startswith("# 修改計畫") and "任務 1 /" in plan and template.startswith("# 修改回報")
    parsed = fixreport.parse_report(template)
    first = parsed["items"][0]
    # 代理:第一個說是誤報並寫理由,其他維持未處理
    filled = template.replace(f"- 指紋:{first['fingerprint']}\n- 結論:未處理",
                              f"- 指紋:{first['fingerprint']}\n- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的", 1)
    report_path = tmp_path / "out" / "report.md"
    report_path.write_text(filled, encoding="utf-8")
    report = backend.load_fix_report(str(report_path))
    assert report["open"] and report["counts"]["marks"] == 1 and report["counts"]["total"] == len(parsed["items"])
    backend.applyFixReport()
    marked = next(d for d in backend._rows if d["fingerprint"] == first["fingerprint"])
    assert marked["mark"] == "false_positive"
    assert "白名單" in store.mark_details(str(sample_project))[first["fingerprint"]]["reason"]
    assert backend.importReport["applied"]
    backend.closeFixReport()
    assert not backend.importReport["open"]
