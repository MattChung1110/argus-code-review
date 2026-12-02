import pytest

from codereview.cli import main


def test_cli_quick_scan_writes_report(sample_project, tmp_path, capsys):
    out = tmp_path / "report.html"
    code = main(["scan", str(sample_project), "--mode", "quick",
                 "--db", str(tmp_path / "cli.db"), "--out", str(out)])
    assert code == 0
    assert "健康分數" in out.read_text(encoding="utf-8")
    assert "健康分數" in capsys.readouterr().out


def test_cli_refuses_report_inside_project(sample_project, tmp_path):
    with pytest.raises(SystemExit):
        main(["scan", str(sample_project), "--mode", "quick",
              "--db", str(tmp_path / "cli.db"), "--out", str(sample_project / "r.html")])
