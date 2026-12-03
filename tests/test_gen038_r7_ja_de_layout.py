"""第 38 代 R7-1:日文、德文(與法文、西班牙文)介面的標題、殘留中文與裁切。

- 問題清單的標題和右邊詳細內容的標題走同一條 finding_title:在設定裡換成日文、德文…之後,清單不能留中文
  (以前 setLanguage 把介面代碼 ja、de 直接給清單,finding_title 不認得就照原文)。
- 總覽的總評與門檻原因是英文(後備)時,裡面的固定標籤(「AI 審查」)也是英文;兩句的樣板不會被切開。
- 1280 寬的日文、德文:頁籤放不下就收進「更多」,不會跑出視窗;問題頁、檢查項目頁的按鈕與選單的字不會超出元件。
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

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
HAN = re.compile(r"[\u4e00-\u9fff]")


# ---------------------------------------------------------------- 句子(不用開介面)
def test_fallback_english_uses_english_labels_not_the_installed_translation():
    from codereview.desktop import sentences

    reason = "上次有執行、這次沒有執行的檢查:AI 審查。這些檢查原本抓得到的新問題,這次不會被發現。"
    english = sentences.finding_text(reason, "en")
    assert "AI review" in english and not HAN.search(english), english
    assert sentences.name_text("AI 審查", "en") == "AI review"
    # 一串名稱:認得的換成英文,工具的名字照原樣
    mixed = sentences.finding_text("上次有執行、這次沒有執行的檢查:AI 審查、Bandit。這些檢查原本抓得到的新問題,這次不會被發現。", "en")
    assert "AI review, Bandit" in mixed and not HAN.search(mixed), mixed


def test_summary_keeps_two_sentence_templates_together():
    from codereview.desktop.sentences import by_sentence

    summary = ("健康分數 14.3 分,共有 28 個待處理的問題(嚴重 4、高 2、中 8、低 14)。有 4 個嚴重問題。"
               "上次有執行、這次沒有執行的檢查:AI 審查。這些檢查原本抓得到的新問題,這次不會被發現。架構上有 1 組循環依賴。")
    english = by_sentence(summary, "en")
    assert not HAN.search(english), english
    assert "4 critical finding(s)." in english or "4 critical findings." in english, english
    assert "Checks that ran last time but not this time: AI review." in english, english


def test_findings_model_maps_interface_codes_to_the_backend_language():
    from codereview.desktop.findings_model import FindingsModel

    model = FindingsModel()
    for code, expected in (("ja", "en"), ("de", "en"), ("fr", "en"), ("es", "en"), ("en", "en"), ("zh_CN", "zh_CN"),
                           ("zh_TW", "zh_TW")):
        model.set_language(code)
        assert model.language == expected, code


def test_layout_rules_in_qml():
    header = (UI / "ProjectHeader.qml").read_text(encoding="utf-8")
    assert 'objectName: "tabMore"' in header and "readonly property bool folded" in header
    assert "Constants.icoMore" in header
    button = (UI / "ActionButton.qml").read_text(encoding="utf-8")
    assert "elide: control.wrap ? Text.ElideNone : Text.ElideRight" in button and "label.truncated" in button
    segmented = (UI / "Segmented.qml").read_text(encoding="utf-8")
    assert "property real maxWidth" in segmented and "readonly property bool collapsed" in segmented
    checks = (UI / "ChecksPage.qml").read_text(encoding="utf-8")
    assert "Segmented {" in checks and "width: 372" not in checks
    for name in ("Picker.qml", "Segmented.qml"):
        assert "ToolTip.visible: hovered &&" in (UI / name).read_text(encoding="utf-8"), name


# ---------------------------------------------------------------- 真的介面:樣本專案、切換語言、1280 寬
SCRIPT = textwrap.dedent('''
    import json, os, sys, time
    from PySide6.QtCore import QCoreApplication, Qt
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtWidgets import QApplication

    def main():
        app = QApplication([])
        # offscreen 只讀 .ttf:介面用的字型是 .ttc,自己載入,量出來的寬度才和真的視窗一樣
        for name in ("msjh.ttc", "msjhbd.ttc", "YuGothR.ttc", "YuGothB.ttc", "SegoeIcons.ttf", "CascadiaMono.ttf"):
            QFontDatabase.addApplicationFont(os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts", name))
        from codereview.desktop import app as desktop_app
        from codereview.desktop.backend import Backend
        from codereview.desktop.settings import Settings
        from codereview.storage.db import Store, data_dir
        backend = Backend(Store(), settings=Settings(data_dir() / "settings.json"))
        engine = desktop_app.create_engine(backend, on_warnings=lambda w: None)
        window = engine.rootObjects()[0]
        window.setWidth(1280); window.setHeight(860); window.show()

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                QCoreApplication.processEvents(); time.sleep(0.005)
                if (backend.property("trustRequest") or {}).get("kind"):
                    backend.declineTrust()

        root = window.contentItem()
        def box(item):
            p = item.mapToItem(root, 0, 0)
            return [round(p.x(), 1), round(p.y(), 1), round(item.width(), 1), round(item.height(), 1)]

        def shown(item):
            while item is not None:
                if not item.isVisible() or item.opacity() < 0.05:
                    return False
                item = item.parentItem()
            return True

        def all_items(start=None):
            """畫面上所有的元件(走 childItems:Repeater 產生的元件不一定是視窗的 QObject 子物件)。"""
            out, stack = [], [start or root]
            while stack:
                item = stack.pop()
                out.append(item)
                stack.extend(item.childItems())
            return out

        def cls(item):
            return item.metaObject().className().split("_QML")[0]

        def texts_overflowing():
            """一行的字比元件寬,又沒有 … 收起來(字會蓋到旁邊或被切掉)。"""
            out = []
            for item in all_items():
                meta = item.metaObject()
                if meta.indexOfProperty("truncated") < 0 or meta.indexOfProperty("lineCount") < 0 or not shown(item):
                    continue
                text = item.property("text")
                if not isinstance(text, str) or not text.strip() or item.width() < 2:
                    continue
                # contentWidth:實際畫出來的寬度(字自己縮小放得下的 HorizontalFit 不算)
                if float(item.property("contentWidth") or 0) > item.width() + 2 and not item.property("truncated") \\
                        and int(item.property("lineCount") or 1) <= 1:
                    out.append({"text": text[:80], "box": box(item), "implicit": item.implicitWidth()})
            return out

        def buttons_overflowing():
            """按鈕裡的字跑出按鈕。"""
            out = []
            for button in all_items():
                if cls(button) != "ActionButton" or not shown(button):
                    continue
                bx = box(button)
                for child in all_items(button)[1:]:
                    if cls(child) == "QQuickText" and shown(child) and child.property("text"):
                        cx = box(child)
                        if cx[0] + min(child.implicitWidth(), cx[2]) > bx[0] + bx[2] + 1:
                            out.append({"text": child.property("text")[:80], "button": bx, "text_box": cx})
            return out

        def tab_state():
            tabs = [o for o in all_items() if o.objectName().startswith("tab-")]
            more = next(o for o in all_items() if o.objectName() == "tabMore")
            bar = tabs[0].parentItem().parentItem()
            hidden = more.property("hidden")
            hidden = hidden.toVariant() if hasattr(hidden, "toVariant") else hidden
            return {"tabs": [{"page": t.objectName()[4:], "box": box(t), "opacity": t.opacity()} for t in tabs],
                    "more": {"visible": more.isVisible(), "box": box(more), "hidden": [h["page"] for h in hidden or []]},
                    "bar": box(bar), "window": window.width()}

        out = {"langs": {}}
        pump(2)
        backend.openSampleProject()
        pump(3)
        backend.startScan("quick")
        for _ in range(900):
            pump(0.2)
            if backend._worker is None:
                break
        pump(1.5)
        backend.setPage("findings")
        pump(1.5)
        model = backend.property("findings")
        for lang in ("ja", "de", "fr", "es", "en"):
            backend.setLanguage(lang)
            pump(1.5)
            pairs = []
            for row in range(min(model.rowCount(), 12)):
                listed = model.data(model.index(row, 0))
                backend.selectFinding(row)
                detail = (backend.property("selected") or {})
                detail = detail.toVariant() if hasattr(detail, "toVariant") else detail
                pairs.append([listed, detail.get("title", "")])
            summary = backend.property("summary")
            gate = backend.property("gate")
            summary = summary.toVariant() if hasattr(summary, "toVariant") else summary
            gate = gate.toVariant() if hasattr(gate, "toVariant") else gate
            info = {"pairs": pairs, "summary": summary.get("summary", ""),
                    "reasons": [r.get("text", "") for r in gate.get("reasons", [])]}
            if lang in ("ja", "de"):
                pages = {}
                for page in ("findings", "checks", "overview"):
                    backend.setPage(page)
                    if page == "findings":
                        pump(0.5); backend.selectFinding(0)
                    pump(2.5)
                    pages[page] = {"texts": texts_overflowing(), "buttons": buttons_overflowing(), "tabs": tab_state()}
                    if page == "findings":
                        detail = next(o for o in all_items() if cls(o) == "FindingDetail" and shown(o))
                        variants = next(o for o in all_items() if o.objectName() == "findVariants" and shown(o))
                        pages[page]["detail"] = box(detail)
                        pages[page]["variants"] = box(variants)
                info["pages"] = pages
                backend.setPage("findings")
                pump(1)
            out["langs"][lang] = info
        print("RESULT" + json.dumps(out, ensure_ascii=False))

    if __name__ == "__main__":
        main()
''')


@pytest.fixture(scope="module")
def walk(tmp_path_factory):
    home = tmp_path_factory.mktemp("r7_ja_de")
    script = home / "walk.py"
    script.write_text(SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QPA_FONTDIR": r"C:\Windows\Fonts",
           "CODEREVIEW_HOME": str(home / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_MEMORY_RESERVE_MB": "200", "CODEREVIEW_LANG": "zh_TW", "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=600, cwd=str(home))
    line = next((l for l in done.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, done.stdout[-2000:] + done.stderr[-3000:]
    return json.loads(line[len("RESULT"):])


@pytest.mark.parametrize("lang", ["ja", "de", "fr", "es", "en"])
def test_list_titles_equal_detail_titles_after_switching_language(walk, lang):
    pairs = walk["langs"][lang]["pairs"]
    assert len(pairs) >= 5
    for listed, detail in pairs:
        assert listed == detail, (lang, listed, detail)
        if lang != "ja":                       # 日文本來就有漢字;其他語言的標題(後端用英文)不能留中文
            assert not HAN.search(listed), (lang, listed)


@pytest.mark.parametrize("lang", ["de", "fr", "es", "en"])
def test_overview_summary_and_gate_reasons_have_no_chinese(walk, lang):
    info = walk["langs"][lang]
    for text in [info["summary"], *info["reasons"]]:
        assert "審查" not in text and not HAN.search(text), (lang, text)


@pytest.mark.parametrize("lang", ["ja", "de"])
def test_tab_bar_fits_or_folds_into_more_at_1280(walk, lang):
    for page, found in walk["langs"][lang]["pages"].items():
        state = found["tabs"]
        bar_right = state["bar"][0] + state["bar"][2]
        assert bar_right <= state["window"], (lang, page)
        more = state["more"]
        limit = more["box"][0] if more["visible"] else bar_right
        folded = []
        for tab in state["tabs"]:
            right = tab["box"][0] + tab["box"][2]
            if tab["opacity"] > 0.5:
                assert right <= limit + 0.5, (lang, page, tab)
            else:
                folded.append(tab["page"])
        assert sorted(folded) == sorted(more["hidden"]), (lang, page, folded, more)
        assert bool(folded) == more["visible"], (lang, page)
        if more["visible"]:
            assert more["box"][0] + more["box"][2] <= bar_right + 0.5, (lang, page)
        # 每一頁都到得了:不是畫在頁籤上,就是在「更多」選單裡
        assert {t["page"] for t in state["tabs"]} == {t["page"] for t in state["tabs"] if t["opacity"] > 0.5} | set(folded)


@pytest.mark.parametrize("lang", ["ja", "de"])
def test_findings_checks_and_overview_text_is_not_cut_at_1280(walk, lang):
    for page, found in walk["langs"][lang]["pages"].items():
        assert not found["texts"], (lang, page, found["texts"])
        assert not found["buttons"], (lang, page, found["buttons"])
    findings = walk["langs"][lang]["pages"]["findings"]
    detail, variants = findings["detail"], findings["variants"]
    assert variants[0] + variants[2] <= detail[0] + detail[2], (lang, detail, variants)     # 「找相似的地方」不跑出右邊
