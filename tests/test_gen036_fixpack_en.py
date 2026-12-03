"""第 36 代 R2-1:英文介面匯出的修改包(工作單、回報範本、檔名)整份是英文;英文填好的回報匯得進來;
繁體中文的輸出和以前一字不差。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from codereview.reports import fixloop, fixprompt, fixreport

BATCH = "ARGUS-R1-202612021200-abc123"
ROWS = [
    {"fingerprint": "a1b2c3d4e5f6a7b8", "severity": "high", "category": "security", "title": "SQL injection",
     "file_path": "app/db.py", "line_start": 6, "line_end": 6, "rule_id": "S608", "message": "user_id goes into the SQL",
     "snippet": "cur.execute('SELECT * FROM users WHERE id = %s' % user_id)", "verified": True, "mark": ""},
    {"fingerprint": "b1b2c3d4e5f6a7b8", "severity": "low", "category": "maintainability", "title": "Function too long",
     "file_path": "app/report.py", "line_start": 3, "line_end": 3, "rule_id": "C901", "message": "", "verified": True,
     "mark": ""},
]
CJK = re.compile(r"[一-鿿]")


def _english_pack(**extra):
    history = extra.pop("history", {})
    ws = fixreport.worksheet(ROWS, {}, "demo", 3, 1, history, batch=BATCH, attempts={"b1b2c3d4e5f6a7b8": 2},
                             report_name=f"demo_report_{BATCH}.md", lang="en")
    tpl = fixreport.report_template(ROWS, "demo", 3, 1, batch=BATCH, history=history, attempts={"b1b2c3d4e5f6a7b8": 2},
                                    report_name=f"demo_report_{BATCH}.md", lang="en")
    return ws + fixreport.git_section(BATCH, ROWS, 1, "en"), tpl


def test_english_worksheet_and_template_have_no_chinese():
    ws, tpl = _english_pack()
    assert not [line for line in (ws + tpl).splitlines() if CJK.search(line)]
    assert ws.startswith("# Fix plan: demo (2 findings)")
    for heading in ("## Start check", "## Task list", "### Rules you must follow", "### Definition of done",
                    "## Fix report format", "## Suggested branch and commits", "You must fill in \"Advice\""):
        assert heading in ws
    # 機器讀的隱藏註解和中文版一樣
    assert f"<!-- argus-worksheet version={fixreport.FORMAT_VERSION} batch={BATCH} " in ws
    assert f"<!-- argus-task batch={BATCH} id=T001 fp=a1b2c3d4e5f6a7b8 -->" in ws
    assert f"<!-- argus-report version={fixreport.FORMAT_VERSION} batch={BATCH} " in tpl
    for field in ("- Fingerprint: a1b2c3d4e5f6a7b8", "- Conclusion: Not handled", "- Root cause:", "- Fix approach:",
                  "- Files changed:", "- Tests:", "- Reason:", "- Remaining risk:", "- Advice: (required"):
        assert field in tpl
    assert "Fixed, False positive, Accepted risk, Won't fix, Not handled" in tpl


def test_untouched_english_template_reads_as_not_handled():
    _ws, tpl = _english_pack()
    parsed = fixreport.parse_report(tpl)
    assert [item["status"] for item in parsed["items"]] == ["open", "open"]
    assert parsed["batch"] == BATCH and parsed["ack"] == "" and parsed["agent"] == ""        # 說明文字不算填了
    assert all(item["advice"] == "" and item["problem"] == "" for item in parsed["items"])


def test_filled_english_template_imports():
    _ws, tpl = _english_pack()
    filled = (tpl.replace("- Start confirmed: (fill in", "- Start confirmed: 2026-12-02 10:00 (fill in", 1)
              .replace("- Agent: (fill in your name and model, e.g. Claude Code)", "- Agent: Claude Code", 1)
              .replace("- Conclusion: Not handled", "- Conclusion: Fixed", 1)
              .replace("- Root cause:", "- Root cause: user_id was formatted into the SQL string", 1)
              .replace("- Fix approach:", "- Fix approach: parameterized query", 1)
              .replace("- Files changed:", "- Files changed: app/db.py:6", 1)
              .replace("- Tests:", "- Tests: python -m pytest -> 12 passed", 1)
              .replace("- Conclusion: Not handled", "- Conclusion: False positive", 1))
    filled = filled.replace("- Reason:\n- Remaining risk:\n- Advice: (required",
                            "- Reason: the function is only called from one place and the length is a generated table\n"
                            "- Remaining risk: none\n- Advice: Mark as false positive (required", 1)
    parsed = fixreport.parse_report(filled)
    first, second = parsed["items"]
    assert first["status"] == "fixed" and first["cause"].startswith("user_id") and first["change"] == "parameterized query"
    assert first["changes"] == "app/db.py:6" and "12 passed" in first["tests"]
    assert second["status"] == "false_positive" and second["reason"].startswith("the function") and second["risks"] == "none"
    assert fixreport.advice_of(second["advice"]) == "false_positive"
    assert parsed["agent"] == "Claude Code" and parsed["ack"].startswith("2026-12-02")
    results = fixreport.verify(parsed, ROWS, Path("."))
    assert results[1]["verdict"] == "confirmed" and results[1]["action"] == "mark_false_positive"


@pytest.mark.parametrize("answer, status", [("Fixed", "fixed"), ("False positive", "false_positive"),
                                            ("Accepted risk", "accepted_risk"), ("Won't fix", "no_change"),
                                            ("Not handled", "open"), ("已修正", "fixed"), ("不值得修改", "no_change")])
def test_both_languages_answers(answer, status):
    assert fixreport._status_of(answer) == status


@pytest.mark.parametrize("label", ["Needs your decision", "Accept the risk", "Mark as false positive", "Needs redesign",
                                   "Cannot do", "Continue fixing"])
def test_english_advice_words(label):
    from codereview.reports import fixpack_en

    key = next(k for k, v in fixpack_en.ADVICE.items() if v == label)
    assert fixreport.advice_of(label) == key


def test_chinese_output_is_unchanged_by_the_language_switch():
    """繁體中文(預設與明白指定 zh_TW)產出的內容完全相同;中文欄位照樣讀得懂。"""
    kwargs = {"batch": BATCH, "attempts": {"b1b2c3d4e5f6a7b8": 2}, "report_name": f"demo_回報_{BATCH}.md"}
    default = fixreport.worksheet(ROWS, {}, "demo", 3, 1, {}, **kwargs)
    explicit = fixreport.worksheet(ROWS, {}, "demo", 3, 1, {}, **kwargs, lang="zh_TW")
    strip = re.compile(r"generated=\S+")
    assert strip.sub("", default) == strip.sub("", explicit) and default.startswith("# 修改計畫:demo")
    assert fixreport.report_template(ROWS, "demo", 3, 1, **kwargs) == fixreport.report_template(ROWS, "demo", 3, 1, **kwargs,
                                                                                                lang="zh_TW")
    assert fixreport.git_section(BATCH, ROWS, 1) == fixreport.git_section(BATCH, ROWS, 1, "zh_TW")
    assert fixprompt.fix_prompt(ROWS[0]) == fixprompt.fix_prompt(ROWS[0], lang="zh_TW")
    assert "結論:未處理" in fixreport.report_template(ROWS, "demo", 3, 1, **kwargs)


def test_english_history_in_the_next_round():
    history = {"a1b2c3d4e5f6a7b8": [
        {"fingerprint": "a1b2c3d4e5f6a7b8", "round": 1, "role": "agent", "kind": "fixed", "text": "",
         "data": {"claimedLabel": "已修正", "cause": "string formatting"}},
        {"fingerprint": "a1b2c3d4e5f6a7b8", "round": 1, "role": "followup", "kind": "user", "text": "please add a test",
         "data": {}}]}
    lines = fixloop.history_markdown(history["a1b2c3d4e5f6a7b8"], lang="en")
    assert lines[0].startswith("### Earlier rounds") and "conclusion \"Fixed\"; root cause: string formatting" in lines[2]
    ws, tpl = _english_pack(history=history)
    assert "Some tasks were handled in earlier rounds" in ws and "- Reply to last round:" in tpl


def test_backend_exports_english_pack_and_imports_it(store, sample_project, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from test_desktop import _scan

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    _scan(backend, sample_project)
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    out = tmp_path / "out"
    out.mkdir()
    template_path = Path(backend.write_fix_plan(str(out / "demo_fix-plan_round1.md")))
    assert template_path.name == "demo_fix-plan_round1_report-template.md"
    batch = backend._last_batch
    expected = backend.report_name(batch)
    assert expected == f"{backend.projectName}_report_{batch}.md"
    worksheet = (out / "demo_fix-plan_round1.md").read_text(encoding="utf-8")
    assert worksheet.startswith("# Fix plan:") and f"`{expected}`" in worksheet and "## Suggested branch and commits" in worksheet
    template = template_path.read_text(encoding="utf-8")
    items = fixreport.parse_report(template)["items"]
    first = items[0]["fingerprint"]
    filled = (template.replace("- Start confirmed: (fill in", "- Start confirmed: 2026-12-02 10:00 (fill in", 1)
              .replace(f"- Fingerprint: {first}\n- Conclusion: Not handled",
                       f"- Fingerprint: {first}\n- Conclusion: False positive\n"
                       "- Reason: the value is checked against an allow list before it reaches this line", 1))
    (out / expected).write_text(filled, encoding="utf-8")
    report = backend.load_fix_report(str(out / expected))
    mine = next(r for r in report["items"] if r["fingerprint"] == first)
    assert mine["claimed"] == "false_positive" and mine["verdict"] == "confirmed"
    assert not any(expected in p for p in report["problems"])            # 英文的指定檔名算數
    # 換回繁體中文介面:同一批的中文檔名也算照指定的存
    monkeypatch.setattr(backend, "_lang", lambda: "zh_TW")
    chinese = out / backend.report_name(batch)
    assert chinese.name == f"{backend.projectName}_回報_{batch}.md"
    chinese.write_text(filled, encoding="utf-8")
    assert not any(chinese.name in p for p in backend.load_fix_report(str(chinese))["problems"])
