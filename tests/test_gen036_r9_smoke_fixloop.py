"""第 36 代 R9-1:打包版的冒煙測試也走一遍修改的循環(匯出繁中與英文修改包、填好回報再匯入確認、
HTML 報告、CSV)。這裡在同一個行程、不打包、不載入介面跑同樣的步驟,讓 CI 也涵蓋。"""
from __future__ import annotations

from pathlib import Path

import pytest

from codereview.desktop import smoke
from codereview.reports import fixreport

LOOP_CHECKS = ("fixPackExport", "reportImport", "htmlReport", "csvExport")


@pytest.fixture
def opened(tmp_path, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "demo"
    smoke._write_sample(project)
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    return backend, tmp_path / "exports"


def test_fix_loop_checks_pass_on_the_smoke_sample(opened):
    backend, out = opened
    checks, notes = smoke.fix_loop_checks(backend, out)
    assert checks == dict.fromkeys(LOOP_CHECKS, True), notes
    names = {p.name for p in out.iterdir()}
    assert "demo_修改包_第1輪.md" in names and "demo_修改包_第1輪_回報範本.md" in names
    assert "demo_fix-plan_round2.md" in names and "demo_fix-plan_round2_report-template.md" in names
    assert any(n.startswith("demo_report_ARGUS-") for n in names) and any(n.startswith("demo_回報_ARGUS-") for n in names)
    assert "demo_scan.csv" in names
    assert backend._settings.values.get("language", "auto") == "auto"        # 跑完換回原本的語言


@pytest.mark.parametrize("lang", ["zh_TW", "en"])
def test_fill_report_reads_back_as_fixed_and_false_positive(lang):
    rows = [{"fingerprint": f"{i}" * 16, "severity": "high", "category": "security", "title": "t", "file_path": "a.py",
             "line_start": i, "line_end": i, "rule_id": "S1", "message": "", "verified": True, "mark": ""}
            for i in (1, 2, 3)]
    template = fixreport.report_template(rows, "demo", 1, 1, batch="ARGUS-R1-x", lang=lang)
    parsed = fixreport.parse_report(smoke.fill_report(template, lang))
    assert [item["status"] for item in parsed["items"]] == ["fixed", "false_positive", "open"]
    assert parsed["items"][0]["cause"] and parsed["items"][1]["reason"].startswith("smoke test sample")
    assert parsed["ack"].startswith("2026-12-02") and parsed["agent"] == "Argus smoke test"


def test_a_failing_step_is_reported_not_raised(opened, monkeypatch):
    backend, out = opened
    monkeypatch.setattr(backend, "write_csv", lambda target: (_ for _ in ()).throw(OSError("disk full")))
    checks, notes = smoke.fix_loop_checks(backend, out)
    assert checks["csvExport"] is False and checks["fixPackExport"] is True
    assert any("csvExport: OSError: disk full" in n for n in notes)


def test_smoke_report_lists_the_new_checks():
    source = Path(smoke.__file__).read_text(encoding="utf-8")
    assert "**loop_checks" in source
    for name in LOOP_CHECKS:
        assert f'"{name}"' in source
