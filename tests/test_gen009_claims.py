"""第 9 代第 5 輪:補測試(請 AI 複核修改回報:完成、沒有設定 AI、出錯、正在跑時再按)。"""
from __future__ import annotations

import time


def _wait(until, timeout=20):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert until()


ITEM = {"fingerprint": "f1", "verdict": "recheck", "claimed": "false_positive", "action": "mark_false_positive", "ai": ""}


def _backend(store, provider_factory):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store, provider_factory=provider_factory)
    backend._project_path = "C:/proj"
    backend._import_report = {"items": [dict(ITEM), {**ITEM, "fingerprint": "f2"}], "fileName": "回報.md"}
    return backend


def test_ai_review_of_a_fix_report(store, monkeypatch):
    from codereview.ai.providers import FakeProvider
    from codereview.reports import fixreport

    def review(provider, results, findings, root, lang="zh_TW"):
        assert lang                                                     # 介面語言一路傳進來(R7-1)
        results[0]["ai"], results[1]["ai"] = "AI 同意:理由成立", "AI 不同意:沒有證據"
        return results, 0.0123

    monkeypatch.setattr(fixreport, "review_claims", review)
    backend = _backend(store, lambda: FakeProvider(lambda user: {}))
    backend.reviewFixReportWithAi()
    assert backend._import_report["aiBusy"] is True
    backend.reviewFixReportWithAi()                                      # 正在跑:再按不會開第二個
    _wait(lambda: backend._claim_worker is None)
    report = backend._import_report
    assert report["aiDone"] and not report["aiBusy"] and report["aiCost"] == 0.0123
    assert "認為有解決(或理由成立)1 個,認為沒有 1 個" in report["aiSummary"] and report["counts"]["total"] == 2


def test_ai_review_without_ai_or_with_errors(store, monkeypatch):
    from codereview.reports import fixreport

    backend = _backend(store, lambda: None)
    backend.reviewFixReportWithAi()
    _wait(lambda: backend._claim_worker is None)
    assert "沒有設定 AI" in backend._notice and backend._import_report["aiBusy"] is False

    def broken(*a, **k):
        raise RuntimeError("額度用完")

    monkeypatch.setattr(fixreport, "review_claims", broken)
    backend = _backend(store, lambda: object())
    backend.reviewFixReportWithAi()
    _wait(lambda: backend._claim_worker is None)
    assert "RuntimeError: 額度用完" in backend._notice
    backend._import_report = {}
    backend.reviewFixReportWithAi()                                      # 沒有回報:什麼都不做
    assert backend._claim_worker is None
