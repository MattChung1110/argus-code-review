"""第 1 代:保存與清理規則、資料去向(數據管控 DG7、DG11)。"""
from __future__ import annotations

import os
import time
from datetime import datetime, timezone
from pathlib import Path

from factories import make
from sqlalchemy import text

from codereview import retention
from codereview.ai.providers import Usage
from codereview.models import Severity, SourceFile

ROOT = Path(__file__).resolve().parents[1]


def _save(store, root, findings, health=80.0):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("app/x.py", "python", "x" * 64, 100)], findings=findings, health=health,
        readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [{"data": {"id": "app.x", "label": "x"}}], "edges": []}, diff_summary=None,
        fixed=[], started_at=datetime.now(timezone.utc), extra={"gate": {"result": "pass"}, "trust": {"x": {"tier": "t"}}})


def _three_scans(store, root):
    first = _save(store, root, [make(rule_id="A", severity=Severity.HIGH), make(rule_id="B")], health=60.0)
    second = _save(store, root, [make(rule_id="B")], health=70.0)
    third = _save(store, root, [make(rule_id="C")], health=90.0)
    return first, second, third


def test_policy_values_are_whole_days_and_zero_means_never():
    assert retention.policy_of({"keep_scans": "3", "keep_reports_days": "abc", "keep_logs_days": "-5"}) == \
        {"keep_scans": 3, "keep_reports_days": 0, "keep_logs_days": 0}


def test_nothing_is_cleaned_by_default(store, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    _three_scans(store, root)
    planned = retention.plan(store, tmp_path, retention.policy_of({}))
    assert planned["empty"] and planned["total"] == 0


def test_old_scans_keep_their_summary_so_history_does_not_change(store, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    first, second, third = _three_scans(store, root)
    before = store.scans_of(root)
    planned = retention.plan(store, tmp_path, {"keep_scans": 1})
    assert [s["id"] for s in planned["scans"]] == [first, second] and planned["scans"][0]["findings"] == 2
    result = retention.apply(store, tmp_path, planned)
    assert result["scans"] == 2 and result["findings"] == 3
    after = store.scans_of(root)
    keys = ("id", "health_score", "finding_count", "open", "open_high", "marked", "reference")
    assert [{k: r[k] for k in keys} for r in after] == [{k: r[k] for k in keys} for r in before]   # 歷史、數量都不變
    assert [r["compacted"] for r in after] == [True, True, False]
    assert store.findings_of(first) == [] and store.findings_of(third) != []
    info = store.scan_info(first)
    assert info["extra"]["gate"] == {"result": "pass"} and "trust" not in info["extra"] and info["graph"]["nodes"] == []
    assert retention.plan(store, tmp_path, {"keep_scans": 1})["empty"]                    # 清過的不會再算一次


def test_scans_used_by_the_fix_workflow_and_the_scan_on_screen_are_kept(store, tmp_path):
    root = tmp_path / "p"
    root.mkdir()
    first, second, _ = _three_scans(store, root)
    with store.engine.begin() as connection:
        connection.execute(text("INSERT INTO fix_batches (project_id, batch_id, round, scan_id, tasks, worksheet, exported_at, "
                                "report_file, summary_json) SELECT project_id, 'B1', 1, :id, 0, '', '2026-11-29 10:00:00', '', '{}' "
                                "FROM scans WHERE id = :id"), {"id": first})
    planned = retention.plan(store, tmp_path, {"keep_scans": 1}, protect={second})
    assert planned["scans"] == []


def test_old_reports_and_logs_are_deleted_only_inside_the_argus_folder(store, tmp_path):
    home = tmp_path / "home"
    (home / "reports").mkdir(parents=True)
    (home / "logs").mkdir()
    old_report, new_report = home / "reports" / "scan_1.html", home / "reports" / "scan_2.html"
    old_log = home / "logs" / "scan_1.log"
    for path in (old_report, new_report, old_log):
        path.write_text("x" * 100, encoding="utf-8")
    old = time.time() - 40 * retention.DAY
    os.utime(old_report, (old, old))
    os.utime(old_log, (old, old))
    planned = retention.plan(store, home, {"keep_reports_days": 30, "keep_logs_days": 30})
    assert sorted(Path(f["path"]).name for f in planned["files"]) == ["scan_1.html", "scan_1.log"]
    outside = tmp_path / "not_argus.html"
    outside.write_text("keep", encoding="utf-8")
    planned["files"].append({"path": str(outside), "bytes": 4, "kind": "report"})        # 計畫被改過也不刪外面的檔案
    result = retention.apply(store, home, planned, vacuum=False)
    assert result["files"] == 2 and not old_report.exists() and new_report.exists() and outside.exists()


def test_usage_lists_each_area_largest_first(tmp_path):
    (tmp_path / "reports").mkdir()
    (tmp_path / "reports" / "a.html").write_bytes(b"x" * 5000)
    (tmp_path / "codereview.db").write_bytes(b"x" * 1000)
    (tmp_path / "settings.json").write_bytes(b"{}")
    use = retention.usage(tmp_path)
    assert use["areas"][0]["key"] == "reports" and use["total"] == 6002
    assert next(a for a in use["areas"] if a["key"] == "other")["bytes"] == 2
    assert retention.size_text(1536) == "1.5 KB" and retention.size_text(5) == "5 B"


def _backend(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    return Backend(store)


def _wait_background(backend, name):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + 20
    while backend.property(name).get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return backend.property(name)


def test_backend_shows_usage_saves_rules_and_cleans_after_confirmation(store, tmp_path, monkeypatch):
    from PySide6.QtCore import QCoreApplication

    root = tmp_path / "p"
    root.mkdir()
    first, second, third = _three_scans(store, root)
    backend = _backend(store)
    backend.openProject(str(root))
    usage = _wait_background(backend, "dataUsage")
    assert usage["plan"]["empty"] and usage["areas"]
    backend.setRetention("keep_scans", 1)
    backend.setRetention("unknown", 5)                                         # 不認得的規則不理會
    assert backend._settings.values["keep_scans"] == "1" and "unknown" not in backend._settings.values
    usage = _wait_background(backend, "dataUsage")
    assert usage["plan"]["scans"] == 2 and usage["plan"]["findings"] == 3
    backend.runCleanup()
    deadline = time.monotonic() + 20
    while getattr(backend, "_job", None) and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert "清理完成" in backend._notice
    assert [h["compacted"] for h in backend.property("history")] == [True, True, False]
    backend.compareScans(first, third)                                         # 只留摘要的版本不能比較
    assert backend.property("scanComparison") == {"active": False} and "只留摘要" in backend._notice
    assert "retention_cleanup" in [row["action"] for row in store.audit_rows(limit=20)]


def test_experiments_switch_is_gone(store):
    """第 26 代:實驗功能都轉正或移除了,開關本身也拿掉;舊的設定檔裡的 experiments 讀進來時忽略。"""
    backend = _backend(store)
    assert backend.property("experiments") is None and not hasattr(backend, "setExperiments")
    assert "experiments" not in backend._settings.values


def test_settings_page_cleanup_needs_a_second_click():
    page = (ROOT / "ui" / "CodeReviewContent" / "SettingsPage.qml").read_text(encoding="utf-8")
    assert 'onClicked: retentionCard.confirming = true' in page
    assert 'onClicked: { retentionCard.confirming = false; Backend.runCleanup() }' in page
    assert "Backend.setRetention(rule.modelData.key" in page and "experimentsSwitch" not in page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    for name in ("property var dataUsage", "function setRetention", "function runCleanup"):
        assert name in mock, name
