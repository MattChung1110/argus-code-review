"""第 38 代 R1-1:實測頁的匯出與總覽後綴跟著英文介面;法德西葡的單數;每種語言單複數的形式數。

1. 實測頁「匯出紀錄」的 Markdown(Backend.trial_report):英文介面整份英文,用字和實測頁一樣;繁體中文一字不變。
2. 總覽「改了什麼」卡片後面接的兩句(上次有、這次沒跑的檢查;不在檢測範圍、和上次不一樣的檔案)在英文介面是英文,
   檢查的名稱也換成英文;句子之間空一格。繁體中文和原本一樣直接接。
3. 法文、德文、西班牙文、葡萄牙文:「1 fichiers」→「1 fichier」。一句有好幾個數字的介面字串用 Constants.plural()
   包起來,照 ui/CodeReview/Singulars.js 的表換;這裡用同一個演算法的 Python 版檢查每一句翻譯,
   再在 QML 裡跑一次確認結果一樣。只有一個數字的句子用 Qt 的 qsTr("%n …", "", n)。
4. tools/i18n.py --check 會擋:每一句 %n 在每種語言的形式數對不對(法德西葡英 [單數, 複數],日韓一個字串)。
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
from codereview.desktop.backend import Backend

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "ui" / "i18n"
CJK = re.compile(r"[一-鿿　-〿！-｠]")
LANGS = ("fr", "de", "es", "pt_BR")


# ---------------------------------------------------------------- 1. 實測頁的匯出
class _TrialStub:
    trial_report = Backend.trial_report

    def __init__(self, language: str):
        self.language = language
        self.projectName = "demo_shop"
        self._trial_rows = [{
            "title": "列出訂單" if language == "zh_TW" else "", "signature": "list_orders(user)", "path": "shop/api.py",
            "line": 12, "issues": [{"severityLabel": "高", "title": "SQL injection" if language == "en" else "SQL 注入",
                                    "line": 14}],
            "cases": [
                {"label": "Problem data" if language == "en" else "問題資料",
                 "verdictLabel": "Reproduced" if language == "en" else "問題重現", "input": "{}", "state": "done",
                 "summary": "done", "returned": "[]", "error": "ValueError: x",
                 "ops": [{"flagged": True, "kindLabel": "Database query" if language == "en" else "資料庫查詢",
                          "text": "SELECT 1"}]},
                {"label": "Normal data" if language == "en" else "一般資料", "verdictLabel": "", "input": "{}",
                 "state": "idle", "summary": "", "returned": "", "error": "", "ops": []}]}]

    def _lang(self) -> str:
        return self.language


def test_trial_report_is_english_in_the_english_interface():
    report = _TrialStub("en").trial_report()
    assert not CJK.search(report), [line for line in report.splitlines() if CJK.search(line)]
    assert report.startswith("# Mock data test log: demo_shop\n")
    for line in ("- Location: `shop/api.py:12`", "- Issue found in this function: [High] SQL injection (line 14)",
                 "### Problem data: Reproduced", "- Result: done", "- Return value: `[]`", "- Exception: ValueError: x",
                 "- [Issue] Database query: `SELECT 1`", "### Normal data: Not run yet"):
        assert line in report.splitlines(), line


def test_trial_report_in_traditional_chinese_is_unchanged():
    report = _TrialStub("zh_TW").trial_report()
    assert report == "\n".join([
        "# 模擬資料測試紀錄:demo_shop", "",
        "在專案的暫存副本與模擬環境裡執行。資料庫、系統指令、網路都是模擬的,沒有動到真正的專案。", "",
        "## 列出訂單  `list_orders(user)`", "", "- 位置:`shop/api.py:12`", "- 檢測出的問題:[高] SQL 注入(第 14 行)",
        "", "### 問題資料:問題重現", "", "```json", "{}", "```", "- 結論:done", "- 回傳:`[]`", "- 例外:ValueError: x",
        "- 【問題】資料庫查詢:`SELECT 1`", "", "### 一般資料:還沒執行", "", "```json", "{}", "```", ""])


# ---------------------------------------------------------------- 2. 總覽的後綴
class _OverviewStub:
    _with_file_changes = Backend._with_file_changes
    _unseen_note_text = Backend._unseen_note_text
    _ui_text = Backend._ui_text
    _in_language = Backend._in_language

    def __init__(self, language: str):
        self.language = language
        self._files = [{"path": "shop/api.py", "language": "python"}]
        self._scan = {"mode": "quick", "extra": {"lostChecks": ["複雜度分析", "密碼外洩掃描"], "aiEgress": {"paths": []}}}

    def _lang(self) -> str:
        return self.language

    def _extra(self, key, default):
        return self._scan["extra"].get(key, default)

    def _risk_view(self, tiers, files):
        return {}


CHANGES = {"changed": ["shop/api.py"], "added": [], "removed": [], "lines": {},
           "unscanned": ["dist/a.js", "dist/b.js", "dist/c.js", "dist/d.js", "dist/e.js"]}


@pytest.fixture
def english_labels():
    """介面的英文翻譯(檢測方式的名稱「快速」等固定標籤在 App 裡由它換);測試完拿掉,不影響別的測試。"""
    from PySide6.QtCore import QTranslator
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    translator = QTranslator()
    assert translator.load(str(I18N / "argus_en.qm"))
    app.installTranslator(translator)
    yield
    app.removeTranslator(translator)


def test_overview_suffixes_are_english(english_labels):
    note = _OverviewStub("en")._with_file_changes({}, CHANGES, False)["unseenNote"]
    assert not CJK.search(note), note
    assert "Checks that ran last time but not this time: Complexity analysis, Secret scanning." in note
    assert ("Also, 5 files outside the scan (excluded in the settings, too large, or generated) changed since last "
            "time: dist/a.js, dist/b.js, dist/c.js, dist/d.js, …. What changed in them was not checked.") in note
    assert note.startswith("This was a Quick scan with no AI review: 1 changed code file did not go through AI. Checks")


def test_overview_suffix_for_one_file_is_singular(english_labels):
    one = {**CHANGES, "unscanned": ["dist/a.js"]}
    note = _OverviewStub("en")._with_file_changes({}, one, False)["unseenNote"]
    assert "Also, 1 file outside the scan (excluded in the settings, too large, or generated) changed since last time: " \
           "dist/a.js." in note


def test_overview_suffixes_in_traditional_chinese_are_unchanged():
    note = _OverviewStub("zh_TW")._with_file_changes({}, CHANGES, False)["unseenNote"]
    assert note == ("這次是快速檢測,沒有 AI 審查:改過的 1 個程式檔沒有經過 AI。"
                    "上次有、這次沒有執行的檢查:複雜度分析、密碼外洩掃描。"
                    "另外有 5 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,或是產生的檔案):"
                    "dist/a.js、dist/b.js、dist/c.js、dist/d.js…。裡面改了什麼沒有檢查。")


# ---------------------------------------------------------------- 3. 法德西葡的單數
def _tables() -> dict:
    text = (ROOT / "ui" / "CodeReview" / "Singulars.js").read_text(encoding="utf-8")
    start = text.index("var tables = ") + len("var tables = ")
    return json.loads(text[start:text.index("\n};", start) + 2])


TABLES = _tables()
LETTERS = "0-9A-Za-zÀ-ɏ"


def singular(text: str, language: str) -> str:
    """Singulars.js 的 singular() 的 Python 版(同樣的正規表示式)。"""
    table = TABLES.get(language)
    if not table:
        return text
    keys = "|".join(re.escape(k) for k in sorted(table["words"], key=len, reverse=True))
    end = f"(?![{LETTERS}'’\\-])"
    run = re.compile(f"(^|[^{LETTERS}.,/\\-])({'[01]' if table.get('zero') else '1'})((?:\\s(?:{keys}){end})+)")
    each = re.compile(f"\\s({keys}){end}")
    return run.sub(lambda m: m.group(1) + m.group(2)
                   + each.sub(lambda w: " " + table["words"][w.group(1)], m.group(3)), text)


def _counted() -> list[str]:
    """英文翻譯裡有「%N <複數名詞>」的介面字串(第 37 代的測試要求它們都包在 Constants.plural 裡)。"""
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    counted = re.compile(r"%%\d((?:\s(?:%s))*)\s(%s)\b" % (
        "|".join(re.escape(m) for m in sentences.PLURAL_MODIFIERS),
        "|".join(re.escape(n) for n in sorted(sentences.PLURAL_NOUNS, key=len, reverse=True))))
    return [src for src, value in english.items() if isinstance(value, str) and "%n" not in src and counted.search(value)]


def _translations(language: str) -> dict:
    return json.loads((I18N / f"{language}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("language, plural, one", [
    ("fr", "1 fichiers, 1 dépendances", "1 fichier, 1 dépendance"),
    ("fr", "0 fichiers", "0 fichier"),                                       # 法文的 0 也是單數
    ("fr", "1 fichiers ont été modifiés par d'autres programmes", "1 fichier a été modifié par d'autres programmes"),
    ("fr", "1 nouveaux problèmes", "1 nouveau problème"),
    ("fr", "dont 1 ont trouvé des problèmes ; 1 ne s'appliquent pas", "dont 1 a trouvé des problèmes ; 1 ne s'applique pas"),
    ("de", "1 Dateien, 1 Abhängigkeiten", "1 Datei, 1 Abhängigkeit"),
    ("de", "1 neue Befunde", "1 neuer Befund"),
    ("de", "Prüfung vor dem Scan: 1 Punkte brauchen Aufmerksamkeit", "Prüfung vor dem Scan: 1 Punkt braucht Aufmerksamkeit"),
    ("de", "Seit 1 Tagen offen", "Seit 1 Tag offen"),
    ("de", "1 Prüfungen ausgeführt, 1 haben Befunde gefunden", "1 Prüfung ausgeführt, 1 hat Befunde gefunden"),
    ("es", "1 archivos, 1 dependencias", "1 archivo, 1 dependencia"),
    ("es", "1 funciones leen o escriben datos", "1 función lee o escribe datos"),
    ("es", "Presente en 1 análisis seguidos", "Presente en 1 análisis seguido"),
    ("pt_BR", "1 arquivos, 1 dependências", "1 arquivo, 1 dependência"),
    ("pt_BR", "1 verificações executadas, 1 encontraram problemas", "1 verificação executada, 1 encontrou problemas"),
    ("pt_BR", "Cerca de 1 horas para corrigir tudo (cerca de 1 dias úteis)", "Cerca de 1 hora para corrigir tudo (cerca de 1 dia útil)"),
])
def test_one_takes_the_singular(language, plural, one):
    assert singular(plural, language) == one


@pytest.mark.parametrize("language, text", [
    ("fr", "2 fichiers"), ("fr", "21 fichiers"), ("fr", "10 fichiers"), ("fr", "1,5 jours"), ("fr", "1 / 3 fichiers"),
    ("de", "0 Dateien"), ("de", "11 Dateien"), ("de", "1.234 Zeilen"), ("es", "0 archivos"), ("es", "31 líneas"),
    ("pt_BR", "0 arquivos"), ("pt_BR", "v1 arquivos"), ("fr", "1 fichierss"),
])
def test_other_numbers_stay_plural(language, text):
    assert singular(text, language) == text


# 數字後面出現、但不用換的詞(不是名詞、本來就單複同形,或是前面有冠詞的「前 N 個」)
KEEP = {
    "fr": {"a", "au", "avec", "cas", "d'entre", "fois", "par", "plus", "pour", "s", "uniquement"},
    "de": {"Behebungspaket-Stapel", "Fremdschlüssel", "Stapel", "Tausend", "als", "anderen", "aufgerufen", "ausführen",
           "ausgeführt", "erkannt", "erledigt", "falsch", "fehlgeschlagen", "frei", "für", "hat", "längsten",
           "nützlich", "pro", "s", "von", "vorgeschlagene", "wichtigsten", "wird", "wurde", "Änderung"},
    "es": {"con", "en", "exportó", "mil", "por", "s"},
    "pt_BR": {"ao", "com", "de", "delas", "exportou", "foi", "mais", "mil", "nesta", "por", "s"},
}


@pytest.mark.parametrize("language", LANGS)
def test_every_word_after_a_count_is_in_the_table(language):
    """每一句有數字的翻譯:數字後面的第一個詞要嘛在表裡(會換成單數),要嘛列在 KEEP(確定不用換)。
    新增的介面字串用到新的名詞時,這個測試會提醒把它加進 Singulars.js。"""
    first = {key.split(" ")[0] for key in TABLES[language]["words"]}
    table = _translations(language)
    missing = set()
    for source in _counted():
        for match in re.finditer(r"%\d\s+([^\s%,.;:()…/·\"“”«»]+)", table[source]):
            if match.group(1) not in first | KEEP[language]:
                missing.add(match.group(1))
    assert not missing, sorted(missing)


@pytest.mark.parametrize("language", LANGS)
def test_singulars_leave_no_plural_noun_after_one(language):
    """每一句都把數字換成 1 之後,表裡的複數名詞不會還接在 1 後面(換得掉)。"""
    plurals = {key for key, value in TABLES[language]["words"].items() if key != value and " " not in key}
    left = []
    for source in _counted():
        text = singular(re.sub(r"%\d", "1", _translations(language)[source]), language)
        for match in re.finditer(r"(?<![\w.,/-])1 (\S+)", text):
            if match.group(1).rstrip(",.;:)…") in plurals:
                left.append(text[max(0, match.start() - 20):match.end() + 20])
    assert not left, left


def test_tables_map_to_different_words():
    for language, table in TABLES.items():
        assert language in LANGS
        same = [k for k, v in table["words"].items() if k == v]
        assert set(same) <= {"weitere", "análisis"}, (language, same)
    assert TABLES["fr"].get("zero") is True and not any(TABLES[c].get("zero") for c in ("de", "es", "pt_BR"))


QML = textwrap.dedent('''
    import json, sys
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    app = QGuiApplication([])
    engine = QQmlEngine()
    engine.addImportPath(sys.argv[1])
    cases = json.loads(open(sys.argv[2], encoding="utf-8").read())
    component = QQmlComponent(engine)
    component.setData(b"""
    import QtQuick
    import CodeReview
    Item {
        property var cases: []
        property var out: []
        function run() {
            var result = []
            for (var i = 0; i < cases.length; i++) {
                Constants.language = cases[i][0]
                result.push(Constants.plural(cases[i][1]))
            }
            Constants.language = "zh_TW"
            out = result
        }
    }
    """, QUrl("inline.qml"))
    item = component.create()
    if not item:
        print("ERROR " + component.errorString())
    else:
        item.setProperty("cases", cases)
        item.metaObject().invokeMethod(item, "run")
        print("RESULT" + json.dumps(item.property("out").toVariant() if hasattr(item.property("out"), "toVariant")
                                    else item.property("out"), ensure_ascii=False))
''')


def test_constants_plural_matches_the_table_in_qml(tmp_path):
    cases = []
    for language in LANGS:
        for source in _counted():
            text = _translations(language)[source]
            cases += [[language, re.sub(r"%\d", "1", text)], [language, re.sub(r"%\d", "0", text)],
                      [language, re.sub(r"%\d", "2", text)]]
    cases += [["ja", "1 個のファイル"], ["ko", "파일 1개"], ["zh_TW", "1 個檔案"], ["en", "Uses 2 files, used by 1 files"]]
    data = tmp_path / "cases.json"
    data.write_text(json.dumps(cases, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", QML, str(ROOT / "ui"), str(data)], capture_output=True, text=True,
                          encoding="utf-8", env=env, timeout=180)
    line = next((l for l in done.stdout.splitlines() if l.startswith(("RESULT", "ERROR"))), done.stdout + done.stderr)
    assert line.startswith("RESULT"), line
    out = json.loads(line[len("RESULT"):])
    expected = [singular(text, language) for language, text in cases[:-4]]
    assert out[:-4] == expected
    assert out[-4:] == ["1 個のファイル", "파일 1개", "1 個檔案", "Uses 2 files, used by 1 file"]
    assert any(a != b for a, (_, b) in zip(out, cases))                   # 真的換了


# ---------------------------------------------------------------- 4. 單複數的形式數
sys.path.insert(0, str(ROOT / "tools"))
import i18n  # noqa: E402


def _numerus_sources() -> list[str]:
    found = []
    for path in sorted((ROOT / "ui").rglob("*.qml")):
        found += re.findall(r'qsTr\("((?:[^"\\]|\\.)*)"\s*,\s*"[^"]*"\s*,', path.read_text(encoding="utf-8"))
    return sorted(set(found))


def test_every_language_has_the_right_number_of_plural_forms():
    numerus = _numerus_sources()
    assert len(numerus) >= 4
    assert i18n.check_plural_forms(numerus, i18n.language_tables()) == []
    for code in LANGS:
        for source in numerus:
            one, many = _translations(code)[source]
            assert one != many and not CJK.search(one + many), (code, source)


def test_plural_form_check_catches_mistakes():
    numerus = ["%n 個問題,%1 行"]
    good = {"en": {numerus[0]: ["%n issue, %1 lines", "%n issues, %1 lines"]}, "ja": {numerus[0]: "%n 件の問題、%1 行"}}
    assert i18n.check_plural_forms(numerus, good) == []
    bad = {"fr": {numerus[0]: "%n problèmes, %1 lignes"},                          # 只有一種形式
           "de": {numerus[0]: ["%n Befunde, %1 Zeilen", "%n Befunde, %1 Zeilen"]},  # 單數沒翻
           "es": {numerus[0]: ["un problema, %1 líneas", "%n problemas, %1 líneas"]},  # 少了 %n
           "ko": {numerus[0]: ["이슈 %n개", "이슈 %n개"]},                             # 韓文只有一種
           "pt_BR": {}}                                                          # 沒有翻
    problems = i18n.check_plural_forms(numerus, bad)
    assert sorted(p.split(" ")[0] for p in problems) == ["de", "es", "fr", "ko", "pt_BR"], problems
