"""匯出與命令列整合:JSON、Excel、PDF、離線 HTML、品質門檻結束碼、提問。"""
import json
import os
import shutil

import pytest
from factories import FIXTURES

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from codereview import cli  # noqa: E402
from codereview.ai.providers import FakeProvider  # noqa: E402
from codereview.reports import exports  # noqa: E402
from codereview.reports.html import build_report_context, render_report  # noqa: E402
from codereview.scan import run_scan  # noqa: E402
from codereview.storage.db import Store  # noqa: E402


def offline_runner(cmd, cwd):
    if "ruff" in cmd:
        return "[]"
    if "bandit" in cmd:
        return '{"results": []}'
    return None


@pytest.fixture
def scanned(tmp_path, store):
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    result = run_scan(project, store, mode="quick", runner=offline_runner)
    return project, result.scan_id


def test_json_export_carries_gate_and_findings(scanned, store, tmp_path):
    _project, scan_id = scanned
    target = tmp_path / "out" / "result.json"
    target.parent.mkdir()
    exports.write_json(store, scan_id, target)
    data = json.loads(target.read_text(encoding="utf-8"))
    assert data["gate"]["result"] == "fail" and data["scan"]["id"] == scan_id
    assert data["findings"][0]["severity"] == "critical" and data["tools"]["secrets"] == "ran"
    assert "S3cretPassw0rd" not in target.read_text(encoding="utf-8")       # 秘密不會被匯出


def test_excel_export_has_summary_and_filterable_list(scanned, store, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _project, scan_id = scanned
    target = tmp_path / "issues.xlsx"
    exports.write_xlsx(store, scan_id, target)
    book = openpyxl.load_workbook(target)
    assert book.sheetnames == ["摘要", "問題清單"]
    sheet = book["問題清單"]
    assert [c.value for c in sheet[1]][:4] == ["嚴重度", "規則", "問題", "檔案"]
    assert sheet.max_row == len(store.findings_of(scan_id)) + 1 and sheet.auto_filter.ref
    assert book["摘要"]["B6"].value == "失敗"


def test_pdf_export_writes_a_pdf(scanned, store, tmp_path):
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])
    _project, scan_id = scanned
    target = tmp_path / "summary.pdf"
    exports.write_pdf(store, scan_id, target)
    assert target.read_bytes().startswith(b"%PDF") and target.stat().st_size > 2000
    assert "品質門檻:失敗" in exports.summary_html(store, scan_id)


def test_html_report_is_self_contained(scanned, store):
    _project, scan_id = scanned
    html = render_report(build_report_context(store, scan_id))
    assert "<svg" in html and "http://" not in html.replace("http://www.w3.org/2000/svg", "")
    assert "https://" not in html and "<script src" not in html
    for expected in ("品質門檻", "未經驗證就到達危險操作的資料流", "資料庫結構", "audit_log", "這次沒有執行的檢測"):
        assert expected in html


def test_cli_gate_exit_code_and_outputs(tmp_path, capsys):
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    common = ["scan", str(project), "--mode", "quick", "--db", str(tmp_path / "cli.db"),
              "--out", str(tmp_path / "r.html")]
    code = cli.main([*common, "--gate", "--json", str(tmp_path / "r.json")])
    assert code == cli.GATE_FAILED and "品質門檻:失敗" in capsys.readouterr().out
    assert json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))["gate"]["result"] == "fail"
    assert cli.main(common) == 0                                              # 沒加 --gate:結束碼一律 0
    with pytest.raises(SystemExit):
        cli.main([*common, "--json", str(project / "inside.json")])           # 不能寫進專案


def test_cli_ask_prints_answer_with_references(tmp_path, capsys, monkeypatch):
    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    db = tmp_path / "cli.db"
    run_scan(project, Store(f"sqlite:///{db.as_posix()}"), mode="quick", runner=offline_runner)
    fake = FakeProvider(lambda user: {"answer": "list_orders 有注入風險。", "references": [
        {"file": "shop/api.py", "line": 16, "note": "字串組 SQL"}]})
    monkeypatch.setattr(cli, "make_provider", lambda name, model: fake)
    assert cli.main(["ask", str(project), "哪裡有 SQL 注入?", "--db", str(db)]) == 0
    output = capsys.readouterr().out
    assert "list_orders 有注入風險。" in output and "shop/api.py:16" in output
    assert "TAINT-SQL" in fake.calls[0]
