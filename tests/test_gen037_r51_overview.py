"""第 37 代 R5-1:英文介面走一遍樣本專案找到的問題。

1. 總覽上的數字一致:總評的「共有 N 個」、嚴重度加總、「和上次比」的新增/還沒解決、「這次的變化」的新出現、
   問題分頁的數字,都是同一批(確認的、沒有標記的);僅供參考的推測另外寫出來。
2. 英文的標籤與句子接起來有空格(Recommendation: Not…、first. Since…)。
3. 狀態「新增」在英文是 New,不是按鈕的 Add。
4. 嚴重度標籤的寬度跟著字(英文的 Critical 不會壓到標題)。
5. AI 審查未完成(AI-FAIL)等標題在英文的報告與 CSV 有英文。
6. 知識庫的名稱、分類、狀態有英文(第一筆「語法錯誤」)。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
I18N = ROOT / "ui" / "i18n"
HAN = re.compile(r"[一-鿿]")


def _project(tmp_path, extra: str = "") -> Path:
    project = tmp_path / "proj"
    project.mkdir(exist_ok=True)
    (project / "app.py").write_text(
        "import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n\n\n"
        "def unsafe(data):\n    return eval(data)\n" + extra, encoding="utf-8")
    return project


def _backend(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    return Backend(store, settings=Settings(tmp_path / "settings.json"))


# ---------- 1. 總覽的數字一致 ----------
def test_all_overview_counts_from_one_scan_agree_with_their_labels(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    options = ScanOptions(behaviour=False, run_tests=False)
    project = _project(tmp_path)
    run_scan(project, store, "quick", options=options)
    (project / "more.py").write_text("import os\n\n\ndef go(cmd):\n    os.system(cmd)\n", encoding="utf-8")
    run_scan(project, store, "quick", options=options)
    backend = _backend(store, tmp_path)
    backend.openProject(str(project))
    backend.setLanguage("en")

    counted = backend.property("countedTotal")
    severity = backend.property("severityCounts")
    diff = backend.property("diffSummary")
    changes = backend.property("changes")
    summary = backend.property("summary")
    assert counted > 0 and diff["new"] > 0 and diff["persisting"] > 0
    # 嚴重度加總 = 問題分頁的數字 = 新增 + 復發 + 還沒解決
    assert sum(severity.values()) == counted == diff["open"] == diff["new"] + diff["reappeared"] + diff["persisting"]
    # 「這次的變化」的新出現 = 「和上次比」的新增 + 復發
    assert changes["newCount"] == diff["new"] + diff["reappeared"] and changes["referenceCount"] == 0
    # 總評(檢測當時寫的):「共有 N 個」與「和上次比」那句的數字
    total = int(re.search(r"with (\d+) open finding", summary["summary"]).group(1))
    new, _fixed, back, still = map(int, re.search(
        r"Since last time: (\d+) new, (\d+) fixed, (\d+) reappeared, (\d+) still open", summary["diff_note"]).groups())
    assert total == counted == new + back + still
    assert (new, back, still) == (diff["new"], diff["reappeared"], diff["persisting"])


def test_for_reference_guesses_are_counted_apart_and_labelled(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    project = _project(tmp_path)
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = _backend(store, tmp_path)
    backend.openProject(str(project))
    before = backend.property("changes")["newCount"]
    assert before == backend.property("countedTotal") > 1
    # 一筆變成僅供參考(例如 AI 的推測沒有經過確認):不算進待處理,另外寫出來
    backend._rows = [{**d, "verified": False} if i == 0 else d for i, d in enumerate(backend._rows)]
    changes = backend._changes_view()
    assert changes["newCount"] == before - 1 and changes["referenceCount"] == 1
    assert changes["newCount"] == backend._diff_summary()["new"] + backend._diff_summary()["reappeared"]
    qml = (UI / "OverviewPage.qml").read_text(encoding="utf-8")
    title = qml[qml.index('objectName: "freshTitle"'):]
    assert 'qsTr("(另有 %1 個僅供參考的推測沒有算進來)").arg(changesBlock.c.referenceCount)' in title[:900]
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert english["(另有 %1 個僅供參考的推測沒有算進來)"].startswith(" (plus %1 for-reference")


def test_summary_diff_counts_only_the_counted_findings():
    from codereview.findings.diff import DiffResult
    from codereview.models import Finding, Severity
    from codereview.scan import _counted_diff

    def finding(n, verified=True, mark=""):
        return Finding(rule_id=f"R{n}", source="ruff", category="maintainability", severity=Severity.LOW, title="t",
                       message="m", file_path="a.py", line_start=n, line_end=n, verified=verified, mark=mark)

    shown, guess, marked, carried = finding(1), finding(2, verified=False), finding(3, mark="accepted"), finding(4)
    diff = DiffResult(new=[shown, guess], persisting=[marked], carried=[carried], fixed=[{"x": 1}])
    counts = _counted_diff(diff, [shown, carried])
    assert counts == {"new": 1, "persisting": 1, "reappeared": 0, "fixed": 1, "carried": 1}
    assert diff.summary()["new"] == 2                    # 原本的(全部)還是全部,給比較與紀錄用


# ---------- 2. 英文的空格 ----------
def _join(a: str, b: str) -> str:
    from PySide6.QtQml import QJSEngine

    qml = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    start = qml.index("function joinText(a, b)")
    body = qml[start:qml.index("function tx(text)", start)]
    engine = QJSEngine()
    return engine.evaluate(f"({body.strip()})({json.dumps(a)}, {json.dumps(b)})").toString()


def test_translated_sentences_are_joined_with_a_space_in_english_only():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    assert _join("Deal with these first.", "Since last time: 2 new.") == "Deal with these first. Since last time: 2 new."
    assert _join("應優先處理。", "和上次比,新增 2 個。") == "應優先處理。和上次比,新增 2 個。"
    assert _join("Done.", "") == "Done."
    assert _join("Done. ", "Next") == "Done. Next"
    assert _join("Recommendation:", "Not now") == "Recommendation: Not now"
    qml = (UI / "OverviewPage.qml").read_text(encoding="utf-8")
    assert "Constants.joinText(Backend.summary.summary, Backend.summary.diff_note" in qml


def test_english_labels_that_end_in_a_colon_leave_a_space_before_the_value():
    sources = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    colon = [k for k in sources if k.endswith((":", ":"))]
    assert "建議:" in colon and "憑什麼這樣判斷:" in colon
    for code in ("en", "de", "es", "fr", "pt_BR", "ko"):
        table = json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))
        # 單數與複數的句子是清單(第 37 代 R7-1),每個形式都要檢查
        forms = [f for v in table.values() for f in (v if isinstance(v, list) else [v])]
        tight = [v for v in forms if v.endswith((":", ":"))]
        assert not tight, (code, tight[:5])
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert english["建議:"] == "Recommendation: " and english["憑什麼這樣判斷:"] == "Why it was flagged: "


# ---------- 3. 狀態「新增」是 New ----------
def test_status_new_reads_new_and_the_add_button_still_reads_add():
    from PySide6.QtCore import QCoreApplication, QTranslator
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N / "argus_en.qm"))
    app.installTranslator(translator)
    try:
        assert QCoreApplication.translate("Backend", "新增") == "New"
        assert QCoreApplication.translate("SettingsPage", "新增") == "Add"
    finally:
        app.removeTranslator(translator)
    overview = (UI / "OverviewPage.qml").read_text(encoding="utf-8")
    assert '{ "key": "new", "label": Constants.tx("新增")' in overview
    assert '{ "value": "new", "text": Constants.tx("新增") }' in (UI / "FilterBar.qml").read_text(encoding="utf-8")
    tool = (ROOT / "tools" / "i18n.py").read_text(encoding="utf-8")
    assert "lambda s: backend_en.get(s) or english.get(s)" in tool     # Backend 情境先用後端標籤的翻譯


# ---------- 4. 嚴重度標籤的寬度跟著字 ----------
def test_severity_tags_are_never_a_fixed_width():
    fixed = []
    for path in sorted(UI.glob("*.qml")):
        lines = path.read_text(encoding="utf-8").splitlines()
        for i, line in enumerate(lines):
            if "severityLabel)" in line and "Constants.tx(" in line and "text:" in line:
                near = lines[max(0, i - 4):i]
                if any(re.fullmatch(r"\s*width: \d+\s*", n) for n in near):
                    fixed.append(f"{path.name}:{i + 1}")
    assert not fixed, fixed


# ---------- 5. AI 審查未完成的英文 ----------
def test_ai_note_titles_have_english_in_reports_and_csv():
    from codereview.desktop.sentences import finding_text, finding_title
    from codereview.reports.export_labels import Localizer
    from codereview.reports.exports import _row

    scan = (ROOT / "src" / "codereview" / "scan.py").read_text(encoding="utf-8")
    titles = re.findall(r'_ai_note\("[A-Z-]+", "([^"]+)"', scan)
    assert "AI 審查未完成" in titles and len(titles) >= 2
    for title in titles:
        assert not HAN.search(finding_title(title, "en")), title
    row = {"severity": "low", "rule_id": "AI-FAIL", "title": "AI 審查未完成", "file_path": "a.py", "line_start": 1,
           "category": "maintainability", "source": "ai", "status": "new", "mark": "", "message": "TimeoutError: x"}
    assert _row(row, Localizer("en"))[2] == "AI review not completed"
    assert _row(row, Localizer("zh_TW"))[2] == "AI 審查未完成"
    cap = "AI 費用達到設定的上限 US$0.5,第 3 個檔案起(2 個)沒有送 AI 審查。"
    assert finding_text(cap, "en").startswith("AI cost reached the set limit of US$0.5")


# ---------- 6. 知識庫 ----------
def test_knowledge_base_names_groups_and_labels_are_english(store, tmp_path):
    from codereview import knowledge
    from codereview.checks import catalog
    from codereview.desktop.sentences import knowledge_entry

    raw = knowledge.entries(catalog.CATALOG)
    for entry in raw:
        english = knowledge_entry(entry, "en")
        for key in ("title", "group", "kindLabel", "statusLabel", "added"):
            assert not HAN.search(english[key] or ""), (entry["id"], key, english[key])
        assert not any(HAN.search(v) for v in english["languages"]), entry["id"]
        assert knowledge_entry(entry, "zh_TW") == entry                  # 繁體中文原樣
    backend = _backend(store, tmp_path)
    chinese = backend.property("knowledgeBase")["entries"]
    backend.setLanguage("en")
    entries = backend.property("knowledgeBase")["entries"]
    first = next(e for e in entries if e["id"] == "KB-R-syntax")
    assert first["title"] == "Syntax errors" and first["group"] == "Correctness" and first["added"] == "Built-in"
    backend.setLanguage("zh_TW")
    assert backend.property("knowledgeBase")["entries"] == chinese
    assert next(e for e in chinese if e["id"] == "KB-R-syntax")["title"] == "語法錯誤"
    board = (UI / "LanguageBoard.qml").read_text(encoding="utf-8")
    assert '({ "深": qsTr("深"), "中": qsTr("中"), "淺": qsTr("淺") })[card.modelData.depth]' in board
