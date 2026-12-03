"""介面語言。

QML 的 qsTr 原文是繁體中文;其他語言用 ui/i18n 的 .qm 翻譯檔(tools/i18n.py 產生)。
換語言時重新安裝翻譯器並呼叫 engine.retranslate(),畫面立刻更新,不用重開。

- 預設是「跟著電腦」(auto):第一次打開時看 Windows 的顯示語言,認得的就用那個語言,認不得的用英文。
- 後端(Python)組出來的句子(檢測發現的說明、通知訊息、報告)有繁體中文、简体中文、English 三種;
  其他介面語言的後端文字用 English(content_language)。
"""
from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

AUTO = "auto"
LANGUAGES = [
    {"code": "zh_TW", "name": "繁體中文"}, {"code": "zh_CN", "name": "简体中文"}, {"code": "en", "name": "English"},
    {"code": "ja", "name": "日本語"}, {"code": "ko", "name": "한국어"}, {"code": "es", "name": "Español"},
    {"code": "fr", "name": "Français"}, {"code": "de", "name": "Deutsch"}, {"code": "pt_BR", "name": "Português (Brasil)"},
]
CODES = {item["code"] for item in LANGUAGES}
CONTENT_LANGUAGES = ("zh_TW", "zh_CN", "en")          # 後端組出來的句子有這三種
FALLBACK = "en"                                       # 抓不到、或不認得電腦的語言時


def detect(locale_name: str | None = None) -> str:
    """電腦的顯示語言對應到哪一種介面語言;認不得的用英文。
    CODEREVIEW_LANG 環境變數可以指定(測試、或想強制某個語言時)。"""
    forced = os.environ.get("CODEREVIEW_LANG", "")
    if forced in CODES:
        return forced
    name = (locale_name if locale_name is not None else _system_locale()).replace("-", "_")
    language, _, region = name.partition("_")
    language, region = language.lower(), region.upper()
    if language == "zh":
        # 繁體:台灣、香港、澳門,以及寫明 Hant 的;其他(中國、新加坡、Hans)用简体
        return "zh_TW" if region in ("TW", "HK", "MO") or "HANT" in region else "zh_CN"
    if language == "pt":
        return "pt_BR"
    return language if language in CODES else FALLBACK


def _system_locale() -> str:
    try:
        languages = QLocale.system().uiLanguages()       # Windows 的顯示語言,例如 ["zh-Hant-TW", "en-US"]
        if languages:
            parts = languages[0].replace("-", "_").split("_")
            if parts[0].lower() == "zh" and len(parts) > 1 and parts[1].lower() == "hant":
                return "zh_TW"
            if parts[0].lower() == "zh" and len(parts) > 1 and parts[1].lower() == "hans":
                return "zh_CN"
            return "_".join(parts[:2]) if len(parts) > 1 else parts[0]
        return QLocale.system().name()
    except Exception:  # noqa: BLE001 - 抓不到就用英文
        return ""


def resolve(setting: str) -> str:
    """設定裡存的(auto 或某個語言)換成實際要用的介面語言。"""
    return setting if setting in CODES else detect()


def content_language(code: str) -> str:
    """後端組出來的句子要用哪一種:繁中、简中照用,其他語言都用英文。"""
    return code if code in CONTENT_LANGUAGES else FALLBACK


class Translations:
    def __init__(self, ui_dir: Path):
        self.folder = ui_dir / "i18n"
        self.translator: QTranslator | None = None
        self.engine = None
        self.code = "zh_TW"

    def apply(self, code: str) -> bool:
        """換成這個語言。翻譯檔不在時退回英文(不是繁體中文:看不懂中文的人至少看得懂英文),連英文都沒有才留在原文。"""
        code = resolve(code)
        app = QCoreApplication.instance()
        if self.translator is not None and app is not None:
            app.removeTranslator(self.translator)
            self.translator = None
        if code == "zh_TW":
            self.code = code
            ok = True
        else:
            ok = False
            for candidate in dict.fromkeys((code, FALLBACK)):
                translator = QTranslator()
                # 沒有應用程式物件時翻譯器裝不上去:不能回報換成功
                if translator.load(str(self.folder / f"argus_{candidate}.qm")) and app is not None:
                    app.installTranslator(translator)
                    self.translator, self.code, ok = translator, candidate, candidate == code
                    break
            else:
                self.code = "zh_TW"
        if self.engine is not None:
            self.engine.retranslate()
        return ok


def backend_text(text: str, code: str) -> str:
    """後端的固定字(檔案對話框的標題、檔案類型)換成介面語言:先用已經載入的翻譯(Backend 情境);
    翻譯檔還沒載入或還沒重新編譯時(測試、命令列),直接查 ui/i18n/backend_<代碼>.json,沒有的用英文。
    繁體中文原樣;简体中文整句轉換。"""
    code = resolve(code)
    if code == "zh_TW" or not text:
        return text
    out = QCoreApplication.translate("Backend", text)
    if out and out != text:
        return out
    if code == "zh_CN":
        from codereview.desktop.sentences import _simplified

        convert = _simplified()
        return convert(text) if convert else text
    for candidate in dict.fromkeys((code, FALLBACK)):
        found = _backend_table(candidate).get(text)
        if found:
            return found
    return text


def english_label(text: str) -> str:
    """後端固定字的英文(backend_en.json),不管現在裝的是哪一種語言的翻譯檔。匯出的英文檔名用它。"""
    return _backend_table("en").get(text, text)


_TABLES: dict[str, dict] = {}


def _backend_table(code: str) -> dict:
    if code not in _TABLES:
        import json

        from codereview.desktop.app import UI_DIR

        try:
            _TABLES[code] = json.loads((UI_DIR / "i18n" / f"backend_{code}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            _TABLES[code] = {}
    return _TABLES[code]
