from factories import apply_v2

from codereview.scan import run_scan


def test_real_tools_find_planted_issues_and_track_diff(sample_project, store):
    first = run_scan(sample_project, store, mode="quick")
    assert {"B608", "E722", "ARCH001"} <= {f.rule_id for f in first.findings}
    assert first.changed_files == []

    apply_v2(sample_project)
    second = run_scan(sample_project, store, mode="quick")

    assert "B307" in {f.rule_id for f in second.diff.new}
    assert "B608" in {d["rule_id"] for d in second.diff.fixed}
    assert {"E722", "ARCH001"} <= {f.rule_id for f in second.diff.persisting}
    assert second.changed_files == []
    assert not (sample_project / ".ruff_cache").exists()
