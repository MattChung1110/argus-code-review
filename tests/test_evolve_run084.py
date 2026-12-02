"""第 84 輪:CI 設定範本(能力地圖 L3)。檢測台「複製 CI 設定」→ GitHub Actions 或 GitLab CI。
快速檢測、不用 AI、品質門檻沒過就擋下;報告寫在專案資料夾外面;不叫人 pip install 公開套件庫上同名的套件。"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from codereview import ci_template

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("lang", ["zh_TW", "zh_CN", "en"])
def test_github_template_is_valid_and_safe(lang):
    text = ci_template.template("github", lang)
    steps = yaml.safe_load(text)["jobs"]["argus"]["steps"]
    run = [s["run"] for s in steps if "run" in s]
    scan = next(r for r in run if r.startswith("codereview scan"))
    assert "--mode quick" in scan and "--provider none" in scan and "--gate" in scan and "--changed" not in scan
    assert "${{ runner.temp }}/argus.sarif" in scan                    # 報告不寫進被檢測的資料夾
    assert ("--lang " + lang in scan) == (lang != "zh_TW")
    install = next(r for r in run if r.startswith("pip install"))
    assert install == f'pip install "tools/argus/{ci_template.wheel_name()}"'
    assert any(s.get("uses", "").startswith("github/codeql-action/upload-sarif") for s in steps)


@pytest.mark.parametrize("lang", ["zh_TW", "en"])
def test_gitlab_template_is_valid_and_keeps_reports_as_artifacts(lang):
    job = yaml.safe_load(ci_template.template("gitlab", lang))["argus"]
    assert job["before_script"] == ["rm -rf ../argus-reports && mkdir -p ../argus-reports"]   # 先清掉上一次的舊報告
    assert any(line.startswith("codereview scan . --mode quick --provider none --gate --sarif ../argus-reports/")
               for line in job["script"])
    assert job["artifacts"]["paths"] == ["argus.md", "argus.sarif"] and job["artifacts"]["when"] == "always"


def test_comments_follow_the_interface_language():
    assert "Install Argus" in ci_template.template("github", "en")
    assert "安裝 Argus" in ci_template.template("github", "zh_TW")
    assert "安装" in ci_template.template("github", "zh_CN") or "安裝" in ci_template.template("github", "zh_CN")


def test_the_scan_line_in_the_template_really_runs(tmp_path):
    """範本裡的檢測指令照樣在一個範例專案上執行:結束碼 0、報告寫在專案外面、專案沒有多出檔案。"""
    project = tmp_path / "proj"
    import shutil

    shutil.copytree(ROOT / "tests" / "fixtures" / "sample_project_v1", project)
    before = sorted(p.relative_to(project) for p in project.rglob("*"))
    out = tmp_path / "argus-reports"                          # 範本用的是專案旁邊的 ../argus-reports
    out.mkdir()
    job = yaml.safe_load(ci_template.template("gitlab", "en"))["argus"]
    scan = next(line for line in job["script"] if line.startswith("codereview scan"))
    args = scan.split()[1:]
    env = dict(os.environ, CODEREVIEW_HOME=str(tmp_path / "home"), CODEREVIEW_OFFLINE="1", PYTHONIOENCODING="utf-8",
               PYTHONPATH=str(ROOT / "src"))
    done = subprocess.run([sys.executable, "-m", "codereview.cli", *args], cwd=project, env=env, capture_output=True,
                          text=True, encoding="utf-8", timeout=300, check=False)
    assert done.returncode == 0, done.stderr[-1500:]
    assert (out / "argus.sarif").is_file() and "Argus scan summary" in (out / "argus.md").read_text(encoding="utf-8")
    assert sorted(p.relative_to(project) for p in project.rglob("*")) == before


def test_launch_page_offers_both_templates_and_backend_copies_them(store, tmp_path):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend.copyCiTemplate("gitlab")
    assert QGuiApplication.clipboard().text().startswith("# Argus") and "gitlab" in QGuiApplication.clipboard().text()
    backend.copyCiTemplate("anything else")
    assert "github/codeql-action" in QGuiApplication.clipboard().text()
    launch = (ROOT / "ui" / "CodeReviewContent" / "LaunchPage.qml").read_text(encoding="utf-8")
    assert 'Backend.copyCiTemplate("github")' in launch and 'Backend.copyCiTemplate("gitlab")' in launch
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function copyCiTemplate(kind)" in mock
