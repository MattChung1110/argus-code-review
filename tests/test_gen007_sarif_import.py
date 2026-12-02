"""第 7 代第 6 輪(突變):匯入其他工具的 SARIF 結果(實驗功能,一律僅供參考)。"""
from __future__ import annotations

import json

import pytest


def _sarif(root, extra_results=()):
    return {
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "Semgrep", "rules": [
                {"id": "py.sqli", "shortDescription": {"text": "SQL 拼接"},
                 "properties": {"security-severity": "9.1", "tags": ["security"]}},
                {"id": "py.style", "defaultConfiguration": {"level": "note"}}]}},
            "originalUriBaseIds": {"SRC": {"uri": (root / "src").as_uri() + "/"}},
            "results": [
                {"ruleId": "py.sqli", "level": "error", "message": {"text": "使用者輸入拼進 SQL"},
                 "locations": [{"physicalLocation": {"artifactLocation": {"uri": "app.py"}, "region": {"startLine": 4}}}]},
                {"ruleId": "py.style", "message": {"text": "命名"},
                 "locations": [{"physicalLocation": {"artifactLocation": {"uri": "db.py", "uriBaseId": "SRC"},
                                                     "region": {"startLine": 2, "endLine": 3}}}]},
                {"ruleId": "py.sqli", "message": {"text": "外面"},
                 "locations": [{"physicalLocation": {"artifactLocation": {"uri": "../outside.py"}}}]},
                {"ruleId": "x", "message": {"text": "網址"},
                 "locations": [{"physicalLocation": {"artifactLocation": {"uri": "https://example.invalid/a.py"}}}]},
                *extra_results,
            ]}]}


def test_parse_sarif_maps_paths_and_severity(tmp_path):
    from codereview.reports import sarif_import

    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    rows, info = sarif_import.parse(json.dumps(_sarif(root)), root)
    assert info == {"tools": ["Semgrep"], "total": 4, "kept": 2, "outside": 2, "passed": 0, "malformed": 0}
    by_path = {r["file_path"]: r for r in rows}
    assert by_path["app.py"]["severity"] == "critical" and by_path["app.py"]["title"] == "SQL 拼接"
    assert by_path["app.py"]["category"] == "security" and by_path["app.py"]["rule_id"] == "Semgrep:py.sqli"
    assert by_path["src/db.py"]["severity"] == "low" and by_path["src/db.py"]["line_end"] == 3
    assert all(r["verified"] is False and r["source"] == "import" for r in rows)
    again, _ = sarif_import.parse(json.dumps(_sarif(root)), root)
    assert [r["fingerprint"] for r in again] == [r["fingerprint"] for r in rows]        # 重新匯入不會變成新的問題


def test_parse_sarif_rejects_bad_files(tmp_path):
    from codereview.reports import sarif_import

    with pytest.raises(ValueError, match="不是 JSON"):
        sarif_import.parse("{nope", tmp_path)
    with pytest.raises(ValueError, match="runs"):
        sarif_import.parse('{"version": "2.1.0"}', tmp_path)
    rows, info = sarif_import.parse('{"runs": [1, {"results": [2, {"locations": []}]}]}', tmp_path)
    assert rows == [] and info["total"] == 1 and info["tools"] == ["SARIF"]
    assert sarif_import.severity_of("warning", None) == "medium" and sarif_import.severity_of("", "7.5") == "high"
    assert sarif_import.severity_of("error", "x") == "high" and sarif_import.severity_of("", "4") == "medium"
    big = tmp_path / "big.sarif"
    big.write_bytes(b" " * (sarif_import.MAX_BYTES + 1))
    with pytest.raises(ValueError, match="太大"):
        sarif_import.read(big, tmp_path)


def test_backend_imports_as_reference_only(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    (root / "src").mkdir(parents=True)
    (root / "app.py").write_text("def f(x):\n    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    health, count = backend._scan.get("health_score"), len(backend._rows)
    source = tmp_path / "semgrep.sarif"
    source.write_text(json.dumps(_sarif(root)), encoding="utf-8")
    assert backend.import_sarif_file(str(source)) is True
    assert backend.importedCount == 2 and len(backend._rows) == count + 2 and "僅供參考" in backend._notice
    imported = [r for r in backend._findings._all if r["source"] == "import"]
    assert len(imported) == 2 and not any(r["counted"] for r in imported) and imported[0]["sourceLabel"] == "匯入"
    assert backend._scan.get("health_score") == health
    meta = backend.metaObject()
    for i in range(meta.propertyCount()):                                  # 有匯入的問題時每個畫面屬性也讀得出來
        backend.property(meta.property(i).name())
    (tmp_path / "bad.sarif").write_text("{", encoding="utf-8")
    assert backend.import_sarif_file(str(tmp_path / "bad.sarif")) is False and "匯入失敗" in backend._notice
    backend.clearImported()
    assert backend.importedCount == 0 and len(backend._rows) == count
