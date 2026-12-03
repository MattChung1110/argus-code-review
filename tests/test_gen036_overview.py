"""第 36 代 R4-1:總覽在每種語言、真的專案上都讀得通。
標題跟著介面語言、第一次檢測有自己的說明、建議的處理順序合併重複並附行號(測試檔排後面)、主動提醒不蓋內容。"""
from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
OVERVIEW = ROOT / "ui" / "CodeReviewContent" / "OverviewPage.qml"
HAN = re.compile(r"[一-鿿]")
TITLE = "外部輸入未經處理就當成系統指令執行"
ENGLISH = "External input runs as a system command without checks"


def _finding(rule, path, severity, line, title="標題"):
    from codereview.models import Severity

    return SimpleNamespace(rule_id=rule, file_path=path, severity=Severity(severity), line_start=line, title=title)


# ---------- 4. 建議的處理順序:合併重複、附行號、測試檔排後面 ----------
def test_top_findings_merge_identical_items_with_lines_and_count():
    from codereview.scan import _top_findings

    current = [_finding("F821", "dup_a.py", "critical", line, "未定義的名稱") for line in (41, 3, 30)]
    current.append(_finding("F821", "dup_a.py", "critical", 7, "別的標題"))
    top = _top_findings(current)
    assert len(top) == 2
    merged = next(t for t in top if t["title"] == "未定義的名稱")
    assert merged["count"] == 3 and merged["lines"] == [3, 30, 41] and merged["line"] == 3


def test_test_and_fixture_files_rank_after_production_code_for_equal_severity():
    from codereview.desktop import insights
    from codereview.scan import _top_findings
    from codereview.trust.reach import is_test_code

    for path in ("tests/x.py", "pkg/test/x.py", "a/fixtures/dup_a.py", "test_x.py", "x_test.py"):
        assert is_test_code(path), path
    assert not is_test_code("src/app/core.py") and not is_test_code("src/latest.py")
    current = [_finding("R", "tests/fixtures/dup_a.py", "critical", 1), _finding("R", "a/test/b.py", "critical", 1),
               _finding("R", "zz/prod.py", "critical", 9), _finding("R", "aa/low.py", "low", 1)]
    order = [t["file"] for t in _top_findings(current)]
    assert order[0] == "zz/prod.py" and order[-1] == "aa/low.py"      # 嚴重度仍然最優先
    rows = [{"severity": "high", "file_path": p, "line_start": 1, "status": "new", "verified": True, "mark": ""}
            for p in ("tests/fixtures/a.py", "app/z.py")]
    assert [d["file_path"] for d in insights.priority_findings(rows)] == ["app/z.py", "tests/fixtures/a.py"]


def test_priority_text_and_its_english_line():
    from codereview.ai.extras import fallback_summary, merge_repeats, priority_text
    from codereview.desktop.sentences import priority_line

    many = {"file": "dup_a.py", "line": 3, "lines": [3, 30, 41], "count": 3, "title": TITLE, "severity": "嚴重"}
    one = {"file": "app.py", "line": 12, "lines": [12], "count": 1, "title": TITLE, "severity": "高"}
    assert priority_text(many) == f"dup_a.py 第 3、30、41 行:{TITLE}(嚴重)×3"
    assert priority_text(one) == f"app.py:12:{TITLE}(高)"
    assert priority_line(priority_text(many), "en") == f"dup_a.py lines 3, 30, 41: {ENGLISH} (critical) ×3"
    assert priority_line(priority_text(one), "en") == f"app.py:12: {ENGLISH} (high)"
    assert priority_line(f"a.py:{TITLE}(嚴重)", "en") == f"a.py: {ENGLISH} (critical)"     # 舊的紀錄沒有行號
    lots = {**many, "lines": list(range(1, 9)), "count": 8}
    assert "第 1、2、3、4、5… 行" in priority_text(lots) and "lines 1, 2, 3, 4, 5…" in priority_line(priority_text(lots), "en")
    facts = {"health": 50.0, "total": 4, "counts": {"critical": 4, "high": 0, "medium": 0, "low": 0}, "top": [many, one]}
    assert fallback_summary(facts)["priorities"] == [priority_text(many), priority_text(one)]
    # 舊的檢測紀錄:一模一樣的句子連列三次 → 一項,標上次數
    assert merge_repeats(["a", "a", "b", "a"]) == ["a×3", "b"]


# ---------- 1、2. 標題跟著語言;第一次檢測的說明 ----------
def test_overview_titles_follow_the_language_and_first_scan_is_known(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.sentences import finding_title
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n",
                                    encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    changes = backend.property("changes")
    assert changes["first"] is True                       # 沒有上一版:總覽說「第一次檢測」,不是「上一版沒留紀錄」
    chinese = [r["title"] for r in backend.property("priorityList")]
    fresh = [r["title"] for r in changes["new"]]
    assert chinese and fresh
    backend.setLanguage("en")
    assert [r["title"] for r in backend.property("priorityList")] == [finding_title(t, "en") for t in chinese]
    assert [r["title"] for r in backend.property("changes")["new"]] == [finding_title(t, "en") for t in fresh]
    assert any(not HAN.search(r["title"]) for r in backend.property("priorityList"))
    for line in backend.property("summary")["priorities"]:
        assert re.search(r"\.py:\d+: |\.py lines \d", line), line          # 附行號
    backend.setLanguage("zh_TW")
    assert [r["title"] for r in backend.property("priorityList")] == chinese


def test_repeated_rule_question_quotes_the_title_in_english(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    rows = [{"rule_id": "R9", "file_path": f"app/m{i}.py", "severity": "medium", "status": "persisting", "verified": True,
             "mark": "", "title": TITLE, "fingerprint": f"f{i}", "line_start": 1} for i in range(4)]
    backend._scan = {"id": 1, "extra": {}}
    backend._rows = rows
    backend.setLanguage("en")
    questions = [s["question"] for s in backend.property("askSuggestions") if "appears" in s["question"]]
    assert questions and ENGLISH in questions[0] and TITLE not in questions[0]


def test_overview_qml_first_scan_message_and_docked_hint():
    qml = OVERVIEW.read_text(encoding="utf-8")
    assert 'changesBlock.c.first ? qsTr("這是第一次檢測;下次檢測時會和這次比,列出改了哪些檔案。")' in qml
    start = qml.index('objectName: "proactiveHint"')
    hint = qml[start:qml.index('objectName: "hintNotReady"')]
    # 不再浮在右下角跟著捲動:放在結論下面的版面裡,下一個區塊接在它下面,所以不會蓋住「這次的變化」
    assert "page.contentY" not in hint and "z: 50" not in hint
    assert "anchors.top: verdictBlock.bottom" in hint and "height: visible ?" in hint
    changes = qml[qml.index("id: changesBlock"):qml.index("Card {", qml.index("id: changesBlock"))]
    assert "anchors.top: proactiveHint.bottom" in changes
    assert "onClicked: page.hintDismissed = Backend.history.length" in qml           # 仍然可以收起來
    import json
    english = json.loads((ROOT / "ui" / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert english["這是第一次檢測;下次檢測時會和這次比,列出改了哪些檔案。"].startswith("This is the first scan")
