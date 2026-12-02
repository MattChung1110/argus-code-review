"""後端組出來的句子(畫面下方的通知、維護的結果)依介面語言顯示。

- 繁體中文:原句。
- 简体中文:用 OpenCC(tw2sp)整句轉換,任何句子都可以。
- English:拿原句去比 notices_en.py 的樣板(值的地方寫成 {}),比對到就把值填進英文;值本身是固定的標籤
  (例如檢測方式、標記)時,再用介面的翻譯(Backend 情境)換成英文。比對不到就顯示原句,不會變成空白。
檢測發現的標題用 titles_en.py 的樣板(finding_title),做法相同。
"""
from __future__ import annotations

import importlib
import re
from functools import lru_cache

_TABLES = {"EN": ("notices_en", "EN"), "PARTS": ("notices_en", "PARTS"),
           "TITLES": ("titles_en", "TITLES"), "TITLE_PARTS": ("titles_en", "TITLE_PARTS"),
           "PARAGRAPHS": ("paragraphs_en", "PARAGRAPHS"), "POLICY": ("paragraphs_en", "POLICY"),
           "POLICY_PARTS": ("paragraphs_en", "POLICY_PARTS"), "ASK": ("notices_en", "ASK"),
           "BASIS": ("notices_en", "BASIS"), "SCAN": ("notices_en", "SCAN")}


@lru_cache(maxsize=len(_TABLES))
def _patterns(table: str = "EN") -> list[tuple[re.Pattern, str]]:
    """每個樣板一個正規表示式;字多的(比較具體的)排前面,例如「匯出失敗:{}」要比「{}失敗:{}」先比。
    table 是 EN(通知整句)、PARTS(通知裡組出來的值)、TITLES(問題標題)、TITLE_PARTS(標題裡的值)。"""
    module, name = _TABLES[table]
    compiled = []
    for template, english in getattr(importlib.import_module(f"codereview.desktop.{module}"), name).items():
        parts = template.split("{}")
        pattern = re.compile("(.+?)".join(re.escape(p) for p in parts), re.DOTALL)
        compiled.append((len("".join(parts)), pattern, english))
    compiled.sort(key=lambda item: -item[0])
    return [(pattern, english) for _length, pattern, english in compiled]


def _label(value: str, parts: str = "PARTS") -> str:
    """值如果是組出來的中文(parts 表的樣板)或介面上的固定標籤,換成英文(都沒有就原樣)。"""
    for pattern, english in _patterns(parts):
        match = pattern.fullmatch(value)
        if match:
            return english.format(*match.groups())
    try:
        from PySide6.QtCore import QCoreApplication

        return QCoreApplication.translate("Backend", value) or value
    except Exception:  # noqa: BLE001 - 沒有 Qt(例如測試或命令列)就原樣
        return value


def to_english(text: str, table: str = "EN", parts: str = "PARTS") -> str:
    for pattern, english in _patterns(table):
        match = pattern.fullmatch(text)
        if match:
            return english.format(*(_label(v, parts) for v in match.groups()))
    return text


# OpenCC(tw2sp)的詞組替換在這個程式裡會換錯的詞:介面是使用者介面(界面,不是 API 的接口)、指標是衡量用的
# 指标(不是 pointer 的指针)、核心檔案不是作業系統的内核、「點節點選取」的「點選」被當成「点击」吃掉了「選」
CN_FIXES = (("点节点击取", "点节点选取"), ("接口", "界面"), ("指针", "指标"), ("内核", "核心"))


def fix_simplified(text: str) -> str:
    for wrong, right in CN_FIXES:
        text = text.replace(wrong, right)
    return text


@lru_cache(maxsize=1)
def _simplified():
    try:
        import opencc

        convert = opencc.OpenCC("tw2sp").convert
        return lambda text: fix_simplified(convert(text))
    except Exception:  # noqa: BLE001 - 沒有 OpenCC 就顯示繁體原句
        return None


def translate(text: str, language: str) -> str:
    """把一句後端組出來的話換成介面的語言。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        return to_english(text)
    convert = _simplified()
    return convert(text) if convert else text


@lru_cache(maxsize=4096)
def finding_title(text: str, language: str) -> str:
    """檢測發現的標題換成介面的語言(清單每一列都會問,所以記住結果)。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        return to_english(text, "TITLES", "TITLE_PARTS")
    convert = _simplified()
    return convert(text) if convert else text


@lru_cache(maxsize=4096)
def finding_text(text: str, language: str) -> str:
    """問題的說明、風險、建議換成介面的語言。可能有好幾段(例如後面加上反方審查的意見):
    一段一段比對,比對不到的那段照原文。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    return "\n".join(to_english(part, "PARAGRAPHS", "TITLE_PARTS") if part else part for part in text.split("\n"))


@lru_cache(maxsize=512)
def by_sentence(text: str, language: str, table: str = "PARAGRAPHS", parts: str = "TITLE_PARTS") -> str:
    """好幾句直接接在一起的中文(主管摘要、門檻規則說明):以「。」切開,一句一句換;比對不到的那句照原文。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    pieces = [piece for piece in re.split(r"(?<=。)", text) if piece.strip()]
    return " ".join(to_english(piece.strip(), table, parts) for piece in pieces)


def priority_line(text: str, language: str) -> str:
    """主管摘要的一項優先事項(固定句型「檔案:標題(嚴重度)」:冒號全形、括號半形,見 ai/extras.py 產生的地方)。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    match = re.fullmatch(r"(.+?):(.+)\((.+?)\)", text)
    if not match:
        return to_english(text, "PARAGRAPHS", "TITLE_PARTS")
    from codereview.reports.export_labels import EN

    path, title, severity = match.groups()
    return f"{path}: {finding_title(title, language)} ({EN.get(severity, severity).lower()})"


def basis_text(text: str, language: str) -> str:
    """可信度分級的依據(「為什麼這樣判定」)換成介面的語言;頓號分開的來源名稱英文用逗號。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        english = to_english(text, "BASIS", "PARTS")
        return english.replace("、", ", ") if english != text else text
    convert = _simplified()
    return convert(text) if convert else text


def ask_text(text: str, language: str) -> str:
    """問答頁的建議問題、依據與「AI 還不能用」的說明換成介面的語言(英文照 notices_en.ASK 的樣板)。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        return to_english(text, "ASK", "PARTS")
    convert = _simplified()
    return convert(text) if convert else text
