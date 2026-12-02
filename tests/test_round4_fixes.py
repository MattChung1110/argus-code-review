"""第 3 輪交回之後接著改的問題(來自同一次檢測,還沒有新的批次編號)。"""
from __future__ import annotations

import json
import os

import pytest

from codereview.analyzers import config_checks
from codereview.reports import sbom


def test_sbom_and_sarif_paths_are_checked_before_the_scan(tmp_path, monkeypatch):
    from codereview import cli

    project = tmp_path / "proj"
    project.mkdir()
    (project / "a.py").write_text("x = 1\n", encoding="utf-8")
    called = []
    monkeypatch.setattr(cli, "run_scan", lambda *a, **k: called.append(1))
    for flag in ("--sbom", "--sarif"):
        with pytest.raises(SystemExit) as stop:
            cli.main(["scan", str(project), flag, str(project / "inside.json")])
        assert stop.value.code == 2 and called == [], flag
    outside = tmp_path / "ok.json"                                    # 路徑沒問題時要真的走到檢測那一步(確認上面不是因為別的原因結束)
    try:
        cli.main(["scan", str(project), "--sbom", str(outside)])
    except BaseException:                                             # noqa: BLE001 - 假的 run_scan 回傳 None,後面會出錯;這裡只看有沒有走到
        pass
    assert called == [1]


def test_gha_inject_ignores_env_assignments_but_not_run_lines():
    def hits(text):
        return [f.line_start for f in config_checks.config_findings(".github/workflows/ci.yml", text, "actions")
                if f.rule_id == "CFG-GHA-INJECT"]
    text = ("jobs:\n  a:\n    steps:\n"
            "      - env:\n"
            "          TITLE: ${{ github.event.issue.title }}\n"
            "        run: echo \"$TITLE\"\n"
            "      - run: echo ${{ github.event.issue.title }}\n"
            "      - run: |\n"
            "          echo ${{ github.head_ref }}\n")
    assert hits(text) == [7, 9]


def test_npm_ranges_are_not_written_as_versions(tmp_path):
    (tmp_path / "package.json").write_text(json.dumps({"dependencies": {
        "exact": "1.2.3", "caret": "^1.2.0", "range": ">=1 <2", "star": "*", "tag": "latest", "x": "1.x",
        "@scope/pkg": "2.0.0-beta.1", "local": "file:../x", "empty": ""}}), encoding="utf-8")
    parts = {c["name"]: c for c in sbom.build(tmp_path)["components"]}
    assert parts["exact"]["purl"] == "pkg:npm/exact@1.2.3" and parts["exact"]["version"] == "1.2.3"
    assert parts["@scope/pkg"]["purl"] == "pkg:npm/%40scope/pkg@2.0.0-beta.1"
    for name in ("caret", "range", "star", "tag", "x", "local", "empty"):
        part = parts[name]
        assert "version" not in part and part["purl"] == f"pkg:npm/{name}", name
        assert {"name": "codereview:pinned", "value": "false"} in part["properties"], name


def test_symlinked_files_are_not_read(tmp_path):
    from codereview.discovery import discover_report

    project, outside = tmp_path / "proj", tmp_path / "secret.py"
    project.mkdir()
    outside.write_text("KEY = 'outside-the-project'\n", encoding="utf-8")
    (project / "real.py").write_text("x = 1\n", encoding="utf-8")
    try:
        os.symlink(outside, project / "link.py")
    except (OSError, NotImplementedError):
        pytest.skip("這台電腦不能建立符號連結(Windows 沒有開發人員模式)")
    report = discover_report(project)
    files = report[0] if isinstance(report, tuple) else report.files
    assert [f.path for f in files] == ["real.py"]


def test_sbom_export_refuses_the_project_folder(tmp_path, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    _ = QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "requirements.txt").write_text("requests==2.0\n", encoding="utf-8")
    backend = Backend(store)
    backend.addProjectPath(str(project))
    assert backend.write_sbom(str(project / "sbom.json")) is False and not (project / "sbom.json").exists()
    assert backend.write_sbom(str(tmp_path / "no_such_folder" / "sbom.json")) is False        # 寫不進去:說出來,不丟例外
    assert backend.write_sbom(str(tmp_path / "sbom.json")) is True and (tmp_path / "sbom.json").exists()
