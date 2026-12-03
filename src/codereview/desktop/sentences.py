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
           "BASIS": ("notices_en", "BASIS"), "SCAN": ("notices_en", "SCAN"),
           "UNITS": ("notices_en", "UNITS"), "TRUST": ("notices_en", "TRUST"),
           "FIXREPORT": ("fixreport_en", "FIXREPORT"), "FIXREPORT_PARTS": ("fixreport_en", "FIXREPORT_PARTS"),
           "FIXLOOP": ("fixreport_en", "FIXLOOP"), "FIXSTATE": ("fixreport_en", "FIXSTATE"),
           "DIALOG": ("fixreport_en", "DIALOG"), "DIALOG_PARTS": ("fixreport_en", "DIALOG_PARTS"),
           "LOOP": ("fixreport_en", "LOOP"),
           "REPORT": ("report_en", "REPORT"), "REPORT_PARTS": ("report_en", "REPORT_PARTS"),
           "KNOWLEDGE": ("knowledge_en", "TITLES"), "KNOWLEDGE_GROUPS": ("knowledge_en", "GROUPS"),
           "KNOWLEDGE_LABELS": ("knowledge_en", "LABELS"), "KNOWLEDGE_ADDED": ("knowledge_en", "ADDED_PARTS")}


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


def _part(value: str, parts: str) -> str | None:
    for pattern, english in _patterns(parts):
        match = pattern.fullmatch(value)
        if match:
            return english.format(*match.groups())
    return None


def _label(value: str, parts: str = "PARTS") -> str:
    """值如果是組出來的中文(parts 表的樣板)或介面上的固定標籤,換成英文(都沒有就原樣)。
    頓號分開的好幾項(例如缺的證據)每一項都在 parts 表裡時,一項一項換,用逗號接起來。"""
    english = _part(value, parts)
    if english is None and parts == "TITLE_PARTS":
        english = _part(value, "TITLES")        # 說明裡引用的問題名稱(「第 5 行出現AWS 存取金鑰」)
        if english and english[1:2].islower():
            english = english[0].lower() + english[1:]      # 句子中間:Password → password(AWS 不變)
    if english is not None:
        return english
    if "、" in value:
        pieces = [_part(piece, parts) for piece in value.split("、")]
        if all(piece is not None for piece in pieces):
            return ", ".join(pieces)
    # 句子是英文的:固定標籤先查後端標籤的英文(backend_en.json),不是現在裝的翻譯檔。
    # 日文、德文介面裝的是那個語言的翻譯檔,查不到就留下中文(「AI 審查」),查得到也是英文句子裡夾日文(R7-1)
    english = _english_label(value)
    if english != value:
        return english
    if "、" in value:
        # 一串名稱(「AI 審查、Bandit」):認得的換成英文,工具的名字(Bandit)本來就是英文
        originals = value.split("、")
        pieces = [_english_label(piece) for piece in originals]
        if any(piece != original for piece, original in zip(pieces, originals, strict=True)) \
                and not any(_HAN_CHAR.search(piece) for piece in pieces):
            return ", ".join(pieces)
    try:
        from PySide6.QtCore import QCoreApplication

        return QCoreApplication.translate("Backend", value) or value
    except Exception:  # noqa: BLE001 - 沒有 Qt(例如測試或命令列)就原樣
        return value


_HAN_CHAR = re.compile(r"[一-鿿]")


def _english_label(value: str) -> str:
    try:
        from codereview.desktop.i18n import english_label

        return english_label(value)
    except Exception:  # noqa: BLE001 - 沒有 Qt 或介面資料夾時照原文
        return value


def name_text(value: str, language: str) -> str:
    """檢查或工具的名稱(固定的標籤,例如「gitleaks 規則庫」「JS/TS 基本檢查」)換成介面的語言:English 先查
    知識庫的名稱表(檢查項目),再查通知的 PARTS 表(工具名稱),都沒有就用介面的翻譯(Backend 情境);
    简体中文整句轉換。R10-1"""
    if not value or language not in ("en", "zh_CN"):
        return value
    if language == "zh_CN":
        return translate(value, language)
    english = to_english(value, "KNOWLEDGE")
    return english if english != value else _label(value, "PARTS")


def to_english(text: str, table: str = "EN", parts: str = "PARTS") -> str:
    for pattern, english in _patterns(table):
        match = pattern.fullmatch(text)
        if match:
            return singular_en(english.format(*(_label(v, parts) for v in match.groups())))
    return text


# 英文的單複數(第 37 代 R10-1):樣板寫的是複數(「{0} files」),數字是 1 時換成單數,後面緊接的動詞也跟著換
# (「1 items need attention」→「1 item needs attention」)。介面的 Constants.plural() 用同一份表(測試比對兩份一致)。
# 數字和名詞之間可以有幾個修飾的字(「1 critical or high issues」、「1 code files」)。
PLURAL_NOUNS = {
    "items": "item", "rounds": "round", "places": "place", "paths": "path", "issues": "issue", "files": "file",
    "lines": "line", "functions": "function", "findings": "finding", "checks": "check", "scans": "scan",
    "tasks": "task", "batches": "batch", "entries": "entry", "tables": "table", "columns": "column",
    "modules": "module", "keys": "key", "rows": "row", "sets": "set", "cases": "case", "points": "point",
    "days": "day", "seconds": "second", "minutes": "minute", "hours": "hour", "versions": "version",
    "records": "record", "answers": "answer", "tools": "tool", "routes": "route", "buttons": "button",
    "dependencies": "dependency", "kinds": "kind", "characters": "character", "parameters": "parameter",
    "imports": "import", "matches": "match", "references": "reference", "notes": "note", "sources": "source",
    "times": "time", "packs": "pack", "categories": "category", "classes": "class", "tests": "test",
    "rules": "rule", "risks": "risk", "results": "result", "projects": "project", "steps": "step",
    "changes": "change", "packages": "package", "services": "service", "comments": "comment",
    "languages": "language", "values": "value", "commits": "commit", "nodes": "node", "links": "link",
    "errors": "error", "warnings": "warning", "bugs": "bug", "methods": "method", "candidates": "candidate",
    "positives": "positive", "words": "word", "fields": "field", "folders": "folder",
    "calls": "call", "callers": "caller", "cells": "cell", "edges": "edge", "branches": "branch",
    "ones": "one", "screens": "screen", "pages": "page", "agents": "agent", "reports": "report",
    "databases": "database", "queries": "query", "statements": "statement", "workers": "worker",
    "chunks": "chunk", "tokens": "token", "requests": "request", "exports": "export", "marks": "mark",
}
PLURAL_MODIFIERS = ("new", "open", "unresolved", "critical", "high", "high-risk", "medium", "low", "or", "and",
                    "code", "old", "unchanged", "changed", "related", "more", "other", "unmarked", "imported",
                    "overdue", "accepted", "independent", "built-in", "applicable", "problematic", "safe", "test",
                    "public", "matching", "fix", "pack", "rule", "review", "detection", "false", "missed",
                    "skipped", "serious", "confirmed", "different", "similar", "dangerous", "python", "mock",
                    "AI", "Python", "TODO", "FIXME", "foreign", "dependent", "duplicate", "unused", "empty")
PLURAL_VERBS = {"have": "has", "are": "is", "were": "was", "need": "needs", "differ": "differs", "depend": "depends",
                "match": "matches", "use": "uses", "give": "gives", "do": "does", "appear": "appears",
                "remain": "remains", "reach": "reaches", "call": "calls", "point": "points", "fail": "fails",
                "exceed": "exceeds", "look": "looks", "show": "shows", "stay": "stays", "affect": "affects"}
_PLURAL = re.compile(r"(?<![\w.,/\-])1((?:\s(?:%s))*)\s(%s)\b(\s(?:%s)\b)?" % (
    "|".join(re.escape(m) for m in PLURAL_MODIFIERS),
    "|".join(re.escape(n) for n in sorted(PLURAL_NOUNS, key=len, reverse=True)),
    "|".join(PLURAL_VERBS)))


def singular_en(text: str) -> str:
    """英文句子裡「1 + 複數名詞」換成單數(緊接的動詞跟著換);其他數字不動。"""
    if not text or "1" not in text:
        return text

    def one(match: re.Match) -> str:
        verb = match.group(3)
        return ("1" + match.group(1) + " " + PLURAL_NOUNS[match.group(2)]
                + (" " + PLURAL_VERBS[verb.strip()] if verb else ""))

    return _PLURAL.sub(one, text)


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


_KNOWLEDGE_FIELDS = (("title", "KNOWLEDGE"), ("group", "KNOWLEDGE_GROUPS"), ("kindLabel", "KNOWLEDGE_LABELS"),
                     ("statusLabel", "KNOWLEDGE_LABELS"), ("added", "KNOWLEDGE_LABELS"), ("added", "KNOWLEDGE_ADDED"))


def knowledge_entry(entry: dict, language: str) -> dict:
    """知識庫的一筆換成英文:名稱、分類、種類、狀態、加入的時間、適用的語言(knowledge_en.py)。
    內文(找什麼、怎麼判斷…)照 knowledge_body_en.py;简体中文整筆轉換;繁體中文原樣。"""
    from codereview.desktop.knowledge_body_en import body_english, body_simplified

    if language != "en":
        return body_simplified(entry, _simplified()) if language == "zh_CN" else entry
    out = body_english(entry)
    for key, table in _KNOWLEDGE_FIELDS:
        if isinstance(out.get(key), str) and out[key]:
            out[key] = to_english(out[key], table)
    out["languages"] = [to_english(v, "KNOWLEDGE_LABELS") for v in out.get("languages") or []]
    return out


def translate(text: str, language: str) -> str:
    """把一句後端組出來的話換成介面的語言。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        return to_english(text)
    convert = _simplified()
    return convert(text) if convert else text


@lru_cache(maxsize=1024)
def loop_text(text: str, language: str) -> str:
    """修改紀錄裡工具寫的句子(決定、重新檢測)換成介面的語言(R3-1)。English 先照 fixreport_en.LOOP
    (句子裡的值本身是工具的話時一層一層換,缺的證據照 FIXREPORT_PARTS),再照匯入回報的判定(FIXREPORT)
    與通知的樣板;比對不到照原文(代理、AI 寫的內容是資料)。简体中文整句轉換。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        return translate(text, language)
    for pattern, english in _patterns("LOOP"):
        match = pattern.fullmatch(text)
        if match:
            return singular_en(english.format(*(_loop_value(v) for v in match.groups())))
    english = table_text(text, language, "FIXREPORT", "FIXREPORT_PARTS")
    return english if english != text else to_english(text)


def _loop_value(value: str) -> str:
    if value.isdigit():
        return value
    english = loop_text(value, "en")
    return english if english != value else _label(value, "FIXREPORT_PARTS")


@lru_cache(maxsize=4096)
def finding_title(text: str, language: str) -> str:
    """檢測發現的標題換成介面的語言(清單每一列都會問,所以記住結果)。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        # 外部工具的標題是「規則代號:說明」(Bandit 的「B602:subprocess call…」):英文的冒號後面要空一格
        return _RULE_PREFIX.sub(r"\1: ", to_english(text, "TITLES", "TITLE_PARTS"))
    convert = _simplified()
    return convert(text) if convert else text


_RULE_PREFIX = re.compile(r"^([A-Z][A-Z0-9_-]*\d):(?=[^\s/\\])")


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
    pieces = [piece.strip() for piece in re.split(r"(?<=。)", text) if piece.strip()]
    out, index = [], 0
    while index < len(pieces):
        # 有的樣板是兩、三句(門檻的「上次有執行、這次沒有執行的檢查:…。這些檢查…。」):先試接起來的,再試一句(R7-1)
        # 只用本身就是好幾句的樣板去比,一句的樣板裡的 {} 不能把後面幾句吞進去
        for size in (3, 2, 1):
            chunk = "".join(pieces[index:index + size])
            if size > 1 and index + size > len(pieces):
                continue
            english = to_english(chunk, table, parts) if size == 1 else _joined_english(chunk, size, table, parts)
            if english != chunk or size == 1:
                out.append(english)
                index += size
                break
    return " ".join(out)


@lru_cache(maxsize=None)
def _joined_patterns(table: str, size: int) -> list[tuple[re.Pattern, str]]:
    """樣板本身有 size 句(句中有 size - 1 個「。」)的那些。"""
    return [(pattern, english) for pattern, english in _patterns(table)
            if pattern.pattern.rstrip("。").count("。") == size - 1]


def _joined_english(text: str, size: int, table: str, parts: str) -> str:
    for pattern, english in _joined_patterns(table, size):
        match = pattern.fullmatch(text)
        if match and not any("。" in value for value in match.groups()):
            return singular_en(english.format(*(_label(v, parts) for v in match.groups())))
    return text


def priority_line(text: str, language: str) -> str:
    """主管摘要的一項優先事項(固定句型「檔案:標題(嚴重度)」:冒號全形、括號半形,見 ai/extras.py 產生的地方)。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    from codereview.reports.export_labels import EN

    count = re.search(r"×(\d+)$", text)
    times = f" ×{count.group(1)}" if count else ""
    body = text[:count.start()] if count else text
    many = re.fullmatch(r"(.+?) 第 ([\d、]+…?) 行:(.+)\((.+?)\)", body)       # 好幾行
    one = re.fullmatch(r"(.+?):(\d+):(.+)\((.+?)\)", body)                   # 一行
    old = re.fullmatch(r"(.+?):(.+)\((.+?)\)", body)                          # 沒有行號(舊的資料)
    if many:
        path, lines, title, severity = many.groups()
        where = f"{path} lines {lines.replace('、', ', ')}"
    elif one:
        path, line, title, severity = one.groups()
        where = f"{path}:{line}"
    elif old:
        (where, title, severity) = old.groups()
    else:
        return to_english(text, "PARAGRAPHS", "TITLE_PARTS")
    return f"{where}: {finding_title(title, language)} ({EN.get(severity, severity).lower()}){times}"


def units_text(text: str, language: str) -> str:
    """架構的型態的判斷依據與限制(graph/units.py 的句子)換成介面的語言;頓號分開的清單英文用逗號。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "en":
        english = to_english(text, "UNITS", "PARTS")
        return english.replace("、", ", ").replace("(專案根目錄)", "(project root)") if english != text else text
    convert = _simplified()
    return convert(text) if convert else text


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


@lru_cache(maxsize=4096)
def table_text(text: str, language: str, table: str, parts: str) -> str:
    """一句後端的話照指定的英文表換(匯入回報的判定用 FIXREPORT、信任與 AI 測試用 DIALOG);
    简体中文整句轉換。英文裡剩下的頓號(檔案清單)換成逗號。比對不到就原句。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    english = to_english(text, table, parts)
    return english.replace("、", ", ") if english != text else text


def fix_report(report: dict, language: str) -> dict:
    """匯入修改回報的對話框要顯示的內容換成介面語言(回傳新的 dict;存起來的、稽核用的仍是中文原句)。
    任務的標題從問題本身翻(finding_title),不是從回報的文字;判定、上方的提醒、代理的結論與建議都換。
    代理自己寫的內容(理由、怎麼改、測試)是資料,照原文。"""
    if not report or language not in ("en", "zh_CN"):
        return report

    def text(value):
        return table_text(value, language, "FIXREPORT", "FIXREPORT_PARTS") if isinstance(value, str) else value

    def label(value):
        if not value or not isinstance(value, str):
            return value
        if language == "en":
            from codereview.desktop.fixreport_en import LABELS

            return LABELS.get(value, value)
        return table_text(value, language, "FIXREPORT", "FIXREPORT_PARTS")

    def item(row: dict) -> dict:
        out = dict(row)
        out["title"] = finding_title(row.get("title", ""), language)
        for key in ("note", "ai"):
            out[key] = text(row.get(key, ""))
        for key in ("claimedLabel", "adviceLabel"):
            out[key] = label(row.get(key, ""))
        if language == "en" and row.get("outcome"):
            from codereview.desktop.fixreport_en import OUTCOME
            from codereview.reports.fixreport import outcome_text

            out["outcome"] = outcome_text(row, OUTCOME)
        elif language == "zh_CN":
            out["outcome"] = text(row.get("outcome", ""))
        return out

    out = dict(report)
    out["items"] = [item(r) for r in report.get("items") or []]
    out["stuck"] = [item(r) for r in report.get("stuck") or []]
    out["problems"] = [text(p) for p in report.get("problems") or []]
    out["aiSummary"] = text(report.get("aiSummary", ""))
    return out


# 修改紀錄的句子:先比修改循環自己的句子,再比匯入回報的判定、一般的通知,最後比問題的狀態與結論的標籤
# (第 37 代:報表的「現在」欄、句子裡引用的建議);各自的值用各自的 PARTS 表
_HISTORY_TABLES = (("FIXLOOP", "FIXREPORT_PARTS"), ("FIXREPORT", "FIXREPORT_PARTS"), ("EN", "PARTS"),
                   ("FIXSTATE", "PARTS"), ("FIXREPORT_PARTS", "FIXREPORT_PARTS"))


def _history_sentence(text: str, depth: int = 0) -> str:
    for table, parts in _HISTORY_TABLES:
        for pattern, english in _patterns(table):
            match = pattern.fullmatch(text)
            if match:
                return singular_en(english.format(*(_history_value(v, parts, depth) for v in match.groups())))
    return text


def _history_value(value: str, parts: str, depth: int) -> str:
    """句子裡的值:PARTS 表的標籤、本身也是一句工具寫的話(例如「採用:」後面的判定)、頓號分開的清單,
    或好幾句接在一起(判定後面接 AI 的答覆)。都不是(代理或使用者寫的)就照原文。"""
    if depth > 3:
        return value
    english = _part(value, parts)
    if english is not None:
        return english
    sentence = _history_sentence(value, depth + 1)
    if sentence != value:
        return sentence
    label = _label(value, parts)
    if label != value:
        return label
    # 好幾句接在一起:從最長的開頭試(一個判定本身可能有兩句),換得了的那段換掉,剩下的再照樣試
    cuts = [m.end() for m in re.finditer("。", value) if m.end() < len(value)]
    for cut in reversed(cuts):
        english = _history_sentence(value[:cut], depth + 1)
        if english != value[:cut]:
            return english + " " + _history_value(value[cut:].lstrip(), parts, depth)
    if cuts:                                    # 開頭那句是代理或使用者寫的:照原文,後面的再試
        rest = value[cuts[0]:]
        return value[:cuts[0]] + rest[:len(rest) - len(rest.lstrip())] + _history_value(rest.lstrip(), parts, depth)
    return value


@lru_cache(maxsize=4096)
def fix_history_text(text: str, language: str) -> str:
    """修改紀錄裡工具寫的句子(套用後的決定、重新檢測的結果、AI 的答覆)換成介面的語言(第 37 代)。
    英文照 fixreport_en.FIXLOOP、FIXREPORT 與 notices_en.EN 的樣板;简体中文整句轉換。比對不到就原句。"""
    if not text or language not in ("en", "zh_CN"):
        return text
    if language == "zh_CN":
        convert = _simplified()
        return convert(text) if convert else text
    return _history_sentence(text)
