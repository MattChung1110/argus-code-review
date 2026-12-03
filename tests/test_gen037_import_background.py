"""R1-1(第 37 代):「匯入回報」整段在背景;英文的修改紀錄沒有中文。

- 按「匯入回報」選好檔案之後,讀檔、確認、到 git 找每個任務的提交(最多等 5 秒)都在背景執行緒做:
  畫面的執行緒馬上回來,右下角的進度卡顯示「匯入修改回報」,做完的結果和當場做完的一模一樣。
- 匯入還在跑時再按一次,不會再開檔案視窗、也不會開第二個。
- 英文修改包裡「前幾輪的紀錄」:工具寫的決定、重新檢測的結果、AI 答覆都換成英文。
"""
from __future__ import annotations

import re
import time
from pathlib import Path

import pytest

from codereview.reports import fixloop, fixreport

CJK = re.compile(r"[　-〿㐀-䶿一-鿿＀-￯]")
DELAY = 1.0                       # 模擬很慢的 git(實際最多等 5 秒)


def _wait(until, timeout=30):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert until()


@pytest.fixture
def imported(store, sample_project, tmp_path, monkeypatch):
    """掃好樣本專案、匯出修改包、填一份回報(一個誤報、一個已修正);git 查詢變慢。"""
    from PySide6.QtWidgets import QApplication
    from test_desktop import _scan

    from codereview import gitinfo
    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    _scan(backend, sample_project)
    out = tmp_path / "out"
    out.mkdir()
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    items = fixreport.parse_report(template)["items"]
    first, second = items[0]["fingerprint"], items[1]["fingerprint"]
    filled = (template.replace(f"- 指紋:{first}\n- 結論:未處理",
                               f"- 指紋:{first}\n- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的", 1)
              .replace(f"- 指紋:{second}\n- 結論:未處理", f"- 指紋:{second}\n- 結論:已修正", 1))
    report = out / backend.report_name(backend._last_batch)
    report.write_text(filled, encoding="utf-8")
    calls = []

    def slow_git(root, batch, run):
        calls.append(batch)
        time.sleep(DELAY)
        return {"T002": [{"commit": "abc1234", "author": "dev", "date": "2026-12-01", "summary": "fix T002"}]}

    monkeypatch.setattr(gitinfo, "batch_commits", slow_git)
    return backend, report, calls


def _verdicts(report: dict) -> list[tuple]:
    return [(r.get("task"), r["fingerprint"], r["verdict"], r["action"], r.get("note"), len(r.get("commits", [])))
            for r in report["items"]]


def _comparable(report: dict) -> dict:
    return {k: v for k, v in report.items() if k not in ("items",)} | {"verdicts": _verdicts(report)}


def test_import_slot_returns_immediately_and_matches_the_synchronous_result(imported, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    backend, report, calls = imported
    expected = _comparable(dict(backend.load_fix_report(str(report))))      # 當場做完的版本(之前的做法)
    assert len(calls) == 1 and any(v[-1] for v in expected["verdicts"])     # git 找到了 T002 的提交
    backend.closeFixReport()

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(report), "")))
    started = time.perf_counter()
    backend.importFixReport()
    elapsed = time.perf_counter() - started
    assert elapsed < 0.2, f"畫面的執行緒等了 {elapsed:.2f} 秒"
    assert backend.job["label"] == "匯入修改回報" and not backend.importReport["open"]   # 進度卡、對話框還沒開
    _wait(lambda: not backend.job and backend.importReport.get("open"))
    assert len(calls) == 2
    assert _comparable(dict(backend.importReport)) == expected


def test_second_click_while_importing_does_not_start_another(imported, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    backend, report, calls = imported
    asked = []

    def ask(*_args, **_kwargs):
        asked.append(1)
        return str(report), ""

    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(ask))
    backend.importFixReport()
    worker = backend._job_worker
    backend.importFixReport()                       # 連按:還在匯入
    assert asked == [1] and backend._job_worker is worker and "還在進行" in backend._notice
    assert backend.start_fix_report_import(str(report)) is False     # 直接呼叫也只會有一個
    _wait(lambda: not backend.job and backend.importReport.get("open"))
    assert len(calls) == 1 and backend.importReport["items"]


def test_import_result_is_dropped_when_the_project_changed(imported, tmp_path):
    backend, report, _calls = imported
    backend.closeFixReport()
    assert backend.start_fix_report_import(str(report))
    backend._project_path = str(tmp_path / "another")          # 做的期間換了專案
    _wait(lambda: not backend.job)
    assert not backend.importReport.get("open")


def test_job_label_follows_the_interface_language(imported, monkeypatch):
    backend, report, _calls = imported
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    assert backend.start_fix_report_import(str(report))
    assert backend.job["label"] == "Importing the fix report"
    _wait(lambda: not backend.job)


# ---------------------------------------------------------------- 英文的修改紀錄
def _results() -> list[dict]:
    base = {"claimedLabel": "", "reason": "see the diff", "changes": "a.py", "tests": "pytest", "ai": ""}
    return [
        # 說已修正但程式沒改,AI 也不同意:退回(未解決)
        {**base, "task": "T001", "fingerprint": "a", "claimed": "fixed", "verdict": "rejected", "action": "none",
         "note": "回報說已修正,但檔案裡被標記的那一行沒有改變。退回下一輪。", "ai": "AI 不同意:the query is still built by hand"},
        # 誤報、理由夠具體:標記(已解決)
        {**base, "task": "T002", "fingerprint": "b", "claimed": "false_positive", "verdict": "confirmed",
         "action": "mark_false_positive", "note": "理由夠具體,標記為誤報。理由會寫進標記與稽核紀錄。",
         "ai": "AI 同意:the value is validated on line 3"},
        # 已修正、證據不足:等重新檢測,之後消失(已解決)
        {**base, "task": "T003", "fingerprint": "c", "claimed": "fixed", "verdict": "recheck", "action": "none",
         "note": "被標記的那一行已經改了。", "gaps": ["沒有寫根本原因", "沒有測試結果"]},
        # 已修正:等重新檢測,之後還在(未解決)
        {**base, "task": "T004", "fingerprint": "d", "claimed": "fixed", "verdict": "recheck", "action": "none",
         "note": "被標記的那一行已經改了。"},
        # 沒有處理:退回
        {**base, "task": "T005", "fingerprint": "e", "claimed": "open", "verdict": "skip", "action": "none", "note": ""},
        # 代理建議接受風險:由使用者決定(hold)
        {**base, "task": "T006", "fingerprint": "f", "claimed": "accepted_risk", "verdict": "hold", "action": "none",
         "note": "代理建議接受這個風險(理由:internal tool only)。要不要接受由你決定:同意的話在這個問題的詳細內容按"
                 "「接受這個風險」;不同意就寫延伸指示,下一輪請代理修。"},
        # AI 不同意、給了回覆
        {**base, "task": "T007", "fingerprint": "g", "claimed": "false_positive", "verdict": "rejected", "action": "none",
         "note": "AI 認為這個理由不成立,不標記,退回下一輪。", "ai": "AI 不同意:the input is user controlled",
         "reply": "上一輪的回答不採用。Validate the input before use."},
        # 接受風險、理由夠具體:標記(已接受)
        {**base, "task": "T008", "fingerprint": "h", "claimed": "accepted_risk", "verdict": "confirmed",
         "action": "mark_accepted_risk", "note": "理由夠具體,標記為接受風險。理由會寫進標記與稽核紀錄。"},
    ]


def test_english_fix_history_has_no_chinese():
    fps = "abcdefgh"
    tasks = [{"fingerprint": fp, "round": 1, "role": "task", "kind": "", "text": "第 1 輪派工", "scan_id": 1} for fp in fps]
    applied = fixloop.apply_entries(_results(), set(fps), 1, 1)
    threads = fixloop.threads(tasks + applied)
    before = {fp: fixloop.state_of(th, True) for fp, th in threads.items()}
    rescans = fixloop.rescan_entries(before, threads, present={"a", "d", "e", "f", "g"}, scan_id=2)
    kinds = {e["kind"] for e in rescans}
    assert {"gone", "still", "seen"} <= kinds
    threads = fixloop.threads(tasks + applied + rescans)
    # 再檢測一次:重新檢測後還在的,記一筆「第 3 次檢測後還在」並接上原本的回覆
    states = {fp: fixloop.state_of(th, fp in "adefg") for fp, th in threads.items()}
    threads = fixloop.threads(tasks + applied + rescans + fixloop.rescan_entries(states, threads, set("adefg"), 3))
    lines = [line for fp in fps for line in fixloop.history_markdown(threads[fp], lang="en")]
    text = "\n".join(lines)
    assert not [line for line in lines if CJK.search(line)], [line for line in lines if CJK.search(line)]
    for phrase in ("After the rescan the issue is gone; resolved.", "Accepted: The reason is specific enough; marked as "
                   "a false positive.", "Missing evidence: the root cause, test results", "AI disagrees:",
                   "Last round's answer was not accepted. Validate the input before use.",
                   "After the rescan (scan 3) the issue is still there.", "The agent suggests accepting this risk"):
        assert phrase in text, phrase
    # 繁體中文的紀錄不變
    zh = "\n".join(line for fp in fps for line in fixloop.history_markdown(threads[fp]))
    assert "重新檢測後問題消失,已解決。" in zh and "Rescan" not in zh
