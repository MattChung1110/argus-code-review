"""第 37 代 R6-1:英文走查找到的兩個畫面問題。

1. 歷史頁:「每一次檢測」卡片的說明在英文太長,跑出卡片、壓到標題;頁首「scanned 1 times」單複數錯。
2. 設定 → 版本紀錄:英文介面整頁是中文;副標題太長,往左壓到「Release notes」標題與設定選單。

說明放不下時改排在標題下面(Card.qml);版本紀錄的英文在 release_notes.EN,跟著程式一起打包。
版面測試在另一個行程用離螢幕畫面載入真的介面,1280 寬,比較標題、說明與卡片的位置。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from codereview import release_notes

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
I18N = ROOT / "ui" / "i18n"
CJK = re.compile(r"[　-〿㐀-鿿＀-￯]")


# ---------------------------------------------------------------- 版本紀錄的語言
def test_every_build_has_english_notes_with_the_same_number_of_items():
    assert sorted(release_notes.EN) == [b["build"] for b in release_notes.BUILDS]
    for build in release_notes.BUILDS:
        title, items = release_notes.EN[build["build"]]
        assert title and len(items) == len(build["items"]), build["build"]


def test_english_release_notes_contain_no_chinese():
    rows = release_notes.notes(english=True)
    assert [r["build"] for r in rows] == [b["build"] for b in reversed(release_notes.BUILDS)]     # 新的在前面
    for row in rows:
        for text in (row["title"], *row["items"]):
            assert not CJK.search(text), text


def test_chinese_release_notes_are_unchanged():
    rows = release_notes.notes()
    assert rows == list(reversed(release_notes.BUILDS))
    assert next(b for b in release_notes.BUILDS if b["build"] == 21)["title"] == "安裝版修正"   # 原文沒有被英文蓋掉


def _backend(tmp_path, language):
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store

    tmp_path.mkdir(parents=True, exist_ok=True)
    store = Store(f"sqlite:///{(tmp_path / 'db.sqlite').as_posix()}")
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.setLanguage(language)
    return backend


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_backend_release_notes_follow_the_interface_language(qt_app, tmp_path):
    english = _backend(tmp_path / "en", "en")._release_notes()
    assert english[0]["title"] == release_notes.EN[release_notes.CURRENT["build"]][0]
    assert not any(CJK.search(t) for row in english for t in (row["title"], *row["items"]))
    assert not any(CJK.search(t) for row in _backend(tmp_path / "de", "de")._release_notes() for t in row["items"])
    taiwan = _backend(tmp_path / "tw", "zh_TW")._release_notes()
    assert taiwan == list(reversed(release_notes.BUILDS))
    simplified = _backend(tmp_path / "cn", "zh_CN")._release_notes()
    assert next(r for r in simplified if r["build"] == 21)["title"] == "安装版修正"   # 简体中文整句轉換


def test_backend_release_notes_are_not_a_constant_property():
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    assert 'releaseNotes = Property("QVariantList", lambda s: s._release_notes(), notify=changed)' in source


def test_release_notes_are_packaged():
    """英文版本紀錄寫在 codereview.release_notes 裡:打包時收進所有 codereview 的子模組。"""
    spec = (ROOT / "packaging" / "argus.spec").read_text(encoding="utf-8")
    assert 'hiddenimports = collect_submodules("codereview")' in spec
    assert (ROOT / "src" / "codereview" / "release_notes.py").is_file()
    assert "EN = {" in (ROOT / "src" / "codereview" / "release_notes.py").read_text(encoding="utf-8")
    # 版本紀錄不讀任何資料檔(docs/releases 只是 GitHub 發行頁用的說明,不在程式裡)
    assert "open(" not in (ROOT / "src" / "codereview" / "release_notes.py").read_text(encoding="utf-8")


# ---------------------------------------------------------------- 單複數
def test_plural_texts_have_singular_and_plural_translations():
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert english["這個專案檢測過 1 次"] == "This project has been scanned once"
    assert english["這個專案檢測過 %1 次"].replace("%1", "2") == "This project has been scanned 2 times"
    assert english["這個專案匯出過 1 次修改包"] == "1 fix pack exported for this project"
    assert english["這個專案匯出過 %1 次修改包"].replace("%1", "2") == "2 fix packs exported for this project"
    assert "pressed once" in english["這個專案按過 1 次開始檢測(成功、失敗、取消、中斷都有記錄)"]
    for code in ("ja", "ko", "es", "fr", "de", "pt_BR"):
        own = json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))
        for key in ("這個專案檢測過 1 次", "這個專案按過 1 次開始檢測(成功、失敗、取消、中斷都有記錄)", "這個專案匯出過 1 次修改包"):
            assert own.get(key), (code, key)
    qml = (UI / "HistoryPage.qml").read_text(encoding="utf-8")
    assert 'Backend.history.length === 1 ? qsTr("這個專案檢測過 1 次")' in qml
    assert 'Backend.fixBatches.length === 1 ? qsTr("這個專案匯出過 1 次修改包")' in qml


# ---------------------------------------------------------------- 真的畫出來:1280 寬,英文與繁體中文
SCRIPT = textwrap.dedent('''
    import json, os, shutil, sys, tempfile, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication, QObject, QPointF
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtWidgets import QApplication
    app = QApplication([])
    from codereview.desktop import app as desktop_app
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store
    language, source, shots = sys.argv[1], sys.argv[2], sys.argv[3]
    home = Path(os.environ["CODEREVIEW_HOME"]) / "work"
    home.mkdir(parents=True, exist_ok=True)
    store = Store(f"sqlite:///{(home / 'db.sqlite').as_posix()}")
    backend = Backend(store, settings=Settings(home / "settings.json"))
    backend.setLanguage(language)
    project = home / "project"
    shutil.copytree(source, project)
    engine = desktop_app.create_engine(backend)
    window = engine.rootObjects()[0]
    window.setWidth(1280); window.setHeight(800)
    window.show()

    def pump(seconds=0.4):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            backend.wait_for_scan(5)
            QCoreApplication.processEvents(); time.sleep(0.003)

    def scan():
        before = len(backend.property("history") or [])
        backend.startScan()
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline and not (backend.property("state") == "results"
                                                   and len(backend.property("history") or []) > before):
            pump(0.1)

    def item(name):
        return next(o for o in window.findChildren(QQuickItem) if o.objectName() == name and o.isVisible())

    def child(parent, name):
        return next(o for o in parent.findChildren(QQuickItem) if o.objectName() == name)

    def rect(it):
        p = it.mapToScene(QPointF(0, 0))
        return [round(p.x(), 1), round(p.y(), 1), round(it.width(), 1), round(it.height(), 1)]

    out = {"titles": []}
    backend.setProjectPath(str(project))
    backend.setScanMode("quick")
    pump(1.0)
    backend.setPage("history")
    for _ in range(2):
        scan()
        backend.setPage("history"); pump(1.2)
        out["titles"].append(item("historyTitle").property("text"))
    card = item("historyScansCard")
    out["scansCard"] = rect(card)
    out["scansHeading"] = rect(child(card, "cardHeading"))
    out["scansNote"] = rect(child(card, "cardNote"))
    out["historyTitle"] = rect(item("historyTitle"))
    out["modeSwitch"] = rect(item("historyModeSwitch"))
    if shots:
        window.grabWindow().save(str(Path(shots) / f"history-{language}.png"))
    backend.setPage("settings"); pump(1.0)
    settings_page = next(o for o in window.findChildren(QQuickItem)
                         if "SettingsPage" in o.metaObject().className() and o.metaObject().indexOfProperty("section") >= 0)
    settings_page.setProperty("section", "releases"); pump(1.5)
    card = item("releaseCard")
    out["releaseCard"] = rect(card)
    out["releaseHeading"] = rect(child(card, "cardHeading"))
    out["releaseNote"] = rect(child(card, "cardNote"))
    def texts(it):          # Repeater 產生的列只掛在 childItems 底下(不是 QObject 的子物件)
        if it.metaObject().indexOfProperty("text") >= 0:
            yield str(it.property("text") or "")
        for sub in it.childItems():
            yield from texts(sub)
    out["releaseText"] = "\\n".join(texts(card))
    if shots:
        window.grabWindow().save(str(Path(shots) / f"releases-{language}.png"))
    print("RESULT " + json.dumps(out, ensure_ascii=False))
    sys.stdout.flush()
    os._exit(0)
''')


def render(language: str, tmp_path: Path, shots: str = "") -> dict:
    from factories import FIXTURES

    env = {**os.environ, "CODEREVIEW_HOME": str(tmp_path / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(ROOT / "src"), "PYTHONIOENCODING": "utf-8"}
    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    if sys.platform == "win32" and fonts.is_dir():
        env["QT_QPA_FONTDIR"] = str(fonts)          # 離螢幕畫面也用真的字型量字寬(不然每個字都是方塊)
    done = subprocess.run([sys.executable, "-c", SCRIPT, language, str(FIXTURES / "sample_project_v1"), shots], env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, check=False)
    line = next((x for x in done.stdout.splitlines() if x.startswith("RESULT ")), None)
    assert line, done.stdout[-2000:] + done.stderr[-3000:]
    return json.loads(line[len("RESULT "):])


def _inside(inner, outer):
    return inner[0] >= outer[0] - 0.5 and inner[0] + inner[2] <= outer[0] + outer[2] + 0.5 \
        and inner[1] >= outer[1] - 0.5 and inner[1] + inner[3] <= outer[1] + outer[3] + 0.5


def _overlap(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


@pytest.mark.parametrize("language", ["en", "zh_TW"])
def test_history_and_release_headers_do_not_overlap_at_1280(language, tmp_path):
    shots = os.environ.get("ARGUS_R6_SHOTS", "")
    result = render(language, tmp_path, shots)
    if language == "en":
        assert result["titles"] == ["This project has been scanned once", "This project has been scanned 2 times"]
    else:
        assert result["titles"] == ["這個專案檢測過 1 次", "這個專案檢測過 2 次"]
    for card, heading, note in (("scansCard", "scansHeading", "scansNote"), ("releaseCard", "releaseHeading", "releaseNote")):
        assert _inside(result[note], result[card]), (card, result[note], result[card])
        assert not _overlap(result[note], result[heading]), (card, result[note], result[heading])
    assert not _overlap(result["historyTitle"], result["modeSwitch"])
    if language == "en":
        assert not CJK.search(result["releaseText"]), result["releaseText"][:400]
        assert release_notes.EN[release_notes.CURRENT["build"]][0] in result["releaseText"]
    else:
        assert release_notes.CURRENT["title"] in result["releaseText"]
