"""修改循環(PDCA):派工、代理回答、決定、重新檢測對帳;下一輪工作單附上回覆;清單的已解決/未解決切換。"""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from codereview.desktop.backend import Backend
from codereview.reports import fixloop, fixreport


def entry(fp, role, kind="", text="", round_no=1, scan_id=1, **data):
    return {"fingerprint": fp, "round": round_no, "role": role, "kind": kind, "text": text, "scan_id": scan_id, "data": data}


def test_state_follows_the_loop():
    assert fixloop.state_of([], True)["phase"] == "plan"
    task = [entry("a", "task")]
    assert fixloop.state_of(task, True)["phase"] == "do"
    answered = task + [entry("a", "agent", "fixed", "改了")]
    assert fixloop.state_of(answered, True)["phase"] == "check"
    waiting = answered + [entry("a", "decision", "rescan", "等重新檢測")]
    assert fixloop.state_of(waiting, True) | {} == {**fixloop.state_of(waiting, True), "phase": "check", "waiting": "等重新檢測"}
    still = waiting + [entry("a", "rescan", "still", "重新檢測後問題還在")]
    back = fixloop.state_of(still, True)
    assert back["phase"] == "plan" and "還在" in back["reply"] and back["round"] == 1
    assert fixloop.state_of(waiting, False) == {**fixloop.state_of(waiting, False), "phase": "act", "resolution": "fixed"}
    assert fixloop.state_of(task, True, "false_positive")["resolution"] == "false_positive"
    # 下一輪派工之後,上一輪的回覆不再算「最近的回覆」
    assert fixloop.state_of(still + [entry("a", "task", round_no=2)], True)["reply"] == ""


def test_apply_and_rescan_entries():
    results = [
        {"task": "T001", "fingerprint": "a", "claimed": "fixed", "claimedLabel": "已修正", "verdict": "rejected", "action": "none",
         "reason": "改了", "note": "回報說已修正,但檔案裡那段程式沒有改變。", "ai": ""},
        {"task": "T002", "fingerprint": "b", "claimed": "false_positive", "claimedLabel": "誤報", "verdict": "confirmed",
         "action": "mark_false_positive", "reason": "值在第 3 行已經轉成整數", "note": "理由夠具體", "ai": "AI 同意:對"},
        {"task": "T003", "fingerprint": "c", "claimed": "fixed", "claimedLabel": "已修正", "verdict": "recheck", "action": "none",
         "reason": "參數化", "note": "那段程式已經改了。", "ai": ""},
        {"task": "T004", "fingerprint": "d", "claimed": "open", "claimedLabel": "未處理", "verdict": "skip", "action": "none",
         "reason": "", "note": "代理沒有處理", "ai": ""},
        {"task": "T005", "fingerprint": "zz", "claimed": "fixed", "claimedLabel": "已修正", "verdict": "recheck", "action": "none",
         "reason": "", "note": "", "ai": ""}]
    entries = fixloop.apply_entries(results, {"a", "b", "c", "d"}, 1, 5)
    decisions = {e["fingerprint"]: e for e in entries if e["role"] == "decision"}
    assert decisions["a"]["kind"] == "back" and "不採用" in decisions["a"]["text"]
    assert decisions["b"]["kind"] == "marked" and decisions["c"]["kind"] == "rescan" and decisions["d"]["kind"] == "back"
    assert "zz" not in decisions and any(e["role"] == "ai" and e["fingerprint"] == "b" for e in entries)
    threads = fixloop.threads([entry(fp, "task") for fp in "abcd"] + entries)
    before = {fp: fixloop.state_of(th, True) for fp, th in threads.items()}
    rescans = fixloop.rescan_entries(before, threads, present={"a", "b", "d"}, scan_id=6)
    assert [(e["fingerprint"], e["kind"]) for e in rescans if e["kind"] != "seen"] == [("c", "gone")]
    # 已經在需要延伸、這次檢測還在的:記一筆「檢測後還在」,狀態不變,也不算多卡一輪
    seen = [e for e in rescans if e["kind"] == "seen"]
    assert seen and all(e["fingerprint"] in ("a", "b", "d") and "還在" in e["text"] for e in seen)
    for e in seen:
        after = fixloop.state_of(threads[e["fingerprint"]] + [e], True)
        assert after["followup"] and after["attempts"] == before[e["fingerprint"]]["attempts"]
    rescans = fixloop.rescan_entries(before, threads, present={"c"}, scan_id=6)
    assert [(e["fingerprint"], e["kind"]) for e in rescans] == [("c", "still")]
    assert fixloop.rescan_entries(before, threads, present={"c"}, scan_id=5) == []      # 同一次檢測不重複對帳


def test_next_worksheet_carries_the_reply():
    finding = {"fingerprint": "f1", "rule_id": "B608", "severity": "high", "category": "security", "title": "SQL 注入",
               "message": "m", "file_path": "a.py", "line_start": 3, "line_end": 3, "snippet": "x = 1", "verified": True, "mark": ""}
    history = {"f1": [entry("f1", "task"), entry("f1", "agent", "fixed", "改用參數化", claimedLabel="已修正"),
                      entry("f1", "rescan", "still", "重新檢測後問題還在,請找出真正的成因")]}
    text = fixreport.worksheet([finding], {}, "Shop", 9, round_no=2, history=history)
    assert text.startswith("# 修改計畫:Shop(第 2 輪,共 1 個問題)") and "round=2" in text
    past = text.index("### 前幾輪的紀錄")
    assert past < text.index("### 修改時必須遵守的規則")
    assert "結論「已修正」;理由:改用參數化" in text and "請找出真正的成因" in text
    assert "round=2" in fixreport.report_template([finding], "Shop", 9, round_no=2)


def test_orbit_places_each_phase_in_its_quadrant():
    rows = [{"fingerprint": f"p{i}", "severity": sev, "title": "t", "location": "a:1"}
            for i, sev in enumerate(["critical", "low", "high", "medium"])]
    states = {"p0": {"phase": "plan"}, "p1": {"phase": "do"}, "p2": {"phase": "check"}, "p3": {"phase": "act", "resolution": "fixed"}}
    dots = {d["fingerprint"]: d for d in fixloop.orbit(rows, states)}
    assert 270 <= dots["p0"]["angle"] < 360 and 0 <= dots["p1"]["angle"] < 90
    assert 90 <= dots["p2"]["angle"] < 180 and 180 <= dots["p3"]["angle"] < 270
    assert dots["p0"]["radius"] < dots["p2"]["radius"] < dots["p3"]["radius"] < dots["p1"]["radius"]   # 越嚴重越靠近中心
    counts = fixloop.counts({**states, "ref": {"phase": "plan", "reference": True}})
    assert {k: counts[k] for k in ("plan", "do", "check", "act", "total", "open", "percent", "followup", "fresh", "reference", "fixed", "marked")}         == {"plan": 1, "do": 1, "check": 1, "act": 1, "total": 4, "open": 3, "percent": 25, "followup": 0, "fresh": 1,
            "reference": 1, "fixed": 1, "marked": 0}                                       # 僅供參考的不算進流程
    assert any("僅供參考" in line and "1 個" in line for line in fixloop.explain(counts))


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def test_two_rounds_through_the_app(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    total = backend.findings.count
    out = tmp_path / "out"
    out.mkdir()
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    assert backend.loopRound == 1 and backend.loopCounts["do"] >= 1
    items = fixreport.parse_report(template)["items"]
    first, second = items[0]["fingerprint"], items[1]["fingerprint"]
    filled = (template.replace(f"- 指紋:{first}\n- 結論:未處理",
                               f"- 指紋:{first}\n- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的", 1)
              .replace(f"- 指紋:{second}\n- 結論:未處理", f"- 指紋:{second}\n- 結論:已修正", 1))
    (out / "r1_report.md").write_text(filled, encoding="utf-8")
    backend.load_fix_report(str(out / "r1_report.md"))
    backend.applyFixReport()
    counts = backend.loopCounts
    assert counts["act"] >= 1 and counts["plan"] >= 2 and counts["total"] >= total
    # 「已解決」只列標記過的與修好的;「未解決」相反
    backend.setView("resolved")
    assert backend.findings.count >= 1 and all(backend.findings.row_at(i)["phase"] == "act" for i in range(backend.findings.count))
    backend.setView("open")
    assert all(backend.findings.row_at(i)["phase"] != "act" for i in range(backend.findings.count))
    # 說已修正但程式沒改:退回,下一輪工作單附上回覆
    index = backend.findings.index_of(second)
    assert backend.findings.row_at(index)["phase"] == "plan" and "不採用" in backend.findings.row_at(index)["reply"]
    backend.selectFindingByFingerprint(second)
    roles = [e["role"] for e in backend.selectedThread]
    assert roles == ["task", "agent", "decision"]
    backend.setView("")
    second_round = backend.fix_plan_text()
    assert "第 2 輪" in second_round and "前幾輪的紀錄" in second_round and first not in second_round.split("## 任務清單")[1]
    # 循環圖
    backend.setPhase("plan")
    assert backend.filterPhase == "plan" and all(d["phase"] == "plan" for d in backend.loopDots)
    backend.setPhase("plan")
    assert backend.filterPhase == ""


def test_report_v2_keeps_the_diff_and_checks_the_evidence(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "db.py").write_text("def get_user(cur, user_id):\n    return 1\n", encoding="utf-8")
    finding = {"fingerprint": "f1aa0000bbbb1111", "rule_id": "B608", "severity": "high", "category": "security", "title": "SQL",
               "message": "m", "file_path": "app/db.py", "line_start": 2, "line_end": 2, "verified": True, "mark": "",
               "snippet": "    cur.execute(\"SELECT * FROM users WHERE id = %s\" % user_id)"}
    weak = {**finding, "fingerprint": "f2bb0000cccc2222"}
    text = fixreport.report_template([finding, weak], "Shop", 3, batch="ARGUS-R1-202611240900-abc123")
    assert "- 批次:ARGUS-R1-202611240900-abc123" in text and "```diff" in text
    full = text.replace("- 指紋:f1aa0000bbbb1111\n- 結論:未處理\n- 根本原因:\n- 怎麼改:\n- 修改的檔案:\n- 修改前後:\n\n```diff\n```",
                        "- 指紋:f1aa0000bbbb1111\n- 結論:已修正\n- 根本原因:user_id 直接組進字串\n- 怎麼改:改用參數化查詢\n"
                        "- 修改的檔案:app/db.py:2\n- 修改前後:\n\n```diff\n- cur.execute(\"x\" % user_id)\n+ cur.execute(\"?\", (user_id,))\n```", 1)
    full = full.replace("- 測試:\n", "- 測試:pytest → 3 passed\n", 1)
    full = full.replace("- 指紋:f2bb0000cccc2222\n- 結論:未處理", "- 指紋:f2bb0000cccc2222\n- 結論:已修正", 1)
    parsed = fixreport.parse_report(full)
    assert parsed["batch"] == "ARGUS-R1-202611240900-abc123" and parsed["version"] == 2
    first, second = parsed["items"]
    assert first["diff"] == "- cur.execute(\"x\" % user_id)\n+ cur.execute(\"?\", (user_id,))"      # 程式碼區塊原樣保留,不會被當成欄位
    assert first["cause"] and first["change"] == "改用參數化查詢" and first["tests"].startswith("pytest")
    results = {r["fingerprint"]: r for r in fixreport.verify(parsed, [finding, weak], tmp_path)}
    assert results[finding["fingerprint"]]["verdict"] == "recheck" and results[finding["fingerprint"]]["gaps"] == []
    assert "證據齊全" in results[finding["fingerprint"]]["note"] and "改了 app/db.py:2" in results[finding["fingerprint"]]["outcome"]
    gaps = results[weak["fingerprint"]]["gaps"]
    assert "沒有寫怎麼改" in gaps and "沒有測試結果" in gaps and "證據不足" in results[weak["fingerprint"]]["note"]
    assert fixreport.summarize(list(results.values()))["weak"] == 1
    entries = fixloop.apply_entries(list(results.values()), {finding["fingerprint"], weak["fingerprint"]}, 1, 3)
    states = {fp: fixloop.state_of([entry(fp, "task")] + [e for e in entries if e["fingerprint"] == fp], True)
              for fp in (finding["fingerprint"], weak["fingerprint"])}
    assert states[finding["fingerprint"]]["followup"] is False and states[weak["fingerprint"]]["followup"] is True
    assert states[weak["fingerprint"]]["waiting"] == "等重新檢測(證據不足)"


def test_worksheet_v2_puts_this_rounds_request_first():
    finding = {"fingerprint": "f1", "rule_id": "B608", "severity": "high", "category": "security", "title": "SQL 注入",
               "message": "m", "file_path": "a.py", "line_start": 3, "line_end": 3, "snippet": "x = 1", "verified": True, "mark": ""}
    history = {"f1": [entry("f1", "task"), entry("f1", "agent", "fixed", "", claimedLabel="已修正", cause="沒檢查", tests="")]}
    text = fixreport.worksheet([finding], {}, "Shop", 9, round_no=2, history=history, batch="ARGUS-R2-x-1",
                               followups={"f1": "請補上 test_get_user_rejects_injection,並說明呼叫端 api.py 為什麼不用改"})
    assert "batch=ARGUS-R2-x-1" in text and "- 批次編號:`ARGUS-R2-x-1`" in text
    request, past, problem = text.index("### 這一輪的要求"), text.index("### 前幾輪的紀錄"), text.index("### 問題")
    assert request < past < problem and "根本原因:沒檢查" in text
    assert "### 完成的定義" in text and "| 延伸 |" in text
    assert "- 對上一輪的回應:" in fixreport.report_template([finding], "Shop", 9, 2, batch="ARGUS-R2-x-1", history=history)


def test_followup_batches_and_history_through_the_app(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    backend.APPLY_CHUNK = 2                                         # 分批套用:每批 2 個
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    batch = backend.fixBatches[0]["batch"]
    assert batch.startswith("ARGUS-R1-") and f"- 批次:{batch}" in template
    items = fixreport.parse_report(template)["items"]
    first = items[0]["fingerprint"]
    (out / "r1_report.md").write_text(template.replace(f"- 指紋:{first}\n- 結論:未處理", f"- 指紋:{first}\n- 結論:已修正", 1),
                                      encoding="utf-8")
    report = backend.load_fix_report(str(out / "r1_report.md"))
    assert report["batch"] == batch and any("開工確認" in p for p in report["problems"])      # 沒填開工確認:提出警告
    backend.closeFixReport()
    acked = (out / "r1_report.md").read_text(encoding="utf-8").replace("- 開工確認:", "- 開工確認:2026-11-24 15:30 ", 1)
    (out / "r1_report.md").write_text(acked, encoding="utf-8")
    report = backend.load_fix_report(str(out / "r1_report.md"))
    assert [p for p in report["problems"] if "檔名" not in p] == [] and report["ack"].startswith("2026-11-24 15:30")
    assert any("檔名不是工作單指定的" in p for p in report["problems"])                 # 檔名和工作單指定的不一樣:提醒
    named = out / backend.report_name(batch)
    named.write_text(acked, encoding="utf-8")
    assert backend.load_fix_report(str(named))["problems"] == [] and named.name in (out / "r1.md").read_text(encoding="utf-8")
    backend.closeFixReport()
    report = backend.load_fix_report(str(out / "r1_report.md"))
    assert "## 開工確認" in (out / "r1.md").read_text(encoding="utf-8")
    backend.applyFixReport()
    for _ in range(200):                                             # 等分批做完
        if backend.importReport.get("applied"):
            break
        QApplication.processEvents()
    assert backend.importReport["applied"] and backend.importReport["progress"] == 1.0
    # 說已修正但程式沒改 → 需要延伸;沒處理的也是
    assert backend.loopCounts["followup"] == len(items)
    backend.setView("followup")
    assert backend.findings.count == len(items)
    backend.selectFindingByFingerprint(first)
    assert backend.selected["followup"] and backend.selected["reply"]
    backend.setFollowup(first, "請先寫一個會失敗的測試,再改 db.py 第 6 行")
    assert backend.selected["instruction"].startswith("請先寫") and backend.selectedThread[-1]["role"] == "followup"
    # 只匯出需要延伸的:第 2 輪,延伸指示放在任務最上面
    backend.write_fix_plan(str(out / "r2.md"), backend._followup_rows())
    second = (out / "r2.md").read_text(encoding="utf-8")
    assert "第 2 輪" in second and "請先寫一個會失敗的測試" in second and "### 這一輪的要求" in second
    batches = backend.fixBatches
    assert [b["round"] for b in batches] == [2, 1]
    assert batches[1]["results"]["back"] + batches[1]["results"]["waiting"] == len(items)
    # 拿錯批次的回報會被警告
    old = backend.load_fix_report(str(out / "r1_report.md"))
    assert any("不是最新一批" in p for p in old["problems"])
    backend.closeFixReport()
    # 歷史:只看某一批、匯出修改結果報告
    backend.showBatch(batch)
    assert backend.batchFilter == batch and backend.findings.count == len(items)
    text = backend.batch_report_text(batch)
    assert text.startswith("# 修改結果報告") and batch in text and "### 代理怎麼說" in text and "需要延伸" in text
    backend.clearBatchFilter()
    assert backend.batchFilter == ""


def test_rescan_also_settles_weak_evidence_claims():
    thread = [entry("w", "task"), entry("w", "agent", "fixed", "改好了"),
              {**entry("w", "decision", "rescan", "等重新檢測。證據不足"), "data": {"gaps": ["沒有測試結果"]}}]
    before = {"w": fixloop.state_of(thread, True)}
    assert before["w"]["waiting"] == "等重新檢測(證據不足)"
    assert [e["kind"] for e in fixloop.rescan_entries(before, {"w": thread}, set(), 9)] == ["gone"]
    assert [e["kind"] for e in fixloop.rescan_entries(before, {"w": thread}, {"w"}, 9)] == ["still"]


def test_progress_tracks_every_round_and_groups_by_category():
    rows = {"a": {"title": "SQL 注入", "severity": "critical", "category": "security", "file_path": "db.py", "line_start": 6},
            "b": {"title": "吞掉例外", "severity": "high", "category": "reliability", "file_path": "s.py", "line_start": 7}}
    threads = {
        "a": [entry("a", "task"), entry("a", "agent", "fixed"), entry("a", "decision", "rescan"), entry("a", "rescan", "still", "還在"),
              entry("a", "task", round_no=2), entry("a", "agent", "fixed", round_no=2), entry("a", "decision", "rescan", round_no=2),
              entry("a", "rescan", "gone", "消失", round_no=2)],
        "b": [entry("b", "task"), entry("b", "agent", "false_positive"), entry("b", "decision", "marked", "採用")],
        "c": [{**entry("c", "task"), "data": {"title": "已經不在的問題", "severity": "low", "category": "style", "file_path": "x.py",
                                               "line_start": 1}}, entry("c", "agent", "fixed"), entry("c", "decision", "rescan")]}
    states = {"a": fixloop.state_of(threads["a"], False), "b": fixloop.state_of(threads["b"], True, "false_positive"),
              "c": fixloop.state_of(threads["c"], False)}
    data = fixloop.progress(threads, states, rows, [{"round": 1, "batch": "ARGUS-R1-x"}], {"security": "資安", "reliability": "可靠性"})
    cells = {i["fingerprint"]: i["cells"] for g in data["groups"] for i in g["issues"]}
    assert cells == {"a": ["back", "solved"], "b": ["solved", "done"], "c": ["solved", "done"]}   # c:等重新檢測後消失,算在那一輪解決
    first, second = data["rounds"]
    assert (first["sent"], first["solved"], first["back"], first["batch"]) == (3, 2, 1, "ARGUS-R1-x")
    assert (second["sent"], second["solved"], second["solvedTotal"]) == (1, 1, 3)
    assert {g["label"] for g in data["groups"]} == {"資安", "可靠性", "style"} and data["solved"] == 3


def test_reference_findings_stay_out_of_the_numbers_until_confirmed(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    counts = backend.loopCounts
    unverified = [d for d in backend._rows if not d["verified"] and not d["mark"]]
    assert counts["reference"] == len(unverified) and counts["total"] == len(backend._rows) - len(unverified)
    assert counts["fresh"] + counts["act"] == counts["total"] and any("僅供參考" in line for line in backend.loopExplain)
    backend.setView("reference")
    assert backend.findings.count == len(unverified)
    backend.setView("open")
    assert all(not backend.findings.row_at(i)["reference"] for i in range(backend.findings.count))
    backend.setView("")
    if unverified:                                                    # 確認要處理:列入待處理,匯出時會包含
        fp = unverified[0]["fingerprint"]
        before = len(fixreport._todo(backend._plan_rows()))
        backend.confirmFinding(fp)
        assert backend.loopCounts["reference"] == len(unverified) - 1 and backend.loopCounts["fresh"] == counts["fresh"] + 1
        assert len(fixreport._todo(backend._plan_rows())) == before + 1


def test_reports_and_progress_chart_through_the_app(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    items = fixreport.parse_report(template)["items"]
    first = items[0]["fingerprint"]
    filled = template.replace(f"- 指紋:{first}\n- 結論:未處理",
                              f"- 指紋:{first}\n- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的", 1)
    (out / "report.md").write_text(filled, encoding="utf-8")
    backend.load_fix_report(str(out / "report.md"))
    backend.applyFixReport()
    chart = backend.progressChart
    assert len(chart["rounds"]) == 1 and chart["rounds"][0]["sent"] == len(items) and chart["rounds"][0]["solved"] == 1
    assert chart["issues"] == len(items) and chart["rounds"][0]["dateText"]
    card = backend.issueCard(first)
    assert card["title"] and card["now"] == "誤報" and [e["role"] for e in card["thread"]] == ["task", "agent", "decision"]
    assert backend.issueCard("nope") == {}
    progress = backend.loop_report_text("progress")
    assert progress.startswith("# 修改進度總表") and "| 第 1 輪 |" in progress and "解決" in progress
    assert backend.loop_report_text("open").startswith("# 未解決問題清單") and "需要延伸的問題" in backend.loop_report_text("open")
    assert "白名單" in backend.loop_report_text("marks") and "## 誤報(1 個)" in backend.loop_report_text("marks")
    assert "代理回答" in backend.loop_report_text("trace")
    csv_text = backend.loop_report_text("csv")
    assert csv_text.startswith(chr(0xFEFF) + "分類,嚴重度,問題") and csv_text.count("\n") == len(items) + 1
    batch = backend.fixBatches[0]
    assert len(store.fix_batches(sample_project)[0]["summary"]["worksheetSha"]) == 64 and "檔案雜湊" in backend.batch_report_text(batch["batch"])


def test_narrow_signals_keep_clicks_cheap(qt_app, store, sample_project):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    fired = {"changed": 0, "selection": 0, "filter": 0, "page": 0}
    backend.changed.connect(lambda: fired.__setitem__("changed", fired["changed"] + 1))
    backend.selectionChanged.connect(lambda: fired.__setitem__("selection", fired["selection"] + 1))
    backend.filterChanged.connect(lambda: fired.__setitem__("filter", fired["filter"] + 1))
    backend.pageChanged.connect(lambda: fired.__setitem__("page", fired["page"] + 1))
    backend.selectFinding(1)
    backend.setPage("history")
    backend.setView("open")
    backend.setFindingsMode("progress")
    assert fired["changed"] == 0 and fired["selection"] >= 2 and fired["page"] == 1 and fired["filter"] >= 2   # 換頁、點選不再重算全部
    backend.changed.emit()
    assert fired["page"] == 2                                          # changed 仍然會帶動細的訊號
    # 確認修改的檢測:用上一次的檢測方式,畫面寫明目的
    last_mode = backend._scan["mode"]
    backend._next_purpose = "verify"
    backend._scan_purpose, backend._mode = "verify", last_mode
    view = backend.scanPurpose
    assert view["kind"] == "verify" and "確認修改" in view["title"] and any("目的" in line for line in view["lines"])


def test_marks_made_after_a_scan_survive_reopening_the_project(qt_app, store, sample_project):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    target = next(d["fingerprint"] for d in backend._rows if d["verified"] and not d["mark"])
    backend.markFinding(target, "accepted_risk", "下一季整個改寫,這次不動")
    solved = backend.loopCounts["act"]
    again = Backend(store)                                            # 關掉再開
    again.openProject(str(sample_project))
    assert next(d for d in again._rows if d["fingerprint"] == target)["mark"] == "accepted_risk"
    assert again.loopCounts["act"] == solved
    again.clearMark(target)
    third = Backend(store)
    third.openProject(str(sample_project))
    assert next(d for d in third._rows if d["fingerprint"] == target)["mark"] == ""


def test_accepting_risk_is_a_human_decision(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    first = fixreport.parse_report(template)["items"][0]["fingerprint"]
    filled = template.replace(f"- 指紋:{first}\n- 結論:未處理",
                              f"- 指紋:{first}\n- 結論:接受風險\n- 理由:這個函式下一季會整個改寫,這次先不動", 1)
    (out / "report.md").write_text(filled, encoding="utf-8")
    report = backend.load_fix_report(str(out / "report.md"))
    assert report["counts"]["risk"] == 1 and report["acceptRisk"] is False
    backend.applyFixReport()                                          # 預設:代理提出的接受風險不替使用者標記
    row = next(r for r in backend.findings.all_rows() if r["fingerprint"] == first)
    assert row["mark"] == "" and row["followup"] and "由你決定" in row["reply"]
    backend.closeFixReport()
    report = backend.load_fix_report(str(out / "report.md"))          # 打勾:照單全收
    backend.setAcceptRisk(True)
    backend.applyFixReport()
    row = next(r for r in backend.findings.all_rows() if r["fingerprint"] == first)
    assert row["mark"] == "accepted_risk" and row["phase"] == "act"


def test_fixed_claims_are_checked_by_file_changes_not_by_the_flagged_line(tmp_path):
    import hashlib

    (tmp_path / "app").mkdir()
    body = "def big(a):\n    if a:\n        return 1\n    return 2\n"
    (tmp_path / "app" / "big.py").write_bytes(body.encode())
    (tmp_path / "app" / "other.py").write_text("x = 1\n", encoding="utf-8")
    scanned = {"app/big.py": hashlib.sha256(body.encode()).hexdigest(), "app/other.py": hashlib.sha256(b"x = 1\n").hexdigest()}
    finding = {"fingerprint": "c0ffee00c0ffee00", "rule_id": "CPLX001", "severity": "medium", "category": "maintainability",
               "title": "函式 big 複雜度過高", "message": "m", "file_path": "app/big.py", "line_start": 1, "line_end": 4,
               "snippet": "def big(a):", "verified": True, "mark": ""}
    report = "## T001\n- 指紋:c0ffee00c0ffee00\n- 結論:已修正\n- 根本原因:分支太多\n- 怎麼改:拆成兩個函式\n- 修改的檔案:app/big.py\n- 測試:pytest 通過\n"
    parsed = fixreport.parse_report(report)
    untouched = fixreport.verify(parsed, [finding], tmp_path, scanned)[0]
    assert untouched["verdict"] == "rejected" and "一模一樣" in untouched["note"]          # 檔案完全沒改:說法不成立
    # 修好了複雜度:函式的 def 那一行沒變,但檔案改了 → 不能退回,要重新檢測才知道
    (tmp_path / "app" / "big.py").write_text("def big(a):\n    return _one(a)\n\n\ndef _one(a):\n    return 1 if a else 2\n", encoding="utf-8")
    touched = fixreport.verify(parsed, [finding], tmp_path, scanned)[0]
    assert touched["verdict"] == "recheck" and "那一行還在" in touched["note"]
    # 問題的檔案沒改,但代理改了別的檔案(問題的成因在別處):也要重新檢測
    (tmp_path / "app" / "big.py").write_bytes(body.encode())
    (tmp_path / "app" / "other.py").write_text("x = 2\n", encoding="utf-8")
    elsewhere = fixreport.parse_report(report.replace("- 修改的檔案:app/big.py", "- 修改的檔案:app/other.py"))
    result = fixreport.verify(elsewhere, [finding], tmp_path, scanned)[0]
    assert result["verdict"] == "recheck" and "app/other.py" in result["note"]


def test_stuck_findings_ask_for_advice_and_stop_the_loop(qt_app, store, sample_project, tmp_path):
    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    first = None
    for round_no in (1, 2):                                           # 兩輪都「未處理」:卡住
        template_path = backend.write_fix_plan(str(out / f"r{round_no}.md"), backend._followup_rows() if round_no > 1 else None)
        template = Path(template_path).read_text(encoding="utf-8")
        first = first or fixreport.parse_report(template)["items"][0]["fingerprint"]
        (out / f"rep{round_no}.md").write_text(template, encoding="utf-8")
        backend.load_fix_report(str(out / f"rep{round_no}.md"))
        backend.applyFixReport()
        backend.closeFixReport()
    row = next(r for r in backend.findings.all_rows() if r["fingerprint"] == first)
    assert row["attempts"] == 2 and row["stuck"] and "2 輪沒解決" in row["waiting"]
    assert backend.importReport["stuckOpen"] and backend.loopCounts["stuck"] >= 1          # 套用後跳出卡住的問題
    # 第三輪的工作單要求寫建議;範本有「建議」欄
    template_path = backend.write_fix_plan(str(out / "r3.md"), backend._followup_rows())
    sheet, template = (out / "r3.md").read_text(encoding="utf-8"), Path(template_path).read_text(encoding="utf-8")
    assert "### 這一輪必須填「建議」" in sheet and "| 需要你決定 |" in sheet and "- 建議:(必填" in template
    filled = template.replace(f"- 指紋:{first}\n- 結論:未處理", f"- 指紋:{first}\n- 結論:未處理\n- 理由:規格沒有說空清單要回傳什麼", 1)
    block = filled.index(f"- 指紋:{first}")
    cut = filled.index("- 建議:(必填", block)
    filled = filled[:cut] + "- 建議:需要你決定\n- 建議說明:空清單要回傳 None 還是丟例外,兩種呼叫端都有\n" + filled[cut:]
    (out / "rep3.md").write_text(filled, encoding="utf-8")
    report = backend.load_fix_report(str(out / "rep3.md"))
    item = next(i for i in report["items"] if i["fingerprint"] == first)
    assert item["advice"] == "decide" and item["adviceLabel"] == "需要你決定" and "兩種呼叫端" in item["adviceNote"]
    backend.applyFixReport()
    backend.closeFixReport()
    stuck = backend.importReport["stuck"]
    mine = next(s for s in stuck if s["fingerprint"] == first)
    assert mine["attempts"] == 3 and mine["adviceLabel"] == "需要你決定"
    others = [s["fingerprint"] for s in stuck if s["fingerprint"] != first]
    # 擱置:不再匯出,另外算
    backend.resolveStuck(first, "park", "等產品確認")
    row = next(r for r in backend.findings.all_rows() if r["fingerprint"] == first)
    assert row["parked"] and not row["followup"] and backend.loopCounts["parked"] == 1
    assert first not in {d["fingerprint"] for d in backend._followup_rows()} and first not in {d["fingerprint"] for d in backend._plan_rows()}
    assert backend.selectedThread is not None and backend._thread_view(first)[-1]["role"] == "park"
    if others:                                                        # 其他的:接受風險、再延伸一輪
        backend.resolveStuck(others[0], "accept_risk", "下一季重寫")
        assert next(r for r in backend.findings.all_rows() if r["fingerprint"] == others[0])["mark"] == "accepted_risk"
    if len(others) > 1:
        backend.resolveStuck(others[1], "again", "")
        assert next(r for r in backend.findings.all_rows() if r["fingerprint"] == others[1])["instruction"]
    # 擱置的問題寫延伸指示就回到需要延伸
    backend.setFollowup(first, "產品說空清單回傳空清單,請照這個改")
    assert next(r for r in backend.findings.all_rows() if r["fingerprint"] == first)["followup"]


def test_export_names_carry_a_timestamp_and_the_progress_chart_follows_the_filters(qt_app, store, sample_project, tmp_path):
    import re as regex

    from test_desktop import _scan

    backend = Backend(store)
    _scan(backend, sample_project)
    assert regex.fullmatch(r"\d{8}_\d{6}", backend._stamp())                              # 年月日_時分秒
    out = tmp_path / "out"
    out.mkdir()
    backend.write_fix_plan(str(out / "r1.md"))
    batch = backend.fixBatches[0]["batch"]
    assert backend.report_name(batch) == f"{backend.projectName}_回報_{batch}.md"
    full = backend.progressChart
    total = sum(len(g["issues"]) for g in full["groups"])
    assert total == backend.fixBatches[0]["tasks"]
    backend.setFilter("low", "", "", "")
    low = backend.progressChart
    shown = [i for g in low["groups"] for i in g["issues"]]
    assert all(i["severity"] == "low" for i in shown) and len(shown) < total and low["rounds"] == full["rounds"]
    backend.setFilter("", "", "", "")
    assert sum(len(g["issues"]) for g in backend.progressChart["groups"]) == total
