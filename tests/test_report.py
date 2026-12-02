from codereview.reports.html import build_report_context, render_report
from codereview.scan import run_scan


def fake_runner(cmd, cwd):
    if "ruff" in cmd:
        return "[]"
    return ('{"results": [{"test_id": "B608", "test_name": "sql", "issue_severity": "MEDIUM", '
            '"issue_confidence": "LOW", "issue_text": "<script>alert(1)</script>", '
            '"filename": "app/db.py", "line_number": 6, "line_range": [6], "issue_cwe": {"id": 89}}]}')


def test_report_renders_scores_graph_and_escapes(sample_project, store):
    result = run_scan(sample_project, store, mode="quick", runner=fake_runner)
    html = render_report(build_report_context(store, result.scan_id))
    assert "健康分數" in html
    assert "B608" in html
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html
    assert "<svg" in html and "app.db" in html
    assert "這是此專案的第一次檢測" in html
