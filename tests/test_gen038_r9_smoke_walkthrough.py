"""第 38 代 R9-1:打包版的冒煙測試涵蓋使用者實際走過的地方:四種語言、XLSX/PDF/JSON/SARIF、歷史比較、知識庫、
實測、網路不通時的更新檢查,以及四種 3D 視圖(在 test_evolve_run054.py 從原始碼跑整個冒煙測試)。
這裡在同一個行程、不載入介面跑不用畫面的那幾項,並確認每一項真的抓得到打包版會少的東西;另外檢查打包規格帶上了它們要的檔案。"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from codereview.desktop import smoke

ROOT = Path(__file__).resolve().parents[1]
WALK_CHECKS = ("languageDe", "languageJa", "languageZhCN", "languageEn", "xlsxExport", "pdfExport", "jsonExport",
               "sarifExport", "knowledgeBase", "updateOffline", "runtimeScan", "historyCompare")
VIEW_CHECKS = ("view3dMesh", "view3dArchitecture", "view3dDataflow", "view3dDatabase")


@pytest.fixture
def opened(tmp_path, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.app import UI_DIR
    from codereview.desktop.backend import Backend
    from codereview.desktop.i18n import Translations
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "demo"
    smoke._write_sample(project)
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend._i18n = Translations(UI_DIR)            # 沒有 QML 引擎:翻譯器自己裝(create_engine 會做的事)
    backend.openProject(str(project))
    yield backend, store, project, tmp_path / "exports"
    backend._i18n.apply("zh_TW")                    # 拿掉翻譯器,不影響其他測試


def test_walkthrough_checks_pass_from_source(opened):
    backend, store, project, out = opened
    checks, notes, timings = smoke.walkthrough_checks(backend, store, project, out)
    assert checks == dict.fromkeys(WALK_CHECKS, True), notes
    assert [t.split()[0] for t in timings] == ["languages", "exports", "knowledge", "update", "runtime", "history"]
    names = {p.name for p in out.iterdir()}
    assert {"demo_scan.xlsx", "demo_scan.pdf", "demo_scan.json", "demo_scan.sarif"} <= names
    assert backend._settings.values.get("language", "auto") == "auto"       # 跑完換回原本的語言
    assert os.environ.get("CODEREVIEW_OFFLINE") == "1"                      # 更新檢查暫時拿掉離線設定,要放回去
    assert (project / "shop" / "schema.sql").is_file()                      # 第二次檢測前的改動(資料庫 3D 要有資料表)


def test_language_check_catches_a_missing_backend_table(opened, monkeypatch):
    """打包版少了 ui/i18n/backend_en.json(0.2.0 就是這樣):英文的固定標籤留中文,英文那一項要失敗。"""
    from codereview.desktop import i18n

    backend = opened[0]
    monkeypatch.setitem(i18n._TABLES, "en", {})
    checks, notes = smoke.language_checks(backend)
    assert checks["languageEn"] is False and checks["languageDe"] is True
    assert any("label='誤報'" in n for n in notes)


def test_language_check_catches_a_missing_qm(opened, monkeypatch):
    backend = opened[0]
    monkeypatch.setattr(backend._i18n, "folder", opened[3] / "no-such-folder")
    checks, notes = smoke.language_checks(backend)
    assert not any(checks.values()) and any("qm=no" in n for n in notes)


def test_runtime_check_catches_a_missing_harness(tmp_path, store, monkeypatch):
    """打包版的 harness.py 只在程式庫壓縮檔裡、不在磁碟上時,每一組資料都「行程當掉」:實測那一項要失敗。"""
    from codereview.trial import runner

    monkeypatch.setattr(runner, "HARNESS", tmp_path / "missing" / "harness.py")
    checks, notes = smoke.runtime_checks(store, tmp_path / "rt")
    assert checks == {"runtimeScan": False}
    assert any("crash" in n for n in notes), notes


def test_runtime_check_does_not_depend_on_free_memory(tmp_path, store, monkeypatch):
    """這台電腦當下的可用記憶體偏低時,實測會先不執行:冒煙測試暫時把保留值調成 0,跑完放回去。"""
    monkeypatch.setenv("CODEREVIEW_MEMORY_RESERVE_MB", "999999")
    checks, notes = smoke.runtime_checks(store, tmp_path / "rt")
    assert checks == {"runtimeScan": True}, notes
    assert os.environ["CODEREVIEW_MEMORY_RESERVE_MB"] == "999999"


def test_update_check_offline_and_without_network(opened, monkeypatch):
    import socket

    backend = opened[0]
    connect, lookup = socket.socket.connect, socket.getaddrinfo
    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)
    checks, notes = smoke.update_checks(backend)
    assert checks == {"updateOffline": True}, notes
    assert "CODEREVIEW_OFFLINE" not in os.environ                        # 本來沒有就不要留下
    assert (socket.socket.connect, socket.getaddrinfo) == (connect, lookup)   # 擋網路的替身要拿掉


def test_a_failing_export_is_reported_not_raised(opened, monkeypatch):
    backend, _store, _project, out = opened
    monkeypatch.setattr(backend, "write_export", lambda kind, target: False)
    checks, notes = smoke.export_checks(backend, out)
    assert checks == {"xlsxExport": False, "pdfExport": False, "jsonExport": False, "sarifExport": True}
    assert any("write_export(pdf) returned False" in n for n in notes)


def test_smoke_runs_3d_where_it_can_be_drawn():
    """offscreen 只有軟體繪圖(畫不了 3D):Windows 在另一個行程用看不見的一般視窗畫,
    Argus.exe 被當成 python 呼叫(-c);子行程的視窗透明、不在工作列、不接收輸入。"""
    source = Path(smoke.__file__).read_text(encoding="utf-8")
    body = source[source.index("def _exercise("):]
    assert body.index("renders_3d(window)") < body.index("view3d_in_child(project)")
    child = source[source.index("def child_3d("):source.index("def view3d_in_child(")]
    for flag in ("Tool", "WindowTransparentForInput", "WindowDoesNotAcceptFocus"):
        assert f"Qt.WindowType.{flag}" in child
    assert "setOpacity(0.0)" in child
    runner = source[source.index("def view3d_in_child("):source.index("def walkthrough_checks(")]
    assert '[sys.executable, "-c", code' in runner and 'env.pop("QT_QPA_PLATFORM"' in runner
    for name in VIEW_CHECKS:
        assert f'"{name}"' in source


def test_spec_packs_what_the_new_checks_need():
    """打包規格:翻譯檔(.qm)與 backend_<代碼>.json、實測的 harness.py、知識庫、報告範本、OpenCC、Quick 3D。"""
    spec = (ROOT / "packaging" / "argus.spec").read_text(encoding="utf-8")
    namespace: dict = {}
    exec(compile(spec[spec.index("def ui_files"):spec.index("def find_ruff")], "argus.spec", "exec"),  # noqa: S102
         {"Path": Path, "UI": ROOT / "ui"}, namespace)
    packed = {Path(source).relative_to(ROOT / "ui").as_posix() for source, _target in namespace["ui_files"]()}
    for code in ("de", "ja", "zh_CN", "en"):
        assert f"i18n/argus_{code}.qm" in packed
    assert {"i18n/backend_en.json", "i18n/backend_de.json", "i18n/backend_ja.json"} <= packed
    assert not any(re.fullmatch(r"i18n/[a-z]{2}(_[A-Z]{2})?\.json|i18n/.*\.ts", p) for p in packed)   # 翻譯的原始檔不帶
    assert any(p.startswith("CodeReviewContent/shaders/") for p in packed)
    assert any(p.startswith("CodeReview/fonts/") for p in packed)
    for needed in ('"src/codereview/trial/harness.py"), "codereview/trial"', '"src/codereview/knowledge/methods.json"',
                   '"src/codereview/reports/templates"', 'collect_data_files("opencc")', '"PySide6.QtQuick3D"',
                   '"openpyxl"'):
        assert needed in spec, needed
