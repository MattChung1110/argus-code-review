"""第 12 輪(效能):測試頁與功能地圖的資料只通知自己那一頁。"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "src" / "codereview" / "desktop" / "backend.py"


def _backend(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    return Backend(store)


def _count(signal) -> list:
    seen: list = []
    signal.connect(lambda: seen.append(1))
    return seen


def test_opening_the_trial_page_only_refreshes_trial_data(store):
    backend = _backend(store)
    changed, trial, page = _count(backend.changed), _count(backend.trialChanged), _count(backend.pageChanged)
    backend.setPage("trial")
    assert changed == [] and trial == [1] and page == [1]
    backend.selectTrial("app.f")
    assert changed == [] and trial == [1, 1]


def test_trial_properties_listen_to_their_own_signal():
    text = BACKEND.read_text(encoding="utf-8")
    for name in ("trialDatabase", "trialRows", "trialSelected", "trialBusy", "trialPool"):
        start = text.index(f"    {name} = Property(")
        assert "notify=trialChanged" in text[start:text.index("\n    ", start + 10) + 400].split("Property(")[1], name


def test_changed_still_refreshes_the_trial_page(store):
    backend = _backend(store)
    trial = _count(backend.trialChanged)
    backend.changed.emit()
    assert trial == [1]


def test_feature_map_results_only_redraw_the_feature_page(store):
    backend = _backend(store)
    changed, feature = _count(backend.changed), _count(backend.featureChanged)
    backend._on_background("featureGraph", "k", {"nodes": {}})
    backend._on_background("featureShot", "k", {})
    assert changed == [] and feature == [1, 1]


def test_messages_say_what_to_do_next(monkeypatch):

    monkeypatch.syspath_prepend(str(ROOT / "scripts" / "evolve"))       # 測試結束自動還原
    import static_metrics

    assert static_metrics.ux_metrics()["guidance_pct"] >= 95


def test_open_warms_the_overview_numbers_in_its_own_step():
    text = BACKEND.read_text(encoding="utf-8")
    warm = text.index('yield 0.76, "整理總覽的數字"')
    assert text.index("self._warm(self.OVERVIEW_PROPERTIES)", warm) < text.index('yield 0.82, "更新各個頁面"', warm)
