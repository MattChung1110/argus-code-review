"""第 54 輪(BL-20):打包版的冒煙測試。Argus.exe --argus-smoke 報告檔:在暫存資料夾裡檢測一個小專案、
載入整個介面並切過每一頁,寫出報告;打包腳本壓 zip 之前會先跑一次。"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_smoke_mode_from_source(tmp_path):
    """從原始碼跑同一個入口(另一個行程:同一個行程建第二個 QML 引擎會弄壞其他測試)。"""
    report_path = tmp_path / "report.json"
    code = ("import sys; sys.argv = ['argus', '--argus-smoke', sys.argv[1]]; "
            "from codereview.desktop.app import main; main()")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=str(ROOT / "src"))
    done = subprocess.run([sys.executable, "-c", code, str(report_path)], env=env, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=300, check=False)
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert done.returncode == 0 and report["ok"], (report, done.stderr[-1500:])
    assert all(report["checks"].values()) and report["warnings"] == []
    assert {"SEC001", "B608"} <= set(report["rules"]) and report["tools"]["ruff"] == "ran"
    assert "project-settings" in report["pages"] and "process" not in report["pages"]
    # 第 36 代 R9-1:修改包(繁中與英文)、匯入回報、HTML 報告、CSV
    assert {"fixPackExport", "reportImport", "htmlReport", "csvExport"} <= set(report["checks"])
    # 第 38 代 R9-1:四種語言、XLSX/PDF/JSON/SARIF、知識庫、離線的更新檢查、實測、歷史比較;
    # 3D 視圖在 Windows 由另一個行程畫(offscreen 只有軟體繪圖),沒有螢幕的 Linux 略過
    assert {"languageDe", "languageJa", "languageZhCN", "languageEn", "xlsxExport", "pdfExport", "jsonExport",
            "sarifExport", "knowledgeBase", "updateOffline", "runtimeScan", "historyCompare"} <= set(report["checks"])
    if sys.platform == "win32":
        assert {"view3dMesh", "view3dArchitecture", "view3dDataflow", "view3dDatabase"} <= set(report["checks"])


def test_smoke_report_when_something_breaks(tmp_path, monkeypatch):
    """出錯時也要寫報告(寫明錯誤),結束碼不是 0;暫存資料夾要清掉。"""
    from codereview.desktop import smoke

    made = []
    original = smoke.tempfile.mkdtemp
    monkeypatch.setattr(smoke.tempfile, "mkdtemp", lambda prefix: made.append(original(prefix=prefix)) or made[-1])
    monkeypatch.setattr(smoke, "_exercise", lambda project: (_ for _ in ()).throw(RuntimeError("介面壞了")))
    for name in ("CODEREVIEW_HOME", "CODEREVIEW_OFFLINE", "CODEREVIEW_NO_TOUR", "QT_QPA_PLATFORM"):
        monkeypatch.setenv(name, os.environ.get(name, ""))
    report_path = tmp_path / "report.json"
    assert smoke.run(str(report_path)) == 1
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["ok"] is False and report["error"] == "RuntimeError: 介面壞了"
    assert made and not Path(made[0]).exists()


def test_build_runs_smoke_before_zipping(monkeypatch):
    build = (ROOT / "packaging" / "build.py").read_text(encoding="utf-8")
    assert build.index("smoke.smoke(") < build.index("zipfile.ZipFile(")
    monkeypatch.syspath_prepend(str(ROOT / "packaging"))       # 測試結束自動還原
    import smoke as runner

    exe = runner.latest_exe()
    assert exe is None or exe.name == "Argus.exe"


@pytest.mark.skipif(os.environ.get("ARGUS_SMOKE_PACKAGED") != "1", reason="打包版的冒煙測試要幾十秒;設 ARGUS_SMOKE_PACKAGED=1 才跑")
def test_packaged_exe_passes_smoke(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "packaging"))       # 測試結束自動還原
    import smoke as runner

    exe = runner.latest_exe()
    if exe is None:
        pytest.skip("還沒有打包")
    report = runner.smoke(exe)
    assert report["ok"] and report["exitCode"] == 0, report
