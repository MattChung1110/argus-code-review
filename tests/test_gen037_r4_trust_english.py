"""第 37 代 R4-1:可信度頁的英文與「每種檢測方式抓得到什麼」的標題不重疊。

- 英文介面:檢測方式的欄位標題(快速/實測/標準/深度/完整)、「這次跑的是」用和其他頁一樣的英文名稱;
  健康分數的算法、自我檢查的樣本、最可能藏著問題的理由、環境的差異、工具版本、稽核紀錄、這次改的行都是英文。
- 繁體中文的內容一個字都不變。
- 兩行的標題不會疊到下面的「抓不到」;英文的「Cannot catch:」後面有空格。
- 背景計算(第 36 代)照舊:trustPanels 仍是 loading → 算好。

QML 的測試在另一個行程裡跑(同一個行程建立第二個 QML 引擎會弄壞主畫面的測試,見 tests/test_brand_mark.py)。
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[぀-ヿ㐀-鿿]")

APP = '''import subprocess


def run(cmd):
    return subprocess.call(cmd, shell=True)


def load(name):
    return eval(name)
'''


@pytest.fixture
def opened(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    root = tmp_path / "proj"
    root.mkdir()
    (root / "app.py").write_text(APP, encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    # 和程式一樣:換語言時裝上那個語言的翻譯檔(最後裝的優先,別的測試留下的翻譯檔不會蓋過它)
    from codereview.desktop.app import UI_DIR
    from codereview.desktop.i18n import Translations

    backend._i18n = Translations(UI_DIR)
    backend.openProject(str(root))
    yield backend
    backend._i18n.apply("zh_TW")


def _wait(backend) -> dict:
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + 20
    panels = backend.property("trustPanels")
    while panels.get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
        panels = backend.property("trustPanels")
    assert panels.get("loading") is False
    return panels


def _strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from _strings(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _strings(item)


def test_english_trust_panels_have_no_chinese(opened):
    backend = opened
    backend.setLanguage("en")
    panels = _wait(backend)
    # 稽核紀錄的 detail 是存起來的原始紀錄(畫面不顯示,顯示的是 detailText)
    shown = {**panels, "audit": [{k: v for k, v in row.items() if k != "detail"} for row in panels["audit"]]}
    leftovers = [text for text in _strings(shown) if CJK.search(text)]
    assert leftovers == []
    modes = panels["modeCoverage"]
    assert [m["label"] for m in modes["modes"]] == ["Quick", "Runtime", "Standard", "Deep", "Full"]
    assert modes["modeLabel"] == "Quick"
    assert panels["audit"] and panels["audit"][0]["actionLabel"] == "Scan finished"
    assert "Mode: Quick" in panels["audit"][0]["detailText"]


def test_english_trust_page_texts_outside_the_panels(opened):
    backend = opened
    backend.setLanguage("en")
    formula = backend.property("scoreBreakdown")["formula"]
    assert formula.startswith("(100 × 12.5 ÷ (12.5 + weighted findings") and not CJK.search(formula)
    items = backend.property("selfCheck")["items"]
    assert items and not any(CJK.search(item["name"]) for item in items)
    assert not any(CJK.search(row["reasonText"]) for row in backend.property("riskMap"))
    assert not any(CJK.search(str(row["version"])) for row in backend.property("provenance")["toolList"])
    assert not any(CJK.search(note) for note in backend.property("provenanceDiff"))


def test_traditional_chinese_is_unchanged(opened):
    from codereview.desktop.backend import _audit_text
    from codereview.findings import scoring
    from codereview.scan import MODE_LABELS
    from codereview.storage.db import AUDIT_ACTIONS

    backend = opened
    backend.setLanguage("zh_TW")
    panels = _wait(backend)
    modes = panels["modeCoverage"]
    assert [m["label"] for m in modes["modes"]] == ["快速", "實測", "標準", "深度", "完整"]
    assert modes["modeLabel"] == MODE_LABELS["quick"] == "快速"
    assert scoring.FORMULA == (
        "(100 × 12.5 ÷ (12.5 + 加權問題數 ÷ 千行數)) × (1 − 架構折扣 ÷ 100)。"
        "架構折扣 = 循環依賴(每組 2,最多 10)+ 過於複雜的函式(每個 0.5,最多 10)。"
        "加權:嚴重 10、高 5、中 2、低 0.5。只計入已驗證、信心足夠、沒有被標記的問題。"
        "每千行加權 12.5 分時是 50 分;問題再多分數會繼續往下,但不會卡在 0 分。")
    assert backend.property("scoreBreakdown")["formula"] == scoring.FORMULA
    first = panels["audit"][0]
    assert first["actionLabel"] == AUDIT_ACTIONS["scan"]
    assert first["detailText"] == _audit_text(first["detail"])
    assert _audit_text({"mode": "quick", "selfCheck": True, "masked": {}}) == "模式:快速;自我檢查通過:是;遮掉的資料:無"
    items = backend.property("selfCheck")["items"]
    assert items[0]["name"] == "資料流:外部輸入組進 SQL"


def test_changed_lines_note_in_both_languages():
    from codereview.desktop.backend import _lines_note

    lines = {"known": True, "dynamic": True, "changed": 10, "exercised": 4,
             "blind": [{"path": "a.py", "lines": "3、7-9"}]}
    assert _lines_note(lines, False) == ("這次改了 10 行 Python 程式。行為比對用模擬資料實際執行到其中 4 行;"
                                         "另外 6 行沒有被執行到,只經過規則的檢查:a.py 第 3、7-9 行。")
    english = _lines_note(lines, True, "en")
    assert english == ("10 lines of Python changed this time. The behaviour check actually ran 4 of them with mock data; "
                       "the other 6 lines never ran and were only checked by the rules and AI: a.py lines 3, 7-9.")
    static = _lines_note({**lines, "dynamic": False}, False, "en")
    assert static.startswith("10 lines of Python changed this time. No behaviour check ran") and not CJK.search(static)


def test_label_strings_take_their_value_as_a_placeholder():
    """「抓不到:」這類標籤改成「抓不到:%1」:英文的冒號後面有空格(不是直接接上去)。"""
    page = (ROOT / "ui" / "CodeReviewContent" / "TrustPage.qml").read_text(encoding="utf-8")
    english = json.loads((ROOT / "ui" / "i18n" / "en.json").read_text(encoding="utf-8"))
    for key in ("抓不到:%1", "做不到:%1", "沒有涵蓋:%1", "看不到:%1", "已停用:%1", "和上次不同:%1", "缺少套件:%1",
                "程式裡的註解略過了 %1 個問題:%2", "%1:%2"):
        assert f'qsTr("{key}")' in page
        assert re.search(r"[:：] ?%\d$", english[key]) and ": %" in english[key], key
    assert english["抓不到:%1"] == "Cannot catch: %1"
    assert 'qsTr("抓不到:") +' not in page
    for code in ("de", "es", "fr", "ja", "ko", "pt_BR"):
        table = json.loads((ROOT / "ui" / "i18n" / f"{code}.json").read_text(encoding="utf-8"))
        assert "抓不到:%1" in table and "%1:%2" in table, code


LAYOUT = textwrap.dedent('''
    import os, sys
    from pathlib import Path
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QT_QUICK_CONTROLS_STYLE"] = "Basic"
    from PySide6.QtCore import QMetaObject, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickWindow

    ROOT, WIDTH = Path(sys.argv[1]), int(sys.argv[2])
    app = QGuiApplication(sys.argv[:1])
    engine = QQmlEngine()
    for path in (ROOT / "ui", ROOT / "ui" / "mock"):
        engine.addImportPath(str(path))
    alive = []

    def load(source=None, file=None):
        component = QQmlComponent(engine)
        if source is not None:
            component.setData(source, QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / "Inline.qml")))
        else:
            component.loadUrl(QUrl.fromLocalFile(str(ROOT / "ui" / "CodeReviewContent" / file)))
        item = component.create()
        assert item is not None, component.errors()
        alive.append(component)
        return item

    def walk(item):
        yield item
        for child in item.childItems():
            yield from walk(child)

    helper = load(source="""import QtQuick
    import CodeReviewBackend
    QtObject {
        // 英文的長標題(換成兩三行)與長的結果文字
        function fill() {
            var long = "External input reaching dangerous operations (including through other functions and object "
                     + "attributes, queues, callbacks and dynamically built names that only exist at run time)"
            var rows = [
                {"name": long, "since": 0, "did": true, "caught": 2, "text": "Found 2", "miss": "Calls decided at run time are not traced."},
                {"name": "Hard-coded passwords and keys", "since": 0, "did": true, "caught": 0, "text": "Done, nothing found",
                 "miss": "Passwords without a recognisable format are not found."},
                {"name": long + " " + long, "since": 2, "did": false, "caught": 0,
                 "text": "This scan mode does not include this, and the explanation is long enough to wrap twice",
                 "miss": "This is AI judgement, not a rule."}]
            var modes = [{"key": "quick", "label": "Quick"}, {"key": "dynamic", "label": "Runtime"},
                         {"key": "standard", "label": "Standard"}, {"key": "deep", "label": "Deep"}, {"key": "full", "label": "Full"}]
            var panels = {}
            for (var k in Backend.trustPanels) panels[k] = Backend.trustPanels[k]
            panels.modeCoverage = {"mode": "quick", "level": 0, "modeLabel": "Quick", "rows": rows, "modes": modes}
            Backend.trustPanels = panels
        }
    }
    """.encode("utf-8"))
    QMetaObject.invokeMethod(helper, "fill")
    window = QQuickWindow()
    window.resize(WIDTH, 900)
    page = load(file="TrustPage.qml")
    page.setParentItem(window.contentItem())
    page.setWidth(WIDTH)
    page.setHeight(900)
    window.show()
    for _ in range(40):
        app.processEvents()
    names = [i for i in walk(page) if i.objectName() == "modeRowName"]
    out = []
    for name in names:
        row = name.parentItem()
        miss = next(c for c in row.childItems() if c.objectName() == "modeRowMiss")
        out.append({"name_bottom": name.y() + name.height(), "miss_top": miss.y(), "miss_bottom": miss.y() + miss.height(),
                    "row_height": row.height(), "name_lines": name.property("lineCount")})
    print("ROWS", __import__("json").dumps(out))
''')


@pytest.mark.parametrize("width", [1000, 1440])
def test_two_line_titles_do_not_overlap_the_line_below(width):
    done = subprocess.run([sys.executable, "-c", LAYOUT, str(ROOT), str(width)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=180, check=False)
    assert done.returncode == 0, done.stderr[-3000:]
    rows = json.loads(done.stdout.split("ROWS", 1)[1])
    assert len(rows) == 3
    assert rows[0]["name_lines"] >= 2 and rows[2]["name_lines"] >= 3      # 真的換行了,才驗得出不重疊
    for row in rows:
        assert row["name_bottom"] <= row["miss_top"], row
        assert row["miss_bottom"] <= row["row_height"], row
