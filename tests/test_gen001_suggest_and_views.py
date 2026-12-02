"""第 1 代:問答的建議問題(理解程式 L2 → L3)、總覽的主動提醒(實驗)、架構圖與資料庫只畫看得到的方塊、
十三個面向的量測(進化程序 v3.0)。"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

from codereview import ask_suggest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))
import score_v3  # noqa: E402


def _row(rule="R1", path="app/a.py", severity="medium", status="persisting", verified=True, mark="", title="標題"):
    return {"rule_id": rule, "file_path": path, "severity": severity, "status": status, "verified": verified,
            "mark": mark, "title": title, "fingerprint": f"{rule}{path}{severity}{status}"}


def test_suggestions_come_from_this_scan_with_reasons_and_fill_up_with_general_ones():
    rows = ([_row(path="app/core.py", severity="critical")] * 2 + [_row(path="app/core.py", severity="high")]
            + [_row(rule="CPLX001", title="太複雜")] * 5 + [_row(status="new", path="app/new.py")]
            + [_row(rule="TAINT-CMD", severity="high", path="app/api.py")]
            + [_row(severity="critical", mark="false_positive", path="app/ignored.py")] * 9    # 已標記的不算
            + [_row(severity="critical", verified=False, path="app/ref.py")] * 9)               # 僅供參考的不算
    extra = {"riskMap": [{"path": "app/core.py", "reasonText": "分支多"}]}
    got = ask_suggest.suggest(rows, extra)
    assert len(got) == 5 and all(s["kind"] == "scan" for s in got)
    assert got[0]["question"].startswith("core.py 有 3 個嚴重或高風險") and "app/core.py" in got[0]["basis"]
    assert "「太複雜」這類問題出現了 5 次" in got[1]["question"]
    assert got[2]["question"].startswith("這一版新出現的 1 個問題") and got[3]["question"].startswith("外部輸入")
    few = ask_suggest.suggest([], {})
    assert [s["kind"] for s in few] == ["generic"] * 4                       # 沒有可以依據的:只給通用的問題


def test_backend_offers_suggestions_in_the_interface_language(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.models import Severity, SourceFile

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    root = tmp_path / "p"
    root.mkdir()
    store.save_scan(root, mode="quick", files=[SourceFile("app/db.py", "python", "x" * 64, 10)],
                    findings=[make(rule_id="A", severity=Severity.HIGH)], health=80.0, readonly_changed=[],
                    usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []}, diff_summary=None, fixed=[],
                    started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    first = backend.property("askSuggestions")[0]
    assert first["kind"] == "scan" and first["question"].startswith("db.py 有 1 個嚴重或高風險")
    backend.setLanguage("en")
    assert backend.property("askSuggestions")[0]["question"].startswith("db.py has 1 critical or high issues")


def test_ask_page_and_overview_hint_use_the_suggestions():
    ask = (UI / "AskPage.qml").read_text(encoding="utf-8")
    assert "model: Backend.askSuggestions" in ask and "Backend.askQuestion(modelData.question)" in ask
    overview = (UI / "OverviewPage.qml").read_text(encoding="utf-8")
    start = overview.index('objectName: "proactiveHint"')
    hint = overview[start:start + 400]
    assert "Backend.experiments" not in hint and "visible: Backend.hasResults" in hint   # 第 25 代轉正:不用打開實驗功能
    assert "property var askSuggestions" in (ROOT / "ui/mock/CodeReviewBackend/Backend.qml").read_text(encoding="utf-8")


SCRIPT = textwrap.dedent('''
    import sys
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, QObject, QUrl
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem  # noqa: F401 - 讓 property() 能把 QQuickItem 交回來
    from PySide6.QtWidgets import QApplication
    ui = Path(sys.argv[1])
    app = QApplication([])
    engine = QQmlEngine()
    engine.addImportPath(str(ui))
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import QtQuick.Controls
    Item {
        width: 400; height: 300
        Flickable {
            id: view
            objectName: "view"
            width: 400; height: 300
            contentWidth: 400; contentHeight: 20000
            Repeater {
                model: 200
                delegate: AbstractButton {
                    required property int index
                    objectName: "node" + index
                    y: index * 100; width: 300; height: 80
                    readonly property bool shown: y + height >= view.contentY - 400 && y <= view.contentY + view.height + 400
                    contentItem: Loader { active: parent.shown; sourceComponent: Text { text: "x" } }
                }
            }
        }
    }
    """, QUrl.fromLocalFile(str(ui / "CodeReviewContent" / "probe.qml")))
    root = component.create()
    assert root is not None, component.errorString()
    QCoreApplication.processEvents()
    view = root.findChild(QObject, "view")
    def nodes():
        return {c.objectName(): c for c in view.property("contentItem").childItems() if c.objectName().startswith("node")}
    def built():
        return sum(1 for c in nodes().values() if c.property("contentItem").property("item") is not None)
    print("TOP", built())
    view.setProperty("contentY", 15000)
    QCoreApplication.processEvents()
    print("SCROLLED", built(), nodes()["node150"].property("contentItem").property("item") is not None)
''')


def test_only_boxes_near_the_viewport_are_drawn_and_scrolling_builds_more():
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    done = subprocess.run([sys.executable, "-c", SCRIPT, str(ROOT / "ui")], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=120, cwd=ROOT, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    lines = dict(line.split(" ", 1) for line in done.stdout.splitlines() if line)
    assert int(lines["TOP"]) <= 8                                            # 200 個裡只畫看得到的(加一圈)
    assert lines["SCROLLED"].endswith("True")                                # 捲下去之後那裡的方塊畫出來了
    architecture = (UI / "ArchitecturePage.qml").read_text(encoding="utf-8")
    database = (UI / "DatabasePage.qml").read_text(encoding="utf-8")
    assert "readonly property bool shown: page.inView(x, y, width, height) || activeFocus || isPicked" in architecture
    assert "active: node.shown" in architecture and "active: card.shown" in database


def _metrics(**over):
    base = {"capabilities": {"accepted_weighted_pct": 100, "dod_pct": 100},
            "ui": {"icon_pct": 100, "forbidden_fonts": 0, "emoji": 0, "hardcoded_colors": 0},
            "interaction": {"pct": 100}, "manual": {"ui_review_ok": True},
            "probe": {"worst_stall": 0.1, "startup_s": 2, "rss_mb": 900, "qml_warnings": 0, "incidents": 0},
            "tests": {"failed": 0, "errors": 0, "coverage_pct": 96, "core_tasks_pct": 100},
            "security": {"critical": 0, "high": 0}, "maintain": {"lint": 0, "doc_pct": 100}}
    for key, value in over.items():
        base[key] = {**base[key], **value}
    return base


ROWS = [{"id": "B1", "section": "B", "priority": "P0", "status": "已驗收"},
        {"id": "SEC1", "section": "SEC", "priority": "P0", "status": "已驗收"},
        {"id": "DG1", "section": "DG", "priority": "P1", "status": "已驗收"}]


def test_v3_score_levels_caps_and_the_not_applicable_dimension():
    full = score_v3.score(_metrics(), ROWS, [("檢測", 3)], {"tasks": 4, "completed": 4})
    assert full["composite"] == 5 and "環境與示範資料" not in full["levels"]
    assert full["details"]["環境與示範資料"]["pct"] is None
    assert [score_v3.level_of(p) for p in (19, 20, 40, 60, 80, 95)] == [0, 1, 2, 3, 4, 5]
    risky = score_v3.score(_metrics(security={"high": 1}), ROWS, [("檢測", 3)], None)
    assert risky["levels"]["資安"] == 2                                        # 掃描有高風險:資安最多 2 級
    crashed = score_v3.score(_metrics(probe={"incidents": 1}), ROWS, [("檢測", 3)], None)
    assert crashed["levels"]["效能與穩定"] == 2
    slow = score_v3.score(_metrics(probe={"rss_mb": 1300}), ROWS, [("檢測", 2), ("報表", 3)], None)
    assert slow["levels"]["效能與穩定"] == 4 and slow["levels"]["智能化與自動化"] == 2
    assert score_v3.markdown(full)[0].startswith("## 十三個面向")


def test_v3_reads_sections_and_automation_from_the_capability_map():
    text = ("## B. 檢測\n| B1 | x | m | P0 | 已驗收 | 測✓ | y |\n## SEC. 資安\n| SEC1 | x | m | P0 | 未開始 |  | y |\n"
            "## 核心流程自動化等級\n| 核心流程 | 等級 | 說明 |\n| --- | --- | --- |\n| 檢測 | L3 | 一鍵 |\n| 問答 | L2 | x |\n")
    rows = score_v3.capability_rows(text)
    assert [(r["id"], r["section"]) for r in rows] == [("B1", "B"), ("SEC1", "SEC")]
    assert score_v3.automation_levels(text) == [("檢測", 3), ("問答", 2)]


def test_asking_without_an_ai_key_explains_what_to_do(store, tmp_path, monkeypatch):
    """第 1 代的使用者模擬發現:沒有金鑰時按下建議的問題,回答的地方只出現程式內部的錯誤。現在先檢查,說原因與下一步。"""
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.models import SourceFile

    QApplication.instance() or QApplication([])
    from codereview.desktop import backend as backend_module

    monkeypatch.setattr(backend_module, "claude_credentials_found", lambda: False)
    root = tmp_path / "p"
    root.mkdir()
    store.save_scan(root, mode="quick", files=[SourceFile("app/db.py", "python", "x" * 64, 10)], findings=[make()],
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = backend_module.Backend(store)
    backend.openProject(str(root))
    backend.askQuestion("哪些函式會寫入資料庫?")
    answer = backend.property("answers")[0]
    assert not answer["pending"] and "設定 → AI 審查" in answer["error"] and backend._question_worker is None
    backend.setLanguage("en")
    assert backend.property("answers")[0]["error"].startswith("No Claude key yet")
