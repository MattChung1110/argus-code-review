"""第 4 代:審查流程的深化與日常操作。"""
from __future__ import annotations

from types import SimpleNamespace


def test_ai_reviews_high_risk_changes_first():
    from codereview.scan import ai_order, risk_rank_of

    files = [SimpleNamespace(path=p) for p in ("a.py", "b.py", "c.py", "d.py")]
    changes = {"riskTiers": {"files": [{"path": "c.py", "tier": "high"}, {"path": "a.py", "tier": "low"},
                                       {"path": "d.py", "tier": "medium"}, {"bad": 1}]}}
    rank = risk_rank_of(changes)
    assert rank == {"c.py": 0, "a.py": 2, "d.py": 1}
    assert [f.path for f in ai_order(files, rank)] == ["c.py", "d.py", "a.py", "b.py"]
    assert ai_order(files, {}) is files and risk_rank_of(None) == {}


def test_variants_know_synonyms(tmp_path):
    from codereview.trust.variants import find, synonyms_of

    assert "os.getenv" in synonyms_of("os.environ.get") and synonyms_of("foo.bar") == ["foo.bar"]
    (tmp_path / "a.py").write_text("import os\nA = os.environ.get('SECRET_KEY', 'x')\nB = os.getenv('TOKEN', 'y')\n",
                                   encoding="utf-8")
    result = find(tmp_path, ["a.py"], {"file_path": "a.py", "line_start": 2,
                                       "snippet": "A = os.environ.get('SECRET_KEY', 'x')"}, set())
    assert [(i["line"], i["level"]) for i in result["items"]] == [(3, 2)]


def test_insecure_defaults_in_config_files():
    from codereview.analyzers.insecure_defaults import findings

    compose = ("services:\n  web:\n    environment:\n      - SECRET_KEY=${SECRET_KEY:-changeme}\n"
               "      - DEBUG=${DEBUG:-true}\n      - PORT=${PORT:-8000}\n      # - TOKEN=${TOKEN:-x}\n"
               "      - API_KEY=${API_KEY:?must be set}\n")
    found = [(f.rule_id, f.line_start) for f in findings("docker-compose.yml", compose)]
    assert found == [("DEF001", 4), ("DEF002", 5)]
    assert findings("Dockerfile", "ENV JWT_SECRET=${JWT_SECRET:-dev}\n")[0].rule_id == "DEF001"
    assert findings("k8s/app.yaml", "value: plain\n") == []


def test_config_files_are_checked_in_a_scan(tmp_path, store):
    from codereview.scan import ScanOptions, run_scan

    (tmp_path / "app.py").write_text("x = 1\n", encoding="utf-8")
    (tmp_path / "docker-compose.yml").write_text("services:\n  web:\n    environment:\n      - SECRET_KEY=${SECRET_KEY:-dev}\n",
                                                encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    assert any(f.rule_id == "DEF001" and f.file_path == "docker-compose.yml" for f in result.findings)


def test_mark_similar_findings_and_undo_the_batch(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.models import Severity, SourceFile

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    findings = [make(rule_id="R1", severity=Severity.LOW, line_start=i, snippet=f"x{i}") for i in range(1, 5)] + \
        [make(rule_id="R2", severity=Severity.LOW, line_start=9, snippet="y")]
    store.save_scan(root, mode="quick", files=[SourceFile("app/a.py", "python", "x" * 64, 10)], findings=findings,
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    first = next(d for d in backend._rows if d["rule_id"] == "R1")
    assert backend.similarCount(first["fingerprint"]) == 3
    backend.markSimilar(first["fingerprint"], "false_positive", "測試資料")
    marks = store.mark_details(str(root))
    assert sum(1 for d in backend._rows if d["rule_id"] == "R1" and d["mark"]) == 4 and len(marks) == 4
    assert backend.similarCount(first["fingerprint"]) == 0
    backend.undoMark()                                       # 一次復原整批
    assert store.mark_details(str(root)) == {} and not any(d["mark"] for d in backend._rows)
    backend.markSimilar(first["fingerprint"], "nope", "x")   # 不認得的標記:不做
    assert store.mark_details(str(root)) == {}


def test_each_project_remembers_its_filter(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.models import Severity, SourceFile

    QApplication.instance() or QApplication([])
    roots = []
    for name in ("p1", "p2"):
        root = tmp_path / name
        root.mkdir()
        roots.append(root)
        store.save_scan(root, mode="quick", files=[SourceFile("a.py", "python", "x" * 64, 10)],
                        findings=[make(severity=Severity.HIGH, snippet="a"), make(severity=Severity.LOW, snippet="b")],
                        health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                        diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(roots[0]))
    backend.setFilter("high", "注入", "", "")
    assert store.project_settings(str(roots[0]))["last_filter"] == {"severity": "high"}       # 搜尋的字不記
    backend.openProject(str(roots[1]))
    assert backend.filterSeverity == ""                                                        # 別的專案不受影響
    backend.openProject(str(roots[0]))
    assert backend.filterSeverity == "high" and backend._findings.rowCount() == 1
    store.set_project_settings(str(roots[1]), last_filter={"severity": "critical"})              # 套用後沒有結果:不套用
    backend.openProject(str(roots[1]))
    assert backend.filterSeverity == "" and backend._findings.rowCount() == 2


def test_summary_has_a_changes_section():
    from codereview.reports.summary_md import markdown_summary

    info = {"id": 2, "root_path": "/p/shop", "mode": "quick", "health_score": 80,
            "diff": {"summary": {"new": 1, "persisting": 0, "reappeared": 0, "fixed": 0}},
            "extra": {"changes": {"riskTiers": {"lines": 30, "files": [
                {"path": "auth.py", "tier": "high", "reasons": [["removed", "2"]]},
                {"path": "util.py", "tier": "low", "reasons": [["cosmetic", ""]]}]}}}}
    rows = [{"severity": "high", "category": "bug", "title": "t", "file_path": "auth.py", "line_start": 1,
             "status": "new", "verified": True, "mark": ""}]
    text = markdown_summary(info, rows)
    assert "### 這一版的改動" in text and "高 1、中 0、低 1" in text and "改了 30 行" in text
    assert "`auth.py` 拿掉了 2 個檢查" in text and "新出現的問題:高 1" in text
    english = markdown_summary(info, rows, "en")
    assert "### Changes in this version" in english and "Removed 2 check(s)" in english
    assert "這一版的改動" not in markdown_summary({**info, "extra": {}}, rows)


def test_control_table_trend_and_delta():
    from codereview.desktop.control import trend_of

    assert trend_of([]) == {"trend": [], "delta": 0.0}
    assert trend_of([50, 70.04]) == {"trend": [50.0, 70.0], "delta": 20.0}
    many = trend_of(list(range(1, 12)))
    assert len(many["trend"]) == 8 and many["delta"] == 1.0
    assert trend_of([90, 80.5])["delta"] == -9.5


def test_noisy_rule_hint_after_false_positive_marks(store, tmp_path):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop.backend import Backend
    from codereview.models import Severity, SourceFile

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    root.mkdir()
    findings = [make(rule_id="R1", severity=Severity.LOW, line_start=i, snippet=f"x{i}") for i in range(1, 6)]
    store.save_scan(root, mode="quick", files=[SourceFile("app/a.py", "python", "x" * 64, 10)], findings=findings,
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    fps = [d["fingerprint"] for d in backend._rows]
    assert backend.ruleNoiseHint(fps[0])["noisy"] is False
    for fp in fps[:3]:
        backend.markFinding(fp, "false_positive", "測試資料")
    hint = backend.ruleNoiseHint(fps[4])
    assert hint == {"noisy": True, "rule": "R1", "falsePositive": 3, "total": 5}
    backend.disableRule("R1", "常被標誤報")
    assert backend.ruleNoiseHint(fps[4])["noisy"] is False and backend.ruleNoiseHint("nope") == {"noisy": False}


def test_auto_scan_waits_for_quiet_files(store, tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from factories import make
    from PySide6.QtWidgets import QApplication

    from codereview.ai.providers import Usage
    from codereview.desktop import backend as backend_module
    from codereview.desktop.backend import Backend
    from codereview.models import SourceFile

    QApplication.instance() or QApplication([])
    root = tmp_path / "p"
    (root / "app").mkdir(parents=True)
    (root / "app" / "a.py").write_text("x = 1\n", encoding="utf-8")
    store.save_scan(root, mode="quick", files=[SourceFile("app/a.py", "python", "x" * 64, 10)], findings=[make()],
                    health=80.0, readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
                    diff_summary=None, fixed=[], started_at=datetime.now(timezone.utc))
    backend = Backend(store)
    backend.openProject(str(root))
    started = []
    monkeypatch.setattr(backend, "startScan", lambda mode="": started.append((mode, backend._scope_state()["kind"])))
    assert backend._check_watch(0) is False                                   # 專案沒開自動檢測(預設關閉)
    backend.setAutoScan(True)                                                 # 第 25 代轉正:不用打開實驗功能
    assert backend._check_watch(0) is False                                   # 第一次:記下現在的樣子
    (root / "app" / "a.py").write_text("x = 2  # changed\n", encoding="utf-8")
    assert backend._check_watch(10) is False                                  # 還在改
    assert backend._check_watch(60) is False                                  # 還沒停滿兩分鐘
    assert backend._check_watch(10 + backend_module.WATCH_QUIET_SECONDS + 1) is True and started == [("quick", "changed")]
    assert backend._scope_state()["kind"] == "full"                           # 範圍改回原本的(第 5 代)
    assert backend._check_watch(500) is False                                 # 沒有再改:不重複檢測
