from datetime import datetime, timezone

from factories import make

from codereview.ai.providers import Usage
from codereview.models import SourceFile


def _save(store, root, findings):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("app/db.py", "python", "x" * 64, 10)],
        findings=findings, health=90.0, readonly_changed=[], usage=Usage(1, 2, 0.5),
        graph={"nodes": [], "edges": []}, diff_summary=None, fixed=[],
        started_at=datetime.now(timezone.utc),
    )


def test_scans_findings_and_history(store, tmp_path):
    root = tmp_path / "proj"
    root.mkdir()
    assert store.latest_scan_id(root) is None
    first = _save(store, root, [make(rule_id="A")])
    second = _save(store, root, [make(rule_id="B")])
    assert store.latest_scan_id(root) == second
    assert [d["rule_id"] for d in store.findings_of(first)] == ["A"]
    assert store.historic_fingerprints(root, second) == {make(rule_id="A").fingerprint}
    info = store.scan_info(second)
    assert info["health_score"] == 90.0 and info["readonly_ok"] and info["cost_usd"] == 0.5
    assert [s["id"] for s in store.scans_of(root)] == [first, second]
    assert store.recent_projects()[0]["last_scan_id"] == second


def test_marks_and_ai_cache(store, tmp_path):
    store.set_mark(tmp_path, "fp1", "false_positive", "測試資料")
    store.set_mark(tmp_path, "fp1", "accepted_risk", "改為接受")
    assert store.marks(tmp_path) == {"fp1": "accepted_risk"}
    assert store.ai_cache.get("k") is None
    store.ai_cache.set("k", {"findings": []})
    assert store.ai_cache.get("k") == {"findings": []}
