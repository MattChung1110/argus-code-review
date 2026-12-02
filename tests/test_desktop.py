"""桌面介面:Backend 的檢測流程,以及 QML(Qt Design Studio 專案)能否無錯誤載入。"""
import os
import time

import pytest
from factories import apply_v2

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from codereview.desktop.backend import Backend, stage_index, stage_percent  # noqa: E402
from codereview.desktop.settings import Settings  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


def _wait(backend, until, timeout=60):
    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        backend.wait_for_scan(50)
        QCoreApplication.processEvents()
    assert until(), f"逾時,目前狀態 {backend.state}:{backend.errorText}"


def _scan(backend, project):
    backend.setProjectPath(str(project))
    backend.setScanMode("quick")
    backend.startScan()
    assert backend.state == "scanning"
    _wait(backend, lambda: backend.state in ("results", "error"))
    assert backend.state == "results", backend.errorText


def _rescan(backend):
    previous = backend.scanId
    backend.startScan()
    _wait(backend, lambda: backend.state == "results" and backend.scanId != previous)


def test_stage_index_and_percent():
    assert stage_index("探索檔案") == 0
    assert stage_index("AI 審查 3/12:app/db.py") == 5
    assert stage_index("準備中") == -1
    assert stage_percent("準備中") == 0.0
    assert stage_percent("AI 審查 6/12:x.py") == pytest.approx(0.55)
    assert stage_percent("儲存結果") > stage_percent("比較差異") > stage_percent("AI 審查 12/12:x.py")


def test_scan_overview_filters_and_marks(qt_app, store, sample_project):
    backend = Backend(store)
    assert backend.state == "empty" and not backend.hasResults
    _scan(backend, sample_project)

    assert backend.readonlyOk and not backend.hasDiff and not backend.hasPrevious
    assert backend.page == "overview"
    assert backend.countedTotal == sum(backend.severityCounts.values()) >= 3
    assert backend.topFiles and backend.categoryStats and backend.priorityList
    assert [h["current"] for h in backend.history] == [True]
    model = backend.findings
    assert backend.selectedIndex == 0 and backend.selected["fingerprint"]

    backend.setFilter("medium", "", "", "")
    assert model.count and all(model.row_at(i)["severity"] == "medium" for i in range(model.count))
    backend.setFilter("", "", "", "bandit")
    assert model.count and all(model.row_at(i)["source"] == "bandit" for i in range(model.count))
    backend.setFilter("", "ARCH001", "", "")
    assert model.count == 1
    cycle = model.row_at(0)

    before = backend.countedTotal
    backend.markFinding(cycle["fingerprint"], "accepted_risk", "")          # 沒寫理由:不標記
    assert store.marks(sample_project) == {}
    backend.markFinding(cycle["fingerprint"], "accepted_risk", "既有架構")
    assert store.marks(sample_project) == {cycle["fingerprint"]: "accepted_risk"}
    assert backend.selected["markLabel"] == "已接受風險" and backend.countedTotal == before - 1
    backend.setFilter("", "", "marked", "")
    assert model.count == 1
    backend.clearMark(cycle["fingerprint"])
    assert store.marks(sample_project) == {} and backend.countedTotal == before

    backend.showFile("app/service.py")
    assert backend.page == "findings" and backend.filterText == "app/service.py"
    assert all(model.row_at(i)["filePath"] == "app/service.py" for i in range(model.count))
    backend.showFinding(cycle["fingerprint"])
    assert backend.selected["fingerprint"] == cycle["fingerprint"] and backend.filterText == ""


def test_second_scan_history_diff_and_graph(qt_app, store, sample_project):
    backend = Backend(store)
    _scan(backend, sample_project)
    first_id = backend.scanId
    apply_v2(sample_project)
    _rescan(backend)

    assert backend.hasDiff and backend.hasPrevious
    assert [d["ruleId"] for d in backend.fixedList] == ["B608"]
    assert len(backend.history) == 2 and backend.history[-1]["current"]
    assert backend.scoreDelta == round(backend.history[1]["score"] - backend.history[0]["score"], 1)

    nodes = {n["id"]: n for n in backend.graph["nodes"]}
    assert {"app", "app.db", "app.service"} <= set(nodes)
    assert nodes["app.db"]["col"] == nodes["app.service"]["col"]            # 循環依賴放同一層
    assert "app.service" in nodes["app.db"]["dependsOn"] and "app.service" in nodes["app.db"]["impact"]
    assert sum(e["cycle"] for e in backend.graph["edges"]) == 2
    backend.selectNode("app.db")
    assert backend.selectedNode["path"] == "app/db.py"

    backend.loadScan(first_id)                                               # 回看第一次
    assert backend.scanId == first_id and not backend.hasDiff


def test_export_csv_refuses_project_folder(qt_app, store, sample_project, tmp_path):
    backend = Backend(store)
    _scan(backend, sample_project)
    assert not backend.write_csv(str(sample_project / "out.csv"))
    assert not (sample_project / "out.csv").exists()
    target = tmp_path / "out.csv"
    assert backend.write_csv(str(target))
    text = target.read_text(encoding="utf-8-sig")
    assert text.startswith("嚴重度,規則,問題") and "ARCH001" in text


def test_cancel_scan_does_not_fail(qt_app, store, sample_project):
    backend = Backend(store)
    backend.setProjectPath(str(sample_project))
    backend.setScanMode("quick")
    backend.startScan()
    backend.cancelScan()
    _wait(backend, lambda: backend.state != "scanning")
    assert backend.state == "empty" and "已取消" in backend.notice
    assert store.latest_scan_id(sample_project) is None


def test_missing_folder_and_preview(qt_app, store, sample_project, tmp_path):
    backend = Backend(store)
    backend.setProjectPath(str(tmp_path / "missing"))
    backend.startScan()
    assert backend.state == "error" and "找不到資料夾" in backend.errorText
    backend.backToSetup()
    assert backend.state == "empty"
    backend.setProjectPath(str(sample_project))
    _wait(backend, lambda: not backend.previewBusy)
    assert backend.previewFiles == 3 and backend.previewLines > 0


def test_settings_are_saved(qt_app, store, tmp_path):
    path = tmp_path / "settings.json"
    backend = Backend(store, settings=Settings(path))
    assert backend.provider == "claude" and backend.claudeModel == "claude-opus-5-5"
    backend.saveSettings("ollama", "claude-sonnet-5-5", "llama3.3", "http://127.0.0.1:1", "2.5", False)
    assert Settings(path).values["provider"] == "ollama"
    assert backend.costCap == 2.5 and backend.adversarial is False
    assert Settings(path).make_provider().model == "llama3.3"
    backend.testOllama()                                                     # 連不上:顯示原因,不丟例外
    assert "連不上" in backend.ollamaStatus and backend.ollamaModels == []


def test_qml_loads_and_every_page_renders_without_warnings(qt_app, store, sample_project):
    from codereview.desktop import app as desktop_app

    warnings = []
    backend = Backend(store)
    engine = desktop_app.create_engine(backend, on_warnings=warnings.extend)
    assert engine.rootObjects(), "App.qml 載入失敗"

    def settle():
        for _ in range(30):
            QCoreApplication.processEvents()
            time.sleep(0.01)

    settle()
    _scan(backend, sample_project)
    apply_v2(sample_project)
    _rescan(backend)
    for page in ("projects", "overview", "findings", "checks", "architecture", "dataflow", "database", "trial", "trust", "ask",
                 "history", "project-settings", "settings", "process"):
        backend.setPage(page)
        settle()
    backend.selectNode("app.db")
    backend.setPage("architecture")
    settle()
    backend.showFile("app/db.py")
    settle()
    backend.setProjectPath("Z:/nope")
    backend.startScan()                                                      # 錯誤頁
    settle()
    assert warnings == []
    engine.deleteLater()


def test_demo_project_pages_exports_and_questions(qt_app, store, tmp_path):
    import shutil

    from factories import FIXTURES

    from codereview.ai.providers import FakeProvider

    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    fake = FakeProvider(lambda user: {"answer": "list_orders 有注入風險。", "references": [
        {"file": "shop/api.py", "line": 16, "note": "字串組 SQL"}]})
    backend = Backend(store, provider_factory=lambda: fake)
    _scan(backend, project)

    assert backend.gate["result"] == "fail" and backend.summary["summary"]
    assert backend.taintedCount == 3 and backend.selectedFlow["tainted"]
    assert {t["name"] for t in backend.schema["tables"]} >= {"users", "orders", "audit_log"}
    backend.selectTable("audit_log")
    assert backend.selectedTable["hasPk"] is False
    backend.selectFlow("shop.api.show_user")
    assert backend.selectedFlow["validated"] and not backend.selectedFlow["tainted"]
    assert {t["name"] for t in backend.tools} >= {"ruff", "secrets", "taint", "ai"}
    assert [l["label"] for l in backend.languages][0] == "Python" and backend.hotspots
    assert backend.previewFiles == 8 and backend.previewCost > 0          # 6 個 Python + 2 個 JS

    for kind in ("xlsx", "pdf", "json"):
        target = tmp_path / f"out.{kind}"
        assert backend.write_export(kind, str(target)) and target.stat().st_size > 100
    assert not backend.write_export("json", str(project / "inside.json"))
    # 背景匯出:畫面不會卡住;做完才寫稽核、說明結果;同時只做一個
    target = tmp_path / "bg.xlsx"
    assert backend.start_export("xlsx", str(target))
    assert backend.job["label"].startswith("匯出 Excel")
    assert not backend.start_export("pdf", str(tmp_path / "second.pdf"))           # 上一個還在做
    _wait(backend, lambda: not backend.job)
    assert target.stat().st_size > 100 and backend.jobProgress() == -1.0
    assert not backend.start_export("pdf", str(project / "inside.pdf"))            # 不能寫進被檢測的專案
    plan = tmp_path / "plan.md"
    assert backend._start_plan_job("修改包", str(plan), backend._plan_rows(),
                                   lambda prepared: backend.write_fix_plan(str(plan), backend._plan_rows(), prepared))
    _wait(backend, lambda: not backend.job)
    assert plan.is_file() and (tmp_path / "plan_回報範本.md").is_file()

    backend.askQuestion("哪裡有 SQL 注入?")
    assert backend.asking and backend.answers[0]["pending"]
    _wait(backend, lambda: not backend.asking)
    assert backend.answers[0]["answer"] == "list_orders 有注入風險。"
    assert backend.answers[0]["references"][0]["file"] == "shop/api.py"

    backend.setScanMode("deep")
    assert backend.scanMode == "deep"


def test_api_key_is_stored_encrypted_and_never_exposed(qt_app, store, tmp_path, monkeypatch):
    from codereview.ai import keystore

    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    fake_key = "sk-ant-test-" + "0123456789abcdef" * 2
    backend = Backend(store)
    assert not backend.claudeKeySaved

    assert backend.saveApiKey("hello") is False and not keystore.exists()   # 不像金鑰:不存
    assert backend.saveApiKey(f"  {fake_key}  ") is True
    assert backend.claudeKeySaved and backend.claudeReady
    stored_file = tmp_path / "home" / keystore.FILE_NAME
    assert fake_key.encode() not in stored_file.read_bytes()                # 檔案裡不是明文
    assert keystore.load() == fake_key
    assert fake_key not in backend.notice                                   # 訊息不會帶出金鑰
    assert not hasattr(backend, "apiKey")                                   # 介面拿不回金鑰

    from codereview.ai.providers import ClaudeProvider

    assert ClaudeProvider().client.api_key == fake_key                      # 檢測時會用到它
    backend.clearApiKey()
    assert not backend.claudeKeySaved and keystore.load() == ""


def test_scan_reports_every_stage_and_keeps_a_detailed_log(qt_app, store, tmp_path):
    import shutil

    from factories import FIXTURES

    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    backend = Backend(store)
    assert [s["state"] for s in backend.stageStates] == ["waiting"] * 8
    _scan(backend, project)

    stages = {s["name"]: s for s in backend.stageStates}
    assert list(stages) == backend.stages and len(stages) == 8
    assert stages["AI 審查"]["state"] == "skipped" and "快速檢測不做 AI 審查" in stages["AI 審查"]["result"]
    assert all(s["state"] == "done" and s["result"] for name, s in stages.items() if name != "AI 審查")
    assert "9 個程式檔" in stages["探索檔案"]["result"] and "Python 6" in stages["探索檔案"]["result"]
    assert "循環依賴" in stages["建立架構圖"]["result"]
    assert "5 張資料表" in stages["資料流與資料庫分析"]["result"]
    assert "健康分數" in stages["比較差異"]["result"] and "第 1 次檢測" in stages["儲存結果"]["result"]
    assert backend.stagePercent == 1.0

    lines = backend.scanLog.lines()
    texts = [line["text"] for line in lines]
    assert texts[0].startswith("開始快速檢測") and texts[-1] == "檢測完成。"
    assert any("解析 shop/api.py" in t for t in texts)                       # 看得到正在處理哪個檔案
    assert any("執行 Ruff" in t for t in texts) and any(t.startswith("Bandit:") for t in texts)
    assert any("Semgrep:沒有安裝或不適用,跳過。" == t for t in texts)
    assert any("追蹤資料流與 SQL:shop/repo.py" in t for t in texts)
    assert any(line["level"] == "found" and "外部輸入未經處理就組進 SQL" in line["text"] for line in lines)
    assert any("資料表 audit_log" in t and "沒有主鍵" in t for t in texts)
    assert any("檔案的內容完全相同" in t for t in texts)
    assert [line["stage"] for line in lines if line["level"] == "stage"] == backend.stages
    assert "S3cretPassw0rd" not in "".join(texts)                            # 過程紀錄不會帶出秘密
    assert backend.scanLog.count == len(lines)
    backend.setPage("process")
    assert backend.page == "process"


def test_projects_are_managed_separately(qt_app, store, sample_project, tmp_path):
    import shutil

    from factories import FIXTURES

    backend = Backend(store)
    assert backend.page == "projects" and backend.projects == [] and not backend.hasProject
    backend.addProjectPath(str(tmp_path / "missing"))
    assert backend.projects == [] and "找不到資料夾" in backend.notice

    backend.addProjectPath(str(sample_project))                              # 加入但還沒檢測
    assert backend.hasProject and backend.page == "overview" and not backend.hasResults
    (row,) = backend.projects
    assert row["name"] == "project" and not row["scanned"] and row["current"] and row["exists"]
    _scan(backend, sample_project)

    demo = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", demo)
    backend.addProjectPath(str(demo))
    _scan(backend, demo)
    rows = {r["name"]: r for r in backend.projects}
    assert set(rows) == {"project", "demo_shop"}
    assert rows["demo_shop"]["gate"] == "fail" and rows["demo_shop"]["counts"]["critical"] >= 3
    assert rows["demo_shop"]["trend"] == [rows["demo_shop"]["score"]] and rows["project"]["scanned"]

    backend.saveProjectSettings("線上商店", "quick", "web、 shop/models.py ,")
    assert backend.projectName == "線上商店" and backend.projectDefaultMode == "quick"
    assert backend.projectExcludes == "web、shop/models.py"
    _wait(backend, lambda: not backend.previewBusy)
    assert backend.previewFiles == 6                                         # 排除 web 之後只剩 Python 檔
    backend.openProject(str(sample_project))
    assert backend.projectName == "project" and backend.scanMode == "standard" and backend.hasResults
    backend.openProject(str(demo))
    assert backend.scanMode == "quick"                                       # 每個專案記得自己的預設方式
    _rescan(backend)
    assert "javascript" not in [l["label"].lower() for l in backend.languages]

    backend.removeProject(str(demo))
    assert [r["name"] for r in backend.projects] == ["project"]
    assert backend.page == "projects" and not backend.hasProject
    assert store.latest_scan_id(demo) is None and (demo / "shop" / "api.py").exists()   # 只刪紀錄,不動檔案


def test_check_catalog_lists_every_item_with_a_reason(qt_app, store, tmp_path):
    import shutil

    from factories import FIXTURES

    from codereview.checks import catalog

    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    backend = Backend(store)
    backend.addProjectPath(str(project))
    _wait(backend, lambda: not backend.previewBusy)

    plans = backend.modePlans                                                # 檢測前:三種方式各會執行幾項
    assert plans["quick"]["total"] == len(catalog.CATALOG) >= 60
    assert plans["quick"]["ran"] < plans["standard"]["ran"] < plans["deep"]["ran"] or not backend.claudeReady
    assert plans["quick"]["na"] >= 1                                         # 沒有 package-lock.json

    _scan(backend, project)
    rows = {r["id"]: r for r in backend.checks}
    assert len(rows) == len(catalog.CATALOG)
    assert all(r["reason"] for r in rows.values() if r["state"] in ("na", "notrun"))    # 沒做的都寫明原因
    assert rows["taint-sql"]["state"] == "found" and rows["taint-sql"]["count"] == 1
    assert rows["secret-aws"]["state"] == "found" and rows["db-pk"]["state"] == "found"
    assert rows["js-html"]["state"] == "found"                               # web/app.js 的 innerHTML
    assert rows["unpinned"]["state"] == "clean"                              # requirements.txt 都有鎖版本
    assert rows["taint-eval"]["state"] == "clean"
    assert rows["npm-audit"]["state"] == "na" and "package-lock.json" in rows["npm-audit"]["reason"]
    assert rows["ai-logic"]["state"] == "notrun" and "標準檢測才會執行" in rows["ai-logic"]["reason"]
    assert rows["semgrep"]["state"] == "notrun" and rows["semgrep"]["reason"]
    assert rows["hotspot"]["state"] == "na" and rows["diff"]["state"] == "na"
    assert rows["readonly"]["state"] == "clean"
    summary = backend.checkSummary
    assert summary["total"] == summary["ran"] + summary["na"] + summary["notrun"]
    assert summary["found"] == sum(1 for r in rows.values() if r["state"] == "found")

    backend.showCheck("taint-sql")
    assert backend.page == "findings" and backend.filterCheckName == "外部輸入流到 SQL"
    assert backend.findings.count == 1 and backend.selected["ruleId"] == "TAINT-SQL"
    backend.clearCheckFilter()
    assert backend.findings.count > 5 and backend.filterCheck == ""


def test_scan_events_grow_the_graph(qt_app, store, tmp_path):
    backend = Backend(store)
    backend._stages[1]["state"] = "running"                  # 解析程式
    backend._on_detail({"type": "files", "files": [{"path": "a.py", "loc": 30, "language": "python"},
                                                   {"path": "b.py", "loc": 10, "language": "python"}]})
    assert backend.neuro.count == 2 and backend.neuro.block("a.py")["level"] == 0
    assert backend.neuroEdges == [] and len(backend.neuroPoints) == 2 and len(backend.neuroIndex) == 2
    before = backend.neuroPoints
    backend._on_detail({"type": "item", "text": "解析 a.py", "done": 1, "total": 2, "path": "a.py"})
    assert backend.neuro.block("a.py")["focus"] and backend.neuro.block("a.py")["level"] >= 1
    assert backend.neuroFocus == backend.neuro.row_of("a.py")
    backend._on_detail({"type": "item", "text": "解析 b.py", "done": 2, "total": 2, "path": "b.py"})
    assert not backend.neuro.block("a.py")["focus"] and backend.neuro.block("b.py")["focus"]
    # 架構出來之後:被匯入的檔案往中心移(畫面用動畫移過去),連線從 0 條開始一條一條長出來
    backend._on_detail({"type": "graph", "links": [{"source": "b.py", "target": "a.py", "cycle": False}]})
    assert len(backend.neuroEdges) == 1 and backend.neuroEdgesShown == 0
    row = backend.neuro.row_of("a.py")
    assert backend.neuroPoints[row][:3] != before[row][:3]
    backend._grow_edges()
    assert backend.neuroEdgesShown == 1 and not backend._grow.isActive()
    backend._on_detail({"type": "note", "text": "b.py:找到問題", "level": "found", "path": "b.py"})
    assert backend.neuro.block("b.py")["hot"]


def test_leaving_and_returning_during_a_scan_keeps_the_scan(qt_app, store, sample_project, tmp_path):
    """檢測中跳去設定再點回專案,要回到檢測畫面,不能把狀態清掉。"""
    backend = Backend(store)
    backend.setProjectPath(str(sample_project))
    backend.setScanMode("quick")
    backend.startScan()
    assert backend.state == "scanning" and backend.scanningPath == backend.projectPath
    busy = [p for p in backend.projects if p["scanning"]]
    assert len(busy) == 1 and 0.0 <= busy[0]["percent"] <= 1.0             # 側欄看得到哪個專案在檢測
    backend.setPage("settings")
    backend.openProject(backend.scanningPath)
    assert backend.state == "scanning" and backend.page == "overview"
    backend.openProject(str(tmp_path))                                      # 別的專案:檢測中不能切過去
    assert backend.state == "scanning" and backend.projectPath == str(sample_project)
    _wait(backend, lambda: backend.state in ("results", "error"))
    assert backend.state == "results" and backend.scanningPath == ""
    assert not any(p["scanning"] for p in backend.projects)
    # 結果:網狀圖一次畫完整,每一版都留著可以切換
    assert backend.neuroEdgesShown == len(backend.neuroEdges) and backend.neuro.count > 0
    _rescan(backend)
    versions = backend.history
    assert [v["version"] for v in versions] == [1, 2] and versions[-1]["current"] and versions[0]["modeLabel"] == "快速"
    backend.loadScan(versions[0]["id"])
    assert [v["current"] for v in backend.history] == [True, False]


def test_fix_prompt_and_flow_labels_reach_the_ui(qt_app, store, sample_project, tmp_path):
    backend = Backend(store)
    _scan(backend, sample_project)
    backend.showFile("app/db.py")
    prompt = backend.fixPrompt
    assert backend.selected["title"] in prompt and "完成的定義" in prompt and "app/db.py" in prompt
    plan = backend.fix_plan_text()
    assert plan.startswith("# 修改計畫") and "任務 1 /" in plan
    assert all("feature" in f and "title" in f for f in backend.dataflows)


def test_ai_context_includes_architecture_and_data_flow(sample_project, store):
    """AI 審查每個檔案時,會拿到它的架構位置與資料流(標準與深度檢測都有)。"""
    from codereview.ai.providers import FakeProvider
    from codereview.scan import run_scan

    provider = FakeProvider(lambda user: {"findings": []})
    run_scan(sample_project, store, mode="standard", provider=provider)
    prompt = next(call for call in provider.calls if call.startswith("檔案:app/db.py"))
    assert "架構位置與資料流" in prompt and "- 架構:被匯入" in prompt and "- 資料流:" in prompt


def test_trial_page_samples_runs_and_reports(qt_app, store, tmp_path):
    """測試頁:抽樣、產生模擬資料、在模擬環境執行、判定;從問題頁可以直接帶一個問題過去測。"""
    import shutil
    from pathlib import Path

    project = tmp_path / "demo_shop"
    shutil.copytree(Path(__file__).parent / "fixtures" / "demo_shop", project)
    backend = Backend(store)
    _scan(backend, project)
    assert backend.trialPool["total"] == 0                              # counted lazily: only once the page is opened
    backend.setPage("trial")
    assert backend.trialPool["loading"]                                 # 在背景讀函式,畫面不會停住
    import time
    deadline = time.monotonic() + 30
    while backend.trialPool["loading"] and time.monotonic() < deadline:
        qt_app.processEvents()
        time.sleep(0.01)
    assert backend.trialPool["total"] >= 10 and backend.trialPool["withIssues"] >= 3
    backend.sampleTrials(3, True)
    assert len(backend.trialRows) == 3 and all(r["issueCount"] > 0 for r in backend.trialRows)
    assert backend.trialSelected["symbol"] == backend.trialRows[0]["symbol"]

    backend.setFilter("", "TAINT-SQL", "", "")
    backend.selectFinding(0)
    backend.trialSelectedFinding()                                        # 從問題頁帶過去
    assert backend.page == "trial" and backend.trialSelected["symbol"] == "shop.api.list_orders"
    attack = next(c for c in backend.trialSelected["cases"] if c["kind"] == "attack")
    backend.runTrialCase("shop.api.list_orders", attack["id"], attack["input"])
    assert backend.trialBusy
    _wait(backend, lambda: not backend.trialBusy)
    done = next(c for c in backend.trialSelected["cases"] if c["id"] == attack["id"])
    assert done["verdict"] == "reproduced" and any(op["flagged"] for op in done["ops"])
    row = next(r for r in backend.trialRows if r["symbol"] == "shop.api.list_orders")
    assert row["worst"] == "reproduced" and row["done"] == 1

    backend.runTrialCase("shop.api.list_orders", "normal", "{ not json")       # 改壞的資料:不執行,說明原因
    broken = next(c for c in backend.trialSelected["cases"] if c["id"] == "normal")
    assert broken["verdict"] == "bad_input" and not backend.trialBusy
    backend.resetTrialInput("shop.api.list_orders", "normal")
    backend.runAllTrials()
    _wait(backend, lambda: not backend.trialBusy)
    assert all(c["state"] == "done" for r in [backend.trialSelected] for c in r["cases"])
    report = backend.trial_report()
    assert {table["name"] for table in backend.trialDatabase} >= {"users", "orders"}   # 依 schema.sql 建的測試資料庫
    saved = backend.trial_tests()
    assert "def test_shop_api_list_orders_attack_sql_is_not_reproducible():" in saved and "DATABASE = {" in saved
    assert "問題重現" in report and "shop/api.py" in report and "【問題】資料庫查詢" in report
    assert not (project / "inside.txt").exists() and sorted(p.name for p in project.iterdir()) == \
        sorted(p.name for p in (Path(__file__).parent / "fixtures" / "demo_shop").iterdir())


def test_scan_in_a_separate_process(qt_app, store, sample_project, monkeypatch):
    """正式執行時檢測放在另一個行程(畫面才不會頓):事件、結果與取消都要照常運作。"""
    # 另開的檢測行程看的是測試機當下真的剩多少記憶體;測試不能因為這台電腦剛好很忙就失敗
    monkeypatch.setenv("CODEREVIEW_MEMORY_RESERVE_MB", "0")
    backend = Backend(store, isolate=True)
    seen = []
    backend.scanTick.connect(lambda: seen.append(backend.stageIndex))
    _scan(backend, sample_project)
    assert backend.scanId > 0 and backend.neuro.count > 0 and backend.scanLog.count > 5
    assert max(seen) >= 6                                         # 階段的進度有從另一個行程送回來
    assert all(s["state"] in ("done", "skipped") for s in backend.stageStates)

    backend.startScan()
    backend.cancelScan()
    _wait(backend, lambda: backend.state != "scanning")
    assert backend.state == "results" and len(backend.history) == 1  # 取消:沒有多存一次
