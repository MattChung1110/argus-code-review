"""教學頁(第 2 版):樣本專案 demo_shop、每一步的實際截圖、修改包的工作單。"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "ui" / "CodeReviewContent" / "images" / "tutorial"
PAGE = (ROOT / "ui" / "CodeReviewContent" / "TutorialPage.qml").read_text(encoding="utf-8")


def test_sample_archive_is_the_demo_fixture():
    from codereview import sample

    fixture = ROOT / "tests" / "fixtures" / "demo_shop"
    with zipfile.ZipFile(sample.ARCHIVE) as archive:
        names = {n.removeprefix("demo_shop/") for n in archive.namelist()}
        expected = {p.relative_to(fixture).as_posix() for p in fixture.rglob("*") if p.is_file() and "__pycache__" not in p.parts}
        assert names == expected
        for name in names:
            assert archive.read("demo_shop/" + name) == (fixture / name).read_bytes().replace(b"\r\n", b"\n"), name


def test_install_extracts_once_and_can_start_fresh(tmp_path):
    from codereview import sample

    path = sample.install(tmp_path)
    assert (path / "shop" / "api.py").is_file() and path.name == "demo_shop"
    (path / "shop" / "api.py").write_text("changed", encoding="utf-8")
    assert sample.install(tmp_path).joinpath("shop/api.py").read_text(encoding="utf-8") == "changed"   # 改到一半的留著
    assert "changed" not in sample.install(tmp_path, fresh=True).joinpath("shop/api.py").read_text(encoding="utf-8")


def test_open_sample_project_adds_it_and_goes_to_the_scan_desk(store):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.storage.db import data_dir

    backend = Backend(store)
    backend.openSampleProject()
    root = Path(backend._project_path)
    assert root == (data_dir() / "samples" / "demo_shop").resolve()
    assert backend.property("page") == "launch" and any(Path(p["root_path"]).resolve() == root for p in store.list_projects())
    assert "修改計畫" in backend.property("tutorialWorksheet")


def test_every_step_has_a_real_screenshot_in_three_languages():
    shots = re.findall(r'"shot": "([^"]*)"', PAGE)
    areas = re.findall(r'"area": \[([^\]]*)\]', PAGE)
    extra = re.findall(r'"areaEn": \[([^\]]*)\]', PAGE)                     # 英文介面位置不同的標註
    assert len(shots) == len(areas) == 26 and shots.count("") == 1          # 一步顯示工作單,其他都是截圖
    for lang in ("zh_TW", "zh_CN", "en"):
        for name in filter(None, shots):
            assert (SHOTS / lang / f"{name}.jpg").stat().st_size > 20_000, (lang, name)
        assert "| T001 |" in (SHOTS / lang / "worksheet.md").read_text(encoding="utf-8")
    for area in areas + extra:
        x, y, w, h = (float(v) for v in area.split(","))
        assert 0 <= x and 0 <= y and x + w <= 1.0001 and y + h <= 1.0001
    assert "Backend.openSampleProject()" in PAGE and "Backend.reduceMotion" in PAGE and "Backend.tutorialWorksheet" in PAGE


def test_the_fix_pack_part_explains_the_whole_loop():
    """修改包那幾步要講清楚:Argus 不改程式、兩個 md、分批、交給代理、開工確認、匯入核對、再檢測。"""
    for words in ("Argus 不改程式碼", "工作單", "回報範本", "每批最多 25 個", "Claude Code", "開工確認",
                  "匯入回報", "證據不足", "重新檢測", "修好"):
        assert words in PAGE, words
    manual = (ROOT / "docs" / "使用說明.md").read_text(encoding="utf-8")
    assert "第一次用:照教學走一遍樣本專案" in manual and "tools/make_tutorial_shots.py" in manual


def test_tutorial_covers_every_page_in_the_sidebar_and_tabs():
    """第 33 代:涵蓋完整。側邊欄與專案的每一個頁籤都有一步教到(「去這一頁」指到它)。"""
    from codereview.desktop.backend import PAGES

    pages = set(re.findall(r'"page": "([^"]+)"', PAGE))
    assert set(PAGES) - {"process", "tutorial"} <= pages
    chapters = re.findall(r'qsTr\("([^"]+)"\)', PAGE[PAGE.index("chapters:"):PAGE.index("readonly property var steps")])
    assert chapters[:3] == ["快速上手", "看懂結果", "交給 AI 代理修改"] and len(chapters) == 6
    for needed in (".argus.toml", "--gate", "HTML 報告", "SARIF", "專案管制表", "知識庫", "回報問題"):
        assert needed in PAGE, needed


def test_sidebar_follows_the_order_of_use():
    """側邊欄:所有專案 → 新增專案 → 專案管制表 → 專案清單;最下面 教學 → 知識庫 → 設定。"""
    bar = (ROOT / "ui" / "CodeReviewContent" / "Sidebar.qml").read_text(encoding="utf-8")
    order = [bar.index(f'qsTr("{name}")') for name in ("所有專案", "新增專案", "專案管制表", "教學", "知識庫", "設定")]
    assert order == sorted(order)


def test_sample_project_refuses_while_scanning_and_explains_unpack_errors(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview import sample
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    backend._worker = object()                                   # 檢測進行中
    backend.openSampleProject()
    assert "檢測進行中" in backend._notice and not backend._project_path
    backend._worker = None

    def broken(_folder, fresh=False):
        raise PermissionError("denied")

    monkeypatch.setattr(sample, "install", broken)
    backend.openSampleProject()
    assert "PermissionError" in backend._notice and not backend._project_path


def test_worksheet_falls_back_to_english_for_other_languages(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    monkeypatch.setattr(backend, "_ui_lang", lambda: "ja")
    assert backend._tutorial_worksheet() == (SHOTS / "en" / "worksheet.md").read_text(encoding="utf-8")
    monkeypatch.setattr("codereview.desktop.app.UI_DIR", Path("Z:/no/such/folder"))
    assert backend._tutorial_worksheet() == ""


def test_missing_qt_quick_3d_is_explained(monkeypatch):
    import builtins

    from codereview.desktop import app

    real = builtins.__import__

    def no_3d(name, *args, **kwargs):
        if name == "PySide6.QtQuick3D":
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_3d)
    assert app.qt_quick_3d_available() is False
    assert "pip install -r requirements.txt" in app.MISSING_3D


def test_highlight_boxes_come_from_the_real_positions_of_the_elements(store, monkeypatch):
    """第 34 代:標註框是拍截圖時從元件的實際位置算的(areas.json),每一步都有,三種語言各一份。"""
    import json

    keys = [k or s for s, k in re.findall(r'"shot": "([^"]+)"(?:, "key": "([^"]*)")?', PAGE)]
    for lang in ("zh_TW", "zh_CN", "en"):
        areas = json.loads((SHOTS / lang / "areas.json").read_text(encoding="utf-8"))
        assert set(keys) <= set(areas), (lang, set(keys) - set(areas))
        for key, (x, y, w, h) in areas.items():
            assert 0 <= x and 0 <= y and w > 0.01 and h > 0.01 and x + w <= 1.0001 and y + h <= 1.0001, (lang, key)
    english = json.loads((SHOTS / "en" / "areas.json").read_text(encoding="utf-8"))
    chinese = json.loads((SHOTS / "zh_TW" / "areas.json").read_text(encoding="utf-8"))
    assert english["02-launch#cli"][0] > chinese["02-launch#cli"][0]      # 英文的字比較長,按鈕在比較右邊,框也跟著

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend

    backend = Backend(store)
    monkeypatch.setattr(backend, "_ui_lang", lambda: "ko")
    assert backend._tutorial_areas() == english                          # 其他語言用英文的截圖與框
    monkeypatch.setattr("codereview.desktop.app.UI_DIR", Path("Z:/no/such/folder"))
    assert backend._tutorial_areas() == {}
    assert "Backend.tutorialAreas[current.key || current.shot]" in PAGE


def test_english_worksheet_is_the_english_fix_pack():
    """第 37 代 R9-1:英文的工作單是英文介面真的匯出的(fixpack_en),不能是中文的工作單。"""
    sheet = (SHOTS / "en" / "worksheet.md").read_text(encoding="utf-8")
    assert sheet.startswith(r"# Fix plan: demo\_shop") and "## Start check" in sheet and "| T001 |" in sheet
    assert not re.findall("[\u3040-\u30ff\u3400-\u9fff]", sheet)                # 沒有中文、日文假名
    assert "\r" not in (SHOTS / "en" / "worksheet.md").read_bytes().decode("utf-8")
    assert (SHOTS / "zh_TW" / "worksheet.md").read_text(encoding="utf-8").startswith("# 修改計畫")


def test_every_image_the_tutorial_shows_exists_in_english_and_traditional_chinese():
    """教學頁引用的每一張截圖(含同一張圖的不同標註)在 en 與 zh_TW 都有,標註框也都有。"""
    import json

    names = set(filter(None, re.findall(r'"shot": "([^"]*)"', PAGE)))
    assert len(names) == 23
    for lang in ("en", "zh_TW"):
        areas = json.loads((SHOTS / lang / "areas.json").read_text(encoding="utf-8"))
        for name in names:
            image = SHOTS / lang / f"{name}.jpg"
            assert image.is_file() and 20_000 < image.stat().st_size < 400_000, (lang, name)
            assert image.read_bytes()[:2] == b"\xff\xd8", (lang, name)             # 真的是 JPEG
            assert name in areas, (lang, name)
