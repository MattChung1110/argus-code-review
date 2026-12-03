"""第 37 代 R10-1:教學截圖裡英文介面還剩下的中文、單複數、少了空格、兩處重疊。

1. 英文頁面上的中文:實測頁(函式的中文說明、判定、模擬資料的名稱與說明、「測試資料」、操作紀錄)、
   歷史頁「這一版新出現的問題」的標題、問答頁的風險地圖理由、檢測台「開始前的檢查」的工具清單、3D 圖的「(根目錄)」。
2. 單複數:英文的樣板寫複數,數字是 1 時換成單數(sentences.singular_en;介面的 Constants.plural 用同一份表)。
3. 少了空格:「(%1)」接在前一段後面、兩句接在一起的地方用 Constants.joinText;Bandit 標題的冒號後面空一格。
4. 重疊:功能地圖沒有 QML 介面時,說明接在「從程式查」後面;檢測中的小視窗不再在節點旁標「正在檢查…」。

最後在另一個行程用離螢幕畫面跑真的介面(英文、樣本專案、快速檢測),走過主要的頁面,畫面上不能有中文
(樣本專案沒有任何中文,所以畫面上的中文一定是工具自己的字)。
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

from codereview.desktop import sentences
from codereview.desktop.sentences import finding_title, singular_en, to_english
from codereview.trial import cases

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
I18N = ROOT / "ui" / "i18n"
CJK = re.compile(r"[　-〿㐀-鿿＀-￯]")
TIGHT = re.compile(r"[a-z]\.[A-Z]|\)[A-Za-z]|[a-z]\(")


# ---------------------------------------------------------------- 單複數
@pytest.mark.parametrize("plural, singular", [
    ("Pre-scan check: 1 items need attention", "Pre-scan check: 1 item needs attention"),
    (" (1 rounds so far)", " (1 round so far)"),
    ("Of the 1 places where unvalidated input", "Of the 1 place where unvalidated input"),
    ("Data-flow analysis found 1 paths from", "Data-flow analysis found 1 path from"),
    ("api.py has 1 critical or high issues. Which", "api.py has 1 critical or high issue. Which"),
    ("1 issues have been unresolved", "1 issue has been unresolved"),
    ("Uses 2 files, used by 1 files", "Uses 2 files, used by 1 file"),
    ("1 fix packs exported for this project", "1 fix pack exported for this project"),
])
def test_one_takes_the_singular(plural, singular):
    assert singular_en(plural) == singular


@pytest.mark.parametrize("text", ["2 items need attention", "21 files", "11 issues", "0.1 files", "v1 files",
                                  "1 of 3 files", "1,201 lines", "10 rounds so far"])
def test_other_numbers_stay_plural(text):
    assert singular_en(text) == text


def test_backend_templates_use_the_singular_for_one():
    one = to_english("外部輸入沒有驗證就流到危險操作的 1 個地方,哪一個最容易被利用?", "ASK")
    two = to_english("外部輸入沒有驗證就流到危險操作的 2 個地方,哪一個最容易被利用?", "ASK")
    assert one.startswith("Of the 1 place where") and two.startswith("Of the 2 places where")
    assert to_english("資料流分析找到 1 條外部輸入到危險操作的路徑", "ASK").startswith("Data-flow analysis found 1 path ")
    assert "1 critical or high issue." in to_english("api.py 有 1 個嚴重或高風險的問題,應該先修哪一個?為什麼?", "ASK")
    assert "2 critical or high issues." in to_english("api.py 有 2 個嚴重或高風險的問題,應該先修哪一個?為什麼?", "ASK")
    assert sentences.table_text("已經有 1 個問題", "en", "TRUST", "PARTS") == "1 issue already"
    assert sentences.table_text("已經有 9 個問題", "en", "TRUST", "PARTS") == "9 issues already"


def _qml_tables() -> dict:
    text = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    out = {}
    for name in ("pluralNouns", "pluralModifiers", "pluralVerbs"):
        found = re.search(rf"readonly property var {name}: (.+)\n", text)
        assert found, name
        out[name] = json.loads(found.group(1))
    return out


def test_interface_uses_the_same_plural_tables_as_the_backend():
    tables = _qml_tables()
    assert tables["pluralNouns"] == sentences.PLURAL_NOUNS
    assert tables["pluralModifiers"] == list(sentences.PLURAL_MODIFIERS)
    assert tables["pluralVerbs"] == sentences.PLURAL_VERBS


def _english_counts() -> re.Pattern:
    return re.compile(r"%%\d((?:\s(?:%s))*)\s(%s)\b" % (
        "|".join(re.escape(m) for m in sentences.PLURAL_MODIFIERS),
        "|".join(re.escape(n) for n in sorted(sentences.PLURAL_NOUNS, key=len, reverse=True))))


def _call_span(text: str, open_at: int) -> tuple[int, int]:
    """text[open_at] 是「(」:回傳到對應的「)」為止的範圍(跳過字串裡的括號)。"""
    depth, i = 0, open_at
    while i < len(text):
        c = text[i]
        if c in "\"'":
            i += 1
            while text[i] != c:
                i += 2 if text[i] == "\\" else 1
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return open_at, i + 1
        i += 1
    return open_at, len(text)


def test_every_counted_interface_string_goes_through_plural():
    """英文是「%1 <複數名詞>」的 qsTr(…).arg(…):整串要包在 Constants.plural(…) 裡(或用 Qt 的 %n 形式)。"""
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    counted = _english_counts()
    plain = {src for src, value in english.items()
             if isinstance(value, str) and "%n" not in src and counted.search(value)}
    missing = []
    for path in sorted(UI.glob("*.qml")):
        text = path.read_text(encoding="utf-8")
        wrapped = [_call_span(text, m.end() - 1) for m in re.finditer(r"Constants\.plural\(", text)]
        for match in re.finditer(r'qsTr\("((?:[^"\\]|\\.)*)"\)\s*\.arg\(', text):
            source = match.group(1).replace("\\n", "\n").replace('\\"', '"')
            if source in plain and not any(start <= match.start() < end for start, end in wrapped):
                missing.append(f"{path.name}:{text.count(chr(10), 0, match.start()) + 1}: {source[:40]}")
    assert not missing, missing


QML_PLURAL = textwrap.dedent('''
    import sys
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    app = QGuiApplication([])
    engine = QQmlEngine()
    engine.addImportPath(sys.argv[1])
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import CodeReview
    Item {
        property string out: ""
        Component.onCompleted: {
            var texts = ["Pre-scan check: 1 items need attention", " (1 rounds so far)", "Uses 2 files, used by 1 files",
                         "Pre-scan check: 2 items need attention"]
            var result = []
            Constants.language = "zh_TW"
            result.push(Constants.plural(texts[0]))
            Constants.language = "en"
            for (var i = 0; i < texts.length; i++) result.push(Constants.plural(texts[i]))
            out = result.join("|")
        }
    }
    """, QUrl("inline.qml"))
    item = component.create()
    print("RESULT" + item.property("out") if item else "ERROR " + component.errorString())
''')


def test_constants_plural_in_qml():
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", QML_PLURAL, str(ROOT / "ui")], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=120)
    line = next((l for l in done.stdout.splitlines() if l.startswith(("RESULT", "ERROR"))), done.stdout + done.stderr)
    assert line.startswith("RESULT"), line
    assert line[len("RESULT"):].split("|") == [
        "Pre-scan check: 1 items need attention",                   # 不是英文:原樣
        "Pre-scan check: 1 item needs attention", " (1 round so far)", "Uses 2 files, used by 1 file",
        "Pre-scan check: 2 items need attention"]


# ---------------------------------------------------------------- 空格
def test_bandit_titles_have_a_space_after_the_rule_id_in_english():
    assert finding_title("B602:subprocess call with shell=True identified, security issue.", "en") \
        == "B602: subprocess call with shell=True identified, security issue."
    assert finding_title("B602:subprocess call with shell=True identified, security issue.", "zh_TW") \
        == "B602:subprocess call with shell=True identified, security issue."          # 繁體中文不變
    assert finding_title("C:/x", "en") == "C:/x"


def test_fix_pack_task_table_has_the_space():
    from codereview.reports import fixpack_en

    finding = {"fingerprint": "f1", "severity": "high", "title": "B602:subprocess call with shell=True identified, security issue.",
               "message": "", "risk": "", "suggestion": "", "file_path": "shop/api.py", "line_start": 3, "rule_id": "B602",
               "category": "security", "source": "bandit", "confidence": "high"}
    table = "\n".join(fixpack_en._task_table([finding], {}))
    assert "B602: subprocess" in table and "B602:subprocess" not in table


def test_joined_sentences_keep_a_space_in_english():
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    for code in ("en", "es", "fr", "de", "pt_BR"):
        assert json.loads((I18N / f"{code}.json").read_text(encoding="utf-8"))["(%1)"] == " (%1)", code
    checks = (UI / "ChecksPage.qml").read_text(encoding="utf-8")
    assert 'result = Constants.joinText(result, qsTr("沒安裝:%1。")' in checks
    usage = (UI / "UsagePage.qml").read_text(encoding="utf-8")
    assert "text: Constants.joinText(line.modelData.cost < 0" in usage
    # 兩句接起來之後:句點後面有空格、括號前面有空格
    found = english["共找到 %1 個"].replace("%1", "21") + english["(%1)"].replace("%1", "Marked 2")
    assert found == "21 found in total (Marked 2)" and not TIGHT.search(found)
    assert not TIGHT.search(english["這種方式還沒有檢測紀錄,沒辦法估;先用它檢測一次,之後就會有。"] + " "
                            + english["要送 AI %1 行"].replace("%1", "90"))


# ---------------------------------------------------------------- 實測頁
FUNCTION = {"symbol": "shop.api.export", "module": "shop.api", "name": "export", "path": "shop/api.py", "line": 1,
            "endLine": 9, "root": "", "signature": "export(name, user_name, items)",
            "params": [{"name": "name", "annotation": "", "optional": False},
                       {"name": "user_name", "annotation": "str", "optional": False},
                       {"name": "items", "annotation": "", "optional": False}]}
FINDING = {"title": "外部輸入直接當成檔案路徑", "rule_id": "TAINT-PATH", "cwe": "CWE-22"}


def test_mock_data_names_and_explanations_are_english():
    english = cases.generate_cases(FUNCTION, {"inputs": [{"kind": "http"}]}, [FINDING], "en",
                                   lambda title: finding_title(title, "en"))
    for case in english:
        for key in ("label", "why", "input"):
            assert not CJK.search(case[key]), (key, case[key])
    assert english[0]["label"] == "Normal data" and '"*": "test data"' in english[0]["input"]
    assert english[-1]["label"] == "Problem data: Path traversal" and english[-1]["why"].startswith("Aimed at “")
    taiwan = cases.generate_cases(FUNCTION, {"inputs": [{"kind": "http"}]}, [FINDING])
    assert taiwan[0]["label"] == "一般資料" and "測試資料" in taiwan[0]["input"]         # 繁體中文不變
    assert taiwan[-1]["why"].startswith("針對「外部輸入直接當成檔案路徑」")


@pytest.mark.parametrize("result", [
    {"status": "pass", "ops": []},
    {"status": "timeout"}, {"status": "crash", "exception": {"message": "x"}},
    {"status": "load_error", "exception": {"type": "ImportError", "message": "x"}},
    {"status": "error", "exception": {"type": "ValueError", "message": "bad", "line": 3}},
    {"status": "error", "exception": {"type": "PermissionError", "message": "x"}, "ops": [{"kind": "file", "text": "/x", "outside": True}]},
])
def test_verdicts_are_english(result):
    case = {"kind": "normal", "expect": []}
    verdict = cases.judge(case, result, "en")
    assert not CJK.search(verdict["label"] + verdict["summary"]), verdict
    assert cases.judge(case, result)["label"] in ("正常結束", "逾時", "行程當掉", "無法載入", "丟出例外", "被擋下")


def test_reproduced_verdict_is_english():
    case = {"kind": "attack", "expect": ["command"]}
    result = {"status": "pass", "ops": [{"kind": "command", "text": f"ping {cases.MARK}", "shell": True}]}
    verdict = cases.judge(case, result, "en")
    assert verdict["label"] == "Reproduced" and "reached a system command unchanged" in verdict["summary"]


# ---------------------------------------------------------------- 真的介面:英文、樣本專案、走過主要的頁面
SCRIPT = textwrap.dedent('''
    import json, os, sys, time
    from pathlib import Path
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtQuick import QQuickItem
    from PySide6.QtWidgets import QApplication

    def main():
        app = QApplication([])
        from codereview.desktop import app as desktop_app
        from codereview.desktop.backend import Backend
        from codereview.desktop.settings import Settings
        from codereview.storage.db import Store, data_dir
        backend = Backend(Store(), settings=Settings(data_dir() / "settings.json"))
        engine = desktop_app.create_engine(backend, on_warnings=lambda w: None)
        window = engine.rootObjects()[0]
        window.setWidth(1440); window.setHeight(900); window.show()

        def pump(seconds):
            end = time.monotonic() + seconds
            while time.monotonic() < end:
                QCoreApplication.processEvents(); time.sleep(0.005)

        def root():
            item = window.contentItem()
            while item.parentItem() is not None:
                item = item.parentItem()
            return item

        def texts():
            out = []
            def walk(item, depth):
                if not item.isVisible() or item.opacity() < 0.05 or depth > 60:
                    return
                if item.metaObject().indexOfProperty("text") >= 0:
                    value = item.property("text")
                    if isinstance(value, str) and value:
                        out.append(value)
                for child in item.childItems():
                    walk(child, depth + 1)
            walk(root(), 0)
            return out

        def box(item):
            p = item.mapToItem(root(), 0, 0)
            return [p.x(), p.y(), item.width(), item.height()]

        def shown(name):
            return [o for o in window.findChildren(QQuickItem, name) if o.isVisible()]

        pages = {}
        def look(name, wait=2.0):
            pump(wait)
            pages[name] = sorted(set(texts()))

        def wait_scan():
            for _ in range(900):
                pump(0.2)
                if backend._worker is None:
                    break
            pump(1.5)

        out = {}
        pump(2)
        backend.openSampleProject()
        look("launch", 3)
        out["launchChecks"] = [row["text"] for row in backend.launchChecks("quick")]
        backend.startScan("quick")
        follow = []
        for _ in range(400):
            pump(0.05)
            for graph in window.findChildren(QQuickItem, "neuroGraph"):
                if graph.property("follow") and graph.isVisible():
                    uses = [o for o in graph.findChildren(QQuickItem, "followUses") if o.isVisible() and o.property("text")]
                    tags = [o for o in graph.findChildren(QQuickItem, "nameTag") if o.isVisible()]
                    if uses:
                        follow.append({"uses": box(uses[0]), "usesText": uses[0].property("text"), "tags": [box(t) for t in tags]})
            if backend._worker is None:
                break
        out["follow"] = follow[-20:]
        look("scanning", 0.1)
        wait_scan()
        for page in ("overview", "findings", "trust", "checks", "architecture", "dataflow", "database", "ask", "usage",
                     "project-settings", "process"):
            backend.setPage(page)
            if page == "findings":
                pump(1); backend.selectFinding(0)
            look(page)
        out["ask"] = [s["basis"] for s in backend.askSuggestions]
        backend.setPage("features")
        for _ in range(100):
            pump(0.2)
            if shown("codeHeading") and shown("angleHint"):
                break
        look("features")
        heading, hint = shown("codeHeading"), shown("angleHint")
        out["feature"] = {"heading": box(heading[0]) if heading else None, "hint": box(hint[0]) if hint else None,
                          "hintText": hint[0].property("text") if hint else ""}
        backend.setPage("trial")
        for _ in range(100):
            pump(0.1)
            if not backend.trialPool.get("loading"):
                break
        # 每一個函式都拿來測(抽樣是隨機的;全部測才每次都一樣,也包含被擋下、丟出例外的情況)
        backend._trial_rows = [backend._trial_row(f) for f in backend._trial_pool()]
        backend.selectTrial(backend._trial_rows[0]["symbol"])
        pump(0.5)
        backend.runAllTrials()
        for _ in range(600):
            pump(0.2)
            if (backend.property("trustRequest") or {}).get("kind"):
                backend.trustProject()
            if backend.property("trialBusy") is not True and backend._worker is None:
                break
        for row in backend.property("trialRows") or []:
            backend.selectTrial(row["symbol"])
            look("trial " + row["symbol"], 1.0)
        # 改一個檔案再檢測一次:歷史頁才有「這一版新出現的問題」
        api = Path(backend._project_path) / "shop" / "api.py"
        api.write_text(api.read_text(encoding="utf-8") + "\\n\\ndef dl():\\n    from flask import request\\n    return open(request.args['p']).read()\\n",
                       encoding="utf-8")
        backend.startScan("quick")
        wait_scan()
        backend.setPage("history")
        look("history")
        out["newList"] = [row["title"] for row in backend.newList]
        backend.setPage("overview")
        look("overview again")
        backend.setPage("settings")
        look("settings")
        out["pages"] = pages
        out["home"] = os.environ["CODEREVIEW_HOME"]
        print("RESULT" + json.dumps(out, ensure_ascii=False))

    if __name__ == "__main__":
        main()
''')


@pytest.fixture(scope="module")
def walk(tmp_path_factory):
    home = tmp_path_factory.mktemp("r10_english")
    script = home / "walk.py"
    script.write_text(SCRIPT, encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "QT_QPA_FONTDIR": r"C:\Windows\Fonts",
           "CODEREVIEW_HOME": str(home / "home"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_MEMORY_RESERVE_MB": "200", "CODEREVIEW_LANG": "en", "PYTHONIOENCODING": "utf-8",
           "PYTHONPATH": str(ROOT / "src")}
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, encoding="utf-8", env=env,
                          timeout=600, cwd=str(home))
    line = next((l for l in done.stdout.splitlines() if l.startswith("RESULT")), None)
    assert line, done.stdout[-2000:] + done.stderr[-3000:]
    return json.loads(line[len("RESULT"):])


def test_english_pages_have_no_chinese(walk):
    home = walk["home"]
    leftovers = {page: [t[:160] for t in found if CJK.search(t) and home not in t]
                 for page, found in walk["pages"].items()}
    leftovers = {page: found for page, found in leftovers.items() if found}
    trial = [t for page, found in walk["pages"].items() if page.startswith("trial ") for t in found]
    assert len(walk["pages"]) >= 15 and "trial shop.api.export" in walk["pages"]
    assert {"Finished normally", "Reproduced", "Normal data", "Empty and zero"} <= set(trial)     # 真的跑過,判定是英文
    assert not leftovers, leftovers


def test_english_pages_say_one_in_the_singular(walk):
    wrong = {page: [t[:160] for t in found if singular_en(t) != t] for page, found in walk["pages"].items()}
    wrong = {page: found for page, found in wrong.items() if found}
    assert not wrong, wrong


def test_pre_scan_tools_risk_reasons_and_new_titles_are_english(walk):
    tools = next(t for t in walk["launchChecks"] if "will not run" in t)
    assert not CJK.search(tools) and "gitleaks rule set" in tools, tools
    hotspot = [b for b in walk["ask"] if b.startswith("Top of the risk map")]
    assert hotspot and not CJK.search(hotspot[0]), walk["ask"]
    assert walk["newList"] and not any(CJK.search(t) for t in walk["newList"]), walk["newList"]


def test_feature_map_hint_does_not_overlap_the_heading(walk):
    feature = walk["feature"]
    assert feature["heading"] and feature["hint"], feature
    hx, _hy, hw, _hh = feature["heading"]
    assert feature["hint"][0] >= hx + hw + 4, feature                    # 說明在標題右邊,不壓在標題上
    assert "QML" in feature["hintText"]


def test_scanning_preview_label_does_not_cover_the_uses_line(walk):
    assert walk["follow"], "檢測中沒有看到跟隨視角的小視窗"
    for frame in walk["follow"]:
        ux, uy, uw, uh = frame["uses"]
        for tx, ty, tw, th in frame["tags"]:
            assert tx >= ux + uw or tx + tw <= ux or ty >= uy + uh or ty + th <= uy, frame
        assert not CJK.search(frame["usesText"]) and singular_en(frame["usesText"]) == frame["usesText"], frame
    follow = (UI / "NeuroGraph.qml").read_text(encoding="utf-8")
    assert "if (graph.focusIndex >= 0 && !graph.follow) out.push(graph.focusIndex)" in follow
