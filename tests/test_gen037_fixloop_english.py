"""R2-1(第 37 代):英文介面的修改迴圈整段是英文。

- 修改流程的報表(進度總表、未解決清單、標記清冊、追蹤全紀錄)、追蹤總表 CSV、修改結果報告跟著介面語言;
- 第二輪修改包裡「這一輪的要求」(上一輪的確認結果)換成英文;
- 詳細內容的時間軸:工具寫的決定、重新檢測的結果、AI 答覆、派工都換成英文;
- 修改包的資料流(回傳值)、整個專案的問題(片段欄)換成英文;匯出全部批次的通知:1 批用單數,批次大小不一時說明原因。
繁體中文的輸出和改之前一字不差(下面的雜湊是在改之前的程式算的)。
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from codereview.reports import fixloop, fixreports

CJK = re.compile(r"[぀-ヿ㐀-鿿]")


def _cjk_lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if CJK.search(line)]


# ---------------------------------------------------------------- 固定的資料(算雜湊用)
FPS = "abcdefgh"
ROWS = {fp: {"fingerprint": fp, "title": "外部輸入未經處理就組進 SQL" if fp in "ab" else "開檔沒有指定編碼", "severity": "high" if fp in "abc" else "low",
             "category": "security" if fp in "abc" else "maintainability", "file_path": f"app/m{fp}.py", "line_start": 3,
             "rule_id": "S608", "mark": "false_positive" if fp == "b" else ("accepted_risk" if fp == "h" else "")}
        for fp in FPS}
BATCHES = [{"round": 1, "batch": "ARGUS-R1-202612020900-aaaaaa"}, {"round": 2, "batch": "ARGUS-R2-202612021000-bbbbbb"}]


def _results() -> list[dict]:
    base = {"claimedLabel": "已修正", "reason": "see the diff", "changes": "a.py", "tests": "pytest", "ai": "",
            "cause": "input trusted", "change": "validate", "diff": "- a\n+ b"}
    return [
        {**base, "task": "T001", "fingerprint": "a", "claimed": "fixed", "verdict": "rejected", "action": "none",
         "note": "回報說已修正,但檔案裡被標記的那一行沒有改變。退回下一輪。", "ai": "AI 不同意:the query is still built by hand"},
        {**base, "task": "T002", "fingerprint": "b", "claimed": "false_positive", "claimedLabel": "誤報", "verdict": "confirmed",
         "action": "mark_false_positive", "note": "理由夠具體,標記為誤報。理由會寫進標記與稽核紀錄。"},
        {**base, "task": "T003", "fingerprint": "c", "claimed": "fixed", "verdict": "recheck", "action": "none",
         "note": "被標記的那一行已經改了。", "gaps": ["沒有寫根本原因", "沒有測試結果"]},
        {**base, "task": "T004", "fingerprint": "d", "claimed": "fixed", "verdict": "recheck", "action": "none",
         "note": "被標記的那一行已經改了。"},
        {**base, "task": "T005", "fingerprint": "e", "claimed": "open", "claimedLabel": "未處理", "verdict": "skip",
         "action": "none", "note": ""},
        {**base, "task": "T006", "fingerprint": "f", "claimed": "accepted_risk", "claimedLabel": "接受風險", "verdict": "hold",
         "action": "none", "note": "代理建議接受這個風險(理由:internal tool only)。要不要接受由你決定:同意的話在這個問題的詳細內容按"
                                   "「接受這個風險」;不同意就寫延伸指示,下一輪請代理修。"},
        {**base, "task": "T007", "fingerprint": "g", "claimed": "false_positive", "claimedLabel": "誤報", "verdict": "rejected",
         "action": "none", "note": "AI 認為這個理由不成立,不標記,退回下一輪。", "ai": "AI 不同意:the input is user controlled",
         "reply": "上一輪的回答不採用。Validate the input before use."},
        {**base, "task": "T008", "fingerprint": "h", "claimed": "accepted_risk", "claimedLabel": "接受風險", "verdict": "confirmed",
         "action": "mark_accepted_risk", "note": "理由夠具體,標記為接受風險。理由會寫進標記與稽核紀錄。"},
    ]


def _stamped(entries: list[dict], start: int) -> list[dict]:
    return [{**e, "at": f"2026-12-02T{9 + (start + i) // 60:02d}:{(start + i) % 60:02d}:00"} for i, e in enumerate(entries)]


def _loop():
    """兩輪:第 1 輪派 8 個、套用、重新檢測;第 2 輪派還沒解決的,再寫一個延伸指示與擱置。"""
    findings = list(ROWS.values())
    tasks = _stamped(fixloop.task_entries(findings, 1, 1, BATCHES[0]["batch"]), 0)
    applied = _stamped(fixloop.apply_entries(_results(), set(FPS), 1, 1), 10)
    threads = fixloop.threads(tasks + applied)
    present = {"a", "b", "d", "e", "f", "g", "h"}
    before = {fp: fixloop.state_of(th, True) for fp, th in threads.items()}
    rescans = _stamped(fixloop.rescan_entries(before, threads, present, 2), 40)
    entries = tasks + applied + rescans
    open_rows = [ROWS[fp] for fp in "adeg"]
    entries += _stamped(fixloop.task_entries(open_rows, 2, 2, BATCHES[1]["batch"]), 50)
    entries += _stamped([{"fingerprint": "a", "round": 2, "role": "followup", "kind": "user", "text": "請先寫一個會失敗的測試"},
                         {"fingerprint": "e", "round": 2, "role": "park", "kind": "user",
                          "text": "已經 2 輪沒有解決。代理的建議:需要你決定"},
                         {"fingerprint": "c", "round": 1, "role": "confirm", "kind": "user",
                          "text": "使用者確認這個推測要處理,列入待處理。"}], 60)
    threads = fixloop.threads(entries)
    states = {fp: fixloop.state_of(th, fp in present, ROWS[fp]["mark"]) for fp, th in threads.items()}
    from codereview.desktop.insights import CATEGORY_LABELS

    progress = fixloop.progress(threads, states, {fp: ROWS[fp] for fp in present}, BATCHES, CATEGORY_LABELS)
    for r in progress["rounds"]:
        r["dateText"] = r["date"][:16].replace("T", " ")
    return threads, states, progress, fixloop.counts(states)


def _outputs(lang: str) -> dict[str, str]:
    threads, states, progress, counts = _loop()
    rows = [ROWS[fp] for fp in FPS]
    marks = {"b": {"mark": "false_positive", "reason": "理由夠具體,標記為誤報。理由會寫進標記與稽核紀錄。"},
             "h": {"mark": "accepted_risk", "reason": "internal tool only"}}
    kw = {} if lang == "zh_TW" else {"lang": lang}
    info = {"batch": BATCHES[0]["batch"], "round": 1, "exported_at": "2026-12-02T09:00:00", "worksheet": "r1.md",
            "report_file": "report.md", "imported_at": "2026-12-02T09:30:00",
            "summary": {"ack": "2026-12-02 09:05", "agent": "Claude Code", "worksheetSha": "ab" * 32, "reportSha": "cd" * 32,
                        "results": {"marked": 2, "back": 3, "waiting": 2, "weak": 1}, "rescan": {"gone": 1, "still": 1}}}
    return {
        "progress": fixreports.progress_report(progress, counts, "demo", **kw),
        "open": fixreports.open_report(rows, states, counts, "demo", **kw),
        "marks": fixreports.marks_register(rows, marks, counts, "demo", **kw),
        "trace": fixreports.trace_report(progress, threads, counts, "demo", lambda v: str(v)[:16].replace("T", " "), **kw),
        "csv": fixreports.tracking_csv(progress, counts, **kw),
        "batch": fixloop.batch_report(info, threads, states, {fp: ROWS[fp] for fp in FPS}, "demo", **kw),
        "history": "\n".join(line for fp in FPS for line in fixloop.history_markdown(threads[fp], **kw)),
    }


@pytest.fixture
def fixed_clock(monkeypatch):
    monkeypatch.setattr(fixreports, "_stamp", lambda: "2026-12-02 12:00")
    from codereview.storage import db

    monkeypatch.setattr(db, "local_time", lambda v: str(v)[:16].replace("T", " "))


# 改之前的程式算出來的雜湊(繁體中文)
ZH_SHA = {
    "progress": "d916e8ac77cc2dd85a94da733c737e0ffeef6c536b3245d799b0d4472f91ce6a",
    "open": "f37eb113c0907e95e233ef3fec0596623d46c42e8198755e6fa00551c8055f85",
    "marks": "9c093720d7b36a1ef76e634be346f5d57ef164b61c10a7199c667e37a5da6974",
    "trace": "e9f230a26aa1708285b449c9ed0f07bc3b6017add6de9bbdff7f3b84385a82b0",
    "csv": "2ce2daf265d1fbb9373ce21a74c3871253c5f59f7b1b390a8471735571b7f3b5",
    "batch": "f274fd175f84d6ff15d1281086076fd66a1f0d3a76e521a3b753368086457190",
    "history": "1bf6d14c181ee364bcee57095e21ff9a036916f57f9e7a588cd8e9edb43913ec",
}


def test_traditional_chinese_outputs_are_byte_identical(fixed_clock):
    got = {name: hashlib.sha256(text.encode("utf-8")).hexdigest() for name, text in _outputs("zh_TW").items()}
    assert got == ZH_SHA


def test_english_reports_have_no_chinese(fixed_clock):
    out = _outputs("en")
    user_text = "請先寫一個會失敗的測試"                  # 使用者自己寫的延伸指示是資料,照原文
    for name, text in out.items():
        left = [line for line in _cjk_lines(text) if user_text not in line]
        assert not left, (name, left)
    assert out["progress"].startswith("# Fix progress: demo") and "| Round 1 | `ARGUS-R1-" in out["progress"]
    assert "| Security | 3 | 2 | 1 | 67% |" in out["progress"]
    assert out["open"].startswith("# Unresolved findings: demo") and "Parked (rounds unsolved: 1;" in out["open"]
    assert "## False positives (1)" in out["marks"] and "marked as a false positive" in out["marks"]
    assert "round 1 Check result: Change received; waiting for a rescan to confirm it." in out["trace"]
    assert "round 2 Parked: Not solved after 2 rounds. The agent's advice: Needs your decision" in out["trace"]
    assert "Round 1 assigned (batch ARGUS-R1-202612020900-aaaaaa)" in out["trace"]
    assert out["csv"].startswith(chr(0xFEFF) + "Category,Severity,Finding,Location,Fingerprint,Status now,Resolved")
    assert "External input built into SQL without checks" in out["csv"] and ",Yes," in out["csv"]
    assert out["batch"].startswith("# Fix results: demo") and "### What the agent said" in out["batch"]
    assert "<!-- argus-batch-report batch=ARGUS-R1-202612020900-aaaaaa round=1 -->" in out["batch"]   # 機器讀的註解不變


def test_simplified_chinese_converts_the_reports():
    from codereview.desktop import sentences

    if sentences._simplified() is None:
        pytest.skip("沒有 OpenCC")
    assert sentences.translate("# 修改進度總表:demo", "zh_CN") == "# 修改进度总表:demo"


# ---------------------------------------------------------------- 整段走一次:git 專案、兩輪
def _git(*args, cwd):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", *args],
                   cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def demo_git(tmp_path):
    if not shutil.which("git"):
        pytest.skip("沒有 git")
    from factories import FIXTURES

    project = tmp_path / "project"
    shutil.copytree(FIXTURES / "demo_shop", project)
    _git("init", "-q", cwd=project)
    _git("add", "-A", cwd=project)
    _git("commit", "-qm", "init", cwd=project)
    return project


def _wait(backend, until, timeout=60):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        backend.wait_for_scan(50)
        QCoreApplication.processEvents()
    assert until()


def _fill(template: str, english: bool, rows: dict, fps: tuple) -> str:
    """回報:第一個已修正、第二個說已修正(沒有提交)、第三個誤報。"""
    if english:
        head, empty = "- Fingerprint: {fp}\n", "- Conclusion: Not handled"
        fixed = ("- Conclusion: Fixed\n- Root cause: input was trusted\n- Fix approach: validate it\n"
                 "- Files changed: {f}\n- Tests: pytest -> 3 passed")
        false_positive = "- Conclusion: False positive\n- Reason: the value is checked against a whitelist before it gets here"
    else:
        head, empty = "- 指紋:{fp}\n", "- 結論:未處理"
        fixed = "- 結論:已修正\n- 根本原因:輸入被信任\n- 怎麼改:先檢查\n- 修改的檔案:{f}\n- 測試:pytest -> 3 passed"
        false_positive = "- 結論:誤報\n- 理由:這個值在進來之前已經被白名單檢查過,不是外部可控的"
    first, second, third = fps
    for fp, body in ((first, fixed.format(f=rows[first]["file_path"])), (second, fixed.format(f=rows[second]["file_path"])),
                     (third, false_positive)):
        template = template.replace(head.format(fp=fp) + empty, head.format(fp=fp) + body, 1)
    return template


def _two_rounds(backend, project: Path, out: Path) -> dict:
    """第 1 輪匯出、填回報、套用、重新檢測、匯出第 2 輪;收集所有的輸出。"""
    from test_desktop import _scan

    from codereview.reports import fixreport

    _scan(backend, project)
    template = Path(backend.write_fix_plan(str(out / "r1.md"))).read_text(encoding="utf-8")
    batch = backend._last_batch
    fps = tuple(i["fingerprint"] for i in fixreport.parse_report(template)["items"][:3])
    rows = {d["fingerprint"]: d for d in backend._rows}
    filled = _fill(template, backend._lang() == "en", rows, fps)
    # 第一個真的改了被標記的那一行,並照修改包建議的訊息提交;第二個說已修正但沒有提交
    target = project / rows[fps[0]]["file_path"]
    lines = target.read_text(encoding="utf-8").splitlines()
    lines[rows[fps[0]]["line_start"] - 1] += "  # changed"
    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _git("add", "-A", cwd=project)
    _git("commit", "-qm", f"fix({batch}/T001): fix it", cwd=project)
    report = out / backend.report_name(batch)
    report.write_text(filled, encoding="utf-8")
    loaded = backend.load_fix_report(str(report))
    assert any(item.get("commits") for item in loaded["items"])          # 找到 T001 的提交
    backend.applyFixReport()
    _wait(backend, lambda: backend.importReport.get("applied") or not backend.importReport.get("open"))
    previous = backend.scanId
    backend.startScan()                                                  # 重新檢測
    _wait(backend, lambda: backend.state == "results" and backend.scanId != previous)
    template2 = Path(backend.write_fix_plan(str(out / "r2.md")))
    texts = {"r1": (out / "r1.md").read_text(encoding="utf-8"), "r2": (out / "r2.md").read_text(encoding="utf-8"),
             "r2_template": template2.read_text(encoding="utf-8"), "batch": backend.batch_report_text(batch)}
    for kind in ("progress", "open", "marks", "trace", "csv"):
        texts[kind] = backend.loop_report_text(kind)
    threads = {fp: backend._thread_view(fp) for fp in fps}
    texts["threads"] = "\n".join(e["text"] for steps in threads.values() for e in steps)
    return {"texts": texts, "threads": threads, "fps": fps}


def test_two_rounds_in_english_have_no_chinese(store, demo_git, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    out = tmp_path / "out"
    out.mkdir()
    result = _two_rounds(backend, demo_git, out)
    texts = result["texts"]
    for name, text in texts.items():
        assert not _cjk_lines(text), (name, _cjk_lines(text)[:5])
    first, second, third = result["fps"]
    steps = {fp: [e["text"] for e in result["threads"][fp]] for fp in result["fps"]}
    assert "After the rescan the issue is gone; resolved." in steps[first]
    assert "Change received; waiting for a rescan to confirm it." in steps[second]
    assert any(s.startswith("After the rescan the issue is still there.") for s in steps[second])
    assert any(s.startswith("Accepted: ") for s in steps[third])
    # 第二輪:「這一輪的要求」是上一輪的確認結果(英文);資料流與整個專案的問題沒有中文
    assert "### This round's request\n\nAfter the rescan the issue is still there." in texts["r2"]
    assert ", return value" in texts["r1"] and "(whole project)" in texts["r1"]
    assert texts["progress"].startswith("# Fix progress: ") and "| Round 2 |" in texts["progress"]
    assert texts["csv"].startswith(chr(0xFEFF) + "Category,") and "Round 2" in texts["csv"].splitlines()[0]
    assert "The AI agent's fix report (" in texts["marks"]


def test_two_rounds_in_traditional_chinese_stay_chinese(store, demo_git, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    out = tmp_path / "out"
    out.mkdir()
    result = _two_rounds(backend, demo_git, out)
    texts = result["texts"]
    assert texts["progress"].startswith("# 修改進度總表:") and "| 第 2 輪 |" in texts["progress"]
    assert texts["csv"].startswith(chr(0xFEFF) + "分類,嚴重度,問題") and texts["trace"].startswith("# 問題追蹤全紀錄")
    assert texts["batch"].startswith("# 修改結果報告") and "回傳值" in texts["r1"] and "(整個專案)" in texts["r1"]
    steps = [e["text"] for e in result["threads"][result["fps"][1]]]
    assert "已收到修改,等重新檢測確認。" in steps and "重新檢測後問題還在。上一輪的修改沒有解決它,請找出真正的成因再改一次。" in steps
    assert "### 這一輪的要求\n\n重新檢測後問題還在。" in texts["r2"]


# ---------------------------------------------------------------- 匯出全部批次的通知
def test_export_all_batches_notice_explains_uneven_batches(store, demo_git, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from test_desktop import _scan

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    _scan(backend, demo_git)
    total = len(backend._exportable(backend._plan_rows()))
    backend.setBatchLimit(max(2, total - 2))                            # 每批比總數少一點:分成幾批,大小不一
    batches = backend._plan_batches(backend._exportable(backend._plan_rows()))
    assert len(batches) >= 2 and sum(len(b) for b in batches) == total
    rank = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    for b in batches:                                   # 分批的規則:每個檔案最嚴重的問題,嚴重度不同的檔案不放同一批
        worst = {}
        for r in b:
            worst[r["file_path"]] = min(worst.get(r["file_path"], 9), rank.get(r["severity"], 9))
        assert len(set(worst.values())) == 1
    note = backend._batch_note(batches)
    assert note.startswith(f"每批最多 {backend._batch_limit()} 個,這次分成 ") and "/".join(str(len(b)) for b in batches) in note
    folder = tmp_path / "all"
    folder.mkdir()
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    backend.export_all_batches(str(folder))
    assert backend.notice.startswith(f"Exported {len(batches)} fix pack batches to ")
    assert "Batches hold up to" in backend.notice and "most severe finding" in backend.notice
    assert not CJK.search(backend.notice)


def test_first_batch_notice_with_the_reason_in_english():
    from codereview.desktop import sentences

    note = "每批最多 25 個,這次分成 12/12/4 個:同一個檔案的問題放在同一批,最嚴重的問題嚴重度不同的檔案也不放在同一批。"
    text = ("已匯出修改工作單與回報範本:a.md、b.md。請 AI 代理改完後把結果填進回報範本,再從這裡匯入。"
            "這次是第 1 批(12 個問題);還有 16 個問題,匯入回報後再匯出下一批。" + note)
    english = sentences.translate(text, "en")
    assert english.endswith("Batches hold up to 25 findings; these batches hold 12/12/4, because findings in the same file "
                            "stay in one batch and files whose most severe finding differs in severity are not put in the "
                            "same batch.") and "This is batch 1 (12 findings)" in english


def test_one_batch_notice_is_singular(store, demo_git, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication
    from test_desktop import _scan

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    _scan(backend, demo_git)
    backend.setBatchLimit(0)                                            # 全部一次:只有 1 批
    folder = tmp_path / "all"
    folder.mkdir()
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    backend.export_all_batches(str(folder))
    assert backend.notice.startswith("Exported 1 fix pack batch to ") and "batches" not in backend.notice
    assert not CJK.search(backend.notice)
