"""第 37 輪:定時檢測(B12):程式開著、打開這個專案時,每天固定時間一次快速檢測。"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _backend(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    store.add_project(str(tmp_path))
    backend._project_path = str(tmp_path)
    started = []
    monkeypatch.setattr(backend, "startScan", lambda mode="": started.append(mode))
    return backend, started


def test_schedule_validates_and_saves(store, tmp_path, monkeypatch):
    backend, _started = _backend(store, tmp_path, monkeypatch)
    assert "時:分" in backend.setSchedule(True, "25:00") and "時:分" in backend.setSchedule(True, "nine")
    assert backend.setSchedule(True, "9:5") == ""
    assert backend.property("schedule") == {"enabled": True, "time": "09:05", "last": ""}
    assert any(r["action"] == "project_settings" for r in store.audit_rows(limit=5))


def test_scheduled_quick_scan_runs_once_a_day(store, tmp_path, monkeypatch):
    backend, started = _backend(store, tmp_path, monkeypatch)
    backend.setSchedule(True, "09:00")
    morning = datetime(2026, 12, 1, 8, 59).astimezone()
    assert backend._check_schedule(morning) is False and started == []
    later = datetime(2026, 12, 1, 9, 30).astimezone()
    assert backend._check_schedule(later) is True and started == ["quick"]
    assert backend._check_schedule(later) is False and started == ["quick"]         # 今天做過了
    assert backend.property("schedule")["last"] == "2026-12-01"
    assert any(r["action"] == "scheduled_scan" and r["actionLabel"] == "定時檢測" for r in store.audit_rows(limit=5))
    assert backend._check_schedule(datetime(2026, 12, 2, 9, 0).astimezone()) is True and started == ["quick", "quick"]


def test_schedule_does_nothing_when_off_busy_or_untrusted_tests(store, tmp_path, monkeypatch):
    backend, started = _backend(store, tmp_path, monkeypatch)
    noon = datetime(2026, 12, 1, 12, 0).astimezone()
    assert backend._check_schedule(noon) is False                                  # 沒有開
    backend.setSchedule(True, "09:00")
    backend._worker = object()
    assert backend._check_schedule(noon) is False                                  # 正在檢測
    backend._worker = None
    store.set_project_settings(str(tmp_path), run_tests=True)
    monkeypatch.setattr(backend, "_trusted", lambda: False)
    assert backend._check_schedule(noon) is False and started == []               # 會執行專案的測試、還沒信任


def test_project_settings_page_has_the_schedule_card():
    page = (ROOT / "ui" / "CodeReviewContent" / "ProjectSettingsPage.qml").read_text(encoding="utf-8")
    assert "Backend.setSchedule(scheduleBox.checked, scheduleTime.text)" in page and "anchors.top: scheduleCard.bottom" in page
    assert "function setSchedule(enabled, time)" in (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
