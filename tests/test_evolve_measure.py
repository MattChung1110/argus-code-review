"""進化量測腳本本身:區塊解析、門檻的等級、分數卡。量測錯了,每一輪的「變強」都不可信。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "evolve"))

import static_metrics  # noqa: E402
import thresholds  # noqa: E402


def test_blocks_match_braces_and_skip_strings():
    text = 'Item {\n ActionButton { text: qsTr("a { b"); glyph: X }\n ActionButton {\n  text: "c"\n  Row { glyph: Y }\n }\n}'
    found = static_metrics.blocks(text, "ActionButton")
    assert len(found) == 2
    assert "glyph" in static_metrics._own_part(found[0])
    assert "glyph" not in static_metrics._own_part(found[1])          # 子區塊裡的 glyph 不算按鈕自己的


def test_climb_stops_at_first_failed_level():
    assert thresholds._climb([(True, "a"), (True, "b"), (False, "c"), (True, "d"), (True, "e")])[0] == 2
    assert thresholds._climb([(False, "a")] + [(True, "x")] * 4)[0] == 0
    assert thresholds._climb([(True, "x")] * 5) == (5, "達到 5 級")


def _metrics(**over):
    base = {
        "capabilities": {"accepted_weighted_pct": 100, "p0_open": 0, "p1_open": 0, "dod_pct": 100},
        "ui": {"icon_pct": 100, "forbidden_fonts": 0, "emoji": 0, "hardcoded_colors": 0},
        "ux": {"guidance_pct": 100, "states_pct": 100, "a11y_pct": 100, "tour": True},
        "interaction": {"pct": 100},
        "probe": {"worst_stall": 0.1, "startup_s": 2, "qml_warnings": 0, "incidents": 0, "rss_mb": 900},
        "tests": {"ran": True, "failed": 0, "errors": 0, "coverage_pct": 90, "core_tasks_pct": 100},
        "security": {"ran": True, "critical": 0, "high": 0, "medium": 0, "secrets": 0, "ai_tests_pass": True},
        "maintain": {"lint_ran": True, "cc_ran": True, "lint": 0, "cc_over_20": 0, "doc_pct": 100, "readme_version": True},
        "manual": {"ui_review_ok": True, "flaky_free": True, "security_review_ok": True},
    }
    for key, value in over.items():
        base[key] = {**base[key], **value}
    return base


def test_perfect_metrics_score_five_everywhere():
    result = thresholds.score(_metrics())
    assert set(result["levels"].values()) == {5} and result["composite"] == 5


def test_a_single_failed_test_caps_stability_and_missing_data_scores_zero():
    result = thresholds.score(_metrics(tests={"failed": 1}))
    assert result["levels"]["穩定性"] == 2 and result["weakest"] == "穩定性"          # 有失敗就到不了 3 級
    broken = _metrics()
    del broken["probe"]
    assert thresholds.score(broken)["levels"]["效能"] == 0


def test_weakest_breaks_ties_by_user_impact():
    result = thresholds.score(_metrics(interaction={"pct": 50}, maintain={"lint": 150}))
    assert result["levels"]["互動性"] == 2 and result["levels"]["可維護性與文件"] == 2
    assert result["weakest"] == "互動性"                               # 同分:對使用者影響大的先算最弱


def test_capability_table_is_parsed(tmp_path, monkeypatch):
    table = tmp_path / "CAPABILITIES.md"
    table.write_text("| 編號 | 功能 | 模組 | 優先 | 狀態 | 完成定義 | 依據 |\n| --- |\n"
                     "| A1 | x | m | P0 | 已驗收 | 測✓ 態✓ | s |\n| A2 | y | m | P1 | 完成 | 測✓ 態✗ | s |\n"
                     "| A3 | z | m | P2 | 不適用 | | s |\n", encoding="utf-8")
    monkeypatch.setattr(static_metrics, "EVOLUTION", tmp_path)
    c = static_metrics.capability_metrics()
    assert c["applicable"] == 2 and c["accepted"] == 1 and c["p0_open"] == 0 and c["p1_open"] == 1
    assert c["accepted_weighted_pct"] == round(100 * 2 / 3, 1) and c["dod_pct"] == 75.0


def test_probe_runs_are_combined_by_median():
    import measure

    runs = [{"worst_stall": 1.6, "startup_s": 5.0, "pages": {"開專案": 1.6, "usage": 0.9}, "qml_warnings": 0, "incidents": 0},
            {"worst_stall": 1.4, "startup_s": 4.0, "pages": {"開專案": 1.4, "usage": 1.0}, "qml_warnings": 1, "incidents": 0},
            {"worst_stall": 1.45, "startup_s": 4.5, "pages": {"開專案": 1.45, "usage": 0.8}, "qml_warnings": 0, "incidents": 0}]
    combined = measure.combine_probes(runs)
    assert combined["pages"] == {"開專案": 1.45, "usage": 0.9} and combined["worst_stall"] == 1.45
    assert combined["startup_s"] == 4.5 and combined["qml_warnings"] == 1 and combined["runs"] == 3
    assert measure.combine_probes([{"error": "x"}]) == {"error": "x"}


def test_scorecards_are_ordered_by_round_and_phase_not_file_time():
    from pathlib import Path

    import measure

    names = ["run-002-end", "run-000-baseline", "run-001-end", "run-002-start", "run-010-end"]
    ordered = sorted((Path(f"{n}.json") for n in names), key=measure._order)
    assert [p.stem for p in ordered] == ["run-000-baseline", "run-001-end", "run-002-start", "run-002-end", "run-010-end"]


def test_round_78_raised_the_ceiling_for_speed_memory_and_coverage():
    """第 78 輪加嚴:5 級要停頓 ≤ 0.25 秒、啟動 ≤ 3.5 秒、記憶體 ≤ 1200 MB,覆蓋率 ≥ 85%;4 級不變。"""
    for probe in ({"worst_stall": 0.28}, {"startup_s": 3.8}, {"rss_mb": 1470}):
        assert thresholds.score(_metrics(probe=probe))["levels"]["效能"] == 4
    assert thresholds.score(_metrics(probe={"worst_stall": 0.25, "startup_s": 3.5, "rss_mb": 1200}))["levels"]["效能"] == 5
    assert thresholds.score(_metrics(tests={"coverage_pct": 82.9}))["levels"]["測試品質"] == 4
    assert thresholds.score(_metrics(tests={"coverage_pct": 85}))["levels"]["測試品質"] == 5
