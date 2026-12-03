"""介面三語:每一句 qsTr 都有英文翻譯、佔位符一致;翻譯檔載得起來;換語言會存進設定。"""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "ui" / "i18n"
sys.path.insert(0, str(ROOT / "tools"))


def _qml_sources() -> set[str]:
    """不靠 lupdate,直接從 QML 抓 qsTr("…") 的單一字串(足以發現漏翻)。"""
    found = set()
    for path in (ROOT / "ui").rglob("*.qml"):
        if "mock" in path.parts:
            continue
        for raw in re.findall(r'qsTr\("((?:[^"\\]|\\.)*)"\s*\)', path.read_text(encoding="utf-8")):
            found.add(raw.encode("utf-8").decode("unicode_escape").encode("latin-1").decode("utf-8"))
    return found


def test_every_string_has_english():
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    missing = sorted(s for s in _qml_sources() if s not in english)
    assert not missing, f"en.json 少了 {len(missing)} 句,先跑 python tools/i18n.py:{missing[:5]}"
    for source, text in english.items():
        for form in text if isinstance(text, list) else [text]:          # 單數與複數(%n)寫成清單
            assert sorted(re.findall(r"%\d", source)) == sorted(re.findall(r"%\d", form)), source


def test_compiled_translations_load():
    from PySide6.QtCore import QTranslator

    en, cn = QTranslator(), QTranslator()
    assert en.load(str(I18N / "argus_en.qm")) and cn.load(str(I18N / "argus_zh_CN.qm"))
    assert en.translate("SettingsPage", "儲存設定") == "Save settings"
    assert cn.translate("SettingsPage", "儲存設定") == "保存设置"


def test_translations_are_up_to_date():
    """en.json 改了卻忘了重新編譯:編好的翻譯(argus_en.ts,.qm 從它編出來)要和 en.json 一致。
    比內容、不比檔案時間(整理換行、複製檔案都會改到檔案時間)。"""
    import xml.etree.ElementTree as ET  # argus: ignore[B405] 讀的是 tools/i18n.py 產生的翻譯檔

    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    backend = json.loads((I18N / "backend_en.json").read_text(encoding="utf-8"))

    def text_of(message):            # 單數與複數的句子(numerus):每個形式排成清單,和 en.json 的寫法一樣
        forms = message.findall("translation/numerusform")
        return [f.text or "" for f in forms] if forms else message.findtext("translation") or ""

    stale = []
    for context in ET.parse(I18N / "argus_en.ts").iter("context"):  # argus: ignore[B314] 同上
        # Backend 情境(Constants.tx)先用 backend_en.json:同一個原文在兩邊意思可能不同(「新增」:New 與 Add)
        table = {**english, **backend} if context.findtext("name") == "Backend" else english
        stale += [m.findtext("source") for m in context.iter("message")
                  if m.findtext("source") in table and table[m.findtext("source")] != text_of(m)]
    assert not stale, f"{len(stale)} 句和 en.json 不一樣,先跑 python tools/i18n.py:{stale[:3]}"
    assert (I18N / "argus_en.qm").stat().st_size > 1000


@pytest.mark.parametrize("code", ["en", "zh_CN", "zh_TW", "xx"])
def test_set_language(code, tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.desktop.i18n import Translations
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store

    backend = Backend(Store(f"sqlite:///{(tmp_path / 't.db').as_posix()}"), settings=Settings(tmp_path / "settings.json"))
    backend._i18n = Translations(ROOT / "ui")
    backend.setLanguage(code)
    expected = code if code != "xx" else "zh_TW"
    assert backend.language == expected
    assert backend._i18n.code == expected
