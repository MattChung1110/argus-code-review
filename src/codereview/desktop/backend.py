"""QML 與檢測核心之間的橋樑。QML 以 `import CodeReviewBackend` 取得 Backend 單例。

Qt Design Studio 裡沒有 Python,所以 ui/mock/CodeReviewBackend/Backend.qml 提供
同名、同屬性的假資料版本;兩邊的屬性與函式名稱必須保持一致。
"""
from __future__ import annotations

from contextlib import contextmanager
import json
from dataclasses import replace as replace_options

import ctypes
import gc
import hashlib
import os
import re
import shutil
import subprocess
import sys
import threading
from collections import Counter
from pathlib import Path

import time
from datetime import datetime, timezone

from PySide6.QtCore import (Property, QAbstractListModel, QByteArray, QCoreApplication, QModelIndex, QObject, QProcess, QProcessEnvironment,
                            Qt, QThread, QTimer, QUrl, Signal, Slot)
from PySide6.QtGui import QDesktopServices, QGuiApplication, QWindow

from codereview.ai import extras, keystore
from codereview.ai.providers import cost_of
from codereview.ai.redact import MASK_LABELS
from codereview.analyzers.external import TOOL_LABELS
from codereview.checks import catalog
from codereview.checks.traits import project_traits
from codereview.findings import scoring
from codereview.storage.db import AUDIT_ACTIONS
from codereview.desktop import control, timing, charts, flowlabels, flowmap, neuro as neuro_data, symbols as file_symbols
from codereview.models import SEVERITY_LABELS
from codereview.reports import fixloop, fixprompt, fixreport, fixreports
from codereview.trial import cases as trial_cases, replay as trial_replay, runner as trial_runner, testdb
from codereview.desktop import insights, sentences
from codereview.desktop import keys
from codereview import modules as module_map
from codereview import incidents
from codereview.desktop import featurejob, featuremap, uilive, uishot
from codereview.desktop.findings_model import FindingsModel, _row, build_rows
from codereview.desktop.settings import AI_PARALLEL_FILES, CLAUDE_MODELS, Settings, claude_credentials_found, ollama_models
from codereview.discovery import CODE_LANGUAGES, discover_report, excluded_folders
from codereview.reports import exports
from codereview.reports.html import build_report_context, render_report
from codereview.scan import AI_MODES, MODE_LABELS, MODES, STAGES, ScanOptions, run_scan
from codereview.storage import snapshots
from codereview.storage.db import Store, data_dir, duration_text, local_time
from codereview.findings import gate as gate_rules
from codereview.trust import benchmark as trust_benchmark, coverage as trust_coverage, feedback as trust_feedback
from codereview.trust import seeded as trust_seeded

PAGES = ("projects", "control", "knowledge", "launch", "overview", "features", "findings", "checks", "architecture", "dataflow", "database", "trial", "trust", "ask",
         "history", "usage",
         "project-settings", "settings", "process", "tutorial")
LANGUAGE_LABELS = {"python": "Python", "javascript": "JavaScript", "typescript": "TypeScript", "java": "Java",
                   "csharp": "C#", "go": "Go", "sql": "SQL"}
TOOL_STATES = {"ran": "已執行", "skipped": "沒有執行", "failed": "執行失敗"}
MARKS = ("false_positive", "accepted_risk", "no_change")
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}
RECENT_VERSIONS = 3          # 最近幾版內出現的問題算「最近出現」
MARK_NAMES = {"false_positive": "誤報", "accepted_risk": "接受風險", "no_change": "不值得修改"}
AUDIT_DETAIL_LABELS = {
    "scan": "第幾次檢測", "mode": "模式", "files": "檔案數", "findings": "問題數", "health": "健康分數", "gate": "品質門檻",
    "gatePolicy": "門檻規則", "selfCheck": "自我檢查通過", "app": "程式版本", "destination": "送到", "model": "模型",
    "bytes": "位元組", "masked": "遮掉的資料", "withheld": "沒有送出的檔案", "fingerprint": "問題代號", "mark": "標記",
    "reason": "理由", "rule": "規則", "location": "位置", "kind": "種類", "path": "存到", "cases": "案例數",
    "recall": "召回率", "precision": "精確率", "changes": "變更", "count": "筆數", "name": "名稱",
    "planted": "植入", "caught": "抓到", "weak": "有反應", "missed": "沒抓到",
    **MASK_LABELS,
}


SHARED_KEYS = ("snippet", "message", "title", "symbol", "file_path", "risk", "suggestion", "category", "rule_id", "source",
               "severity", "status", "cwe", "mark")


def _share_strings(rows: list[dict]) -> list[dict]:
    """同樣內容的字串只留一份(第 20 代):三萬多個問題裡,說明、建議、規則代號、檔案路徑大多重複,
    從資料庫讀出來卻是一個問題一份。在背景讀的時候做,不佔畫面的時間。"""
    pool: dict[str, str] = {}
    for d in rows:
        for key in SHARED_KEYS:
            value = d.get(key)
            if type(value) is str:
                d[key] = pool.setdefault(value, value)
    return rows


def _app_active() -> bool:
    return QGuiApplication.applicationState() == Qt.ApplicationState.ApplicationActive


def _alert_if_away() -> None:
    """長時間的工作(檢測、匯出、修改包、備份)做完或失敗時,使用者如果在別的程式,讓工作列上的 Argus 閃爍提醒,
    點回來就停(Windows 的標準提醒方式,不會跳出視窗搶焦點)。"""
    if QGuiApplication.instance() is None or _app_active():
        return
    for window in QGuiApplication.topLevelWindows():
        if window.isVisible():
            window.alert(0)


def _browse_modules(graph: dict, needle: str, expanded: str) -> list[dict]:
    """功能地圖「從程式查」的模組清單:符合篩選字的模組,以及名稱符合的函式(它的模組自動展開)。最多 1,500 列。"""
    nodes, into, out = graph["nodes"], graph["into"], graph["out"]
    rows: list[dict] = []
    for module in sorted((n for n in nodes.values() if n["kind"] == "module"), key=lambda n: n["path"]):
        funcs = [nodes[a] for a, k in into.get(module["id"], ()) if k == "belongs"]
        own = not needle or needle in module["path"].lower() or needle in module["label"].lower()
        hits = [f for f in funcs if needle and (needle in f["label"].lower() or needle in f["sub"].lower())]
        if not own and not hits:
            continue
        folder, _, name = module["path"].rpartition("/")
        folder = folder or "(專案根目錄)"
        opened = expanded == module["id"] or bool(hits)
        rows.append({"id": module["id"], "kind": "module", "label": name, "sub": module["label"],
                     "folder": folder, "count": len(funcs), "depth": 1, "open": opened})
        if opened:
            rows += [{"id": f["id"], "kind": "function", "label": f["label"], "sub": f"第 {f['line']} 行", "folder": folder,
                      "count": len(out.get(f["id"], ())) + len(into.get(f["id"], ())), "depth": 2, "open": False}
                     for f in sorted(funcs if expanded == module["id"] else hits, key=lambda n: n["line"])[:300]]
        if len(rows) >= 1500:
            break
    return rows


def _browse_items(graph: dict, wanted: str, needle: str) -> list[dict]:
    """功能地圖「從程式查」的資料表或資料來源清單,附上幾個寫入、幾個讀取。"""
    nodes, into, out = graph["nodes"], graph["into"], graph["out"]
    rows: list[dict] = []
    for item in sorted((n for n in nodes.values() if n["kind"] == wanted), key=lambda n: n["label"]):
        if needle and needle not in item["label"].lower():
            continue
        writers = sum(1 for _a, k in into.get(item["id"], ()) if k in ("writes", "flows"))
        readers = sum(1 for _b, k in out.get(item["id"], ()) if k in ("reads", "flows"))
        rows.append({"id": item["id"], "kind": wanted, "label": item["label"], "sub": item["sub"], "folder": "",
                     "count": writers + readers, "depth": 1, "open": False, "writers": writers, "readers": readers})
    return rows


def _python_span(rows: list[str], line: int) -> tuple[int, int]:
    """Python 函式從第 line 行開始的範圍(第一行, 最後一行):裝飾器算進來,結尾的空行不算。"""
    start = line
    while start > 1 and rows[start - 2].lstrip().startswith("@"):
        start -= 1
    indent = len(rows[line - 1]) - len(rows[line - 1].lstrip())
    end = line
    for i in range(line, len(rows)):
        body = rows[i]
        if body.strip() and len(body) - len(body.lstrip()) <= indent and not body.lstrip().startswith(("#", ")", "]", "}")):
            break
        end = i + 1
    while end > line and not rows[end - 1].strip():
        end -= 1
    return start, end


def _qml_span(rows: list[str], line: int) -> tuple[int, int]:
    """QML 元件從第 line 行的「{」配對到結束的範圍。"""
    end, depth, opened = line, 0, False
    for i in range(line - 1, len(rows)):
        depth += rows[i].count("{") - rows[i].count("}")
        opened = opened or "{" in rows[i]
        end = i + 1
        if opened and depth <= 0:
            break
    return line, end


def _audit_text(detail: dict, ui_language: str = "zh_TW") -> str:
    from codereview.desktop.i18n import content_language

    if content_language(ui_language) == "en":
        return _audit_text_en(detail, ui_language)
    parts = []
    for key, raw in detail.items():
        value = raw
        if isinstance(value, bool):
            value = "是" if value else "否"
        elif key == "mode":
            value = MODE_LABELS.get(value, value)
        elif key == "gate":
            value = gate_rules.RESULT_LABELS.get(value, value)
        elif isinstance(value, dict):
            value = "、".join(f"{MASK_LABELS.get(k, k)} {v}" for k, v in value.items()) or "無"
        elif isinstance(value, list):
            value = "、".join(str(v) for v in value) or "無"
        parts.append(f"{AUDIT_DETAIL_LABELS.get(key, key)}:{value}")
    return ";".join(parts)


def _audit_text_en(detail: dict, ui_language: str) -> str:
    """稽核紀錄的明細(英文介面;R4-1):欄位名稱、檢測方式、門檻結果、遮掉的資料用介面的翻譯(Backend 情境,
    沒載入時查 backend_<代碼>.json),門檻規則的句子用 POLICY 表;使用者自己寫的字(理由、名稱)照原樣。"""
    from codereview.desktop.i18n import backend_text
    from codereview.desktop.sentences import by_sentence, translate

    def label(text: str) -> str:
        return backend_text(text, ui_language)

    parts = []
    for key, raw in detail.items():
        value = raw
        if isinstance(value, bool):
            value = "yes" if value else "no"
        elif key == "mode":
            value = label(MODE_LABELS.get(value, value))
        elif key == "gate":
            value = label(gate_rules.RESULT_LABELS.get(value, value))
        elif key == "gatePolicy" and isinstance(value, str):
            value = by_sentence(value, "en", "POLICY", "POLICY_PARTS")
        elif isinstance(value, dict):
            value = ", ".join(f"{label(MASK_LABELS.get(k, k))} {v}" for k, v in value.items()) or "none"
        elif isinstance(value, list):
            value = ", ".join(str(v) for v in value) or "none"
        elif isinstance(value, str):
            value = translate(value, "en")
        parts.append(f"{label(AUDIT_DETAIL_LABELS.get(key, key))}: {value}")
    return "; ".join(parts)


WATCH_MAX_FILES = 5000       # 檔案改了自動檢測:最多看這麼多個檔案(第 4 代,第 25 代轉正)
WATCH_QUIET_SECONDS = 120    # 檔案停了這麼久沒再變,才當成改完了
NOTES_LIMIT = 100            # 每個專案最多存幾則問答筆記(第 5 代)
MARK_BATCH_LIMIT = 500       # 一次標記最多幾個(第 4 代)
LARGE_CHANGE_LINES = 400       # 改超過這麼多行,一次審不完(第 3 代,參考 awesome-skills/code-review-skill)

# 沒有這個專案的紀錄時用的粗估:每種方式每個檔案大約多花幾秒(在這台電腦上量過的專案推出來的,只是量級)
PER_FILE_SECONDS = {"quick": 0.0, "dynamic": 2.0, "standard": 20.0, "deep": 34.0, "full": 46.0}


def _fresh_count(h: dict) -> int:
    """歷史清單一列的「新出現」:確認的、沒有標記的新增加復發(和總覽同一批,第 38 代 R8-1)。
    第一次檢測沒有「上一次」,沿用 0;舊的資料沒有 fresh 時用當時存的新增加復發。"""
    stored = h.get("new", 0) + h.get("reappeared", 0)
    return stored if h.get("first") else int(h.get("fresh", stored))


def _brief(d: dict) -> dict:
    """總覽「改了什麼」卡片上的一個問題。"""
    return {"fingerprint": d["fingerprint"], "title": d["title"], "severity": d["severity"],
            "severityLabel": SEVERITY_LABELS[d["severity"]], "location": f"{d['file_path']}:{d['line_start']}",
            "ruleId": d["rule_id"], "version": d.get("firstVersion", 0)}


def _unseen_note(mode: str | None, unseen: int) -> str:
    """改過的程式檔裡,有幾個沒有經過 AI、為什麼。"""
    if not unseen:
        return ""
    if mode not in AI_MODES:
        return f"這次是{MODE_LABELS.get(mode, '')}檢測,沒有 AI 審查:改過的 {unseen} 個程式檔沒有經過 AI。"
    return f"改過的檔案裡有 {unseen} 個這次沒有送給 AI(到達費用上限、被設定排除,或 AI 沒有設定好),只經過規則檢查。"


def _lines_note(lines: dict, sent: bool, language: str = "zh_TW") -> str:
    """改過的行有幾行被實際執行過;沒被執行到的行只經過哪些檢查。English 用 notices_en.LINES_NOTE 的句子
    (可信度頁、總覽都會顯示;R4-1)。"""
    if not (lines.get("known") and lines.get("changed")):
        return ""
    if language == "en":
        return _lines_note_en(lines, sent)
    checks = "規則" + ("與 AI" if sent else "")
    if not lines["dynamic"]:
        return (f"這次改了 {lines['changed']} 行 Python 程式。這次沒有做行為比對,所以這些行只經過{checks}"
                "的檢查;邏輯錯誤(條件寫反、少算一筆)這樣抓不到。")
    blind = lines["changed"] - lines["exercised"]
    head = f"這次改了 {lines['changed']} 行 Python 程式。行為比對用模擬資料實際執行到其中 {lines['exercised']} 行"
    if not blind:
        return head + "。"
    where = ";".join(f"{b['path']} 第 {b['lines']} 行" for b in lines["blind"][:4]) + ("…" if len(lines["blind"]) > 4 else "")
    return head + f";另外 {blind} 行沒有被執行到,只經過{checks}的檢查:" + where + "。"


def _lines_note_en(lines: dict, sent: bool) -> str:
    from codereview.desktop.notices_en import LINES_NOTE as en

    checks = en["checks_ai"] if sent else en["checks"]
    if not lines["dynamic"]:
        return en["static"].format(lines["changed"], checks)
    blind = lines["changed"] - lines["exercised"]
    head = en["head"].format(lines["changed"], lines["exercised"])
    if not blind:
        return head + "."
    where = "; ".join(en["where"].format(b["path"], str(b["lines"]).replace("、", ", "))
                      for b in lines["blind"][:4]) + ("…" if len(lines["blind"]) > 4 else "")
    return head + en["blind"].format(blind, checks, where)


# 總覽「改了什麼」卡片的結論:固定的幾句,介面用 Constants.tx 換成介面的語言
CHANGE_NOTES = {
    "outside": "檢測範圍內的檔案都沒有改過;但有不在檢測範圍的檔案改了,見左邊的說明。",
    "none": "和上一次檢測比,沒有任何檔案改過,所以不會有新的問題。",
    "removed": "和上一版比,只有檔案被刪除,沒有新的問題。",
    "quiet": ("這些檔案改過,但沒有出現新的問題。左邊寫了改過的行裡有幾行被實際執行過;"
              "沒有被執行到的行,邏輯錯誤(條件寫反、少算一筆)仍然可能藏在裡面。"),
}


def _change_note(files: list[dict], fresh: bool, unscanned: bool) -> str:
    """總覽「改了什麼」卡片的結論。"""
    if not files and unscanned:
        return CHANGE_NOTES["outside"]
    if not files:
        return CHANGE_NOTES["none"]
    if not fresh and not [f for f in files if f["kind"] != "removed"] and not unscanned:
        return CHANGE_NOTES["removed"]
    if not fresh:
        return CHANGE_NOTES["quiet"]
    return ""


def estimate_seconds(mode: str, files: int, lines: int, history: list[dict]) -> tuple[int, str]:
    """預估這次檢測要多久。回傳 (秒數, 依據)。

    這個專案用同一種方式檢測過:用最近一次實際花的時間(檔案沒什麼改的話 AI 會沿用上次的結果,通常更快)。
    沒有:用檔案數與行數粗估,誤差可能到兩三倍,畫面上會寫明是粗估。
    """
    same = [row for row in history if row.get("mode") == mode and row.get("seconds", 0) > 0]
    if same:
        return int(same[-1]["seconds"]), f"依這個專案上一次{MODE_LABELS.get(mode, mode)}檢測實際花的時間"
    base = 8 + lines / 2900
    return int(base + files * PER_FILE_SECONDS.get(mode, 0.0)), "依檔案數與行數粗估,誤差可能到兩三倍;檢測過一次之後會改用實際花的時間"


_RUNNING_THREADS: set = set()


_handoff_lock = threading.Lock()
_handoff = {"users": 0, "previous": 0.005}


@contextmanager
def quick_handoff():
    """背景執行緒在算的時候,畫面的執行緒每次呼叫 Python(屬性、通知)都要等它讓出 GIL:預設最多等 5 毫秒,
    一格畫面裡有幾十次呼叫就會停住。有背景計算的這段時間把讓出的間隔縮短;幾個同時在算時,最後一個算完才還原。"""
    with _handoff_lock:
        if _handoff["users"] == 0:
            _handoff["previous"] = sys.getswitchinterval()
            sys.setswitchinterval(min(_handoff["previous"], 0.0002))
        _handoff["users"] += 1
    try:
        yield
    finally:
        with _handoff_lock:
            _handoff["users"] -= 1
            if _handoff["users"] == 0:
                sys.setswitchinterval(_handoff["previous"])


class SafeThread(QThread):
    """背景執行緒。跑完之前一直留著參照:如果 Python 這邊已經沒有人參照它(例如換了要算的東西,舊的被換掉),
    Qt 的執行緒物件會在還在跑的時候被刪掉,Qt 就直接讓整個程式結束(QThread: Destroyed while thread is still running)。"""

    def start(self, *args) -> None:
        _RUNNING_THREADS.add(self)
        self.finished.connect(self._release)
        super().start(*args)

    def _release(self) -> None:
        _RUNNING_THREADS.discard(self)


def wait_for_threads(seconds: float = 3.0) -> bool:
    """程式要結束時:請還在跑的背景執行緒停下來,最多等 seconds 秒。回傳是不是全部都停了。"""
    import time

    end = time.monotonic() + seconds
    for thread in list(_RUNNING_THREADS):
        thread.requestInterruption()
    for thread in list(_RUNNING_THREADS):
        left = max(0, int((end - time.monotonic()) * 1000))
        if thread.isRunning():
            thread.wait(left)
    return not any(thread.isRunning() for thread in list(_RUNNING_THREADS))


class SeededWorker(SafeThread):
    done = Signal("QVariantMap")
    failed = Signal(str)
    stepped = Signal(str)

    def __init__(self, root: str, mode: str = "quick", provider_factory=None):
        super().__init__()
        self.root, self.mode, self.provider_factory = root, mode, provider_factory

    def run(self) -> None:
        try:
            provider = self.provider_factory() if self.mode in AI_MODES and self.provider_factory else None
            self.done.emit(trust_seeded.run(self.root, mode=self.mode if provider else "quick", provider=provider,
                                            progress=self.stepped.emit))
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class BenchmarkWorker(SafeThread):
    done = Signal("QVariantMap")
    failed = Signal(str)

    def run(self) -> None:
        try:
            self.done.emit(trust_benchmark.run())
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上
            self.failed.emit(f"{type(exc).__name__}: {exc}")
_AI_PROGRESS = re.compile(r"AI 審查 (\d+)/(\d+)")


def stage_index(stage: str) -> int:
    for i, name in enumerate(STAGES):
        if stage.startswith(name):
            return i
    return -1


def stage_percent(stage: str) -> float:
    """整體進度 0–1。AI 審查佔中間最大一段,依「第幾個檔案」推進。"""
    index = stage_index(stage)
    if index < 0:
        return 0.0
    match = _AI_PROGRESS.match(stage)
    if match:
        return 0.2 + 0.7 * int(match.group(1)) / max(int(match.group(2)), 1)
    return {0: 0.03, 1: 0.07, 2: 0.10, 3: 0.13, 4: 0.17, 5: 0.2, 6: 0.93, 7: 0.97}[index]


def system_prefers_reduced_motion() -> bool:
    """Windows「顯示動畫」關閉時回傳 True。"""
    if os.name != "nt":
        return False
    try:
        enabled = ctypes.c_bool()
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(enabled), 0)  # SPI_GETCLIENTAREAANIMATION
        return not enabled.value
    except (AttributeError, OSError):
        return False


from codereview.desktop.scan_process import ScanCancelled, child as scan_child  # noqa: E402


STAGE_WEIGHTS = [3, 5, 3, 12, 7, 60, 5, 5]      # 各階段佔整體進度的比重(AI 審查最久)
LOG_ROLES = ["time", "stage", "level", "text"]
LOG_LIMIT = 5000


class LogModel(QAbstractListModel):
    """檢測過程的逐行紀錄。只往後加;超過上限時丟掉最舊的。"""
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lines: list[dict] = []

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._lines)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._lines):
            return None
        key = LOG_ROLES[role - Qt.UserRole - 1] if role > Qt.UserRole else "text"
        value = self._lines[index.row()][key]
        owner = self.parent()
        if key in ("text", "stage") and hasattr(owner, "_ui_text"):   # 換成介面語言(繁體中文原樣)
            return owner._ui_text(value)
        return value

    def roleNames(self):
        return {Qt.UserRole + 1 + i: QByteArray(name.encode()) for i, name in enumerate(LOG_ROLES)}

    count = Property(int, lambda s: len(s._lines), notify=countChanged)

    def lines(self) -> list[dict]:
        return list(self._lines)

    def clear(self) -> None:
        self.beginResetModel()
        self._lines = []
        self.endResetModel()
        self.countChanged.emit()

    def append(self, stage: str, level: str, text: str) -> None:
        if len(self._lines) >= LOG_LIMIT:
            self.beginRemoveRows(QModelIndex(), 0, 0)
            self._lines.pop(0)
            self.endRemoveRows()
        row = len(self._lines)
        self.beginInsertRows(QModelIndex(), row, row)
        self._lines.append({"time": datetime.now().astimezone().strftime("%H:%M:%S"), "stage": stage, "level": level, "text": text})
        self.endInsertRows()
        self.countChanged.emit()


NEURO_ROLES = ["path", "label", "district", "language", "loc", "size", "risk", "issues", "severity", "category",
               "core", "usedBy", "dependsOn", "level", "hot", "focus",
               "sx", "sy", "sz", "kx", "ky", "kz", "vx", "vy", "vz"]


class NeuroModel(QAbstractListModel):
    """立體網狀圖的節點(檔案)。檢測中只更新有變的那一個,不重建整個場景。"""
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._blocks: list[dict] = []
        self._index: dict[str, int] = {}

    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._blocks)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._blocks):
            return None
        return self._blocks[index.row()][NEURO_ROLES[role - Qt.UserRole - 1] if role > Qt.UserRole else "label"]

    def roleNames(self):
        return {Qt.UserRole + 1 + i: QByteArray(name.encode()) for i, name in enumerate(NEURO_ROLES)}

    count = Property(int, lambda s: len(s._blocks), notify=countChanged)

    def blocks(self) -> list[dict]:
        return self._blocks

    def row_of(self, path: str) -> int:
        return self._index.get(path, -1)

    def block(self, path: str) -> dict:
        row = self._index.get(path)
        return self._blocks[row] if row is not None else {}

    def set_blocks(self, blocks: list[dict]) -> None:
        if blocks and [b["path"] for b in blocks] == [b["path"] for b in self._blocks]:
            # 同一批檔案:只更新有變的欄位,畫面上的節點不用整批重建(檢測結束時才不會卡一下)
            for block in blocks:
                self.update(block["path"], **{k: v for k, v in block.items() if k != "path"})
            return
        self.beginResetModel()
        self._blocks = blocks
        self._index = {b["path"]: i for i, b in enumerate(blocks)}
        self.endResetModel()
        self.countChanged.emit()

    def update(self, path: str, **fields) -> None:
        row = self._index.get(path)
        if row is None:
            return
        block = self._blocks[row]
        changed = [key for key, value in fields.items() if key in NEURO_ROLES and block.get(key) != value]
        block.update({key: value for key, value in fields.items() if key not in NEURO_ROLES})
        if not changed:
            return
        block.update(fields)
        index = self.index(row)
        self.dataChanged.emit(index, index, [Qt.UserRole + 1 + NEURO_ROLES.index(key) for key in changed])


TRIAL_OPS = {"sql": "資料庫查詢", "command": "系統指令", "file": "檔案", "code": "執行程式碼",
             "deserialize": "反序列化", "html": "輸出 HTML", "network": "對外連線", "db-connect": "連線資料庫",
             "db-commit": "寫入資料庫", "db-rollback": "復原資料庫"}
TRIAL_OPS_EN = {"sql": "Database query", "command": "System command", "file": "File", "code": "Run code",
                "deserialize": "Deserialize", "html": "HTML output", "network": "Outside connection",
                "db-connect": "Connect to database", "db-commit": "Write to database", "db-rollback": "Roll back database"}
# 測試頁「匯出紀錄」的 Markdown(Backend.trial_report):繁體中文與 English 各一份,英文的用字和測試頁一樣(R1-1)
TRIAL_REPORT = {"title": "# 模擬資料測試紀錄:{}",
                "intro": "在專案的暫存副本與模擬環境裡執行。資料庫、系統指令、網路都是模擬的,沒有動到真正的專案。",
                "where": "- 位置:`{}`", "issue": "- 檢測出的問題:[{}] {}(第 {} 行)", "case": "### {}:{}",
                "notRun": "還沒執行", "summary": "- 結論:{}", "returned": "- 回傳:`{}`", "error": "- 例外:{}",
                "op": "- {}{}:`{}`", "flagged": "【問題】"}
TRIAL_REPORT_EN = {"title": "# Mock data test log: {}",
                   "intro": "Run in a temporary copy of the project with a simulated environment. The database, system "
                            "commands and network are simulated, so the real project was untouched.",
                   "where": "- Location: `{}`", "issue": "- Issue found in this function: [{}] {} (line {})",
                   "case": "### {}: {}", "notRun": "Not run yet", "summary": "- Result: {}",
                   "returned": "- Return value: `{}`", "error": "- Exception: {}", "op": "- {}{}: `{}`",
                   "flagged": "[Issue] "}


class TrialWorker(SafeThread):
    """在專案的暫存副本裡,依序執行幾組模擬資料。每一批都重新複製一次,跑完就刪掉副本。"""
    started_case = Signal(str, str)
    finished_case = Signal(str, str, "QVariantMap")
    failed = Signal(str)

    def __init__(self, root: str, jobs: list[tuple[str, str, str, str, dict]]):
        super().__init__()
        self.root, self.jobs = root, jobs

    def run(self) -> None:
        sandbox = None
        try:
            sandbox = trial_runner.prepare_sandbox(self.root)
            for symbol, case_id, module, function, spec in self.jobs:
                self.started_case.emit(symbol, case_id)
                self.finished_case.emit(symbol, case_id, trial_runner.run_case(sandbox, module, function, spec))
        except Exception as exc:                               # noqa: BLE001 - 回報給畫面,不讓執行緒默默結束
            self.failed.emit(f"{type(exc).__name__}: {exc}")
        finally:
            trial_runner.remove_sandbox(sandbox)


class ScanWorker(SafeThread):
    progressed = Signal(str)
    detailed = Signal("QVariantMap")
    batched = Signal(list)          # 幾十毫秒內累積的事件一次送出:[("stage", 名稱) 或 ("detail", 事件)]
    succeeded = Signal(int)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, root: str, store: Store, mode: str, provider_factory, options: ScanOptions,
                 isolate: bool = False, settings_path: Path | None = None):
        super().__init__()
        self.root, self.store, self.mode, self.provider_factory = root, store, mode, provider_factory
        self.options = options
        self.cancel_requested = False
        # isolate:檢測放到另一個行程跑(見 scan_process.py),畫面才不會被拖慢。這個執行緒只負責讀事件。
        self.isolate, self.settings_path = isolate, settings_path
        self._cancel_event = None
        self.failure: dict = {}              # 失敗時的細節:{message, type, stage, item, traceback}
        self._cancel_at = 0.0                # 什麼時候要求取消的
        self._last_stage = ""                # 檢測行程最後回報的步驟
        self._pending: list = []
        self._flushed = 0.0

    def request_cancel(self) -> None:
        self.cancel_requested = True
        self._cancel_at = self._cancel_at or time.monotonic()
        if self._cancel_event is not None:
            self._cancel_event.set()

    def _run_isolated(self) -> None:
        import multiprocessing
        from dataclasses import asdict

        context = multiprocessing.get_context("spawn")
        receiver, sender = context.Pipe(duplex=False)
        self._cancel_event = context.Event()
        if self.cancel_requested:
            self._cancel_event.set()
        process = context.Process(
            target=scan_child, daemon=True,
            args=(sender, self.root, self.mode, self.store.engine.url.render_as_string(hide_password=False),
                  str(self.settings_path) if self.settings_path else None, asdict(self.options), self._cancel_event))
        process.start()
        sender.close()
        finished = False
        try:
            while True:
                try:
                    ready = receiver.poll(0.2)              # 等事件的時候不佔用 Python 的鎖
                except (EOFError, OSError):                 # Windows:行程沒送結果就結束時,poll 直接丟 BrokenPipeError
                    break                                   # 當成「沒有回報結果就結束」,下面照樣診斷、通知失敗
                if not ready:
                    if self._should_force_stop(process):
                        process.terminate()
                        finished = True
                        self.cancelled.emit()
                        break
                    continue
                try:
                    kind, payload = receiver.recv()
                except (EOFError, OSError):
                    break
                if kind == "batch":
                    self._last_stage = next((p for k, p in reversed(payload) if k == "stage"), self._last_stage)
                    self.batched.emit(payload)
                    continue
                finished = True
                if kind == "done":
                    self.succeeded.emit(payload)
                elif kind == "cancelled":
                    self.cancelled.emit()
                else:
                    self.failure = payload if isinstance(payload, dict) else {"message": str(payload)}
                    self.failure.setdefault("stage", self._last_stage)
                    self.failed.emit(self.failure.get("message", ""))
                break
        finally:
            receiver.close()
            process.join(5)
            if process.is_alive():
                process.terminate()
        if not finished:
            self._report_exit(process)

    def _report_exit(self, process) -> None:
        """檢測行程沒有回報結果就結束了:讀結束代碼與它留下的錯誤輸出,記成失敗並通知畫面。"""
        code = process.exitcode
        # 0xC0000017(記憶體不足)、0xC0000409 這類是 Windows 直接結束行程的代碼
        hint = "可能是記憶體不足。" if code in (-1073741801, 3221225495) else ""
        # 檢測行程把錯誤輸出寫在檔案裡(見 scan_process._capture_stderr):讀回最後一段,才知道它最後發生了什麼
        tail = ""
        try:
            from codereview.desktop.scan_process import stderr_path

            tail = stderr_path(process.pid).read_text(encoding="utf-8", errors="replace")[-8000:].strip()
        except (OSError, ValueError):
            tail = ""
        if "MemoryError" in tail and not hint:
            hint = "原因是記憶體不足。"
        message = f"檢測行程沒有回報結果就結束了(結束代碼 {code})。{hint}"
        self.failure = {"message": message, "type": "ProcessExit", "stage": self._last_stage, "item": "",
                        "traceback": tail or "檢測行程在沒有送出錯誤細節的情況下結束,也沒有留下錯誤輸出,"
                                             "通常是行程被系統直接終止(記憶體不足、被防毒軟體或工作管理員結束)。"}
        self.failed.emit(message)

    FORCE_STOP_AFTER = 6.0      # 要求取消之後,檢測行程超過幾秒還沒停下來,就直接結束它

    def _should_force_stop(self, process) -> bool:
        """取消之後檢測行程一直沒停(例如卡在某個外部工具或很大的檔案),就直接結束它。
        正在存結果的時候不這樣做:存到一半被中斷的話,資料庫會自己退回,但寧可等它存完。"""
        return (self.cancel_requested and process.is_alive() and self._last_stage != "儲存結果"
                and time.monotonic() - self._cancel_at > self.FORCE_STOP_AFTER)

    # 檢測會送出幾百個小事件。每送一個,畫面的執行緒就要和檢測的執行緒搶一次 Python 的鎖,畫面會一頓一頓。
    # 所以先累積,大約每 80 毫秒一次送出。
    def _queue(self, kind: str, payload) -> None:
        self._pending.append((kind, payload))
        if time.monotonic() - self._flushed >= 0.08 or len(self._pending) >= 400:
            self._flush()

    def _flush(self) -> None:
        if self._pending:
            events, self._pending = self._pending, []
            self.batched.emit(events)
        self._flushed = time.monotonic()

    def _progress(self, stage: str) -> None:
        if self.cancel_requested:
            raise ScanCancelled
        self._last_stage = stage
        self._queue("stage", stage)

    def run(self) -> None:
        if self.isolate:
            self._run_isolated()
            return
        from codereview import cancel

        cancel.install(lambda: self.cancel_requested)
        try:
            provider = self.provider_factory() if self.mode in AI_MODES else None
            result = run_scan(self.root, self.store, mode=self.mode, provider=provider,
                              progress=self._progress, options=self.options,
                              detail=lambda event: self._queue("detail", event))
            self._flush()
            self.succeeded.emit(result.scan_id)
        except ScanCancelled:
            self._flush()
            self.cancelled.emit()
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上,並存進紀錄
            from codereview.desktop.scan_process import failure_detail

            self._flush()
            self.failure = failure_detail(exc, self._last_stage, "")
            self.failed.emit(self.failure["message"])
        finally:
            cancel.install(None)


class QuestionWorker(SafeThread):
    answered = Signal(str, "QVariantMap")
    failed = Signal(str, str)

    def __init__(self, question: str, context: str, provider_factory, language: str = "zh_TW"):
        super().__init__()
        self.question, self.context, self.provider_factory = question, context, provider_factory
        self.language = language                 # 回答用的語言(跟著介面)

    def run(self) -> None:
        try:
            answer, _usage = extras.answer_question(self.provider_factory(), self.question, self.context, self.language)
            self.answered.emit(self.question, answer)
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上
            self.failed.emit(self.question, f"{type(exc).__name__}: {exc}")


class CallWorker(SafeThread):
    """在背景執行一個計算,做完把結果送回來(畫面那邊用 _background 記住)。"""
    done = Signal(str, object, object)

    def __init__(self, name: str, key, compute):
        super().__init__()
        self.name, self.key, self.compute = name, key, compute

    def run(self) -> None:
        try:
            with quick_handoff():
                value = self.compute()
        except Exception as exc:  # noqa: BLE001 - 算不出來就給空的結果,不能讓畫面壞掉
            value = {"error": f"{type(exc).__name__}: {exc}"}
        self.done.emit(self.name, self.key, value)


def discover_isolated(root: str, files: list[dict]) -> list[dict]:
    """在另一個行程找測試頁的函式(第 38 代第 10 輪)。大專案要 ast.parse 四千多個檔案,在背景執行緒做也會和畫面搶
    Python 的鎖(compile 整個檔案做完才放),設定頁等每次呼叫 Python 都要排隊,切換一次停 0.66–0.94 秒。
    子行程開不起來(例如沒有權限)時才退回在這個執行緒做。"""
    import multiprocessing
    from concurrent.futures import ProcessPoolExecutor

    slim = [{"path": f["path"], "language": f.get("language")} for f in files if f.get("language") == "python"]
    try:
        with ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn")) as pool:
            return pool.submit(trial_cases.discover_functions, str(root), slim).result(timeout=600)
    except Exception:  # noqa: BLE001 - 子行程失敗就在這裡做,結果一樣,只是會和畫面搶鎖
        return trial_cases.discover_functions(root, slim)


class TrialPoolWorker(SafeThread):
    """測試頁要的函式清單:讀完專案的每個 Python 檔才知道,大型專案要好幾秒,所以在背景做。"""
    found = Signal(str, object, int)          # object:直接交 Python 的清單(幾千個函式轉成 QVariant 要好幾秒)

    def __init__(self, root: str, files: list[dict], rows: list[dict]):
        super().__init__()
        self.root, self.files, self.rows = root, files, rows

    def run(self) -> None:
        try:
            functions = discover_isolated(self.root, self.files) if Path(self.root).is_dir() else []
        except Exception:  # noqa: BLE001 - 讀不到就當沒有,不能讓畫面壞掉
            functions = []
        index = trial_cases.open_by_file(self.rows)
        self.found.emit(self.root, functions, sum(1 for f in functions if trial_cases.issues_of(f, index)))


class ModuleRankWorker(SafeThread):
    """請 AI 排出最需要檢測的模組(只送統計數字,不送程式碼)。"""
    ranked = Signal("QVariantList")
    failed = Signal(str)

    def __init__(self, modules: list[dict], provider_factory):
        super().__init__()
        self.modules, self.provider_factory = modules, provider_factory

    def run(self) -> None:
        try:
            ranking, _usage = extras.rank_modules(self.provider_factory(), self.modules)
            self.ranked.emit(ranking)
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class ClaimReviewWorker(SafeThread):
    """讓 AI 複核修改回報裡「誤報」與「接受風險」的理由。"""
    done = Signal("QVariantList", float)
    failed = Signal(str)

    def __init__(self, results: list, findings: list, root: str, provider_factory, lang: str = "zh_TW"):
        super().__init__()
        self.results, self.findings, self.root, self.provider_factory = results, findings, root, provider_factory
        self.lang = lang                                  # AI 的說明用介面語言寫

    def run(self) -> None:
        try:
            provider = self.provider_factory()
            if provider is None:
                self.failed.emit("沒有設定 AI")
                return
            results, cost = fixreport.review_claims(provider, [dict(r) for r in self.results], self.findings, self.root,
                                                 lang=self.lang)
            self.done.emit(results, cost)
        except Exception as exc:  # noqa: BLE001 - 錯誤要顯示在介面上
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class PreviewWorker(SafeThread):
    """檢測前先看一下專案:有幾個檔案、哪些語言、具備哪些條件。"""
    done = Signal(str, "QVariantMap")

    def __init__(self, root: str, excludes: tuple[str, ...] = ()):
        super().__init__()
        self.root, self.excludes = root, excludes

    def run(self) -> None:
        info = {"files": 0, "lines": 0, "bytes": 0, "languages": [], "has": [], "counts": {}, "skipped": 0, "unsupported": {}}
        try:
            root = Path(self.root)
            unsupported: dict[str, int] = {}
            found, skipped = discover_report(root, self.excludes, unsupported)
            files = [f for f in found if f.language in CODE_LANGUAGES]
            counts: dict[str, int] = {}
            for f in found:
                counts[f.language] = counts.get(f.language, 0) + 1
            info = {"files": len(files), "lines": sum(f.loc for f in files),
                    "bytes": sum((root / f.path).stat().st_size for f in files),
                    "languages": sorted(counts), "has": sorted(project_traits(root, found)),
                    "counts": counts, "skipped": sum(1 for s in skipped if not s.get("folder")), "unsupported": unsupported,
                    # 第 38 代:預設不檢測的資料夾(.claude、.work、site-packages、備份、巢狀的 worktree…),檢測前的檢查列出來
                    "excludedDirs": [{"path": d["path"], "reason": d["reason"]} for d in excluded_folders(skipped)][:200],
                    # 第 18 代:「這個分支」的範圍要認得腳本、notebook、樣板(程式檔已經在 hashes 裡,不重複存)
                    "found": [f.path for f in found if f.language not in CODE_LANGUAGES],
                    "hashes": {f.path: [f.sha256, f.loc] for f in files}}
        except OSError:
            pass
        finally:                                    # 其他例外照樣往外丟(會記下來),但畫面一定收得到結果,不會一直等
            self.done.emit(self.root, info)


def _excluded_rows(excludes: list[str], defaults: list[str]) -> list[dict]:
    """檢測前的檢查:專案設定排除的資料夾,以及預設不檢測的資料夾(第 38 代:代理的工作資料夾、草稿、
    第三方套件、備份、巢狀的 worktree;預覽時找到的)。"""
    rows = []
    if excludes:
        rows.append({"level": "ok", "text": f"排除的資料夾 {len(excludes)} 個:" + "、".join(excludes[:4]) + ("…" if len(excludes) > 4 else "")})
    if defaults:
        rows.append({"level": "ok", "text": f"預設不檢測的資料夾 {len(defaults)} 個:" + "、".join(defaults[:4])
                     + ("…" if len(defaults) > 4 else "") + "(複本、草稿、第三方套件;要檢測請寫在 .argus.toml 的 include)"})
    return rows


RUN_OUTCOMES = {"running": "執行中", "succeeded": "成功", "partial": "完成,部分檢查失敗", "failed": "失敗",
               "cancelled": "已取消", "interrupted": "中斷"}
FINDINGS_MODES = ("list", "orbit", "progress")       # 清單、狀態圖、修改進程圖


def _mark_age(rows: list[dict], first_seen: dict, finished: dict, scan_id) -> None:
    """每個問題放了幾天(ageDays)與是不是放太久(overdue;第 7 代)。算法在 aging(HTML 報告用同一套)。"""
    from codereview import aging

    days = aging.days_open([d["fingerprint"] for d in rows], first_seen, finished, scan_id)
    for d in rows:
        d.update(ageDays=days[d["fingerprint"]], overdue=aging.is_overdue(d, days[d["fingerprint"]]))


IMPORT_KEYS = ("fingerprint", "severity", "rule_id", "title", "message", "file_path", "line_start", "source", "category")


def _usable_import(d) -> bool:
    """存在專案設定裡的匯入結果(第 7 代):欄位不齊、嚴重度不認得的不放進清單(設定檔被手動改壞時不會讓清單出錯)。"""
    from codereview.models import SEVERITY_LABELS

    return (isinstance(d, dict) and all(d.get(k) not in (None, "") for k in IMPORT_KEYS)
            and d["severity"] in SEVERITY_LABELS and isinstance(d["line_start"], int) and d.get("source") == "import")


def _this_week() -> str:
    """今天是哪一年的第幾週(ISO,週一開始),例如 2026-W49。"""
    from datetime import date

    year, week, _day = date.today().isocalendar()
    return f"{year}-W{week:02d}"


def _apply_snoozes(rows: list[dict], snoozed: dict) -> None:
    """暫緩到某一天的問題(第 7 代):日期還沒到就記上 snoozedUntil;過了就自動回到清單。"""
    from datetime import date

    today = date.today().isoformat()
    for d in rows:
        until = snoozed.get(d["fingerprint"], "") if isinstance(snoozed, dict) else ""
        d["snoozedUntil"] = until if isinstance(until, str) and until > today else ""


def _share_grades(grades: dict) -> dict:
    """可信度分級(每個問題一筆)裡重複的說明共用同一份(第 31 代)。
    檢測紀錄是 JSON,讀進來時每一筆的「依據」都是新的字串;3 萬多個問題的依據其實只有幾十種句子,
    大專案打開時光這裡就佔 50 多 MB。就地換成共用的字串與清單,原本的那些就釋放了。"""
    lists: dict[tuple, list] = {}
    for grade in grades.values():
        if not isinstance(grade, dict):
            continue
        for key in ("basis", "sources"):
            value = grade.get(key)
            if isinstance(value, list) and all(isinstance(v, str) for v in value):
                shared = tuple(sys.intern(v) for v in value)
                grade[key] = lists.setdefault(shared, list(shared))
        for key in ("tier", "label"):
            if isinstance(grade.get(key), str):
                grade[key] = sys.intern(grade[key])
    return grades

_FIX_AT = re.compile(r"出事的地方在 ?(?:(?P<file>[^\s:,]+?) )?第 (?P<line>\d+) 行")
FIX_AT_LINES = 3


def fix_location(project: str, row: dict) -> dict:
    """跨檔案(或經過另一個函式)的問題:出事的那一行前後幾行(第 30 代)。只讀專案裡的檔案,讀不到回傳空的。"""
    found = _FIX_AT.match(row.get("suggestion") or "")
    if not found or not project:
        return {}
    relative = (found.group("file") or row.get("file_path", "")).replace("\\", "/")
    target = (Path(project) / relative).resolve()
    if ".." in relative.split("/") or not target.is_file() or Path(project).resolve() not in target.parents:
        return {}
    try:
        lines = target.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return {}
    number = int(found.group("line"))
    start, end = max(1, number - FIX_AT_LINES), min(len(lines), number + FIX_AT_LINES)
    from codereview.ai.redact import mask_secrets

    snippet = "\n".join(f"{i:>5}  {lines[i - 1]}" for i in range(start, end + 1))
    return {"path": relative, "line": number, "code": mask_secrets(snippet)} if lines else {}

# 檔案對話框的標題與檔案類型(第 36 代 R5-1):跟著介面語言,翻譯在 ui/i18n/backend_<代碼>.json(Backend 情境)
FILE_DIALOG_LABELS = (
    "匯出 SBOM", "匯出稽核紀錄", "匯出診斷包", "備份檢測紀錄", "從備份還原", "選擇專案的程式碼資料夾",
    "選擇要檢測的程式碼資料夾", "匯入其他工具的 SARIF 結果", "匯出{}", "匯出專案管制表", "匯出修改結果報告",
    "匯出延伸修改包(第 {} 輪,{} 個問題)", "匯出給 AI 代理的修改工作單", "選一個資料夾存放全部的修改包",
    "匯入 AI 代理的修改回報", "所有檔案", "存成 pytest 測試檔", "匯出測試紀錄", "匯出問題清單",
    "匯出 Excel 問題清單", "匯出 PDF 摘要", "匯出 JSON",
    "修改進度總表", "未解決問題清單", "標記清冊", "問題追蹤全紀錄", "追蹤總表",
)


FLOW_GRAPH_INFO = ("hidden", "tables", "tablesTotal", "testModules", "testsHidden", "rows")


class Backend(QObject):
    changed = Signal()
    scanFinished = Signal()
    scanTick = Signal()              # 檢測進度有更新(只有進度相關的畫面要重算)
    # 常按的動作各有自己的訊號:換頁、選問題、改篩選時只重算相關的屬性。
    # changed 仍然代表「全部都可能變了」,它發出時這三個也會跟著發出。
    pageChanged = Signal()
    selectionChanged = Signal()
    filterChanged = Signal()
    sidebarChanged = Signal()        # 側邊欄收合;只有它自己要重畫,不帶動整個畫面
    scopeChanged = Signal()          # 檢測台的範圍(勾選模組、檔案、快選)變了:只有檢測台要重算
    jobChanged = Signal()            # 背景工作(匯出、修改包、備份…)開始或結束
    poked = Signal()                 # 使用者按下了畫面上任何一個按鈕(側欄的晶體會閃一下白光)
    openingChanged = Signal()        # 正在開啟哪個專案(只有側欄的晶體與那一列要重畫)
    neuroChanged = Signal()          # 網狀圖的節點位置或連線換了
    makeRoom = Signal()              # 立體圖要建立了:沒在看的頁(release: true)先拿掉,記憶體給立體圖用(R10-1)
    neuroGrown = Signal()            # 多長出幾條連線,或正在檢查的節點換了
    trialChanged = Signal()          # 測試頁的資料(函式清單、模擬資料、執行結果);changed 發出時也會跟著發出
    backgroundChanged = Signal()     # 背景算好的費用、管制表、系統架構(changed 發出時也會跟著發出)
    # 這次檢測的大份資料(幾千筆資料流、幾百張資料表,各幾 MB)換了一份才發出。它們掛在 changed 上時,
    # 畫面每次更新都要把整份資料重新搬到 QML,資料表的卡片也全部重建(大專案每次 0.2 到 0.3 秒)
    scanDataChanged = Signal()

    def __init__(self, store: Store, provider_factory=None, settings: Settings | None = None, parent=None,
                 isolate: bool = False):
        super().__init__(parent)
        self._store = store
        self._settings = settings or Settings(None)
        self._sidebar_collapsed = self._settings.values.get("sidebar_collapsed", "0") == "1"
        # 檢測放到另一個行程跑(正式執行時開啟)。自訂 provider_factory(測試用的假 AI)沒辦法送到另一個行程,只能同行程
        self._isolate = isolate and provider_factory is None
        self._provider_factory = provider_factory or self._settings.make_provider
        self._findings = FindingsModel(self)
        self._findings.language = self._lang()
        self._log = LogModel(self)
        self._neuro = NeuroModel(self)
        self._neuro_meta = {"edges": [], "mesh": {"outer": [], "inner": []}, "coreRadius": 0.0, "shell": 3.0,
                            "hasCore": False,
                            "groups": {"structure": [], "category": [], "severity": []},
                            "radius": 4.0, "hidden": 0, "total": 0}
        self._neuro_focus = ""
        self._neuro_src: tuple = ([], [], None, 0)    # 網狀圖用的 (檔案, 連線, 問題, 階段):找沒畫出來的檔案時用
        self._neuro_facts: dict | None = None
        # 整理記憶體(R5-1):拿掉立體場景之後,JavaScript 的垃圾回收加上繪圖快取的釋放;幾個要求併成一次
        self._qml_engine = None                     # create_engine 填進來
        self._tidy_graphics = False
        self._tidy_timer = QTimer(self)
        self._tidy_timer.setSingleShot(True)
        self._tidy_timer.setInterval(800)           # 等拿掉的場景真的刪掉、繪圖執行緒也放掉它的東西再整理
        self._tidy_timer.timeout.connect(self._tidy_now)
        self._edges_shown = 0
        self._project_cache: list[dict] | None = None
        self._cache: dict = {}
        self._threads: set = set()
        self._trial_functions: list[dict] | None = None
        self._trial_pool_worker: TrialPoolWorker | None = None
        self._bg_workers: dict[str, CallWorker] = {}       # 正在背景算的(名稱 → 執行緒)
        self._bg_failed: dict[str, tuple] = {}             # 背景計算失敗的(名稱 → (鍵, 時間, 原因)),冷卻時間內不重算
        self._feature = {"selected": "", "depth": 2, "screen": ""}
        self._incident_dirty = False                         # 有新的異常紀錄:每秒最多通知畫面一次
        incidents.on_change(self._mark_incident_dirty)     # 弱參照:這個畫面物件不在了就自動移除
        self._incident_timer = QTimer(self)
        self._incident_timer.setInterval(1000)
        self._incident_timer.timeout.connect(self._incident_tick)
        self._incident_timer.start()
        self._watch_state: dict = {}
        self._noise_hints: dict = {}
        self._schedule_timer = QTimer(self)                  # 定時檢測:每分鐘看一次是不是到了
        self._schedule_timer.setInterval(60_000)
        self._schedule_timer.timeout.connect(lambda: self._check_schedule() or self._check_watch())
        self._schedule_timer.start()
        self._feature_cache: Path | None = None
        self._feature_timer = QTimer(self)
        self._feature_timer.setInterval(300)
        self._feature_timer.timeout.connect(self._feature_tick)
        self._liveui = {"state": "off", "reason": "", "width": 0, "height": 0}   # 可以操作的專案介面(另一個行程)
        self._live_process: QProcess | None = None
        self._live_width = 640
        self._live_retired: list = []
        self._thumb_lock = threading.Lock()                  # 畫面清單的縮圖:排隊一個一個畫
        self._thumb_queue: list = []
        self._thumb_failed: set = set()
        self._thumb_thread: threading.Thread | None = None
        self._thumb_rev = 0
        self._live_window: QWindow | None = None
        self._live_work: Path | None = None
        self._live_worker: CallWorker | None = None
        self._live_buffer = b""   # 功能地圖:選到的節點、往外幾階、左邊在看哪個畫面
        self._trial_with_issues = 0
        self._trial_rows: list[dict] = []
        self._trial_database: dict | None = None
        self._trial_symbol = ""
        self._trial_worker: TrialWorker | None = None
        self._benchmark_worker: BenchmarkWorker | None = None
        self._seeded_worker: SeededWorker | None = None
        self._seeded_step = ""
        self._seeded_started = 0.0
        self._seeded_with_ai = False
        self._scan_started = 0.0
        self._scan_plan: dict = {}
        self._ai_clock: dict = {"started": None, "finished": None, "doneLines": 0, "current": "", "fresh": False}
        self._scan_estimate = (0, "")
        self._clock = QTimer(self)               # 檢測中每秒更新一次「已經跑了多久」
        self._clock.setInterval(1000)
        self._clock.timeout.connect(lambda: self.scanTick.emit() if self._state == "scanning" else self._clock.stop())
        self._seeded_timer = QTimer(self)
        self._seeded_timer.setInterval(1000)
        self._seeded_timer.timeout.connect(self.seededTick.emit)
        self._audit_rev = 0
        self._scan_root = ""                     # 正在檢測的專案(沒有在檢測時是空的)
        self._flow_rows: list[dict] = []
        self._call_chain: dict = {}
        self._import_report: dict = {"open": False, "items": [], "counts": {}, "problems": []}
        self._loop: dict = {"states": {}, "round": 0}
        self._batch_filter = ""
        self._last_batch = ""
        self._scan_purpose = "full"
        self._purpose_list: list[str] = []
        self._next_purpose = "full"
        self._purpose_waiting = 0
        self._scan_was_present = False
        self._loop_rev = 0
        self._mark_rev = 0                      # 問題的標記每變一次就加一:清單的版本不必每次掃過幾萬筆
        self._batch_rev = 0
        self._timing_rev = 0
        self._findings_mode = "list"
        self._claim_worker = None
        self._flow_node = ""
        self._flow_hide_tests = False            # 資料流向圖不畫測試檔(R7-1)
        self._grow = QTimer(self)               # 檢測中連線一條一條長出來
        self._grow.setInterval(90)
        self._grow.timeout.connect(self._grow_edges)
        self._stages: list[dict] = self._blank_stages()
        self._stage_started = 0.0
        self._refresh = QTimer(self)             # 檢測中每 0.12 秒最多更新一次畫面
        self._refresh.setInterval(120)
        self._refresh.setSingleShot(True)
        self._refresh.timeout.connect(self.scanTick.emit)
        self.changed.connect(self.scanTick.emit)
        self.changed.connect(self.backgroundChanged.emit)
        self.changed.connect(self.trialChanged.emit)
        self._scan_data_key: tuple = ()
        self.changed.connect(self._scan_data_tick)
        self._worker: ScanWorker | None = None
        self._preview_worker: PreviewWorker | None = None
        self._question_worker: QuestionWorker | None = None
        # 檢測範圍:kind 是 full(全專案)或 modules(按模組);related:連同相關的模組一起檢測
        self._scope = {"root": "", "kind": "full", "modules": [], "files": [], "related": True, "skipClean": False,
                       "keepRelated": True}
        self._rank = {"root": "", "busy": False, "error": "", "reasons": {}, "order": []}
        self._rank_worker: ModuleRankWorker | None = None
        self._answers: list[dict] = []
        self._flow: dict = {}
        self._table: dict = {}
        self._state = "empty"            # empty / scanning / results / error
        self._page = "overview"
        self._project_path = ""
        self._stage = ""
        self._mode = "standard"
        self._error = ""
        self._notice = ""
        self._away_result: dict | None = None    # 第 17 代:使用者在別的程式時做完的檢測,回來時說結果
        if QGuiApplication.instance() is not None:
            QGuiApplication.instance().applicationStateChanged.connect(self._on_app_state)
        self._scan: dict = {}
        self._rows: list[dict] = []
        self._files: list[dict] = []
        self._history: list[dict] = []
        self._graph: dict = {"nodes": [], "edges": [], "columns": 0, "rows": 0}
        self._node: dict = {}
        self._selected: dict = {}
        for narrow in (self.pageChanged, self.selectionChanged, self.filterChanged, self.featureChanged, self.scopeChanged):
            self.changed.connect(narrow)
        self._selected_index = -1
        self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": ""}
        self._progress_filter = {"round": 0, "result": "", "category": ""}       # 只給進程圖用的篩選
        self._opening = ""                  # 正在開啟的專案(點下去到畫面換好之間)
        self._scope_undo: list[dict] = []   # 檢測台的範圍選取改之前的樣子(模組與檔案),Ctrl+Z 一步一步復原
        self._undo_marks: list[dict] = []   # 標記改之前的樣子,Ctrl+Z 一步一步復原(新的在後面)
        self._opening_progress = 0.0        # 開啟專案的進度(0 到 1)
        self._opening_step = ""             # 開啟專案時正在做什麼
        self._preview_pending = False       # 開啟專案途中算好的預估,還沒通知畫面
        self._cancelling = False            # 已經按了取消檢測,還在等它停下來
        self._run_id: int | None = None     # 這一次檢測的紀錄編號(scan_runs)
        self._error_detail: dict = {}       # 上一次失敗的細節:畫面上看得到,也存進紀錄與文字檔
        self._runs_rev = 0                  # 檢測紀錄有新增或更新
        try:
            closed = store.close_interrupted_runs()      # 上次開著程式時沒有正常結束的檢測
        except Exception:  # noqa: BLE001 - 舊的資料庫或唯讀時不影響開程式
            closed = 0
        if closed:
            self._notice = f"上次有 {closed} 次檢測沒有正常結束(程式被關掉或當掉),已記在歷史頁的「每一次執行」。"
        self._scans_memo: tuple | None = None       # (專案, 檢測編號, 清單):同一次載入裡不重複讀
        self._preview = {"root": "", "files": 0, "lines": 0, "bytes": 0, "busy": False, "languages": [], "has": []}
        self._check_filter = ""
        self._unavailable = catalog.tool_availability()
        self._page = "projects"
        self._ollama_status = ""
        self._ollama_models: list[str] = []
        self._recent = store.recent_projects()
        self._reduce_motion = system_prefers_reduced_motion()

    # ---------- 屬性(名稱需與 mock Backend.qml 一致) ----------
    state = Property(str, lambda s: s._state, notify=changed)
    page = Property(str, lambda s: s._page, notify=pageChanged)
    projectPath = Property(str, lambda s: s._project_path, notify=changed)
    projectName = Property(str, lambda s: (s._store.project_settings(s._project_path).get("display_name")
                                           or Path(s._project_path).name) if s._project_path else "", notify=changed)
    stage = Property(str, lambda s: s._ui_text(s._stage), notify=scanTick)
    stageIndex = Property(int, lambda s: stage_index(s._stage), notify=scanTick)
    def _overall_percent(self) -> float:
        total = sum(w for w, st in zip(STAGE_WEIGHTS, self._stages, strict=False) if st["state"] != "skipped")
        done = sum(w * (1.0 if st["state"] == "done" else st["fraction"] if st["state"] == "running" else 0.0)
                   for w, st in zip(STAGE_WEIGHTS, self._stages, strict=False) if st["state"] != "skipped")
        return done / total if total else 0.0

    stagePercent = Property(float, _overall_percent, notify=scanTick)
    scanClock = Property("QVariantMap", lambda s: s._scan_clock(), notify=scanTick)
    scanEstimates = Property("QVariantList", lambda s: s._scan_estimates(), notify=changed)
    lastDuration = Property(str, lambda s: s._last_duration(), notify=changed)

    def _history_base(self, scan_id: int) -> list[dict]:
        """每一次檢測一列。評級用「檢測當時」的分數與當時還沒處理的嚴重、高風險問題算;
        數量分成還沒處理、已經標記(誤報或接受風險)、僅供參考三種,不把三種加在一起叫「幾個問題」。"""
        rows = []
        memo = self._scans_memo
        scans = memo[2] if memo and memo[:2] == (self._project_path, scan_id) else self._store.scans_of(self._project_path)
        for number, h in enumerate(scans, 1):
            grade = scoring.grade(float(h["health_score"]), h.get("open_critical", 0), h.get("open_high", 0))
            rows.append({
                "id": h["id"], "finishedAt": local_time(h["finished_at"]), "seconds": h.get("seconds", 0),
                "duration": self._duration(h.get("seconds", 0)), "score": h["health_score"], "grade": grade["letter"],
                "gradeTitle": grade["title"], "count": h["finding_count"], "open": h.get("open", 0),
                "marked": h.get("marked", 0), "reference": h.get("reference", 0), "current": h["id"] == scan_id,
                "version": number, "mode": h.get("mode", ""), "newCount": _fresh_count(h),
                "fixedCount": h.get("fixed", 0), "first": h.get("first", False), "latest": False,
                "compacted": h.get("compacted", False),
                "modeLabel": MODE_LABELS.get(h.get("mode", ""), "")})
        if rows:
            rows[-1]["latest"] = True
        return rows

    def _history_view(self) -> list[dict]:
        """畫面用的歷史。最新一次檢測的評級與分數換成「現在」的(標記之後會變),和總覽同一個數字。"""
        if not self._history:
            return []
        return self._memo("historyView", (self._scan.get("id"), self._loop_rev, self._mark_rev, len(self._history),
                                          self._history[-1]["id"], self._lang()), self._compute_history_view)

    def _compute_history_view(self) -> list[dict]:
        # 花了多久跟著現在的介面語言(歷史是載入檢測時算好的,之後換了語言也要跟著換)
        rows = [{**h, "duration": self._duration(h.get("seconds", 0))} for h in self._history]
        last = rows[-1]
        try:
            if self._is_latest():
                live = self._live()
                # 新出現的數字和總覽「這次的變化」同一批(現在的標記、修改流程轉成僅供參考的不算)
                if not last.get("first"):
                    last["newCount"] = len(self._appeared()[1])
            else:
                found = self._store.current_findings(last["id"]) or []
                loc = next((int(h.get("loc") or 0) for h in self._store.scans_of(self._project_path) if h["id"] == last["id"]), 0)
                live = scoring.live(found, loc)
            last.update(score=float(live["score"]), grade=live["grade"]["letter"], gradeTitle=live["grade"]["title"])
        except Exception:  # noqa: BLE001 - 算不出現在的評級時,留著檢測當時的
            pass
        return rows

    def _history_rows(self) -> list[dict]:
        try:
            return self._store.scans_of(self._project_path) if self._project_path else []
        except Exception:  # noqa: BLE001 - 預估時間不能讓畫面壞掉
            return []

    def _last_duration(self) -> str:
        """目前顯示的這一次檢測花了多久。"""
        if not self._scan:
            return ""
        try:
            started = datetime.fromisoformat(self._scan["started_at"])
            finished = datetime.fromisoformat(self._scan["finished_at"])
        except (KeyError, ValueError):
            return ""
        return self._duration(max(0.0, (finished - started).total_seconds()))

    def _minutes_seconds(self, seconds: int) -> str:
        """碼錶的樣子(一直是「分 秒」:0 分 05 秒),跟著介面語言。"""
        if self._lang() == "en":
            return f"{seconds // 60} min {seconds % 60:02d} sec"
        return f"{seconds // 60} 分 {seconds % 60:02d} 秒"

    def _about_time(self, seconds: float) -> str:
        """預估的時間:「約 3 分 05 秒」/ About 3 min 05 sec。"""
        return f"About {self._duration(seconds)}" if self._lang() == "en" else "約 " + self._duration(seconds)

    def _duration(self, seconds: float) -> str:
        """給人看的「花了多久」,跟著介面語言(English:45 sec、3 min 05 sec)。"""
        return duration_text(seconds, self._lang())

    def _timing_rows(self) -> list[dict]:
        """所有檢測的耗時紀錄。要解析每一次檢測的整份紀錄,所以只在檢測次數變了才重讀。"""
        try:
            key = (self._store.scan_count(), self._timing_rev)
            return self._memo("timingRows", key, self._store.timing_history)
        except Exception:  # noqa: BLE001 - 預估時間不能讓畫面壞掉
            return []

    def _scan_of(self, scan_id: int) -> dict:
        """一次檢測的紀錄。就是畫面上這一次的話直接用已經讀好的那一份:大型專案的紀錄有幾十 MB,重讀要零點幾秒。"""
        if self._scan and self._scan.get("id") == scan_id:
            return self._scan
        return self._store.scan_info(scan_id)

    def _previous_files(self, scan_id: int) -> dict:
        return self._memo("previousFiles", scan_id, lambda: {f["path"]: f["sha256"] for f in self._store.files_of(scan_id)})

    def _timing_plan(self, mode: str) -> dict:
        """這次檢測大約要多久:這次要送 AI 的行數 × 這台電腦量到的 AI 速度,加上這個專案其他步驟實際花的時間。"""
        lines = self._preview["lines"] or sum(f.get("loc", 0) for f in self._files)
        current = {path: (digest, loc) for path, (digest, loc) in (self._preview.get("hashes") or {}).items()}
        if not current:
            current = {f["path"]: (f.get("sha256", ""), f.get("loc", 0)) for f in self._files}
        history = self._timing_rows()
        project_id = None
        previous: dict = {}
        latest = max((row["id"] for row in history if row.get("root") == self._project_key()), default=None)
        if latest is not None:
            last = next((row for row in history if row["id"] == latest), None)
            if last:
                project_id = last["project"]
                provider = self._settings.values.get("provider", "")
                model = f"{provider}:{self._settings.values.get(provider + '_model', '')}" if provider not in ("", "none") else ""
                previous = {"mode": last["mode"], "aiRan": last["aiRan"], "aiModel": last["aiModel"], "model": model,
                            "sha": self._previous_files(latest), "aiReviewed": last["aiPaths"]}
        project_rows = [row for row in history if project_id is not None and row["project"] == project_id]
        ai_off = self._settings.values.get("provider", "") in ("", "none")
        fresh, reused, why = (0, 0, "沒有設定 AI") if ai_off and mode in AI_MODES else timing.fresh_lines_now(mode, current, previous)
        plan = timing.estimate(mode, lines, fresh, history, project_rows, why, files=len(current))
        plan.update(fresh=fresh, reused=reused, loc={path: loc for path, (_, loc) in current.items()})
        return plan

    def _project_key(self) -> str:
        return str(Path(self._project_path).resolve()) if self._project_path else ""

    def _scan_estimates(self) -> list[dict]:
        """開始檢測之前:五種方式各自大約要多久。資料沒變就不重算。"""
        if not self._preview["files"]:
            return []
        key = (self._preview["root"], self._preview["files"], self._preview["lines"], id(self._preview.get("hashes")),
               self._scan.get("id"), self._settings.values.get("provider"), self._settings.values.get("claude_model"),
               self._settings.values.get("ollama_model"), self._timing_rev, self._state)
        return self._memo("scanEstimates", (key, self._lang()), self._compute_scan_estimates)

    def _compute_scan_estimates(self) -> list[dict]:
        rows = []
        for mode in MODES:
            plan = self._timing_plan(mode)
            rows.append({"mode": mode, "label": MODE_LABELS[mode], "seconds": plan["seconds"],
                         "text": self._about_time(plan["seconds"]), "measured": plan["measured"], "basis": plan["basis"],
                         "freshLines": plan["fresh"], "reusedLines": plan["reused"]})
        return rows

    def _scan_clock(self) -> dict:
        """檢測中:已經跑了多久、預估還要多久。"""
        if self._state != "scanning" or not self._scan_started:
            return {"running": False, "elapsed": "", "remaining": "", "basis": "", "seconds": 0, "estimate": 0}
        elapsed = time.monotonic() - self._scan_started
        estimate, basis = self._scan_estimate
        running = next((st["name"] for st in self._stages if st["state"] == "running"), "")
        stage_elapsed = time.monotonic() - self._stage_started if running else 0.0
        left, how = timing.remaining(self._scan_plan, running, stage_elapsed, self._ai_clock.get("doneLines", 0))
        english = self._lang() == "en"
        if left is None:
            text = "Still estimating" if english else "還在估算"
        elif left < 5 and elapsed > estimate * 1.1:
            text = "Taking longer than expected, almost done" if english else "比預估的久,快好了"
        else:
            text = (f"About {self._duration(max(5, left))} left" if english
                    else "大約還要 " + self._duration(max(5, left)))
        return {"running": True, "elapsed": self._duration(elapsed), "remaining": text, "basis": how or basis,
                "seconds": int(elapsed), "estimate": int(estimate), "total": int(elapsed + (left or 0))}
    stageStates = Property("QVariantList", lambda s: s._ui_fields(s._stages, ("name", "detail", "result")),
                           notify=scanTick)

    def _get_log(self):
        return self._log

    scanLog = Property(QObject, _get_log, constant=True)

    # ---------- 立體網狀圖 ----------
    def _get_neuro(self):
        return self._neuro

    neuro = Property(QObject, _get_neuro, constant=True)
    neuroPoints = Property("QVariantList", lambda s: [
        [b[k] for k in ("sx", "sy", "sz", "kx", "ky", "kz", "vx", "vy", "vz")] for b in s._neuro.blocks()],
        notify=neuroChanged)
    neuroIndex = Property("QVariantList", lambda s: [
        {k: b[k] for k in ("path", "label", "district", "loc", "size", "issues", "severity", "category", "core",
                           "usedBy", "dependsOn")} for b in s._neuro.blocks()], notify=neuroChanged)
    neuroEdges = Property("QVariantList", lambda s: s._neuro_meta["edges"], notify=neuroChanged)
    # 另外兩張分析圖:風險矩陣(先修哪裡)、樹狀地圖(問題集中在哪個資料夾)
    riskMatrix = Property("QVariantMap", lambda s: s._memo(
        "riskMatrix", (s._scan.get("id"), s._state, s._audit_rev, s._neuro.rowCount()),
        lambda: charts.risk_matrix(s._neuro.blocks() if s._state == "results" else [])), notify=neuroChanged)
    treemap = Property("QVariantMap", lambda s: s._memo(
        "treemap", (s._scan.get("id"), s._state, s._audit_rev, s._neuro.rowCount()),
        s._treemap_view), notify=neuroChanged)

    def _treemap_view(self) -> dict:
        data = charts.treemap(self._neuro.blocks() if self._state == "results" else [])
        reach = self._extra("reach", None) or {}
        per_file = reach.get("byFile", {})
        for tile in data["tiles"]:
            row = per_file.get(tile["path"])
            tile["functions"] = row["functions"] if row else 0
            tile["ran"] = row["ran"] if row else 0
            tile["ranPercent"] = round(100 * row["ran"] / row["functions"]) if row and row["functions"] else -1
        data["measured"] = bool(reach.get("measured"))
        return data
    neuroLevels = Property("QVariantList", lambda s: s._memo(
        "neuroLevels", (s._scan.get("id"), s._state, s._audit_rev, s._neuro.rowCount()), s._neuro_levels), notify=neuroChanged)
    neuroDataPairs = Property("QVariantList", lambda s: s._memo(
        "neuroDataPairs", (s._scan.get("id"), s._state, s._neuro.rowCount(), len(s._flow_rows)), s._neuro_data_pairs),
        notify=neuroChanged)

    def _neuro_levels(self) -> list[list[str]]:
        """每個檔案節點有哪幾個等級的問題(由輕到重),給外環用:一個等級一圈。"""
        if self._state != "results":
            return []
        found: dict[str, set[str]] = {}
        for d in self._rows:
            if d["verified"] and not d["mark"]:
                found.setdefault(d["file_path"], set()).add(d["severity"])
        order = ["low", "medium", "high", "critical"]
        return [[level for level in order if level in found.get(block["path"], ())] for block in self._neuro.blocks()]

    def _neuro_data_pairs(self) -> list[list[int]]:
        """哪兩個檔案之間有資料流動:一個寫進資料表、另一個讀出來;或處理資料的函式互相呼叫。回傳節點編號的配對。"""
        if self._state != "results":
            return []
        index = {block["path"]: position for position, block in enumerate(self._neuro.blocks())}
        pairs: set[tuple[int, int]] = set()
        readers: dict[str, set[str]] = {}
        writers: dict[str, set[str]] = {}
        for flow in self._flow_rows:
            for table in flow.get("tablesRead", []):
                readers.setdefault(table, set()).add(flow["path"])
            for table in flow.get("tablesWritten", []):
                writers.setdefault(table, set()).add(flow["path"])
        for table, sources in writers.items():
            for source in sources:
                for target in readers.get(table, ()):
                    if source != target and source in index and target in index:
                        pairs.add((index[source], index[target]))
        for edge in self.flowGraph.get("edges", []):
            if edge["kind"] == "call":
                a, b = edge["from"][2:], edge["to"][2:]
                if a in index and b in index:
                    pairs.add((index[a], index[b]))
        return [list(pair) for pair in sorted(pairs)][:4000]
    neuroMesh = Property("QVariantMap", lambda s: s._neuro_meta["mesh"], notify=neuroChanged)
    neuroShell = Property(float, lambda s: float(s._neuro_meta["shell"]), notify=neuroChanged)
    neuroCore = Property(float, lambda s: float(s._neuro_meta["coreRadius"]) if s._neuro_meta["hasCore"] else 0.0,
                         notify=neuroChanged)
    neuroEdgesShown = Property(int, lambda s: s._edges_shown, notify=neuroGrown)
    neuroGroups = Property("QVariantMap", lambda s: s._neuro_groups(), notify=neuroChanged)

    def _neuro_groups(self) -> dict:
        """3D 圖的群組名稱。依結構分時是資料夾名稱(使用者的資料,原樣);根目錄的檔案那一組是工具取的
        「(根目錄)」,跟著介面語言(R10-1)。"""
        groups = self._neuro_meta["groups"]
        root = neuro_data.district_of("x")
        if self._lang() == "zh_TW" or not any(g.get("label") == root for g in groups.get("structure") or []):
            return groups
        label = "(root)" if self._lang() == "en" else sentences.translate(root, self._lang())
        return {**groups, "structure": [{**g, "label": label} if g.get("label") == root else g for g in groups["structure"]]}
    neuroRadius = Property(float, lambda s: float(s._neuro_meta["radius"]), notify=neuroChanged)
    neuroHidden = Property(int, lambda s: s._neuro_meta["hidden"], notify=neuroChanged)
    # 網狀圖算進來的檔案數(有內容的檔案,含設定檔與文件):畫出來的加上 neuroHidden 等於它
    neuroTotal = Property(int, lambda s: s._neuro_meta.get("total", 0), notify=neuroChanged)
    neuroFocus = Property(int, lambda s: s._neuro.row_of(s._neuro_focus), notify=neuroGrown)
    scanningPath = Property(str, lambda s: s._scan_root, notify=changed)

    def _symbols(self) -> dict[str, list]:
        """這次檢測每個檔案裡的函式與類別。舊的檢測沒有存:專案資料夾還在的話,直接從檔案讀。"""
        stored = self._extra("symbols", None)
        if stored is not None:
            return stored
        root = Path(self._project_path)
        if not self._scan or not root.is_dir():
            return {}
        sources = {}
        for f in self._files[:1500]:
            try:
                sources[f["path"]] = (root / f["path"]).read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
        return file_symbols.extract_all(self._files, sources)

    def _neuro_calls(self) -> list[list]:
        """給網狀圖:函式之間的呼叫 [檔案節點, 第幾個函式, 檔案節點, 第幾個函式]。只留兩端都有畫出來的。"""
        if self._state != "results":
            return []
        calls = self._extra("calls", None)
        if calls is None:                                   # 舊的檢測沒有存:專案資料夾還在的話,從檔案算
            root = Path(self._project_path)
            symbols = self._symbols()
            sources = {}
            for path in symbols:
                try:
                    sources[path] = (root / path).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
            imports: dict[str, set[str]] = {}
            for link in neuro_data.links_from_graph(self._scan.get("graph", {})):
                imports.setdefault(link["source"], set()).add(link["target"])
            calls = file_symbols.call_links(symbols, sources, imports)
        node = {block["path"]: index for index, block in enumerate(self._neuro.blocks())}
        return [[node[a], i, node[b], j] for a, i, b, j in calls if a in node and b in node][:6000]

    neuroCalls = Property("QVariantList", lambda s: s._memo(
        "neuroCalls", (s._scan.get("id"), s._state, s._neuro.rowCount()), s._neuro_calls), notify=neuroChanged)

    def _neuro_symbols(self) -> list[dict]:
        """給網狀圖:每個檔案節點周圍要畫幾個小節點,其中哪幾個有問題。順序和節點一樣。"""
        if self._state != "results":
            return []
        symbols = self._symbols()
        issues: dict[str, list[int]] = {}
        for d in self._rows:
            if d["verified"] and not d["mark"]:
                issues.setdefault(d["file_path"], []).append(d["line_start"])
        out = []
        for index, block in enumerate(self._neuro.blocks()):
            items = symbols.get(block["path"], [])
            if not items:
                continue
            lines = issues.get(block["path"], [])
            hot = [position for position, (_name, _kind, start, end) in enumerate(items)
                   if any(start <= line <= end for line in lines)]
            out.append({"i": index, "n": len(items), "hot": hot})
        return out

    @Slot(str, result="QVariantList")
    def fileSymbols(self, path: str) -> list[dict]:
        lines = [d["line_start"] for d in self._rows if d["file_path"] == path and d["verified"] and not d["mark"]]
        return [{"name": name, "kind": kind, "line": start,
                 "issues": sum(1 for line in lines if start <= line <= end)}
                for name, kind, start, end in self._symbols().get(path, [])]

    @Slot(str, result="QVariantList")
    def searchSymbols(self, text: str) -> list[dict]:
        """名稱裡有這段文字的函式、類別與方法(只找圖上有畫出來的檔案)。最多 40 個,名稱開頭符合的排前面。"""
        needle = text.strip().lower()
        if len(needle) < 2:
            return []
        node = {block["path"]: index for index, block in enumerate(self._neuro.blocks())}
        lines: dict[str, list[int]] = {}
        for d in self._rows:
            if d["verified"] and not d["mark"]:
                lines.setdefault(d["file_path"], []).append(d["line_start"])
        hits = []
        for path, items in self._symbols().items():
            if path not in node:
                continue
            for position, (name, kind, start, end) in enumerate(items):
                short = name.rsplit(".", 1)[-1].lower()
                if needle in name.lower():
                    hits.append((not short.startswith(needle), len(name), path, {
                        "node": node[path], "k": position, "name": name, "kind": kind, "path": path,
                        "issues": sum(1 for line in lines.get(path, ()) if start <= line <= end)}))
        hits.sort(key=lambda h: h[:3])
        return [h[3] for h in hits[:40]]

    neuroSymbols = Property("QVariantList", lambda s: s._memo(
        "neuroSymbols", (s._scan.get("id"), s._state, s._audit_rev, s._neuro.rowCount()), s._neuro_symbols),
        notify=neuroChanged)

    def _set_neuro(self, files: list[dict], links: list[dict], findings: list[dict] | None, level: int,
                   reveal: bool, layout: dict | None = None, notify: bool = True) -> None:
        """layout:已經在背景算好的排列;notify=False:先不通知畫面(開專案時最後一段才一起通知,圖只重建一次)。"""
        if layout is None:
            layout = neuro_data.brain_layout(files, links, findings, insights.CATEGORY_LABELS)
        for block in layout["nodes"]:
            block["level"] = level
            block["hot"] = False
        self._neuro_meta = {k: layout[k] for k in ("edges", "mesh", "coreRadius", "shell", "hasCore", "groups",
                                                   "radius", "hidden")}
        self._neuro_meta["total"] = layout.get("total", len(layout["nodes"]) + layout["hidden"])
        self._neuro_src = (files, links, findings, level)        # 搜尋沒畫出來的檔案、把它們畫出來時要用
        self._neuro_facts = None
        self._neuro_focus = ""
        self._grow.stop()
        self._edges_shown = len(layout["edges"]) if reveal else 0
        self._neuro.set_blocks(layout["nodes"])
        if notify:
            self.neuroChanged.emit()
            self.neuroGrown.emit()

    def _hidden_facts(self) -> dict:
        if self._neuro_facts is None:
            files, links, findings, _ = self._neuro_src
            self._neuro_facts = neuro_data.file_facts(files, links, findings)
        return self._neuro_facts

    @Slot()
    def makeRoomFor3d(self) -> None:
        """切到立體圖時呼叫(R10-1):沒在看、離開後本來 15 秒才拿掉的頁現在就拿掉。
        立體圖是整個程式最佔記憶體的畫面;實測大型專案走過每一頁再切到 3D,記憶體最高的時候
        有好幾頁是「剛看過、還沒到 15 秒」的頁。先拿掉它們,立體圖建立時就用它們空出來的記憶體,不用再跟系統要。"""
        self.makeRoom.emit()

    @Slot(bool)
    def tidyMemory(self, graphics: bool) -> None:
        """拿掉大的畫面(立體圖)之後呼叫:0.8 秒後(graphics=True 時先放掉視窗的繪圖快取,再過 0.5 秒)做一次 JavaScript 垃圾回收。
        實測大型專案的架構圖 3D 換回平面:不整理時記憶體一點都沒少,整理之後還給系統約 100 MB。"""
        self._tidy_graphics = self._tidy_graphics or graphics
        self._tidy_timer.start()

    def _tidy_now(self) -> None:
        from PySide6.QtQuick import QQuickWindow

        graphics, self._tidy_graphics = self._tidy_graphics, False
        if graphics:
            for window in QGuiApplication.topLevelWindows():
                if isinstance(window, QQuickWindow) and window.isVisible():
                    window.releaseResources()
        # 繪圖快取放掉之後,原本被它留住的 JavaScript 物件才會變成垃圾:等它放完再回收(實測順序反過來只還 20 MB)
        QTimer.singleShot(1500 if graphics else 0, self._collect_js)

    def _collect_js(self) -> None:
        if self._qml_engine is not None:
            self._qml_engine.collectGarbage()

    @Slot(result=bool)
    def building(self) -> bool:
        """畫面還有東西在分批建立(非同步建立中)嗎?PageSlot 拿掉離開的頁之前先問(R10-2):換語言或資料更新時,
        沒在看的頁裡的清單也會重建,建到一半把整頁拿掉會出「Object or context destroyed during incubation」。"""
        engine = self._qml_engine
        controller = engine.incubationController() if engine is not None else None
        return controller is not None and controller.incubatingObjectCount() > 0

    @Slot(str, str, result="QVariantMap")
    def neuroFindHidden(self, text: str, kind: str) -> dict:
        """網狀圖的搜尋與篩選也找沒畫出來的檔案(R5-1:原本只找畫出來的 320 個,其他的一律說「沒有符合的檔案」)。
        回傳 {total, rows}:沒畫出來、但符合的檔案有幾個,先列 80 個。"""
        if not self._neuro_meta.get("hidden"):
            return {"total": 0, "rows": []}
        drawn = {block["path"] for block in self._neuro.blocks()}
        return neuro_data.find_hidden(self._hidden_facts(), drawn, text.strip(), kind)

    @Slot("QVariantList")
    def neuroInclude(self, paths: list) -> None:
        """把搜尋到、但沒畫出來的檔案畫出來:它們先佔網狀圖的位置,其餘照行數排(圖上最多一樣是 320 個)。"""
        files, links, findings, level = self._neuro_src
        wanted = [str(p) for p in paths or [] if p]
        if not files or not wanted:
            return
        drawn = {block["path"] for block in self._neuro.blocks()}
        if all(path in drawn for path in wanted):
            return
        keep = [path for path in wanted if path in self._hidden_facts()][:neuro_data.MAX_NODES]
        layout = neuro_data.brain_layout(files, links, findings, insights.CATEGORY_LABELS, include=keep)
        for name in ("neuroLevels", "neuroDataPairs", "neuroCalls", "neuroSymbols", "riskMatrix", "treemap", "depMatrix"):
            self._cache.pop(name, None)          # 這些照節點的順序算;換了畫哪些檔案,節點數一樣但順序不同
        self._set_neuro(files, links, findings, level=level, reveal=True, layout=layout)

    def _connect_neuro(self, links: list[dict]) -> None:
        """檢測到架構之後:被依賴的檔案往中心移(前端用動畫移過去),連線開始一條一條長出來。"""
        files = [{"path": b["path"], "loc": b["loc"], "language": b["language"]} for b in self._neuro.blocks()]
        layout = neuro_data.brain_layout(files, links, None, insights.CATEGORY_LABELS)
        for block in layout["nodes"]:
            self._neuro.update(block["path"], core=block["core"], size=block["size"], usedBy=block["usedBy"],
                               dependsOn=block["dependsOn"], sx=block["sx"], sy=block["sy"], sz=block["sz"])
        for key in ("edges", "mesh", "coreRadius", "shell", "hasCore", "radius"):
            self._neuro_meta[key] = layout[key]
        self._neuro_meta["groups"]["structure"] = layout["groups"]["structure"]
        self._edges_shown = 0
        self._grow.start()
        self.neuroChanged.emit()
        self.neuroGrown.emit()

    def _grow_edges(self) -> None:
        total = len(self._neuro_meta["edges"])
        self._edges_shown = min(total, self._edges_shown + max(1, total // 110))
        if self._edges_shown >= total:
            self._grow.stop()
        self.neuroGrown.emit()
    stages = Property("QVariantList", lambda s: STAGES, notify=changed)
    scanMode = Property(str, lambda s: s._mode, notify=changed)
    errorText = Property(str, lambda s: s._error, notify=changed)
    def _ui_lang(self) -> str:
        """實際使用的介面語言:設定是 auto 時看電腦的語言(認不得用英文)。"""
        from codereview.desktop.i18n import resolve

        return resolve(self._settings.values.get("language", "auto"))

    def _lang(self) -> str:
        """後端組出來的句子用的語言(zh_TW、zh_CN、en);日文、韓文…這些介面語言的後端文字用英文。"""
        from codereview.desktop.i18n import content_language

        return content_language(self._ui_lang())

    def _in_language(self, text: str) -> str:
        """後端組出來的句子換成介面的語言(简体中文整句轉換;English 照 notices_en.py 的樣板)。"""
        from codereview.desktop import sentences

        return sentences.translate(text, self._lang())

    def _ui_text(self, text: str) -> str:
        """畫面上顯示的後端文字(檢測過程的步驟、目的、評級的上限、費用的說明):整句樣板比對不到時,
        再當成固定的標籤用介面的翻譯(Backend 情境)換。繁體中文原樣。"""
        if not text or not isinstance(text, str):
            return text
        language = self._lang()
        if language == "zh_TW":
            return text
        cache = self.__dict__.setdefault("_ui_text_cache", {})      # 檢測中每一格都會問,記住結果
        key = (language, text)
        if key not in cache:
            out = self._in_language(text)
            if out == text and language == "en":
                from codereview.desktop import sentences

                out = sentences.to_english(text, "SCAN")
            if out == text:
                out = QCoreApplication.translate("Backend", text) or text
            if len(cache) > 5000:
                cache.clear()
            cache[key] = out
        return cache[key]

    def _ui_fields(self, data, keys: tuple[str, ...]):
        """dict(或 dict 的清單)裡指定欄位的文字換成介面語言;清單欄位一項一項換。"""
        if isinstance(data, list):
            return [self._ui_fields(item, keys) for item in data]
        if not isinstance(data, dict) or self._lang() == "zh_TW":
            return data
        out = dict(data)
        for key in keys:
            value = out.get(key)
            if isinstance(value, str):
                out[key] = self._ui_text(value)
            elif isinstance(value, list):
                out[key] = [self._ui_text(v) if isinstance(v, str) else v for v in value]
        return out

    # 通知裡的「Ctrl+Z」在 macOS 寫成 ⌘Z(Qt 在 Mac 把 Ctrl 對應到 Command)
    notice = Property(str, lambda s: keys.native(s._in_language(s._notice)), notify=changed)

    @Slot(str, result=str)
    def keyText(self, sequence: str) -> str:
        """快捷鍵說明、提示上的按鍵寫法跟著系統:macOS 的 Ctrl+K 寫成 ⌘K,其他系統原樣。"""
        return keys.native(sequence)

    reduceMotion = Property(bool, lambda s: s._reduce_motion, notify=changed)
    recentProjects = Property("QVariantList", lambda s: s._recent, notify=changed)
    hasResults = Property(bool, lambda s: bool(s._scan), notify=changed)

    previewBusy = Property(bool, lambda s: s._preview["busy"], notify=changed)
    # 有沒有正在運算:檢測、算檢測前的預估、AI 複核回報、實測、基準測試。側欄的標誌用它決定要不要加速發光
    working = Property(bool, lambda s: s._state == "scanning" or bool(s._preview["busy"]) or any(
        getattr(s, name, None) is not None for name in ("_claim_worker", "_trial_worker", "_benchmark_worker", "_seeded_worker")),
        notify=changed)
    # 側欄的晶體要不要轉:只看使用者在等的事(檢測、開專案、AI 複核、實測…)。
    # 開專案之後在背景算專案大小(previewBusy)不算:那時使用者已經在用了,晶體還在轉會以為程式還沒好
    busyMark = Property(bool, lambda s: s._state == "scanning" or any(
        getattr(s, name, None) is not None for name in ("_claim_worker", "_trial_worker", "_benchmark_worker", "_seeded_worker")),
        notify=changed)
    previewFiles = Property(int, lambda s: s._preview["files"], notify=changed)
    previewLines = Property(int, lambda s: s._preview["lines"], notify=changed)
    # 第 18 代:這個專案裡 Argus 不檢查的程式檔(檢測範圍外的),多的在前
    unsupportedFiles = Property("QVariantList", lambda s: [{"label": k, "count": v} for k, v in sorted(
        (s._preview.get("unsupported") or {}).items(), key=lambda kv: (-kv[1], kv[0]))], notify=changed)

    def _preview_cost(self) -> float:
        """粗估標準檢測的 AI 費用:每 3 個位元組約 1 個 token,每個檔案另加提示詞與輸出。"""
        if self._settings.values["provider"] != "claude" or not self._preview["files"]:
            return 0.0
        files = self._preview["files"]
        return cost_of(self._settings.values["claude_model"], self._preview["bytes"] // 3 + 900 * files, 700 * files)

    previewCost = Property(float, _preview_cost, notify=changed)

    def _extra(self, key: str, default):
        return self._scan.get("extra", {}).get(key, default)

    def _scan_data_tick(self) -> None:
        """changed 發出時:載入的檢測或資料流換了一份,才通知讀大份資料的畫面(資料流頁、資料庫頁)。"""
        key = (id(self._scan), self._scan.get("id"), id(self._flow_rows), len(self._flow_rows))
        if key != self._scan_data_key:
            self._scan_data_key = key
            self.scanDataChanged.emit()

    def _gate_view(self) -> dict:
        """品質門檻(總覽的卡片、印章):原因跟著介面語言(English 照樣板、简体中文整句轉換;比對不到照原文)。"""
        gate = self._live().get("gate") or self._extra("gate", {"result": "", "label": "", "reasons": []})
        language = self._lang()
        if language == "zh_TW" or not gate.get("reasons"):
            return gate
        from codereview.desktop.sentences import by_sentence, finding_text

        return {**gate, "reasons": [{**r, "text": finding_text(r.get("text", ""), language)} for r in gate["reasons"]],
                "policyText": by_sentence(gate.get("policyText", ""), language, "POLICY", "POLICY_PARTS")}

    gate = Property("QVariantMap", _gate_view, notify=changed)
    def _summary_view(self) -> dict:
        """總覽的總評。AI 寫的已經是檢測當時的介面語言;沒有 AI 時的固定句型跟著現在的介面語言。"""
        summary = self._extra("summary", {"summary": "", "priorities": [], "diff_note": "", "by_ai": False})
        # 舊的紀錄裡同一句話可能連列好幾次(同一個檔案的同一個問題):合成一項、標上次數
        summary = {**summary, "priorities": extras.merge_repeats(list(summary.get("priorities") or []))}
        language = self._lang()
        if language == "zh_TW" or summary.get("by_ai"):
            return summary
        from codereview.desktop import sentences

        return {**summary, "summary": sentences.by_sentence(summary.get("summary", ""), language),
                "diff_note": sentences.by_sentence(summary.get("diff_note", ""), language),
                "priorities": [sentences.priority_line(p, language) for p in summary.get("priorities", [])]}

    summary = Property("QVariantMap", _summary_view, notify=changed)
    staleList = Property("QVariantList", lambda s: s._titled(s._extra("stale", [])), notify=changed)

    def _titled(self, rows: list) -> list:
        """總覽上的問題清單:標題換成介面的語言(存起來的是中文;英文介面不能列中文標題)。"""
        language = self._lang()
        if language == "zh_TW":
            return rows
        from codereview.desktop.sentences import finding_title

        return [{**r, "title": finding_title(r.get("title", ""), language)} if isinstance(r, dict) else r for r in rows]
    hotspots = Property("QVariantList", lambda s: s._extra("hotspots", []), notify=changed)
    riskMap = Property("QVariantList", lambda s: s._trust_rows(s._extra("riskMap", []), "reasonText"), notify=changed)

    def _trust_rows(self, rows: list, key: str) -> list:
        """可信度頁上後端組的中文(最可能藏著問題的地方的理由、自我檢查的樣本名稱):跟著介面語言換
        (notices_en 的 TRUST 表;理由用分號接起來的,一段一段換)。繁體中文原樣。R4-1"""
        language = self._lang()
        if language == "zh_TW" or not isinstance(rows, list):
            return rows
        from codereview.desktop.sentences import table_text

        def text(value):
            if not isinstance(value, str):
                return value
            parts = [table_text(part, language, "TRUST", "PARTS") for part in value.split(";")]
            return ("; " if language == "en" else ";").join(parts)

        return [{**row, key: text(row.get(key))} if isinstance(row, dict) else row for row in rows]
    limitsNote = Property(str, lambda s: s._limits_note(), notify=changed)

    def _limits_note(self) -> str:
        """大型專案:哪些東西因為數量上限沒有全部列出。沒有被截掉就回傳空字串。"""
        limits = self._extra("limits", None) or {}
        parts = []
        if limits.get("flowsTotal", 0) > limits.get("flows", 0):
            parts.append(f"資料流有 {limits['flowsTotal']} 個函式,畫面與流向圖只放前 {limits['flows']} 個(有未驗證輸入的排在前面,不會被截掉)")
        if limits.get("symbolFilesTotal", 0) > limits.get("symbolFiles", 0):
            parts.append(f"{limits['symbolFilesTotal']} 個檔案有函式,其中 {limits['symbolFiles']} 個的函式有列在網狀圖與執行統計裡")
        reused = self._extra("toolsReused", [])
        if reused:
            parts.append(f"專案內容和上次完全一樣,{len(reused)} 個檢查工具的結果是沿用的")
        return ";".join(parts) + ("。" if parts else "")
    reach = Property("QVariantMap", lambda s: s._memo("reach", (s._scan.get("id"),), s._reach_view), notify=changed)

    def _reach_view(self) -> dict:
        """實際執行到多少函式;沒有被執行到的列出來(最長的在前面)。"""
        data = self._extra("reach", None) or {}
        functions, ran = data.get("functions", 0), data.get("ran", 0)
        return {"known": bool(data), "measured": bool(data.get("measured")), "functions": functions, "ran": ran,
                "neverTotal": data.get("neverTotal", 0), "percent": round(100 * ran / functions) if functions else 0,
                "never": [{**row, "location": f"{row['path']}:{row['line']}"} for row in data.get("never", [])[:40]]}
    directories = Property("QVariantList", lambda s: s._extra("directories", []), notify=changed)
    archDiff = Property("QVariantMap", lambda s: {
        "addedModules": [], "removedModules": [], "addedDependencies": [], "removedDependencies": [],
        **s._extra("archDiff", {})}, notify=changed)
    mttrDays = Property(float, lambda s: float(s._extra("mttrDays", None) or -1.0), notify=changed)
    gitAvailable = Property(bool, lambda s: bool(s._extra("gitAvailable", False)), notify=changed)
    languages = Property("QVariantList", lambda s: [
        {"label": LANGUAGE_LABELS.get(k, k), "count": n}
        for k, n in sorted(s._extra("languages", {}).items(), key=lambda kv: -kv[1])], notify=changed)
    def _analysis_problems(self) -> dict:
        """這次檢測有哪些檔案的檢查出錯(那個檔案略過那項檢查):架構圖、資料流可能少了它們。"""
        errors = self._extra("analysisErrors", [])
        paths = list(dict.fromkeys(e.get("path", "") for e in errors if e.get("path")))
        checks = list(dict.fromkeys(e.get("check", "") for e in errors if e.get("check")))
        return {"count": len(paths), "files": paths[:5], "checks": checks[:5]}

    analysisProblems = Property("QVariantMap", _analysis_problems, notify=changed)
    tools = Property("QVariantList", lambda s: [
        {"name": k, "label": TOOL_LABELS.get(k, "AI 審查" if k == "ai" else k), "state": v,
         "stateLabel": TOOL_STATES.get(v, v)} for k, v in s._extra("tools", {}).items()], notify=changed)
    schema = Property("QVariantMap", lambda s: s._extra("schema", {"tables": [], "relations": []}), notify=scanDataChanged)
    selectedTable = Property("QVariantMap", lambda s: s._table, notify=changed)
    dataflows = Property("QVariantList", lambda s: s._flow_rows, notify=scanDataChanged)
    # 資料流向圖:來源 → 處理的檔案 → 資料表 → 出口
    flowGraph = Property("QVariantMap", lambda s: s._memo(
        "flowGraph", (s._scan.get("id"), s._state, len(s._flow_rows), s._flow_hide_tests),
        lambda: flowmap.build(s._flow_rows, s._extra("schema", {"tables": []}), s._extra("calls", []),
                              hide_tests=s._flow_hide_tests)), notify=changed)
    # 資料流向圖的幾個數字(gen-036 R10-1):頁面上的勾選框與說明只要數字,不要每讀一次就把整張圖(節點、連線、
    # 每個檔案的函式)轉成一份新的 QML 物件;大型專案上每多一個 Backend.flowGraph.x 綁定,記憶體就多一份整張圖
    flowGraphInfo = Property("QVariantMap", lambda s: {key: s.flowGraph.get(key, 0) for key in FLOW_GRAPH_INFO},
                             notify=changed)
    # 資料流向圖不畫測試檔(R7-1;預設照畫,排在正式程式後面)
    flowHideTests = Property(bool, lambda s: s._flow_hide_tests, notify=changed)

    @Slot(bool)
    def setFlowHideTests(self, hide: bool) -> None:
        if bool(hide) != self._flow_hide_tests:
            self._flow_hide_tests = bool(hide)
            self._flow_node = ""                            # 選到的節點可能被拿掉了
            self.changed.emit()
    flowNode = Property("QVariantMap", lambda s: flowmap.describe_node(s.flowGraph, s._flow_node) if s._flow_node else {},
                        notify=changed)

    @Slot(str)
    def selectFlowNode(self, node_id: str) -> None:
        if node_id != self._flow_node:
            self._flow_node = node_id
            self.changed.emit()
    dataflowTotal = Property(int, lambda s: s._extra("dataflowTotal", 0), notify=changed)
    taintedCount = Property(int, lambda s: sum(1 for f in s._extra("dataflow", []) if f["tainted"]), notify=changed)
    selectedFlow = Property("QVariantMap", lambda s: s._flow, notify=changed)
    answers = Property("QVariantList", lambda s: [{**a, "error": s._answer_error(a["error"])} if a.get("error") else a
                                                  for a in s._answers], notify=changed)
    asking = Property(bool, lambda s: s._question_worker is not None, notify=changed)
    costCap = Property(float, lambda s: s._settings.cost_cap, notify=changed)
    adversarial = Property(bool, lambda s: s._settings.adversarial, notify=changed)
    aiParallel = Property(bool, lambda s: s._settings.ai_parallel > 1, notify=changed)
    aiParallelFiles = Property(int, lambda s: AI_PARALLEL_FILES, constant=True)

    @Slot(bool)
    def setAiParallel(self, on: bool) -> None:
        """AI 審查要不要同時送出好幾個檔案。關著的時候和以前一樣,一個檔案審完才送下一個。"""
        if on == (self._settings.ai_parallel > 1):
            return
        self._settings.update(ai_parallel="1" if on else "0")
        self._audit("settings", "", changes=[f"ai_parallel:{'0 → 1' if on else '1 → 0'}"])
        self._say(f"AI 審查會同時送出最多 {AI_PARALLEL_FILES} 個檔案,下次檢測開始使用。" if on
                  else "AI 審查改回一個檔案一個檔案送,下次檢測開始使用。")
        self.changed.emit()
    filterAuthor = Property(str, lambda s: s._filter["author"], notify=filterChanged)
    authorOptions = Property("QVariantList", lambda s: s._findings.authors(), notify=changed)

    # ---------- 可信度(讓結果可以被檢驗的資料) ----------
    def _audit(self, action: str, target: str | None = None, **detail) -> None:
        self._store.audit(action, self._project_path if target is None else target, **detail)
        self._audit_rev += 1

    def _project_setting(self, key: str, default):
        return self._store.project_settings(self._project_path).get(key, default) if self._project_path else default

    def _trust_ready(self) -> bool:
        return "selfCheck" in self._scan.get("extra", {})

    def _provenance_view(self) -> dict:
        from codereview.desktop.sentences import table_text

        info = self._extra("provenance", {})
        language = self._lang()          # 「內建」「版本不明」跟 HTML 報告同一張英文表(REPORT)
        if not info:
            return {"toolList": []}
        return {**info, "toolList": [
            {"name": sentences.name_text(TOOL_LABELS.get(k, k), language),          # 工具名稱(JS/TS 基本檢查…)跟著介面語言
             "version": table_text(v, language, "REPORT", "REPORT_PARTS") if isinstance(v, str) else v}
            for k, v in info.get("tools", {}).items()]}

    def _disabled_view(self) -> list[dict]:
        last = {d["rule"]: d.get("skipped", 0) for d in self._extra("disabledRules", [])}
        return [{"rule": d["rule"], "reason": d["reason"], "skipped": last.get(d["rule"], 0),
                 "applied": d["rule"] in last} for d in self._project_setting("disabled_rules", [])]

    def _audit_view(self, ui_language: str | None = None) -> list[dict]:
        """稽核紀錄(最新 200 筆)。ui_language 由呼叫的地方在畫面執行緒先取好(背景算時不讀設定);
        英文等介面:動作名稱與明細換成介面語言(紀錄本身仍是中文,R4-1)。"""
        from codereview.desktop.i18n import backend_text, content_language

        ui_language = ui_language or self._ui_lang()
        english = content_language(ui_language) == "en"
        return [{**row, "detailText": _audit_text(row["detail"], ui_language),
                 "actionLabel": backend_text(row["actionLabel"], ui_language) if english else row["actionLabel"],
                 "targetName": Path(row["target"]).name if row["target"] else ""}
                for row in self._store.audit_rows(limit=200)]

    def _benchmark_view(self) -> dict:
        data = trust_benchmark.load()
        if not data:
            return {"ready": False, "families": [], "missed": [], "falseAlarms": [], "overall": {}, "at": "", "note": "",
                    "byTier": []}

        def percent(row: dict) -> dict:
            return {**row, "recallText": "—" if row["recall"] is None else f"{row['recall']:.0%}",
                    "precisionText": "—" if row["precision"] is None else f"{row['precision']:.0%}"}

        return {**data, "ready": True, "at": local_time(data["at"]), "overall": percent(data["overall"]),
                "families": [percent(f) for f in data["families"]],
                "byTier": [{**t, "precisionText": "—" if t["precision"] is None else f"{t['precision']:.0%}"}
                           for t in data.get("byTier", [])]}

    def _gate_policy_view(self) -> dict:
        from codereview.desktop.sentences import by_sentence

        policy = gate_rules.normalize(self._project_setting("gate_policy", {}))
        language = self._lang()
        return {**policy, "text": by_sentence(gate_rules.describe(policy), language, "POLICY", "POLICY_PARTS")}

    def _egress_notice(self) -> dict:
        """開始檢測前告訴使用者:程式碼會送去哪裡、哪些不會送。"""
        local = self._settings.local_only
        ollama = local or self._settings.values["provider"] == "ollama"
        excludes = self._project_setting("ai_excludes", [])
        return {
            "leavesMachine": not ollama, "localOnly": local,
            "destination": (f"這台電腦上的 Ollama({self._settings.values['ollama_model']}),程式碼不會離開這台電腦" if ollama
                            else f"Anthropic 的 Claude API({self._settings.values['claude_model']}),程式碼會離開這台電腦"),
            "excludes": excludes,
            "masking": "送出前會遮掉密碼、金鑰、電子郵件、電話、身分證字號與卡號。",
            "quick": "快速與實測不使用 AI,不會送出任何程式碼。",
        }

    trustReady = Property(bool, lambda s: s._trust_ready(), notify=changed)
    def _self_check_view(self) -> dict:
        data = self._extra("selfCheck", {"ok": True, "passed": 0, "total": 0, "items": []})
        return {**data, "items": self._trust_rows(data.get("items", []), "name")}

    selfCheck = Property("QVariantMap", _self_check_view, notify=changed)
    trustCounts = Property("QVariantMap", lambda s: {"confirmed": 0, "likely": 0, "review": 0,
                                                     **s._extra("trustCounts", {})}, notify=changed)
    aiEgress = Property("QVariantMap", lambda s: {
        "files": 0, "calls": 0, "bytes": 0, "masked": {}, "paths": [], "provider": "", "model": "", "destination": "",
        "leavesMachine": False, "withheld": [], "withheldTotal": 0, "reused": 0,
        **s._extra("aiEgress", {}),
        "maskedText": "、".join(f"{MASK_LABELS.get(k, k)} {v} 處"
                               for k, v in s._extra("aiEgress", {}).get("masked", {}).items())},
        notify=changed)
    provenance = Property("QVariantMap", lambda s: s._provenance_view(), notify=changed)
    # 和上次的環境哪裡不同:跟 HTML 報告同一張英文表(report_en 的 REPORT)
    def _provenance_diff(self) -> list[str]:
        from codereview.desktop.sentences import table_text

        language = self._lang()
        return [table_text(note, language, "REPORT", "REPORT_PARTS") for note in self._extra("provenanceDiff", [])]

    provenanceDiff = Property("QVariantList", _provenance_diff, notify=changed)
    # 專案自己定義的規則(每行:代號 | 嚴重度 | 正規表示式 | 說明)
    customRulesText = Property(str, lambda s: "\n".join(
        f"{r['id']} | {SEVERITY_LABELS.get(r['severity'], r['severity'])} | {r['pattern']} | {r['message']}"
        for r in s._project_setting("custom_rules", [])), notify=changed)
    suppressedList = Property("QVariantList", lambda s: [
        {**row, "location": f"{row['path']}:{row['line']}"} for row in s._extra("suppressed", [])[:60]], notify=changed)
    suppressedTotal = Property(int, lambda s: int(s._extra("suppressedTotal", 0)), notify=changed)
    depMatrix = Property("QVariantMap", lambda s: s._memo(
        "depMatrix", (s._scan.get("id"), s._state, s._neuro.rowCount()),
        lambda: charts.dependency_matrix(s._neuro.blocks(), s._neuro_meta["edges"]) if s._state == "results"
        else {"labels": [], "cells": [], "size": 0, "hidden": 0, "back": 0, "cycles": 0}), notify=neuroChanged)
    callChainData = Property("QVariantMap", lambda s: s._call_chain, notify=changed)

    @Slot(str, int)
    def selectCallChain(self, path: str, index: int) -> None:
        """選一個函式,看誰呼叫它、它呼叫誰(各三層)。"""
        self._call_chain = charts.call_chain(self._symbols(), self._extra("calls", []), path, index) if path else {}
        self.changed.emit()

    @Slot(str, result="QVariantList")
    def searchFunctions(self, text: str) -> list[dict]:
        """名稱裡有這段文字的函式(整個專案,不限圖上畫出來的)。沒有輸入時列出全部(依檔案與行號排,最多 800 個)。"""
        needle = text.strip().lower()
        if not needle:
            rows = [{"path": path, "index": index, "name": name, "line": line}
                    for path, items in sorted(self._symbols().items())
                    for index, (name, kind, line, _end) in enumerate(items) if kind != "class"]
            return rows[:800]
        hits = []
        for path, items in self._symbols().items():
            for index, (name, kind, line, _end) in enumerate(items):
                if kind != "class" and needle in name.lower():
                    hits.append((not name.lower().startswith(needle), len(name), path, {"path": path, "index": index, "name": name, "line": line}))
        hits.sort(key=lambda h: h[:3])
        return [h[3] for h in hits[:200]]

    @Slot(str, result=str)
    def saveCustomRules(self, text: str) -> str:
        """存專案自己的規則。格式不對的那幾行不存,回傳錯誤訊息(空字串表示全部存好了)。"""
        from codereview.analyzers import more_checks

        if not self._project_path:
            return ""
        rules, problems = more_checks.parse_custom_rules(text)
        if problems:
            return ";".join(problems)
        self._store.set_project_settings(self._project_path, custom_rules=rules)
        self._audit("project_settings", self._project_path, change=f"自訂規則改成 {len(rules)} 條:" + "、".join(r["id"] for r in rules))
        self._say(f"已儲存 {len(rules)} 條自訂規則,下次檢測生效。")
        return ""

    cweCoverage = Property("QVariantList", lambda s: s._trust_part("cwe25"), notify=changed)
    projectMetrics = Property("QVariantMap", lambda s: {
        "known": bool(s._extra("metrics", None)), "functions": 0, "public": 0, "documented": 0, "docPercent": 0, "annotated": 0,
        "typePercent": 0, "tests": 0, "codeLines": 0, "testLines": 0, "testRatio": 0.0, "routes": 0, "routesProtected": 0,
        **(s._extra("metrics", None) or {})}, notify=changed)

    @Slot()
    def exportSbom(self) -> None:
        """把專案宣告的套件匯出成 CycloneDX 的 SBOM。只讀專案裡的宣告檔,寫到使用者選的位置。"""
        from PySide6.QtWidgets import QFileDialog

        if not self._project_path:
            return
        default = str(Path.home() / "Documents" / f"{Path(self._project_path).name}_sbom.cdx.json")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("匯出 SBOM"), default, "CycloneDX JSON (*.json)")
        if target:
            self.write_sbom(target)

    def write_sbom(self, target: str) -> bool:
        """把 SBOM 寫到 target。和其他匯出一樣:不能存在被檢測的專案裡,寫檔失敗要說出來。"""
        from codereview.reports import sbom

        if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
            return False
        try:
            count = sbom.write(self._project_path, target)
        except OSError as exc:
            self._say(f"匯出失敗:{exc}")
            return False
        self._audit("sbom_export", self._project_path, components=count)
        self._say(f"已匯出 SBOM:{count} 個套件。" if count else "已匯出 SBOM,但專案裡沒有找到宣告套件的檔案。")
        return True

    owaspCoverage = Property("QVariantList", lambda s: s._memo(
        "owasp", (s._scan.get("id"), s._lang()),
        lambda: trust_coverage.matrix(s._extra("tools", None) if s._scan else None, s._scan.get("mode", ""),
                                      s._lang())),
        notify=changed)
    modeCoverage = Property("QVariantMap", lambda s: s._trust_part("modeCoverage"), notify=changed)
    ruleStats = Property("QVariantList", lambda s: s._trust_part("ruleStats"), notify=changed)

    # ---- 可信度頁的重計算(gen-036 R1-1):大型專案上這幾份合起來要 0.3 秒以上,切到可信度頁會卡住畫面 ----
    TRUST_EMPTY = {
        "noiseFilter": {"on": True, "total": 0, "rules": [], "measured": False, "preview": False},
        "modeCoverage": {"rows": [], "modes": [], "level": -1, "modeLabel": ""},
        "ruleStats": [], "cwe25": [], "audit": [],
        "auditCheck": {"ok": True, "count": 0, "brokenAt": 0, "head": ""},
    }

    def _trust_jobs(self) -> dict:
        """{快取名: (key, compute)}。輸入都在畫面執行緒先取好,compute 只用取好的值,所以可以丟到背景算;
        key 和原本各屬性 _memo 的 key 一樣,背景算好之後各屬性直接讀到同一份快取。"""
        from codereview.desktop import sentences
        from codereview.trust import noise

        language = self._lang()
        scan, rows, root, store = self._scan, self._rows, self._project_path, self._store
        sid, extra = scan.get("id"), scan.get("extra", {})
        noise_off = set(self._project_setting("noise_disabled", []) or [])
        noise_on = bool(self._project_setting("noise_filter", True))
        rules_off = {d["rule"] for d in self._project_setting("disabled_rules", [])}
        measured = "noise" in extra

        def noise_view() -> dict:
            # 舊的檢測沒有預篩的紀錄:先算出「如果預篩會篩掉哪些」(不改紀錄;第 3 代,P33)
            counts = extra.get("noise", {}) if measured else noise.preview(rows, noise_off)
            items = [{"key": r.key, "label": sentences.ask_text(r.label, language),
                      "why": sentences.ask_text(r.why, language),
                      "count": counts.get(r.key, {}).get("count", 0), "examples": counts.get(r.key, {}).get("examples", []),
                      "enabled": r.key not in noise_off} for r in noise.RULES]
            items.sort(key=lambda r: -r["count"])
            return {"on": noise_on, "total": sum(r["count"] for r in items), "rules": items, "measured": measured,
                    "preview": not measured and bool(scan)}

        # 檢測方式的名稱(欄位標題、「這次跑的是」):和其他頁一樣用介面語言的名稱(Backend 情境,沒載入翻譯時查
        # backend_<代碼>.json);在畫面執行緒先換好,背景只用換好的字
        from codereview.desktop.i18n import backend_text

        ui_language = self._ui_lang()
        mode_names = {key: backend_text(label, ui_language) for key, label in MODE_LABELS.items()}

        def mode_view() -> dict:
            return {**trust_coverage.by_mode(scan.get("mode", "quick"), extra.get("tools", {}), rows, extra, language),
                    "modeLabel": mode_names.get(scan.get("mode", ""), ""),
                    "modes": [{"key": key, "label": mode_names[key]} for key in MODES]}

        def rule_stats() -> list[dict]:
            marks = store.mark_details(root) if root else {}
            # 例子是問題的標題(存起來的是中文):英文介面換成英文標題
            return [{**row, "disabled": row["rule"] in rules_off, "sharePercent": round(row["share"] * 100),
                     "example": sentences.finding_title(row["example"], language)}
                    for row in trust_feedback.rule_stats(rows, marks)]

        return {
            "noiseFilter": ((sid, self._mark_rev, tuple(sorted(noise_off)), language, noise_on), noise_view),
            "modeCoverage": ((sid, self._audit_rev, language, ui_language), mode_view),
            "ruleStats": ((sid, self._audit_rev, tuple(sorted(rules_off)), language), rule_stats),
            "cwe25": ((sid, self._audit_rev, language), lambda: trust_coverage.cwe_matrix(rows if scan else [], language)),
            # 稽核紀錄:驗算整條雜湊鏈要讀全部紀錄,紀錄越多越慢(所有專案共用,不分專案)
            "audit": ((self._audit_rev, ui_language), lambda: self._audit_view(ui_language)),
            "auditCheck": (self._audit_rev, store.verify_audit),
        }

    def _trust_part(self, name: str):
        """單獨讀其中一份(測試、其他呼叫的地方):已經算好就用快取,沒有就當場算。"""
        key, compute = self._trust_jobs()[name]
        return self._memo(name, key, compute)

    def _trust_panels(self) -> dict:
        """可信度頁用:這幾份重計算一起在背景算,還沒算好時先給上一次的結果(或空的)並標上 loading。"""
        jobs = self._trust_jobs()
        ready = {name: self._cache.get(name) for name in jobs}
        if all(hit is not None and hit[0] == jobs[name][0] for name, hit in ready.items()):
            return {**{name: hit[1] for name, hit in ready.items()}, "loading": False}
        key = tuple(key for key, _ in jobs.values())
        result = self._background("trustPanels", key, lambda: {name: compute() for name, (_, compute) in jobs.items()},
                                  {name: hit[1] if hit is not None else self.TRUST_EMPTY[name] for name, hit in ready.items()})
        if not result.get("loading") and "error" not in result:
            for name, (part_key, _) in jobs.items():         # 算好了:各屬性的快取也換成這一份,之後不再重算
                self._cache[name] = (part_key, result[name])
        return result

    trustPanels = Property("QVariantMap", _trust_panels, notify=backgroundChanged)   # 算好時只通知這一頁(見 QUIET_BACKGROUND)
    disabledRules = Property("QVariantList", lambda s: s._disabled_view(), notify=changed)
    # 算法的說明是後端的中文:跟著介面語言換(notices_en 的 SCAN 表)
    scoreBreakdown = Property("QVariantMap", lambda s: s._ui_fields({k: v for k, v in s._live().items() if k != "grade"},
                                                                   ("formula",)) if s._scan else {}, notify=changed)
    def _units_view(self) -> dict:
        """架構的型態。判斷的依據與限制是後端組的中文句子:跟著介面語言換(英文介面不能出現一段中文)。"""
        units = self._extra("units", {"style": "", "styleLabel": "", "units": [], "signals": [], "limits": []})
        language = self._lang()
        if language == "zh_TW" or not isinstance(units, dict):
            return units
        from codereview.desktop.sentences import units_text

        return {**units, "signals": [units_text(t, language) for t in units.get("signals") or []],
                "limits": [units_text(t, language) for t in units.get("limits") or []]}

    units = Property("QVariantMap", _units_view, notify=changed)
    auditRows = Property("QVariantList", lambda s: s._trust_part("audit"), notify=changed)
    auditCheck = Property("QVariantMap", lambda s: s._trust_part("auditCheck"), notify=changed)
    benchmark = Property("QVariantMap", lambda s: s._memo("benchmark", s._audit_rev, s._benchmark_view),
                         notify=changed)
    benchmarkBusy = Property(bool, lambda s: s._benchmark_worker is not None, notify=changed)
    gatePolicy = Property("QVariantMap", lambda s: s._gate_policy_view(), notify=changed)
    aiExcludes = Property(str, lambda s: "、".join(s._project_setting("ai_excludes", [])), notify=changed)
    aiPolicy = Property(str, lambda s: s._settings.values["ai_policy"], notify=changed)
    egressNotice = Property("QVariantMap", lambda s: s._egress_notice(), notify=changed)

    # ---------- 這次的變化、植入測試、專案的測試 ----------
    def _counted_rule(self):
        """算進「新出現」「還沒處理」的問題:確認的、沒有標記的、修改流程沒有轉成僅供參考的。
        總覽、歷史清單的那一列、歷史頁的比較都用這一條(第 38 代 R8-1)。"""
        from codereview.scan_compare import counted

        states = self._loop.get("states", {})
        return lambda d: counted(d) and not states.get(d["fingerprint"], {}).get("reference")

    def _appeared(self) -> tuple[list[dict], list[dict]]:
        """這次新出現(含復發)的問題:沒有標記的全部,以及其中算進數字的。"""
        appeared = [d for d in self._rows if d.get("status") in ("new", "reappeared") and not d.get("mark")]
        rule = self._counted_rule()
        return appeared, [d for d in appeared if rule(d)]

    def _changes_view(self) -> dict:
        """和上一次比:哪些檔案改了、因此多了哪些問題。給總覽用,讓「改了程式之後有沒有被發現」一眼看得到。"""
        changes = self._extra("changes", None)
        empty = {"known": False, "first": not self._previous(), "files": [], "fileCount": 0, "new": [], "newCount": 0, "referenceCount": 0,
                 "recheck": [], "recent": [], "recentCount": 0, "overdueCount": 0, "reviewCount": 0, "scoreBefore": -1.0, "scoreDelta": 0.0, "note": "",
                 "unseen": [], "unseenNote": "", "unscanned": [], "linesNote": "", "risky": [], "riskyTotal": 0,
                 "risk": {"known": False, "counts": {"high": 0, "medium": 0, "low": 0}, "files": [], "depthNote": ""},
                 "lines": {"known": False, "dynamic": False, "changed": 0, "exercised": 0, "blind": []}}
        if not self._scan:
            return empty
        # 和「和上次比」的數字、嚴重度的數字算同一批:確認的、沒有標記的、修改流程沒有轉成僅供參考的。
        # 僅供參考的推測另外數,標在標題上(不然「這次找到 35 個」旁邊是「28 個待處理」,對不起來)
        appeared, fresh = self._appeared()
        fresh.sort(key=lambda d: (SEVERITY_RANK.get(d["severity"], 9), d["file_path"], d["line_start"]))
        recent = [d for d in self._rows if d.get("recent") and d.get("status") == "persisting" and not d.get("mark")]
        previous = self._previous()
        view = {**empty, "new": self._titled([_brief(d) for d in fresh[:8]]), "newCount": len(fresh),
                "referenceCount": len(appeared) - len(fresh),
                "recent": self._titled([_brief(d) for d in recent[:5]]), "recentCount": len(recent),
                "overdueCount": sum(1 for d in self._rows if d.get("overdue")),      # 第 8 代:放太久的
                "reviewCount": sum(1 for d in self._rows if d.get("reviewDue")),     # 第 12 代:接受風險太久的(第 17 代轉正)
                "recheck": self._extra("aiRecheck", [])[:20]}
        if previous:
            view.update(scoreBefore=float(previous["score"]),
                        scoreDelta=round(float(self._scan.get("health_score", 0.0)) - float(previous["score"]), 1))
        if changes is None:
            return view
        return self._with_file_changes(view, changes, bool(fresh))

    def _with_file_changes(self, view: dict, changes: dict, fresh: bool) -> dict:
        """「改了什麼」卡片:改過的檔案、有沒有經過 AI、改過的行有沒有被執行到、不在檢測範圍的檔案。"""
        files = ([{"path": p, "kind": "changed", "kindLabel": "改過"} for p in changes["changed"]]
                 + [{"path": p, "kind": "added", "kindLabel": "新增"} for p in changes["added"]]
                 + [{"path": p, "kind": "removed", "kindLabel": "刪除"} for p in changes["removed"]])
        sent = set(self._extra("aiEgress", {}).get("paths", []))
        code = {f["path"] for f in self._files if f.get("language") in CODE_LANGUAGES}
        unseen = [f["path"] for f in files if f["kind"] != "removed" and f["path"] in code and f["path"] not in sent]
        for f in files:
            f["ai"] = f["path"] in sent
        view["unseen"] = unseen[:20]
        lines = changes.get("lines") or {}
        view["lines"] = {"known": False, "dynamic": False, "changed": 0, "exercised": 0, "blind": [], **lines}
        view["linesNote"] = _lines_note(lines, bool(sent), self._lang())
        view["risky"] = [{**item, "location": f"{item['path']}:{item['line']}"} for item in changes.get("risky", [])[:12]]
        view["riskyTotal"] = changes.get("riskyTotal", 0)
        unscanned = changes.get("unscanned", [])
        view["unscanned"] = unscanned[:20]
        view["unseenNote"] = self._unseen_note_text(len(unseen), unscanned)
        view["risk"] = self._risk_view(changes.get("riskTiers"), files)
        return {**view, "known": True, "files": files[:30], "fileCount": len(files),
                "note": _change_note(files, fresh, bool(unscanned))}

    def _unseen_note_text(self, unseen: int, unscanned: list[str]) -> str:
        """「改了什麼」卡片的說明:沒有經過 AI 的檔案、上次有這次沒跑的檢查、不在檢測範圍而改過的檔案,
        都換成介面的語言(R1-1)。繁體、简体中文的句子直接接;English 句子之間空一格,清單用逗號。"""
        language = self._lang()
        english = language == "en"
        notes = [self._ui_text(_unseen_note(self._scan.get("mode"), unseen))]
        lost = self._extra("lostChecks", [])
        if lost:
            # 檢查的名稱是固定的標籤:一個一個換成介面的語言(和檢測台的工具清單同一套)
            names = [sentences.name_text(name, language) for name in lost]
            notes.append(self._ui_text(f"上次有、這次沒有執行的檢查:{(', ' if english else '、').join(names)}。"))
        if unscanned:
            sep, more = (", ", ", …") if english else ("、", "…")
            notes.append(self._ui_text(f"另外有 {len(unscanned)} 個不在檢測範圍的檔案和上次不一樣(被設定排除、太大,或是產生的檔案):"
                                       + sep.join(unscanned[:4]) + (more if len(unscanned) > 4 else "") + "。裡面改了什麼沒有檢查。"))
        return (" " if english else "").join(n for n in notes if n)

    def _risk_view(self, tiers: dict | None, files: list[dict]) -> dict:
        """改動的風險分級(第 3 代):每個改過的檔案標上高、中、低風險與原因,高風險、沒有測試的排前面。
        files(總覽上的檔案清單)依風險重新排序,並標上 tier。"""
        from codereview.desktop import sentences
        from codereview.trust import change_risk

        if not tiers or not tiers.get("files"):
            return {"known": False, "counts": {"high": 0, "medium": 0, "low": 0}, "files": [], "depthNote": ""}
        language = self._lang()
        known = [f for f in tiers["files"] if isinstance(f, dict) and f.get("tier") in change_risk.TIER_ORDER
                 and f.get("path")]
        tier_of = {f["path"]: f["tier"] for f in known}
        for f in files:
            f["tier"] = tier_of.get(f["path"], "")
            f["tierLabel"] = change_risk.TIER_LABELS.get(f["tier"], "")
        files.sort(key=lambda f: change_risk.TIER_ORDER.get(f["tier"], 3))
        rows = [{"path": f["path"], "tier": f["tier"], "tierLabel": change_risk.TIER_LABELS[f["tier"]],
                 "untested": any(k == "untested" for k, _ in f.get("reasons", [])),
                 "reasons": ";".join(sentences.ask_text(change_risk.reason_text(k, v), language)
                                     for k, v in f.get("reasons", []))}
                for f in known[:40]]
        counts = {"high": 0, "medium": 0, "low": 0, **tiers.get("counts", {})}
        total = sum(counts.values())
        note = {"small": "改了 {} 個程式檔:每一個都值得看過。",
                "medium": "改了 {} 個程式檔:先看高風險的 {} 個。",
                "large": "改了 {} 個程式檔,沒辦法每一個都深看:只看高風險的 {} 個。"}[tiers.get("depth", "small")]
        text = note.format(total, counts["high"]) if note.count("{}") == 2 else note.format(total)
        if tiers.get("lines", 0) > LARGE_CHANGE_LINES:              # 參考 code-review-skill:一次審不完
            text += "這次改了 {} 行(超過 400 行),一次審不完,建議分批看或拆成幾次提交。".format(tiers["lines"])
        return {"known": True, "counts": counts, "files": rows, "depthNote": sentences.ask_text(text, language)}

    def _seeded_view(self) -> dict:
        data = trust_seeded.load(self._project_path) if self._project_path else {}
        if not data:
            return {"ready": False, "kinds": [], "seeds": [], "notes": [], "total": {}, "at": "", "withAi": False}
        # 舊的結果沒有分欄:從每一個 bug 是被哪些規則抓到的推回來
        seeds = []
        for stored in data["seeds"]:
            row = stored
            if "program" not in row:
                program, ai = trust_seeded.split_sources(row["by"]) if row["outcome"] == "caught" else (False, False)
                row = {**row, "program": program, "ai": ai, "hint": False}
            seeds.append(row)
        kinds = [{**kind, **trust_seeded.columns([r for r in seeds if r["kind"] == kind["kind"]])} for kind in data["kinds"]]
        total = {**data["total"], **trust_seeded.columns(seeds)}
        return {**data, "seeds": seeds, "kinds": kinds, "total": total, "ready": True, "at": local_time(data["at"]),
                "withAi": data.get("mode", "quick") != "quick"}

    changes = Property("QVariantMap", lambda s: s._memo(
        "changes", (s._scan.get("id"), s._audit_rev, s._lang()), s._changes_view), notify=changed)   # 說明依語言
    seededTest = Property("QVariantMap", lambda s: s._memo(
        "seeded", (s._project_path, s._audit_rev), s._seeded_view), notify=changed)
    seededBusy = Property(bool, lambda s: s._seeded_worker is not None, notify=changed)
    seededStep = Property(str, lambda s: s._seeded_step, notify=changed)
    seededTick = Signal()
    seededProgress = Property("QVariantMap", lambda s: s._seeded_progress(), notify=seededTick)

    def _seeded_progress(self) -> dict:
        """植入測試跑到哪裡:第幾步、這一步在做什麼、已經跑了多久。"""
        import re

        text = self._seeded_step
        match = re.match(r"步驟 (\d+)/(\d+):(.*?)(?: — (.*))?$", text)
        index, total, title, detail = (int(match[1]), int(match[2]), match[3], match[4] or "") if match else (0, 5, text, "")
        inner = re.search(r"(\d+)/(\d+)", detail)
        part = min(1.0, int(inner[1]) / max(int(inner[2]), 1)) if inner else 0.0
        seconds = int(time.monotonic() - self._seeded_started) if self._seeded_worker is not None else 0
        return {"busy": self._seeded_worker is not None, "index": index, "total": total, "title": title, "detail": detail,
                "fraction": min(1.0, (max(index - 1, 0) + part) / max(total, 1)), "seconds": seconds,
                "elapsed": self._minutes_seconds(seconds), "withAi": self._seeded_with_ai}
    runTests = Property(bool, lambda s: bool(s._project_setting("run_tests", False)), notify=changed)
    behaviourOn = Property(bool, lambda s: bool(s._project_setting("behaviour", True)), notify=changed)
    behaviourState = Property("QVariantMap", lambda s: {
        "ready": bool(s._extra("behaviour", None)), "functions": 0, "cases": 0, "ran": 0, "pending": 0, "unstable": 0,
        "changed": 0, "seconds": 0.0, "active": s._extra("tools", {}).get("behaviour") == "ran",
        **{k: v for k, v in (s._extra("behaviour", None) or {}).items() if k not in ("baseline", "observed", "covered", "aiCases")}},
        notify=changed)

    testCommand = Property(str, lambda s: str(s._project_setting("test_command", "")), notify=changed)
    testPython = Property(str, lambda s: str(s._project_setting("test_python", "")), notify=changed)

    @Slot(str, str)
    def saveTestSettings(self, command: str, python: str) -> None:
        """測試指令與執行測試用的 Python。兩個都留空表示用 pytest 與這套工具自己的 Python。"""
        if not self._project_path:
            return
        command, python = command.strip(), python.strip().strip('"')
        if python and not Path(python).is_file():
            self._say(f"找不到這個 Python:{python}。請確認路徑,或留空改用 Argus 自己的 Python。")
            return
        before = (self.testCommand, self.testPython)
        if before == (command, python):
            return
        self._store.set_project_settings(self._project_path, test_command=command, test_python=python)
        self._audit("project_settings", changes=[f"測試指令:{command or 'pytest'}", f"執行測試的 Python:{python or '(這套工具的)'}"])
        self._say("測試的設定已儲存,下次檢測開始使用。")

    # ---------- 定時檢測:程式開著、正在看這個專案時,每天固定時間做一次快速檢測 ----------
    def _schedule_view(self) -> dict:
        saved = self._project_setting("schedule", {}) or {}
        return {"enabled": bool(saved.get("enabled")), "time": saved.get("time", "09:00"), "last": saved.get("last", "")}

    schedule = Property("QVariantMap", _schedule_view, notify=changed)

    @Slot(bool, str, result=str)
    def setSchedule(self, enabled: bool, time_text: str) -> str:
        """開或關定時檢測、改時間。回傳錯誤訊息(成功是空字串)。只做快速檢測:不用 AI、不花錢、不執行專案的程式。"""
        if not self._project_path:
            return "先打開一個專案。"
        time_text = time_text.strip()
        try:
            hour, minute = (int(part) for part in time_text.split(":"))
            if not (0 <= hour < 24 and 0 <= minute < 60):
                raise ValueError
        except ValueError:
            return "時間請寫成 時:分,例如 09:00 或 18:30。"
        time_text = f"{hour:02d}:{minute:02d}"
        saved = {**(self._project_setting("schedule", {}) or {}), "enabled": bool(enabled), "time": time_text}
        self._store.set_project_settings(self._project_path, schedule=saved)
        self._audit("project_settings", changes=[f"定時檢測:{'每天 ' + time_text if enabled else '關'}"])
        self._say(f"已設定:程式開著、而且打開這個專案時,每天 {time_text} 做一次快速檢測。" if enabled
                  else "已關閉定時檢測。")
        self.changed.emit()
        return ""

    def _check_schedule(self, now=None) -> bool:
        """到了設定的時間、今天還沒做過,而且沒有在檢測:開始一次快速檢測。回傳有沒有開始。"""
        if not self._project_path or self._worker is not None or self._opening:
            return False
        saved = self._project_setting("schedule", {}) or {}
        if not saved.get("enabled"):
            return False
        now = now or datetime.now().astimezone()
        today = now.strftime("%Y-%m-%d")
        if saved.get("last") == today or now.strftime("%H:%M") < saved.get("time", "09:00"):
            return False
        self._store.set_project_settings(self._project_path, schedule={**saved, "last": today})
        if self._project_setting("run_tests", False) and not self._trusted():
            # 快速檢測也會執行專案的測試,但還沒信任這個專案:不在沒有人看著的時候問,今天先跳過
            self._say("定時檢測今天跳過:專案設定會執行專案自己的測試,但還沒信任這個專案。手動檢測一次並選擇信任,之後就會照常執行。")
            return False
        self._audit("scheduled_scan", time=saved.get("time", ""))
        self._next_purpose = "full"
        self.startScan("quick")
        return True

    # ---------- 檔案改了自動做快速檢測(第 4 代的突變,第 25 代轉正;每個專案自己開,預設關閉) ----------
    def _watch_signature(self) -> str:
        """這個專案程式檔的修改時間與大小(最多 5,000 個檔案;只看,不讀內容)。"""
        root = Path(self._project_path)
        parts = []
        for f in self._files[:WATCH_MAX_FILES]:
            try:
                stat = (root / f["path"]).stat()
            except (OSError, KeyError):
                continue
            parts.append(f"{f['path']}:{stat.st_mtime_ns}:{stat.st_size}")
        return hashlib.sha1("\n".join(parts).encode("utf-8"), usedforsecurity=False).hexdigest()

    def _check_watch(self, now: float | None = None) -> bool:
        """這個專案開了「檔案改了自動檢測」:檔案有變,而且停了兩分鐘沒再變(改完了),就做一次快速檢測。"""
        if not (self._project_path and self._project_setting("auto_scan", False)) \
                or self._worker is not None or self._opening or not self._files:
            return False
        now = time.monotonic() if now is None else now
        signature = self._watch_signature()
        state = self._watch_state
        if state.get("root") != self._project_path or "base" not in state:
            self._watch_state = {"root": self._project_path, "base": signature, "seen": signature, "since": now}
            return False
        if signature != state["seen"]:                  # 還在改:重新計時
            state.update(seen=signature, since=now)
            return False
        if signature == state["base"] or now - state["since"] < WATCH_QUIET_SECONDS:
            return False
        if self._project_setting("run_tests", False) and not self._trusted():
            return False
        state["base"] = signature
        self._audit("auto_scan")
        self._say("檔案改過了:自動做一次快速檢測(可以在專案設定關掉)。")
        # 只檢查改過的檔案(第 5 代):大型專案整個重新檢測要十幾分鐘;用完把範圍改回原本的
        scope = self._scope_state()
        before = scope.get("kind", "full")
        scope["kind"] = "changed"
        try:
            self.startScan("quick")
        finally:
            scope["kind"] = before
        return True

    autoScan = Property(bool, lambda s: bool(s._project_setting("auto_scan", False)) if s._project_path else False,
                        notify=changed)

    def _history_secrets_on(self) -> bool:
        """全專案檢測時也找 git 歷史裡刪掉的金鑰(第 18 代的突變,第 25 代轉正):每個專案可以關,預設開。
        只讀最近 500 個提交、git 最多 60 秒,只檢查一部分(異動、分支、資料夾)時不做。"""
        value = self._project_setting("history_secrets", None) if self._project_path else None
        return True if value is None else bool(value)

    historySecrets = Property(bool, lambda s: s._history_secrets_on(), notify=changed)

    @Slot(bool)
    def setHistorySecrets(self, enabled: bool) -> None:
        if not self._project_path or self._history_secrets_on() == bool(enabled):
            return
        self._store.set_project_settings(self._project_path, history_secrets=bool(enabled))
        self._audit("project_settings", changes=["找 git 歷史裡刪掉的金鑰:" + ("開" if enabled else "關")])
        self.changed.emit()

    @Slot(bool)
    def setAutoScan(self, enabled: bool) -> None:
        if not self._project_path or bool(self._project_setting("auto_scan", False)) == enabled:
            return
        self._store.set_project_settings(self._project_path, auto_scan=enabled)
        self._watch_state = {}
        self._audit("project_settings", changes=["檔案改了自動檢測:" + ("開" if enabled else "關")])
        self.changed.emit()

    @Slot(bool)
    def setBehaviourCheck(self, enabled: bool) -> None:
        if not self._project_path or bool(self._project_setting("behaviour", True)) == enabled:
            return
        self._store.set_project_settings(self._project_path, behaviour=enabled)
        self._audit("project_settings", changes=["檢測時比對行為基準:" + ("開" if enabled else "關")])
        self._say("下次檢測會比對行為基準。" if enabled else "下次檢測不會比對行為基準;已經建立的基準會留著。")
    projectTests = Property("QVariantMap", lambda s: s._extra(
        "projectTests", {"state": "off", "passed": 0, "failed": 0, "errors": 0, "seconds": 0.0, "failures": []}),
        notify=changed)

    # ---- 這次審查的範圍(第 2 代;Google eng-practices:沒有看完要說明看了哪些) ----
    def _review_scope(self) -> dict:
        if not self._scan:
            return {"total": 0, "aiSeen": 0, "unseen": [], "unseenTotal": 0, "byReason": [], "aiUsed": False}
        from codereview.desktop import sentences
        from codereview.discovery import CODE_LANGUAGES
        from codereview.trust import scope_report

        language = self._lang()

        def compute() -> dict:
            code = [f["path"] for f in self._files if f.get("path") and f.get("language") in CODE_LANGUAGES]
            failed = {d["file_path"] for d in self._rows if d["rule_id"] == "AI-FAIL"}
            result = scope_report.review_scope(self._scan.get("extra", {}), code, self._scan.get("mode", ""), failed)
            for item in result["byReason"]:
                item["text"] = sentences.ask_text(item["text"], language)
            for item in result["unseen"]:
                item["reasonText"] = sentences.ask_text(scope_report.REASONS[item["reason"]], language)
            for gate in result["gates"]:
                gate["text"] = sentences.ask_text(gate["text"], language)
            return result

        return self._memo("reviewScope", (self._scan.get("id"), len(self._files), language), compute)

    reviewScope = Property("QVariantMap", _review_scope, notify=changed)

    # ---- 常見誤報類別預篩(第 2 代;trust/noise.py,採用 Anthropic claude-code-security-review 的排除類別) ----
    # 這次每一類篩了幾個(含例子)、每一類的說明與有沒有關掉、整個預篩開著沒有;算法在 _trust_jobs,可信度頁讀 trustPanels
    noiseFilter = Property("QVariantMap", lambda s: s._trust_part("noiseFilter"), notify=changed)

    @Slot(bool)
    def setNoiseFilter(self, enabled: bool) -> None:
        """整個預篩開或關(這個專案;下次檢測生效)。"""
        if not self._project_path or bool(self._project_setting("noise_filter", True)) == enabled:
            return
        self._store.set_project_settings(self._project_path, noise_filter=enabled)
        self._audit("project_settings", changes=["常見誤報類別預篩:" + ("開" if enabled else "關")])
        self._say("下次檢測會把常見的誤報類別改列為僅供參考。" if enabled
                  else "下次檢測不會預篩常見的誤報類別,推測出來的問題全部照原樣計入。")
        self.changed.emit()

    @Slot(str, bool)
    def setNoiseRule(self, key: str, enabled: bool) -> None:
        """開或關某一類(例如確定「資源沒有關閉」在這個專案是真的問題)。"""
        from codereview.trust import noise

        rule = next((r for r in noise.RULES if r.key == key), None)
        if not self._project_path or rule is None:
            return
        disabled = set(self._project_setting("noise_disabled", []) or [])
        if (key not in disabled) == enabled:
            return
        disabled = (disabled - {key}) if enabled else (disabled | {key})
        self._store.set_project_settings(self._project_path, noise_disabled=sorted(disabled))
        self._audit("project_settings", changes=[f"誤報類別「{rule.label}」:" + ("預篩" if enabled else "不預篩")])
        self._say("下次檢測會預篩這一類。" if enabled else "下次檢測不再預篩這一類,這類問題照原樣計入。")
        self.changed.emit()

    @Slot(bool)
    def setRunTests(self, enabled: bool) -> None:
        if not self._project_path or bool(self._project_setting("run_tests", False)) == enabled:
            return
        self._store.set_project_settings(self._project_path, run_tests=enabled)
        self._audit("project_settings", changes=["檢測時執行專案自己的測試:" + ("開" if enabled else "關")])
        self._say("下次檢測會在副本上執行專案的測試。" if enabled else "下次檢測不會執行專案的測試。")

    @Slot()
    @Slot(bool)
    def runSeededTest(self, with_ai: bool = False) -> None:
        """with_ai:連 AI 一起測。AI 只審查被植入的那些檔案(植入前後各一次),會用到設定裡的 AI,可能有費用。"""
        if self._seeded_worker is not None or not self._project_path:
            return
        worker = SeededWorker(self._project_path, "standard" if with_ai else "quick", self._provider_factory)
        worker.done.connect(self._on_seeded)
        worker.failed.connect(self._on_seeded_failed)
        worker.stepped.connect(self._on_seeded_step)
        self._threads.add(worker)
        worker.finished.connect(lambda w=worker: self._threads.discard(w))
        self._seeded_worker, self._seeded_step = worker, "準備中"
        self._seeded_started, self._seeded_with_ai = time.monotonic(), with_ai
        self._seeded_timer.start()
        worker.start()
        self.seededTick.emit()
        self.changed.emit()

    def _on_seeded_step(self, step: str) -> None:
        self._seeded_step = step
        self.seededTick.emit()

    def _on_seeded(self, result: dict) -> None:
        self._seeded_worker, self._seeded_step = None, ""
        self._seeded_timer.stop()
        self.seededTick.emit()
        trust_seeded.save(result)
        total = result["total"]
        self._audit("seedtest", result["root"], **{k: total[k] for k in ("planted", "caught", "weak", "missed")})
        self._say(f"植入 {total['planted']} 個 bug:抓到 {total['caught']} 個,沒抓到 {total['missed']} 個。")

    def _on_seeded_failed(self, message: str) -> None:
        self._seeded_worker, self._seeded_step = None, ""
        self._seeded_timer.stop()
        self.seededTick.emit()
        self.changed.emit()
        self._say(f"植入測試沒有跑完:{message}")

    @Slot(str, str, str, str)
    def saveTrustSettings(self, fail_on: str, min_score: str, tiers: str, ai_excludes: str) -> None:
        """專案的品質門檻規則,以及不送給 AI 的路徑。"""
        if not self._project_path:
            return
        before = self._store.project_settings(self._project_path)
        policy = gate_rules.normalize({"fail_on": fail_on, "min_score": min_score or 0, "tiers": tiers})
        paths = [p.strip().replace("\\", "/").strip("/") for p in
                 ai_excludes.replace(",", "、").replace(",", "、").replace("\n", "、").split("、")]
        paths = [p for p in paths if p]
        self._store.set_project_settings(self._project_path, gate_policy=policy, ai_excludes=paths)
        changes = []
        if gate_rules.normalize(before.get("gate_policy", {})) != policy:
            changes.append("品質門檻改成:" + gate_rules.describe(policy))
        if before.get("ai_excludes", []) != paths:
            changes.append("不送給 AI 的路徑改成:" + ("、".join(paths) or "(無)"))
        if changes:
            self._audit("project_settings", changes=changes)
        self._say("已儲存,下次檢測開始使用。" if changes else "設定沒有變動。")

    @Slot(str, str, result=bool)
    def disableRule(self, rule: str, reason: str) -> bool:
        """停用一條規則。一定要寫理由;會記進稽核紀錄,之後每次檢測都會顯示它略過了幾個問題。"""
        rule, reason = rule.strip(), reason.strip()
        if not self._project_path or not rule:
            return False
        if not reason:
            self._say("停用規則要寫理由,之後別人才知道為什麼關掉。")
            return False
        rules = [d for d in self._project_setting("disabled_rules", []) if d["rule"] != rule]
        rules.append({"rule": rule, "reason": reason})
        self._store.set_project_settings(self._project_path, disabled_rules=rules)
        self._audit("project_settings", changes=[f"停用規則 {rule}"], rule=rule, reason=reason)
        self._say(f"已停用 {rule},下次檢測開始生效。")
        return True

    @Slot(str)
    def enableRule(self, rule: str) -> None:
        rules = self._project_setting("disabled_rules", [])
        kept = [d for d in rules if d["rule"] != rule]
        if len(kept) != len(rules):
            self._store.set_project_settings(self._project_path, disabled_rules=kept)
            self._audit("project_settings", changes=[f"重新啟用規則 {rule}"], rule=rule)
            self._say(f"已重新啟用 {rule},下次檢測開始生效。")

    @Slot(str)
    def setAiPolicy(self, policy: str) -> None:
        if policy not in ("any", "local") or policy == self._settings.values["ai_policy"]:
            return
        self._settings.update(ai_policy=policy)
        self._audit("settings", "", changes=["AI 政策改成:" + ("只用這台電腦上的模型" if policy == "local" else "可以使用雲端 AI")])
        self._say("已改成只用這台電腦上的模型,程式碼不會送到雲端。" if policy == "local" else "已允許使用雲端 AI。")

    @Slot()
    def runBenchmark(self) -> None:
        if self._benchmark_worker is not None:
            return
        worker = BenchmarkWorker()
        worker.done.connect(self._on_benchmark)
        worker.failed.connect(self._on_benchmark_failed)
        self._threads.add(worker)
        worker.finished.connect(lambda w=worker: self._threads.discard(w))
        self._benchmark_worker = worker
        worker.start()
        self.changed.emit()

    def _on_benchmark(self, result: dict) -> None:
        self._benchmark_worker = None
        trust_benchmark.save(result)
        overall = result["overall"]
        self._audit("benchmark", "內建題庫", recall=overall["recall"], precision=overall["precision"],
                    cases=overall["cases"])
        self._say(f"題庫 {overall['cases']} 題:召回率 {overall['recall']:.0%},精確率 {overall['precision']:.0%}。")

    def _on_benchmark_failed(self, message: str) -> None:
        self._benchmark_worker = None
        self._say(f"題庫沒有跑完:{message}")

    def write_audit(self, target: str) -> bool:
        if self._project_path and Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
            return False
        try:
            count = exports.write_audit_csv(self._store, target)
        except OSError as exc:
            self._say(f"匯出失敗:{exc}")
            return False
        self._audit("audit_export", "", count=count, path=str(target))
        self._say(f"已匯出 {count} 筆稽核紀錄到 {target}")
        return True

    @Slot()
    def exportAudit(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        day = f"{datetime.now().astimezone():%Y%m%d}"
        default = str(Path.home() / "Documents" / f"{self._file_label(f'程式碼檢測_稽核紀錄_{day}', f'Argus_audit_log_{day}')}.csv")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("匯出稽核紀錄"), default, "CSV (*.csv)")
        if target:
            self.write_audit(target)

    # ---------- 專案 ----------
    def _excludes(self, root: str | None = None) -> tuple[str, ...]:
        root = root or self._project_path
        if not root:
            return ()
        return tuple(self._store.project_settings(root).get("excludes", []))

    def _scan_excludes(self, root: str | None = None) -> tuple[str, ...]:
        """檢測實際用的範圍(第 38 代):專案設定的排除,加上 .argus.toml 的 exclude 與 include(「!路徑」)。
        預覽、功能地圖找 QML 檔都用這一份,和按下開始後的檢測、命令列看到的檔案一樣。"""
        from codereview import project_options

        root = root or self._project_path
        if not root:
            return ()
        try:
            return tuple(project_options.project_fields(self._store, root)["excludes"])
        except Exception:  # noqa: BLE001 - 設定讀不到時退回畫面上存的排除
            return self._excludes(root)

    def _project_rows(self) -> list[dict]:
        # Reading every project's latest scan is slow; keep it until something is saved.
        if self._project_cache is None:
            self._project_cache = self._read_projects()
        current = str(Path(self._project_path)) if self._project_path else ""
        scanning = Path(self._scan_root) if self._scan_root else None
        percent = self._overall_percent() if scanning else 0.0
        return [{**row, "current": row["rootPath"] == current,
                 "scanning": scanning is not None and Path(row["rootPath"]) == scanning, "percent": percent}
                for row in self._project_cache]

    def _read_projects(self) -> list[dict]:
        rows = []
        current = ""
        stats = getattr(self, "_project_stats", None)
        if stats is None:
            stats = self._project_stats = {}
        for project in self._store.list_projects():
            row = {"rootPath": project["root_path"], "name": project["name"], "scanCount": project["scan_count"],
                   "lastScanId": project["last_scan_id"] or 0, "exists": Path(project["root_path"]).is_dir(),
                   "current": project["root_path"] == current, "scanned": bool(project["last_scan_id"]),
                   "score": 0.0, "grade": "", "gate": "", "gateLabel": "", "total": 0, "finishedAt": "", "trend": [],
                   "counts": {"critical": 0, "high": 0, "medium": 0, "low": 0}}
            if project["last_scan_id"]:
                marks = self._store.marks(project["root_path"])              # 檢測之後才做的標記也要算
                # 最新的檢測、檢測次數、標記都沒變,統計就一樣:記住,不用每次都讀幾萬筆問題(大型專案要兩秒多)
                key = (project["last_scan_id"], project["scan_count"], hash(frozenset(marks.items())))
                hit = stats.get(project["root_path"])
                if hit is None or hit[0] != key:
                    hit = (key, self._project_stats_for(project, marks))
                    stats[project["root_path"]] = hit
                row.update(hit[1])
            rows.append(row)
        return rows

    def _project_stats_for(self, project: dict, marks: dict) -> dict:
        # 只讀算分數要的欄位與門檻:每個專案都讀整份問題與紀錄的話,開程式時大型專案一瞬間多佔兩百多 MB
        info = self._store.scan_brief(project["last_scan_id"])
        found = self._store.score_rows(project["last_scan_id"])
        for d in found:
            d["mark"] = marks.get(d["fingerprint"], "")
        counts = Counter(d["severity"] for d in found if d["verified"] and not d["mark"])
        gate = info["gate"] or {}
        current_score = scoring.live(found, int(info.get("loc", 0) or 0))
        return {"score": current_score["score"], "grade": current_score["grade"]["letter"],
                "gate": gate.get("result", ""), "gateLabel": gate.get("label", ""),
                "finishedAt": local_time(info["finished_at"]), "total": sum(counts.values()),
                "counts": {k: counts.get(k, 0) for k in ("critical", "high", "medium", "low")},
                "trend": self._store.score_trend(project["root_path"])[-12:]}

    projects = Property("QVariantList", _project_rows, notify=changed)
    hasProject = Property(bool, lambda s: bool(s._project_path), notify=changed)
    projectDefaultMode = Property(str, lambda s: s._store.project_settings(s._project_path).get(
        "default_mode", "standard") if s._project_path else "standard", notify=changed)
    projectExcludes = Property(str, lambda s: "、".join(s._excludes()), notify=changed)

    def _project_file_view(self) -> dict:
        """專案資料夾裡的 .argus.toml(第 24 代):有沒有、排除幾個、停用幾條、調整幾條、哪裡寫錯。依檔案的修改時間記住。"""
        from codereview import project_file

        empty = {"found": False, "exclude": [], "disable": [], "severity": [], "problems": []}
        if not self._project_path:
            return empty
        path = Path(self._project_path) / project_file.FILE_NAME
        try:
            stamp = path.stat().st_mtime if path.is_file() else 0.0
        except OSError:
            stamp = 0.0
        cached = getattr(self, "_project_file_cache", None)
        if cached and cached[0] == (self._project_path, stamp):
            return cached[1]
        loaded = project_file.load(self._project_path)
        view = {"found": loaded["found"], "exclude": loaded["exclude"],
                "disable": [f"{d['rule']}:{d['reason']}" for d in loaded["disable"]],
                "severity": [f"{rule} → {level}" for rule, level in sorted(loaded["severity"].items())],
                "problems": loaded["problems"]}
        self._project_file_cache = ((self._project_path, stamp), view)
        return view

    projectFile = Property("QVariantMap", _project_file_view, notify=changed)
    projectScanCount = Property(int, lambda s: len(s._history), notify=changed)

    # ---------- 檢查項目 ----------
    def _check_context(self, mode: str | None = None) -> dict:
        """檢測前的預估用:依專案現況與這台電腦的工具,判斷每一項會不會執行。"""
        return {"languages": self._preview["languages"], "mode": mode or self._mode,
                "unavailable": self._unavailable, "has": self._preview["has"],
                "ai_ready": self._settings.values["provider"] == "ollama" or claude_credentials_found()}

    ORBIT_LIMIT = 3000                # 狀態圖最多畫幾個光點
    BACKGROUND_RETRY = 30.0     # 背景計算失敗之後,同一份資料隔多少秒才重算

    def _background(self, name: str, key, compute, empty):
        """和 _memo 一樣記住結果,但算的時候不擋住畫面:還沒算好時先回傳上一次的結果(沒有就是 empty),
        並標上 loading;算好之後通知畫面更新。給要讀整個資料庫、會花幾秒的統計用。"""
        hit = self._cache.get(name)
        if hit is not None and hit[0] == key:
            return {**hit[1], "loading": False}
        failed = self._bg_failed.get(name)
        if failed is not None and failed[0] == key and time.monotonic() - failed[1] < self.BACKGROUND_RETRY:
            # 同一份資料剛算失敗:冷卻時間內不重算(不然「失敗→通知→重讀→再算」會變成沒有間隔的迴圈)
            return {**(hit[1] if hit is not None else empty), "loading": False, "error": failed[2]}
        worker = self._bg_workers.get(name)
        if worker is None or worker.key != key:
            worker = CallWorker(name, key, compute)
            worker.done.connect(self._on_background)
            worker.finished.connect(worker.deleteLater)
            self._bg_workers[name] = worker
            worker.start()
        return {**(hit[1] if hit is not None else empty), "loading": True}

    def _on_background(self, name: str, key, value) -> None:
        if isinstance(value, dict) and "error" in value and len(value) == 1:
            incidents.record("error", f"背景計算失敗({name})", str(value["error"]), "背景計算")
        worker = self._bg_workers.get(name)
        if worker is not None and worker.key == key:
            self._bg_workers.pop(name, None)
        if isinstance(value, dict) and "error" in value and len(value) == 1:
            # 失敗:上一次成功的結果留著,記下失敗的時間;冷卻時間過了或資料換了才重算
            self._bg_failed[name] = (key, time.monotonic(), str(value["error"]))
        else:
            self._bg_failed.pop(name, None)
            self._cache[name] = (key, value)
        # 算好了只通知用得到它的畫面:changed 會讓每一頁都重算(大型專案要一秒多),用量頁一打開就卡住
        if name in self.QUIET_BACKGROUND:
            self.backgroundChanged.emit()
        elif name == "moduleOverview":
            self.scopeChanged.emit()
        elif name in ("featureGraph", "featureShot"):          # 功能地圖的圖與截圖:只有功能地圖那一頁用
            self.featureChanged.emit()
        else:
            self.changed.emit()

    QUIET_BACKGROUND = ("usage", "control", "systemMap", "fixDiff", "thirdParty", "scanComparison", "dataUsage",
                        "variants", "lineBlame", "fileHistory", "trustPanels")     # 只有自己那一頁用到的背景統計

    def _memo(self, name: str, key, compute):
        """同樣的資料只算一次。畫面每次更新都會重新讀這些屬性,不能每次都重算整份檢查目錄。"""
        hit = self._cache.get(name)
        if hit is None or hit[0] != key:
            hit = (key, compute())
            self._cache[name] = hit
        return hit[1]

    def _check_rows(self) -> list[dict]:
        context = self._scan.get("extra", {}).get("context")
        if not context:
            return []
        return self._memo("checks", (self._scan.get("id"), self._rows_key(), id(self._unavailable)),
                          lambda: catalog.evaluate({**context, "unavailable": self._unavailable}, self._rows))

    checks = Property("QVariantList", _check_rows, notify=changed)
    # ---- 信任專案:實測模式、測試頁、功能地圖的介面會執行被檢測專案的程式,第一次之前先問 ----
    TRUST_REASONS = {
        "scan": "實測以上的檢測方式會在專案的副本裡實際執行它的函式(行為基準、壓力測試),有設定的話也會執行專案自己的測試。",
        "trial": "測試頁會在專案的副本裡實際執行你選的函式。",
        "ui": "功能地圖會在另一個行程裡載入專案自己的 QML 介面;QML 裡可以寫 JavaScript,載入時就會執行。",
    }

    def _trusted(self) -> bool:
        return bool(self._project_path) and bool(self._store.project_settings(self._project_path).get("trusted"))

    def _needs_trust(self, kind: str, retry) -> bool:
        """還沒信任這個專案:記下要做的事、請畫面問使用者,回傳 True(呼叫的地方先不要做)。"""
        if self._trusted():
            return False
        self._trust_request = {"kind": kind, "reason": self.TRUST_REASONS.get(kind, ""),
                               "project": Path(self._project_path).name, "page": self._page}
        self._trust_retry = retry
        self.changed.emit()
        return True

    def _dialog_fields(self, data: dict, key: str = "text") -> dict:
        """信任詢問的原因、AI 測試連線的結果換成介面語言(英文照 fixreport_en.DIALOG)。"""
        from codereview.desktop import sentences

        language = self._lang()
        if not data or language == "zh_TW" or not isinstance(data.get(key), str):
            return data
        return {**data, key: sentences.table_text(data[key], language, "DIALOG", "DIALOG_PARTS")}

    trustRequest = Property("QVariantMap", lambda s: s._dialog_fields(getattr(s, "_trust_request", None) or {}, "reason"),
                            notify=changed)
    projectTrusted = Property(bool, lambda s: s._trusted(), notify=changed)

    @Slot()
    def trustProject(self) -> None:
        """使用者確認信任這個專案:記在專案設定裡(以後不再問),接著做剛才被擋下的事。"""
        if not self._project_path:
            return
        self._store.set_project_settings(self._project_path, trusted=True)
        self._project_cache = None
        self._audit("project_trusted", self._project_path)
        retry, self._trust_retry, self._trust_request = getattr(self, "_trust_retry", None), None, None
        self.changed.emit()
        self.featureChanged.emit()
        if retry is not None:
            retry()

    def _drop_trust_request(self) -> bool:
        """把還沒回答的信任詢問收起來(不算拒絕,也不顯示通知)。第 36 代:使用者離開問的那一頁之後,
        對話框不能還留在別的頁面上。有收起來回傳 True。"""
        if not getattr(self, "_trust_request", None):
            return False
        self._trust_retry, self._trust_request = None, None
        return True

    @Slot()
    def declineTrust(self) -> None:
        self._trust_retry, self._trust_request = None, None
        self._say("沒有執行。只要不信任這個專案,就只用快速檢測(只讀檔案、不執行程式)。")
        self.changed.emit()

    @Slot()
    def revokeTrust(self) -> None:
        if self._project_path:
            self._store.set_project_settings(self._project_path, trusted=False)
            self._project_cache = None
            self._audit("project_untrusted", self._project_path)
            self.changed.emit()

    # ---- 關於與維護:授權、隱私、診斷包、備份還原、檢查新版本、AI 測試連線、導覽 ----
    def _about(self) -> dict:
        from codereview import legal

        language = self._lang()
        return self._memo("about", language, lambda: dict(legal.texts(language)))

    def _third_party(self) -> dict:
        """第三方元件清單要讀每個套件的說明檔(約 0.25 秒):在背景讀,讀好之前顯示「正在讀取」。
        原本放在 aboutInfo 裡,設定頁一建立就在畫面的執行緒上讀,切到設定頁要停一下。"""
        from codereview import legal

        return self._background("thirdParty", 1, lambda: {"rows": legal.third_party()}, {"rows": []})

    aboutInfo = Property("QVariantMap", _about, notify=changed)
    thirdParty = Property("QVariantMap", _third_party, notify=backgroundChanged)
    maintenanceText = Property(str, lambda s: s._in_language(getattr(s, "_maintenance_text", "")), notify=changed)
    updateInfo = Property("QVariantMap", lambda s: s._ui_fields(getattr(s, "_update_info", None) or {}, ("text",)),
                          notify=changed)
    # 自動檢查發現的新版本(畫面下方的提示用):略過的版本、這次關掉的都不提示
    updateOffer = Property("QVariantMap", lambda s: getattr(s, "_update_offer", None) or {}, notify=changed)
    updateAuto = Property(bool, lambda s: s._settings.values.get("update_auto", "1") != "0", notify=changed)
    updateSkipped = Property(str, lambda s: s._settings.values.get("update_skip", ""), notify=changed)
    aiTest = Property("QVariantMap", lambda s: s._dialog_fields(getattr(s, "_ai_test", None) or {}), notify=changed)
    updateUrl = Property(str, lambda s: s._settings.values.get("update_url", ""), notify=changed)
    tourDone = Property(bool, lambda s: s._settings.values.get("tour_done") == "1" or bool(os.environ.get("CODEREVIEW_NO_TOUR"))
                        and s._settings.values.get("tour_done") != "again", notify=changed)

    def _maintained(self, action: str, path: str, text: str) -> None:
        """維護的動作做完:寫進稽核紀錄(只記檔名,不記完整路徑),再告訴使用者。"""
        self._audit(action, "", file=Path(path).name)
        self._maintain(text)

    def _maintain(self, text: str) -> None:
        self._maintenance_text = text
        self._say(text)
        self.changed.emit()

    # ---- 作者與意見回饋(設定 → 關於與維護) ----
    authorInfo = Property("QVariantMap", lambda s: {"name": __import__("codereview").__author__,
                                                    "email": __import__("codereview").FEEDBACK_EMAIL}, constant=True)

    @Slot()
    def sendFeedback(self) -> None:
        """用這台電腦的郵件程式開一封寄給作者的信(只帶版本與環境)。Argus 自己不送出任何東西。"""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from codereview.desktop import feedback

        if not QDesktopServices.openUrl(QUrl(feedback.mailto(self._ui_lang()))):
            self.copyFeedbackInfo()
            return
        self._say("已經用郵件程式開好一封回饋信;寫好之後由你按寄出。")

    @Slot(str)
    def openFeedback(self, kind: str) -> None:
        """在 GitHub 回饋:bug 開錯誤回報表單(預先填好版本與環境),idea 與 question 開 Discussions。
        只是用瀏覽器打開網頁,Argus 自己不送出任何東西。"""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from codereview.desktop import feedback

        url = feedback.issue_url(self._ui_lang()) if kind == "bug" else feedback.discussion_url(kind)
        QDesktopServices.openUrl(QUrl(url))

    @Slot()
    def copyFeedbackInfo(self) -> None:
        """沒有郵件程式時:把收件人、範本、版本與環境複製起來,貼到網頁信箱。"""
        from PySide6.QtGui import QGuiApplication

        from codereview.desktop import feedback

        QGuiApplication.clipboard().setText(feedback.clipboard_text(self._ui_lang()))
        self._say(f"已複製回饋信的收件人與範本({__import__('codereview').FEEDBACK_EMAIL}),可以貼到網頁信箱。")

    @Slot()
    def exportDiagnostics(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from codereview.desktop import maintenance

        now = f"{datetime.now():%Y%m%d_%H%M%S}"
        default = str(Path.home() / f"{self._file_label(f'Argus_診斷包_{now}', f'Argus_diagnostics_{now}')}.zip")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("匯出診斷包"), default, "ZIP (*.zip)")
        if not target:
            return
        values, projects = dict(self._settings.values), self._store.list_projects()
        self._run_job("匯出診斷包", lambda _r: maintenance.export_diagnostics(target, values, projects),
                      lambda _v: self._maintained("diagnostics_export", target,
                                                  f"已匯出診斷包:{target}(不含程式碼與金鑰)。"), expected=2)

    @Slot()
    def backupData(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from codereview.desktop import maintenance

        now = f"{datetime.now():%Y%m%d_%H%M%S}"
        default = str(Path.home() / f"{self._file_label(f'Argus_備份_{now}', f'Argus_backup_{now}')}.zip")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("備份檢測紀錄"), default, "ZIP (*.zip)")
        if not target:
            return
        size = (data_dir() / "codereview.db").stat().st_size if (data_dir() / "codereview.db").is_file() else 0
        self._run_job("備份檢測紀錄", lambda _r: maintenance.backup(target),
                      lambda _v: self._maintained("backup", target,
                                                  f"已備份到 {target}。AI 金鑰沒有放進備份,換電腦時要重新貼一次。"),
                      expected=1 + size / 40e6)

    @Slot()
    def restoreData(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        from codereview.desktop import maintenance

        source, _ = QFileDialog.getOpenFileName(None, self._dialog("從備份還原"), str(Path.home()), "ZIP (*.zip)")
        if not source:
            return
        try:
            info = maintenance.stage_restore(source)
            when = f"(備份時間 {info['time']})" if info.get("time") else ""
            self._maintained("restore_staged", source,
                             f"備份檔沒問題{when}。請關掉 Argus 再打開,就會換成備份的資料;現在的資料會另存一份。")
        except Exception as exc:  # noqa: BLE001 - 壞掉的檔案、不是備份檔:說清楚就好
            self._maintain(f"不能用這個檔案還原:{exc}。請選 Argus「備份檢測紀錄」存下來的 .zip。")

    @Slot(str)
    def checkUpdate(self, url: str) -> None:
        """「立即檢查更新」。url 空的就讀 GitHub Releases(或設定裡的網址)。"""
        from codereview import release_notes
        from codereview.desktop import maintenance

        url = url.strip() or self._settings.values.get("update_url", "").strip()
        if url != self._settings.values.get("update_url", "").strip():
            self._settings.values["update_url"] = url
            self._settings.update(update_url=url or " ")
        self._update_info = {"state": "checking", "text": "正在檢查…"}
        self.changed.emit()
        worker = CallWorker("update", url, lambda: maintenance.check_update(url, release_notes.CURRENT["build"]))
        worker.done.connect(self._on_update_checked)
        worker.finished.connect(worker.deleteLater)
        self._update_worker = worker
        worker.start()

    def autoCheckUpdate(self, now=None) -> bool:
        """啟動之後在背景檢查一次新版本:有開自動檢查、不是離線模式、離上一次超過一天才查。
        查不到(沒有網路、GitHub 連不上)不說任何話。回傳有沒有開始檢查。"""
        from codereview import release_notes
        from codereview.desktop import maintenance

        values = self._settings.values
        if values.get("update_auto", "1") == "0" or os.environ.get("CODEREVIEW_OFFLINE") or \
                getattr(self, "_update_auto_worker", None) is not None:
            return False
        now = now or datetime.now(timezone.utc)
        try:
            last = datetime.fromisoformat(values.get("update_checked", ""))
        except ValueError:
            last = None
        if last is not None and (now - last).total_seconds() < 86_400:
            return False
        self._settings.update(update_checked=now.isoformat(timespec="seconds"))
        url = values.get("update_url", "").strip()
        worker = CallWorker("update-auto", url, lambda: maintenance.check_update(url, release_notes.CURRENT["build"]))
        worker.done.connect(self._on_update_auto)
        worker.finished.connect(worker.deleteLater)
        self._update_auto_worker = worker
        worker.start()
        return True

    def _on_update_auto(self, _name: str, _key, value) -> None:
        self._update_auto_worker = None
        if isinstance(value, dict) and value.get("state") == "newer" and \
                value.get("version") != self._settings.values.get("update_skip", ""):
            self._update_offer = value
            self._update_info = value
            self.changed.emit()

    @Slot()
    def openUpdate(self) -> None:
        """打開這台電腦該下載的檔案(找不到就打開發行頁)。只開 GitHub 或設定的網址,不自動安裝。"""
        offer = getattr(self, "_update_offer", None) or getattr(self, "_update_info", None) or {}
        target = offer.get("url") or offer.get("page") or ""
        if target.startswith("https://"):
            QDesktopServices.openUrl(QUrl(target))
        self._update_offer = {}
        self.changed.emit()

    @Slot()
    def skipUpdate(self) -> None:
        """這個版本不再提示(下一個版本出來會再提示)。"""
        offer = getattr(self, "_update_offer", None) or getattr(self, "_update_info", None) or {}
        if offer.get("version"):
            self._settings.update(update_skip=offer["version"])
        self._update_offer = {}
        self.changed.emit()

    @Slot()
    def dismissUpdate(self) -> None:
        """這次先不要(下次啟動、隔天檢查時還會再提示)。"""
        self._update_offer = {}
        self.changed.emit()

    @Slot(bool)
    def setUpdateAuto(self, on: bool) -> None:
        self._settings.update(update_auto="1" if on else "0")
        self.changed.emit()

    @Slot()
    def testAiConnection(self) -> None:
        from codereview.desktop import maintenance

        values = self._settings.values
        provider = values.get("provider", "")
        model = values.get(f"{provider}_model", "")
        self._ai_test = {"state": "checking", "text": "正在測試…"}
        self.changed.emit()
        info = self._settings.provider_info(provider)
        if info is not None:                       # 其他供應者:只查模型清單(不花錢)
            key = os.environ.get(info["env"], "") if info.get("env") else ""
            key = key or keystore.load(provider)
            worker = CallWorker("aitest", provider, lambda: maintenance.test_other(info, key))
        else:
            worker = CallWorker("aitest", provider, lambda: maintenance.test_ai(provider, model, values.get("ollama_host", "")))
        worker.done.connect(self._on_ai_tested)
        worker.finished.connect(worker.deleteLater)
        self._ai_test_worker = worker
        worker.start()

    def _on_update_checked(self, _name: str, _key, value) -> None:
        self._update_info = value if isinstance(value, dict) else {"state": "error", "text": str(value)}
        self.changed.emit()

    def _on_ai_tested(self, _name: str, _key, value) -> None:
        self._ai_test = {**(value if isinstance(value, dict) else {"ok": False, "text": str(value)}), "state": "done"}
        self.changed.emit()

    @Slot(bool)
    def setTourDone(self, done: bool) -> None:
        self._settings.update(tour_done="1" if done else "again")         # again:從設定按「重新看導覽」
        self.changed.emit()

    # 介面語言(翻譯器由 app.create_engine 裝上;沒有引擎時只記下設定)
    language = Property(str, lambda s: s._ui_lang(), notify=changed)
    languageSetting = Property(str, lambda s: s._settings.values.get("language", "auto"), notify=changed)
    detectedLanguage = Property(str, lambda s: __import__("codereview.desktop.i18n", fromlist=["detect"]).detect(), constant=True)
    uiLanguages = Property("QVariantList", lambda s: __import__("codereview.desktop.i18n", fromlist=["LANGUAGES"]).LANGUAGES,
                         constant=True)

    @Slot(str)
    def setLanguage(self, code: str) -> None:
        from codereview.desktop.i18n import AUTO, CODES

        if code not in CODES and code != AUTO:
            return
        self._settings.update(language=code)
        # 清單的標題和右邊的詳細內容走同一個語言(R7-1):日文、德文…的後端文字是英文,
        # 不能把介面代碼(ja、de、auto)直接給清單,finding_title 不認得就會照原文(中文)
        self._findings.set_language(self._lang())
        self.selectionChanged.emit()
        translations = getattr(self, "_i18n", None)
        if translations is not None:
            translations.apply(code)
        self.changed.emit()
        self.filterChanged.emit()               # 修改進度圖與它的篩選選單也跟著換語言(R3-1)

    # ---- 版本與版次、更新紀錄、Argus 自己的程式架構(設定頁)----
    def _version_info(self) -> dict:
        from codereview import __version__, release_notes

        current = release_notes.CURRENT
        return {"version": __version__, "build": current["build"], "date": current["date"], "label": release_notes.label()}

    versionInfo = Property("QVariantMap", _version_info, constant=True)
    def _release_notes(self) -> list[dict]:
        """版本紀錄跟著介面語言:繁體中文原文;简体中文整句轉換;其他語言用英文(release_notes.EN)。"""
        from codereview import release_notes

        language = self._lang()
        rows = release_notes.notes(english=language not in ("zh_TW", "zh_CN"))
        if language == "zh_CN":
            rows = [{**row, "title": self._in_language(row["title"]), "items": [self._in_language(i) for i in row["items"]]}
                    for row in rows]
        return rows

    releaseNotes = Property("QVariantList", lambda s: s._release_notes(), notify=changed)

    def _system_map(self) -> dict:
        """讀 Argus 自己的原始碼畫出程式架構:要讀一百個檔案(約兩秒),在背景算,算好之後記住。"""
        from codereview import __version__
        from codereview.desktop import system_map

        return self._background("systemMap", __version__, system_map.build,
                                {"nodes": [], "edges": [], "layers": 0, "groups": [], "total": 0})

    systemMap = Property("QVariantMap", _system_map, notify=backgroundChanged)

    languageSupport = Property("QVariantList", lambda s: catalog.language_support(
        s._unavailable, s._scan.get("extra", {}).get("context", {}).get("counts") or s._preview.get("counts", {})), notify=changed)
    otherSupport = Property("QVariantList", lambda s: catalog.other_support(), constant=True)
    languageDepth = Property("QVariantList", lambda s: catalog.language_depth(
        s._scan.get("extra", {}).get("context", {}).get("counts") or s._preview.get("counts", {}),
        s._unavailable), notify=changed)
    skippedFiles = Property("QVariantList", lambda s: s._extra("skipped", []), notify=changed)
    skippedTotal = Property(int, lambda s: s._extra("skippedTotal", 0), notify=changed)
    checkSummary = Property("QVariantMap", lambda s: s._memo(
        "checkSummary", id(s._check_rows()), lambda: catalog.summarize(s._check_rows())), notify=changed)

    def _plan_key(self) -> tuple:
        context = self._check_context()
        return (context["mode"], tuple(context["languages"]), tuple(context["has"]), id(self._unavailable),
                context["ai_ready"])

    def _mode_plans(self) -> dict:
        return self._memo("plans", self._plan_key()[1:], self._compute_mode_plans)

    def _compute_mode_plans(self) -> dict:
        plans = {}
        for mode in MODES:
            rows = catalog.evaluate(self._check_context(mode))
            summary = catalog.summarize(rows)
            summary["missing"] = [{"name": r["name"], "reason": r["reason"]} for r in rows
                                  if r["state"] == "notrun" and "檢測才會執行" not in r["reason"]][:6]
            plans[mode] = summary
        return plans

    modePlans = Property("QVariantMap", _mode_plans, notify=changed)
    plannedChecks = Property("QVariantList", lambda s: s._memo(
        "planned", s._plan_key(), lambda: catalog.evaluate(s._check_context())), notify=changed)
    filterCheck = Property(str, lambda s: s._check_filter, notify=filterChanged)
    filterCheckName = Property(str, lambda s: next(
        (c.name for c in catalog.CATALOG if c.id == s._check_filter), ""), notify=filterChanged)

    scanId = Property(int, lambda s: s._scan.get("id", 0), notify=changed)
    def _is_latest(self) -> bool:
        return bool(self._history) and self._scan.get("id") == self._history[-1]["id"]

    def _live(self) -> dict:
        """現在的分數與評級。看最新一次檢測時,用現在的標記重算(標記之後不用重新檢測分數就會變);
        回頭看舊的檢測時,用當時存下來的分數。"""
        if not self._scan:
            return {"score": 0.0, "grade": scoring.grade(0.0), "live": False, "stored": 0.0}
        # 整份門檻設定都放進鍵:只改最低分數或「遇到哪一級就不通過」時,門檻的判定也要重算
        policy = json.dumps(self._project_setting("gate_policy", {}), sort_keys=True, ensure_ascii=False, default=str)
        return self._memo("live", (self._scan.get("id"), self._loop_rev, policy, len(self._history)), self._compute_live)

    def _compute_live(self) -> dict:
        stored = float(self._scan.get("health_score", 0.0))
        if not self._is_latest():
            counts = Counter(d["severity"] for d in self._rows if d["verified"] and not d["mark"])
            return {**self._extra("scoreBreakdown", {}), "score": stored, "stored": stored, "live": False,
                    "grade": scoring.grade(stored, counts.get("critical", 0), counts.get("high", 0))}
        solid = self._project_setting("gate_policy", {}).get("tiers") == "solid"
        skip = {d["fingerprint"] for d in self._rows if d.get("tier") == "review"} if solid else set()
        data = scoring.live(self._rows, int(self._scan.get("loc", 0) or 0), skip)
        return {**self._extra("scoreBreakdown", {}), **data, "stored": stored, "live": True,
                "changedSinceScan": round(data["score"] - stored, 1), "gate": self._live_gate(data["score"], skip)}

    def _live_gate(self, score: float, skip: set[str]) -> dict:
        """品質門檻的判定,用現在的標記與分數重算。和檢測時同一套規則(findings.gate.evaluate)。"""
        from types import SimpleNamespace

        from codereview.models import Finding

        stored = self._extra("gate", {"result": "", "label": "", "reasons": []})
        try:
            # 門檻只看「嚴重」的個數,以及這次新出現、復發的問題:只把這些轉成 Finding。
            # 大型專案有三萬多筆,全部轉一次要零點幾秒,開專案時就在畫面的執行緒上
            kept = [d for d in self._rows if d["fingerprint"] not in skip]
            findings = [Finding.from_dict(d) for d in kept if d.get("severity") == "critical"]
            previous = self._previous()
            diff = None
            if self._scan.get("diff"):
                diff = SimpleNamespace(new=[Finding.from_dict(d) for d in kept if d.get("status") == "new"],
                                       reappeared=[Finding.from_dict(d) for d in kept if d.get("status") == "reappeared"])
            return gate_rules.evaluate(findings, diff, score, previous["score"] if previous else None,
                                       policy=self._project_setting("gate_policy", {}),
                                       self_check_ok=bool(self._extra("selfCheck", {}).get("ok", True)),
                                       lost_checks=self._extra("lostChecks", []))
        except Exception:  # noqa: BLE001 - 重算不了就用檢測當時的判定
            return stored

    healthScore = Property(float, lambda s: float(s._live()["score"]), notify=changed)
    grade = Property("QVariantMap", lambda s: {**s._ui_fields(s._live()["grade"], ("capped",)),
                                               "live": s._live().get("live", False),
                                               "stored": s._live().get("stored", 0.0),
                                               "changedSinceScan": s._live().get("changedSinceScan", 0.0)}, notify=changed)
    gradeTable = Property("QVariantList", lambda s: scoring.GRADES, constant=True)
    gradeRules = Property("QVariantList", lambda s: scoring.GRADE_RULES, constant=True)
    fileCount = Property(int, lambda s: s._scan.get("file_count", 0), notify=changed)
    lineCount = Property(int, lambda s: s._scan.get("loc", 0), notify=changed)
    finishedAt = Property(str, lambda s: local_time(s._scan.get("finished_at", "")), notify=changed)
    scanModeUsed = Property(str, lambda s: s._scan.get("mode", ""), notify=changed)
    readonlyOk = Property(bool, lambda s: bool(s._scan.get("readonly_ok", True)), notify=changed)
    changedFiles = Property("QVariantList", lambda s: s._scan.get("changed_files", []), notify=changed)
    aiCost = Property(float, lambda s: float(s._scan.get("cost_usd", 0.0)), notify=changed)
    aiTokens = Property(int, lambda s: s._scan.get("ai_input_tokens", 0) + s._scan.get("ai_output_tokens", 0),
                        notify=changed)
    hasDiff = Property(bool, lambda s: bool(s._scan.get("diff")), notify=changed)
    def _diff_summary(self) -> dict:
        """和上一次檢測比。只算「確認的問題」裡還沒解決的:標記為誤報或接受風險的、僅供參考的推測另外列,
        不然全部解決了,「還沒處理」還會顯示幾百個。"""
        stored = (self._scan.get("diff") or {}).get("summary", {})
        live = [d for d in self._rows if d.get("verified", True) and not d.get("mark")]
        states = self._loop.get("states", {})
        live = [d for d in live if not states.get(d["fingerprint"], {}).get("reference")]
        counts = Counter(d.get("status", "new") for d in live)
        return {"new": counts.get("new", 0), "reappeared": counts.get("reappeared", 0), "persisting": counts.get("persisting", 0),
                "fixed": stored.get("fixed", 0), "open": len(live),
                "marked": sum(1 for d in self._rows if d.get("mark")),
                "reference": sum(1 for d in self._rows if not d.get("verified", True) and not d.get("mark"))}

    diffSummary = Property("QVariantMap", lambda s: s._memo("diffSummary", (s._scan.get("id"), s._loop_rev), s._diff_summary),
                           notify=changed)

    @Slot(str)
    def showStatus(self, status: str) -> None:
        """從總覽點「新增、復發、還沒處理」:到問題頁,只列那一種、而且還沒解決的確認問題。"""
        self._filter = {"severity": "", "text": "", "status": status, "source": "", "author": ""}
        self._findings.set_filter("", "", status, "", "", check="")
        self._check_filter = ""
        self._findings_mode = "list"
        self._findings.set_view("open", "")
        self._select(0)
        self._page = "findings"
        self.changed.emit()
    # 歷史頁「這一版修好的、新出現的問題」:標題跟著介面語言(_titled;存起來的是中文)
    fixedList = Property("QVariantList", lambda s: s._titled([
        {"ruleId": d["rule_id"], "title": d["title"], "location": f"{d['file_path']}:{d['line_start']}",
         "severity": d["severity"]} for d in (s._scan.get("diff") or {}).get("fixed", [])]), notify=changed)

    newList = Property("QVariantList", lambda s: s._titled(s._memo("newList", (s._scan.get("id"), s._audit_rev), lambda: [
        {"fingerprint": d["fingerprint"], "ruleId": d["rule_id"], "title": d["title"], "severity": d["severity"],
         "location": f"{d['file_path']}:{d['line_start']}", "reappeared": d.get("status") == "reappeared"}
        for d in sorted((d for d in s._rows if d.get("status") in ("new", "reappeared") and d.get("verified", True)
                         and not d.get("mark")),
                        key=lambda d: (SEVERITY_RANK.get(d["severity"], 9), d["file_path"], d["line_start"]))][:200]
        if s._previous() else [])), notify=changed)

    def _counts(self) -> dict:
        def compute() -> dict:
            counts = Counter(d["severity"] for d in self._rows if d["verified"] and not d["mark"])
            return {level: counts.get(level, 0) for level in ("critical", "high", "medium", "low")}

        return dict(self._memo("severityCounts", self._rows_key(), compute))     # 畫面一次更新會讀好幾次

    severityCounts = Property("QVariantMap", _counts, notify=changed)
    countedTotal = Property(int, lambda s: sum(s._counts().values()), notify=changed)
    # 技術債:還沒處理的確認問題全部修完大約要多久(依嚴重度粗估,見 insights.DEBT_MINUTES)
    debtEstimate = Property("QVariantMap", lambda s: s._memo("debtEstimate", s._rows_key(),
                                                             lambda: insights.debt_estimate(s._rows)), notify=changed)

    def _rows_key(self) -> tuple:
        """這份問題清單的版本:同一份清單、同樣的標記就不重算(大型專案有幾萬筆,每次畫面更新都重排會卡)。"""
        return (id(self._rows), len(self._rows), self._mark_rev)

    categoryStats = Property("QVariantList", lambda s: s._memo("categoryStats", s._rows_key(),
                                                               lambda: insights.category_stats(s._rows)), notify=changed)
    topFiles = Property("QVariantList", lambda s: s._memo("topFiles", s._rows_key(),
                                                          lambda: insights.top_files(s._rows)), notify=changed)
    priorityList = Property("QVariantList", lambda s: s._memo("priorityList", (s._rows_key(), s._lang()), lambda: s._titled([
        _row(d) for d in insights.priority_findings(s._rows)])), notify=changed)

    history = Property("QVariantList", lambda s: s._history_view(), notify=changed)
    hasPrevious = Property(bool, lambda s: s._previous() is not None, notify=changed)
    scoreDelta = Property(float, lambda s: round(s.healthScore - s._previous()["score"], 1)
                          if s._previous() else 0.0, notify=changed)

    graph = Property("QVariantMap", lambda s: s._graph, notify=changed)
    selectedNode = Property("QVariantMap", lambda s: s._node, notify=changed)

    def _selected_view(self) -> dict:
        """右邊的問題細節:標題跟著介面語言(規則產生的標題有英文與简体中文)。"""
        language = self._lang()
        if not self._selected or language == "zh_TW":
            return self._selected
        from codereview.desktop.sentences import basis_text, finding_text, finding_title

        return {**self._selected, "title": finding_title(self._selected.get("title", ""), language),
                "tierBasis": [basis_text(b, language) for b in self._selected.get("tierBasis", [])],
                **{name: finding_text(self._selected.get(name, ""), language) for name in ("message", "risk", "suggestion")}}

    selected = Property("QVariantMap", _selected_view, notify=selectionChanged)
    selectedIndex = Property(int, lambda s: s._selected_index, notify=selectionChanged)
    filterSeverity = Property(str, lambda s: s._filter["severity"], notify=filterChanged)
    filterText = Property(str, lambda s: s._filter["text"], notify=filterChanged)
    filterStatus = Property(str, lambda s: s._filter["status"], notify=filterChanged)
    filterSource = Property(str, lambda s: s._filter["source"], notify=filterChanged)
    sourceOptions = Property("QVariantList", lambda s: s._findings.sources(), notify=changed)

    provider = Property(str, lambda s: s._settings.values["provider"], notify=changed)
    claudeModel = Property(str, lambda s: s._settings.values["claude_model"], notify=changed)
    claudeModels = Property("QVariantList", lambda s: CLAUDE_MODELS, notify=changed)
    claudeReady = Property(bool, lambda s: claude_credentials_found(), notify=changed)
    claudeKeySaved = Property(bool, lambda s: keystore.exists(), notify=changed)
    ollamaModel = Property(str, lambda s: s._settings.values["ollama_model"], notify=changed)
    ollamaHost = Property(str, lambda s: s._settings.values["ollama_host"], notify=changed)
    ollamaStatus = Property(str, lambda s: s._ollama_status, notify=changed)
    ollamaModels = Property("QVariantList", lambda s: s._ollama_models, notify=changed)

    # ---- 其他 AI 供應者(OpenAI、Gemini、Azure…與使用者自己新增的) ----
    def _ai_providers(self) -> list[dict]:
        from codereview.desktop.settings import provider_key_found

        import os

        from codereview.ai.catalog import POPULAR

        return [{"id": p["id"], "name": p["name"], "baseUrl": p["base_url"], "model": p["model"], "custom": p["custom"],
                 "local": p["local"], "keyReady": provider_key_found(p), "envName": p.get("env", ""),
                 "fromEnv": bool(p.get("env") and os.environ.get(p["env"])), "popular": p["id"] in POPULAR,
                 "needsUrl": p["kind"] == "azure" or p["custom"], "kind": p["kind"]} for p in self._settings.providers()]

    aiProviders = Property("QVariantList", _ai_providers, notify=changed)

    @Slot(str, str, str)
    def saveProviderConfig(self, provider_id: str, base_url: str, model: str) -> None:
        """改某個供應者的網址與模型,並選用它。"""
        import json

        from codereview.ai import catalog

        info = self._settings.provider_info(provider_id)
        if info is None:
            return
        if base_url.strip() and not catalog.valid_base_url(base_url):
            self._say("網址要以 http:// 或 https:// 開頭。")
            return
        changed = catalog.overrides(self._settings.values.get("ai_overrides", "{}"))
        changed[provider_id] = {"base_url": base_url.strip(), "model": model.strip()}
        self._settings.update(ai_overrides=json.dumps(changed, ensure_ascii=False), provider=provider_id)
        self._audit("settings", "", changes=[f"provider → {provider_id}"])
        self._say(f"已改用 {info['name']},下次檢測開始使用。")
        self.changed.emit()

    @Slot(str, str, result=bool)
    def saveProviderKey(self, provider_id: str, key: str) -> bool:
        """把某個供應者的金鑰加密存在這台電腦(一個供應者一個檔案)。只進不出。"""
        info = self._settings.provider_info(provider_id)
        key = key.strip()
        if info is None or len(key) < 8 or any(c.isspace() for c in key):
            self._say("這看起來不是 API 金鑰:太短或中間有空白。")
            return False
        if info.get("prefix") and not key.startswith(info["prefix"]):
            self._say(f"{info['name']} 的金鑰通常以 {info['prefix']} 開頭,請確認沒有貼錯。")
            return False
        try:
            keystore.save(key, provider_id)
        except (keystore.KeyStoreUnavailable, OSError) as exc:
            self._say(f"金鑰沒有存成功:{exc}")
            return False
        self._audit("api_key_saved", "", provider=provider_id)            # 只記「存了」,不記金鑰內容
        self._say(f"{info['name']} 的金鑰已安全地存在這台電腦。")
        self.changed.emit()
        return True

    @Slot(str)
    def clearProviderKey(self, provider_id: str) -> None:
        if self._settings.provider_info(provider_id) is None:
            return
        keystore.clear(provider_id)
        self._audit("api_key_removed", "", provider=provider_id)
        self._say("已移除儲存的金鑰。")
        self.changed.emit()

    @Slot(str, str, str, result=bool)
    def addCustomProvider(self, name: str, base_url: str, model: str) -> bool:
        """新增一個沒有列在清單上的供應者(要有 OpenAI 相容的 /chat/completions)。"""
        import json

        from codereview.ai import catalog

        name, base_url, model = name.strip(), base_url.strip(), model.strip()
        if not name or not catalog.valid_base_url(base_url) or not model:
            self._say("名稱、網址(http:// 或 https:// 開頭)、模型都要填。")
            return False
        existing = catalog.custom_list(self._settings.values.get("custom_providers", "[]"))
        item = {"id": catalog.new_custom_id(name, existing), "name": name[:60], "base_url": base_url, "model": model[:120]}
        self._settings.update(custom_providers=json.dumps([*existing, item], ensure_ascii=False))
        self._audit("settings", "", changes=[f"custom provider added: {item['id']}"])
        self._say(f"已新增 {item['name']};選它、貼上金鑰之後就可以使用。")
        self.changed.emit()
        return True

    @Slot(str)
    def removeCustomProvider(self, provider_id: str) -> None:
        import json

        from codereview.ai import catalog

        existing = catalog.custom_list(self._settings.values.get("custom_providers", "[]"))
        kept = [p for p in existing if p["id"] != provider_id]
        if len(kept) == len(existing):
            return
        values = {"custom_providers": json.dumps([{k: p[k] for k in ("id", "name", "base_url", "model")} for p in kept],
                                                 ensure_ascii=False) if kept else "[]"}
        if self._settings.values.get("provider") == provider_id:
            values["provider"] = "claude"
        self._settings.update(**values)
        keystore.clear(provider_id)
        self._audit("settings", "", changes=[f"custom provider removed: {provider_id}"])
        self.changed.emit()

    dataFolder = Property(str, lambda s: str(data_dir()), notify=changed)

    def _get_findings(self):
        return self._findings

    findings = Property(QObject, _get_findings, constant=True)

    def _previous(self) -> dict | None:
        earlier = [h for h in self._history if h["id"] < self._scan.get("id", 0)]
        return earlier[-1] if earlier else None

    @staticmethod
    def _blank_stages() -> list[dict]:
        return [{"name": name, "state": "waiting", "detail": "", "result": "", "fraction": 0.0,
                 "done": 0, "total": 0, "seconds": 0.0, "found": 0} for name in STAGES]

    def _close_running_stage(self) -> None:
        for st in self._stages:
            if st["state"] == "running":
                st.update(state="done", fraction=1.0, seconds=round(time.monotonic() - self._stage_started, 1))

    # ---------- 導覽與專案 ----------
    @Slot(str)
    def setPage(self, page: str) -> None:
        if page in PAGES:
            if page != "features" and (self._live_process is not None or self._liveui["state"] != "off"):
                self.stopLiveUi()                           # 離開功能地圖:可以操作的介面關掉,不在背景佔記憶體
            asked = (getattr(self, "_trust_request", None) or {}).get("page")
            dropped = asked is not None and asked != page and self._drop_trust_request()   # 離開問信任的那一頁
            self._page = page
            incidents.trail(f"換頁:{page}")
            if dropped:
                self.changed.emit()
            if page == "trial":
                self.trialChanged.emit()                 # 這一頁的資料是第一次打開時才準備的:只叫測試頁的屬性重讀
            self.pageChanged.emit()

    @Slot()
    def showProjects(self) -> None:
        self._page = "projects"
        self.changed.emit()

    @Slot()
    def addProject(self) -> None:
        """選一個資料夾加進專案清單(不會馬上檢測)。"""
        from PySide6.QtWidgets import QFileDialog

        folder = QFileDialog.getExistingDirectory(None, self._dialog("選擇專案的程式碼資料夾"), self._project_path)
        if folder:
            self.addProjectPath(folder)

    @Slot()
    def openSampleProject(self) -> None:
        """教學用的樣本專案 demo_shop:解壓到使用者資料夾底下(不是任何真的專案),加進清單、打開到檢測台。"""
        from codereview import sample

        if self._worker is not None:
            self._say("檢測進行中,結束後才能打開樣本專案。")
            return
        try:
            path = sample.install(data_dir() / "samples")
        except OSError as exc:
            self._say(f"樣本專案解壓不了({type(exc).__name__}):請確認資料資料夾可以寫入,再試一次。")
            return
        self.addProjectPath(str(path))
        self.setPage("launch")

    @Slot(str)
    def addProjectPath(self, folder: str) -> None:
        if not Path(folder).is_dir():
            self._say(f"找不到資料夾:{folder}。請確認資料夾還在,再重新選一次。")
            return
        root = Path(folder).resolve()
        known = any(Path(p["root_path"]).resolve() == root for p in self._store.list_projects())
        self._store.add_project(folder)
        if not known:                              # 已經在清單上的專案再選一次只是打開它,不算新增
            self._audit("project_added", str(root), name=root.name)
        self._project_cache = None
        self.openProject(str(root))

    @Slot(str)
    def removeProject(self, root_path: str) -> None:
        """從清單移除專案,並刪除它在這個工具裡的檢測紀錄。不會動到專案資料夾。"""
        name = Path(root_path).name
        self._store.delete_project(root_path)
        snapshots.forget(root_path)
        self._audit("project_removed", root_path, name=name)
        self._project_cache = None
        if self._project_path and Path(self._project_path) == Path(root_path):
            self._project_path, self._scan, self._rows, self._history = "", {}, [], []
            self._findings.set_findings([])
            self._state, self._page = "empty", "projects"
        self._recent = self._store.recent_projects()
        self._say(f"已移除專案 {name} 和它的檢測紀錄。專案資料夾沒有被更動。")

    @Slot(str, str, str)
    def saveProjectSettings(self, name: str, default_mode: str, excludes: str) -> None:
        self._project_cache = None
        if not self._project_path:
            return
        folders = [part.strip().strip("/\\") for part in excludes.replace(",", "、").replace(",", "、").split("、")]
        before = self._store.project_settings(self._project_path)
        after = self._store.set_project_settings(
            self._project_path, display_name=name.strip(),
            default_mode=default_mode if default_mode in MODES else "standard",
            excludes=[f for f in folders if f])
        changes = [f"{label}:{before.get(key) or '(無)'} → {after.get(key) or '(無)'}"
                   for key, label in (("display_name", "顯示名稱"), ("default_mode", "預設模式"), ("excludes", "排除的資料夾"))
                   if before.get(key) != after.get(key)]
        if changes:
            self._audit("project_settings", changes=changes)
        current, self._project_path = self._project_path, ""
        self.setProjectPath(current)                       # 排除的資料夾變了,重新預覽
        self._say("專案設定已儲存。")

    @Slot(str)
    def showCheck(self, check_id: str) -> None:
        """從檢查項目總表點一項:只列出這一項找到的問題。"""
        self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": ""}
        self._check_filter = check_id
        self._findings.set_filter("", "", check=check_id)
        self._select(0)
        self._page = "findings"
        self.changed.emit()

    @Slot()
    def clearCheckFilter(self) -> None:
        self._check_filter = ""
        f = self._filter
        self._findings.set_filter(f["severity"], f["text"], f["status"], f["source"], f["author"])
        self._select(0)
        self.changed.emit()

    @Slot()
    def refreshTools(self) -> None:
        found = catalog.tool_availability()
        if found != self._unavailable:
            self._unavailable = found
            self.changed.emit()

    @Slot()
    def browseFolder(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        folder = QFileDialog.getExistingDirectory(None, self._dialog("選擇要檢測的程式碼資料夾"), self._project_path)
        if folder:
            self.setProjectPath(folder)

    @Slot(str)
    def setProjectPath(self, path: str) -> None:
        self._set_project_path(path)

    def _set_project_path(self, path: str, announce: bool = True) -> None:
        """announce=False:呼叫的人接著就會載入檢測結果並通知畫面,這裡不要先通知一次(畫面會白白重算一輪)。"""
        path = str(Path(path)) if path.strip() else ""
        if path == self._project_path:
            return
        self._project_path = path
        self._preview = {"root": path, "files": 0, "lines": 0, "bytes": 0, "busy": False, "languages": [], "has": []}
        if path and Path(path).is_dir():
            self._preview["busy"] = True
            worker = PreviewWorker(path, self._scan_excludes(path))
            worker.done.connect(self._on_preview)
            worker.finished.connect(worker.deleteLater)
            self._preview_worker = worker
            worker.start()
        if announce:
            self.changed.emit()

    def _on_preview(self, root: str, info: dict) -> None:
        self._preview_worker = None
        if root == self._preview["root"]:
            self._preview.update(busy=False, **info)
            if self._opening:
                # 正在分段開啟專案:這裡通知畫面會讓整個畫面多重算一次(要半秒以上),進度停在那裡。
                # 資料先放著,開啟的最後一段「更新畫面」會一起帶上;那一段之後才到的,收尾時再通知
                self._preview_pending = True
                return
            self.changed.emit()

    @Slot(str)
    def setScanMode(self, mode: str) -> None:
        if mode in MODES:
            self._mode = mode
            self.changed.emit()

    @Slot(str)
    def openProject(self, root_path: str) -> None:
        if self._worker is not None:
            # 檢測中:點正在檢測的專案就回到檢測畫面;其他專案要等檢測結束
            if self._scan_root and Path(root_path) == Path(self._scan_root):
                self._page = "overview"
                self.changed.emit()
            else:
                self._say("檢測進行中,結束後才能切換到其他專案。")
            return
        for _step in self._open_steps(root_path):
            pass

    def _open_steps(self, root_path: str):
        """開啟一個專案的每一段。每一段開始前回報 (進度, 正在做什麼)。
        一口氣做完(openProject)或每段之間讓畫面喘口氣(openProjectSmooth)都用這一份,做的事完全一樣。"""
        yield 0.03, "讀取專案設定"
        self._store.add_project(root_path)
        known = {row["rootPath"] for row in self._project_cache or []}
        if str(Path(root_path)) not in known and root_path not in known:
            self._project_cache = None             # 新加入的專案才需要重讀清單;點進已經在清單上的專案,清單的內容沒有變
        self._scan, self._rows, self._history = {}, [], []
        self._graph = {"nodes": [], "edges": [], "columns": 0, "rows": 0}
        self._findings.set_findings([])
        self._check_filter = ""
        self._state = "empty"
        scan_id = self._store.latest_scan_id(root_path)
        self._set_project_path(root_path, announce=scan_id is None)
        self._mode = self._store.project_settings(root_path).get("default_mode", "standard")
        self._page = "overview"
        if scan_id is not None:
            yield from self._load_steps(scan_id, refresh_projects=False)
        else:
            yield 0.9, "更新畫面"
            self._preview_pending = False
            self.changed.emit()

    # ---------- 檢測 ----------
    @Slot()
    def startVerifyScan(self) -> None:
        """確認修改:用和上一次一樣的檢測方式重新檢測。方式一樣,結果才能比;沒改的檔案沿用上次的 AI 結果。"""
        last_mode = self._scan.get("mode", "") if self._scan else ""
        self._next_purpose = "verify"
        self.startScan(last_mode if last_mode in MODES else "")

    def _purpose_view(self) -> dict:
        """檢測畫面的標題與說明:這次是哪一種檢測、為什麼做、會做哪些事。"""
        mode_label = MODE_LABELS.get(self._mode, self._mode)
        plan = self._scan_plan or {}
        counts = self._loop_counts()
        lines = []
        if self._scan_purpose == "verify":
            title = f"{mode_label}檢測 · 確認修改"
            waiting = self._purpose_waiting
            lines.append(f"目的:確認代理改過的地方。有 {waiting} 個問題說已修正,檢測完會自動對帳:消失的算已解決,還在的列進需要延伸。")
            lines.append(f"範圍:整個專案都會重新檢查(改一個地方可能影響別處),用和上一次一樣的{mode_label},結果才能比較。")
        else:
            title = f"{mode_label}檢測 · 全專案"
            lines.append("目的:完整檢查整個專案,產生新的一版問題清單。" if not self._scan_was_present
                         else "目的:重新檢查整個專案。和上一版比較後,會列出新出現與修好的問題。")
        if self._mode in AI_MODES and plan:
            if plan.get("reused"):
                lines.append(f"AI 審查:只重新審查改過的檔案,共 {plan.get('fresh', 0):,} 行;其餘 {plan.get('reused', 0):,} 行沒改,沿用上次的結果。")
            else:
                lines.append(f"AI 審查:{plan.get('fresh', 0):,} 行" + (f"({plan['reason']})" if plan.get("reason") else "") + "。")
        elif self._mode not in AI_MODES:
            lines.append("這種方式不使用 AI。")
        # 時間估得不準,先不顯示預估(檢測中只顯示百分比)
        scope = self._scope_view()
        if scope["kind"] == "modules" and scope["modules"]:
            lines.append("範圍:" + scope["summary"])
        scope_label = "確認修改" if self._scan_purpose == "verify" else (
            "按模組" if scope["kind"] == "modules" and scope["modules"] else "全專案")
        scope_hint = ("整個專案重新檢查;AI 只重新審查改過的檔案,用來確認代理的修改" if self._scan_purpose == "verify"
                      else scope["summary"] if scope_label == "按模組" else "整個專案重新檢查一次")
        return self._ui_fields({"title": title, "kind": self._scan_purpose, "mode": self._mode, "modeLabel": mode_label,
                                "lines": lines, "modeName": mode_label + "檢測", "scope": scope_label, "scopeHint": scope_hint,
                                "followup": counts.get("followup", 0), "waitingList": self._purpose_list},
                               ("modeName", "scope", "scopeHint", "lines", "title"))

    scanPurpose = Property("QVariantMap", _purpose_view, notify=scanTick)

    def _last_scan_title(self) -> str:
        """目前顯示的這一次檢測是哪一種(檢測完之後,過程頁的標題用)。"""
        if not self._scan:
            return ""
        label = MODE_LABELS.get(self._scan.get("mode", ""), self._scan.get("mode", ""))
        purpose = self._scan.get("extra", {}).get("purpose", "full")
        return f"{label}檢測 · " + ("確認修改" if purpose == "verify" else "全專案")

    lastScanTitle = Property(str, lambda s: " · ".join(s._ui_text(part) for part in s._last_scan_title().split(" · ")),
                             notify=changed)

    def _start_scan_for(self, mode: str, purpose: str) -> None:
        """信任之後再開始的檢測:帶著當初按下去時的目的。"""
        self._next_purpose = purpose
        self.startScan(mode)

    @Slot()
    @Slot(str)
    def startScan(self, mode: str = "") -> None:
        # 目的(確認修改或一般檢測)只給這一次:先取出來重設,被擋下(已經在檢測、要先信任)時也不會留給下一次
        purpose, self._next_purpose = self._next_purpose, "full"
        if self._worker is not None or not self._project_path:
            return
        wanted = mode if mode in MODES else self._mode
        runs_code = wanted != "quick" or bool(self._store.project_settings(self._project_path).get("run_tests"))
        if runs_code and self._needs_trust("scan", lambda: self._start_scan_for(wanted, purpose)):
            return
        self._scan_purpose = purpose
        self._purpose_waiting = self._loop_counts().get("check", 0)
        states = self._loop.get("states", {})
        self._purpose_list = [f"{d['title']}({d['file_path']}:{d['line_start']})" for d in self._rows
                              if states.get(d["fingerprint"], {}).get("phase") == "check"][:12]
        self._scan_was_present = bool(self._scan)
        if mode in MODES:
            self._mode = mode
        if not Path(self._project_path).is_dir():
            self._fail(f"找不到資料夾:{self._project_path}。可能被移走或刪除;可以把資料夾放回原處,或在「所有專案」移除它。")
            return
        self._state, self._stage, self._error, self._notice = "scanning", "準備中", "", ""
        incidents.trail(f"開始檢測:{wanted},{Path(self._project_path).name}")
        self._error_detail = {}
        self._scan_root = self._project_path
        self._scan_started = time.monotonic()
        self._scan_plan = self._timing_plan(self._mode)
        self._scan_estimate = (self._scan_plan["seconds"], self._scan_plan["basis"])
        self._ai_clock = {"started": None, "finished": None, "doneLines": 0, "current": "", "fresh": False}
        self._clock.start()
        if self._page in ("settings", "projects"):
            self._page = "overview"
        self._stages = self._blank_stages()
        self._set_neuro([], [], None, level=0, reveal=False)
        self._log.clear()
        mode_label = MODE_LABELS[self._mode]
        self._log.append("", "info", f"開始{mode_label}檢測:{self._project_path}")
        purpose = self._purpose_view()
        self._log.append("", "info", "這次檢測:" + purpose["title"] + "。" + " ".join(purpose["lines"]))
        self.changed.emit()
        self._store.add_project(self._project_path)
        self._project_cache = None
        scope = self._scope_for_run()
        options = self._scan_options(scope)
        try:
            self._run_id = self._store.start_run(self._project_path, mode=self._mode, scope=scope["kind"],
                                                 modules=scope["modules"],
                                                 files=len(scope["paths"]) or self._preview["files"] or len(self._files),
                                                 skip_clean=scope["skipClean"])
        except Exception:  # noqa: BLE001 - 寫不進紀錄不能擋住檢測
            self._run_id = None
        self._runs_rev += 1
        self._log_scope(scope)
        worker = ScanWorker(self._project_path, self._store, self._mode, self._provider_factory, options,
                            isolate=self._isolate, settings_path=self._settings.path)
        worker.progressed.connect(self._on_progress)
        worker.detailed.connect(self._on_detail)
        worker.batched.connect(self._on_batch)
        worker.succeeded.connect(self._on_success)
        worker.failed.connect(self._fail)
        worker.cancelled.connect(self._on_cancelled)
        # keep the thread object alive until its run() has really returned (it outlives the result signal)
        self._threads.add(worker)
        worker.finished.connect(lambda w=worker: self._threads.discard(w))
        self._worker = worker
        worker.start()

    def _scan_options(self, scope: dict) -> ScanOptions:
        """這次檢測的選項:程式設定(費用上限、AI)、專案設定(測試、排除、規則、門檻)與範圍。"""
        from codereview import project_options

        root = self._project_path
        options = ScanOptions(cost_cap_usd=self._settings.cost_cap, adversarial=self._settings.adversarial,
                              ai_parallel=self._settings.ai_parallel, ai_language=self._lang(),
                              run_tests=project_options.wants_tests(self._store, root),
                              behaviour=project_options.behaviour_on(self._store, root, self._mode),
                              **project_options.project_fields(self._store, root))
        options = replace_options(options, history_secrets=self._history_secrets_on())    # 第 18 代的突變,第 25 代轉正
        return replace_options(options, scope_paths=tuple(scope["paths"]), skip_clean=scope["skipClean"],
                               keep_related=scope["keepRelated"],
                               scope_label="只檢查異動" if scope["kind"] == "changed" else
                               scope.get("label", "") if scope["kind"] == "branch" else "")

    def _log_scope(self, scope: dict) -> None:
        """在檢測過程寫下這次的範圍。"""
        if scope["kind"] == "changed":
            self._log.append("", "info", f"範圍:只檢查異動,{len(scope['paths'])} 個檔案(和上一次檢測比改過、新增的,"
                             "以及匯入了它們的檔案)。")
        if scope["kind"] == "branch":
            self._log.append("", "info", f"範圍:{scope.get('label', '這個分支改了的')},{len(scope['paths'])} 個檔案。")
        if scope["kind"] == "modules":
            self._log.append("", "info", f"範圍:按模組,{len(scope['modules'])} 個模組、{len(scope['paths'])} 個檔案("
                             + "、".join(scope["modules"][:8]) + ("…" if len(scope["modules"]) > 8 else "") + ")。")
        if scope["skipClean"]:
            self._log.append("", "info", "略過已經沒問題、也沒有改過的檔案(條件不符時照常檢測)。")

    @Slot()
    def cancelScan(self) -> None:
        if self._worker is not None and not self._cancelling:
            self._worker.request_cancel()
            self._cancelling = True
            self._stage = "正在取消"
            self._log.append("", "warn", "已要求取消:正在停止目前的工作,幾秒內會結束(不會儲存這次的結果)。")
            self.changed.emit()

    cancelling = Property(bool, lambda s: s._cancelling, notify=changed)

    @Slot(int)
    def loadScan(self, scan_id: int) -> None:
        if not self._known_scan(scan_id):
            return
        self._load_scan(scan_id)

    def _known_scan(self, scan_id: int) -> bool:
        """這個專案有這一次檢測嗎(第 11 代:歷史頁點到已經刪掉的一列、或傳進來 0 時不要出錯)。"""
        if not self._project_path or not scan_id:
            return False
        return any(h["id"] == scan_id for h in self._store.scans_of(self._project_path))

    opening = Property(str, lambda s: s._opening, notify=openingChanged)
    openingProgress = Property(float, lambda s: s._opening_progress, notify=openingChanged)
    openingStep = Property(str, lambda s: s._opening_step, notify=openingChanged)

    @Slot(str)
    def openProjectSmooth(self, root_path: str) -> None:
        """畫面上點專案用的:先讓畫面回應(顯示載入的進度、晶體變金色),再一段一段載入。

        每一段之間停一格畫面的時間,讓進度與文字更新得出來。做的事和 openProject 完全一樣,只是分開做。
        """
        if self._worker is not None or self._opening:
            if not self._opening:
                self.openProject(root_path)
            return
        self._run_steps(str(Path(root_path)), self._open_steps(root_path), "開啟專案")

    @Slot(int)
    def loadScanSmooth(self, scan_id: int) -> None:
        """歷史頁與版本清單點一列回看舊的檢測:和開專案一樣一段一段載入、顯示進度(大型專案一次載入要停兩秒多)。"""
        if not self._known_scan(scan_id):
            return
        if any(h["id"] == scan_id and h.get("compacted") for h in self._history):
            self._say("那一版只留摘要(照保存規則清理過):分數、數量與時間還在,問題清單已經清掉了。")
            return
        if self._worker is not None or self._opening:
            if not self._opening:
                self.loadScan(scan_id)
            return
        self._run_steps(self._project_path or "", self._load_steps(scan_id, refresh_projects=False), "載入這一次的檢測")

    # ---- 資料與隱私:資料去向、保存規則、清理(數據管控 DG7、DG11) ----
    def _data_usage(self) -> dict:
        key = (self._store.scan_count(), getattr(self, "_retention_rev", 0), self._scan.get("id"))
        empty = {"home": str(data_dir()), "total": 0, "totalText": "", "areas": [], "policy": {}, "plan": {"empty": True}}
        return self._background("dataUsage", key, self._compute_data_usage, empty)

    def _compute_data_usage(self) -> dict:
        """在背景算:每一區多大、照現在的規則會清掉什麼(只算,不動)。"""
        from codereview import retention

        home = data_dir()
        use = retention.usage(home)
        policy = retention.policy_of(self._settings.values)
        planned = retention.plan(self._store, home, policy, protect={self._scan.get("id")} - {None})
        for area in use["areas"]:
            area["text"] = retention.size_text(area["bytes"])
        summary = {"empty": planned["empty"], "scans": len(planned["scans"]),
                   "findings": sum(s["findings"] for s in planned["scans"]),
                   "files": len(planned["files"]), "total": planned["total"], "totalText": retention.size_text(planned["total"]),
                   "rows": [{**s, "text": retention.size_text(s["bytes"]), "finishedAt": local_time(s["finishedAt"])}
                            for s in planned["scans"][:40]]}
        return {**use, "totalText": retention.size_text(use["total"]), "policy": policy, "plan": summary}

    dataUsage = Property("QVariantMap", _data_usage, notify=backgroundChanged)

    @Slot(str, int)
    def setRetention(self, key: str, value: int) -> None:
        """保存規則:每個專案保留完整紀錄的次數、報告與紀錄檔保留天數。0 表示不清理。"""
        from codereview import retention

        if key not in retention.POLICY_KEYS:
            return
        value = max(0, min(3650, int(value)))
        before = retention.policy_of(self._settings.values)[key]
        if value == before:
            return
        self._settings.update(**{key: str(value)})
        self._audit("settings", "", changes=[f"{key}:{before} → {value}"])
        self._retention_rev = getattr(self, "_retention_rev", 0) + 1
        self.backgroundChanged.emit()

    @Slot()
    def runCleanup(self) -> None:
        """照保存規則清理(畫面上已經讓使用者看過會清掉什麼並確認)。舊的檢測改成只留摘要、刪掉舊的報告與紀錄檔。"""
        from codereview import retention

        home, policy = data_dir(), retention.policy_of(self._settings.values)
        protect = {self._scan.get("id")} - {None}
        self._run_job("清理舊紀錄", lambda _report: retention.apply(self._store, home, retention.plan(
            self._store, home, policy, protect=protect)), self._cleaned, expected=5)

    def _cleaned(self, result: dict) -> None:
        from codereview import retention

        self._audit("retention_cleanup", "", scans=result["scans"], findings=result["findings"], files=result["files"],
                    freed=retention.size_text(result["bytes"]))
        self._project_cache, self._project_stats = None, {}
        if self._scan:
            self._history = self._history_base(self._scan["id"])
            self._cache.pop("historyView", None)
        self._retention_rev = getattr(self, "_retention_rev", 0) + 1
        self._say(f"清理完成:{result['scans']} 次檢測改成只留摘要、刪掉 {result['files']} 個舊檔案,"
                  f"大約空出 {retention.size_text(result['bytes'])}。" if result["scans"] or result["files"]
                  else "照現在的規則,沒有要清理的東西。")
        self.changed.emit()

    # ---- 比較任意兩次檢測(能力地圖 L1):歷史頁選兩個版本,看中間新出現與修好的問題 ----
    @Slot(int, int)
    def compareScans(self, from_id: int, to_id: int) -> None:
        ids = [h["id"] for h in self._history if not h.get("compacted")]
        if from_id == to_id or from_id not in ids or to_id not in ids:
            if any(h.get("compacted") and h["id"] in (from_id, to_id) for h in self._history):
                self._say("那一版只留摘要(照保存規則清理過),沒有問題清單可以比較。請選其他版本。")
            return
        older, newer = sorted((from_id, to_id))               # 編號越大越新:不管先選哪一個,都是從舊的比到新的
        self._comparison = (self._project_path, older, newer)
        self.backgroundChanged.emit()

    def _annotate_change_risk(self, graph: dict) -> None:
        """架構圖的每個模組標上這次改動的風險,以及受到幾個高風險改動影響(第 3 代,參考 Trail of Bits 的
        differential-review:改動先分風險,再看影響範圍)。依賴它的模組都算受影響(impact 已經算好)。"""
        from codereview.trust import change_risk

        tiers = (self._extra("changes", None) or {}).get("riskTiers") or {}
        files = [f for f in tiers.get("files", []) if isinstance(f, dict) and f.get("tier") in change_risk.TIER_ORDER]
        tier_of = {f["path"]: f for f in files}
        affected: dict[str, int] = {}
        for node in graph.get("nodes", []):
            entry = tier_of.get(node.get("path", ""))
            node["change"] = entry["tier"] if entry else ""
            node["changeLabel"] = change_risk.TIER_LABELS.get(node["change"], "")
            node["changeReasons"] = [list(r) for r in entry.get("reasons", [])] if entry else []
            if node["change"] == "high":
                for other in node.get("impact", []):
                    affected[other] = affected.get(other, 0) + 1
        for node in graph.get("nodes", []):
            node["affectedBy"] = affected.get(node["id"], 0)
        graph["changeKnown"] = bool(files)
        graph["changeCounts"] = {t: sum(1 for n in graph.get("nodes", []) if n["change"] == t) for t in change_risk.TIER_ORDER}

    @Slot(str, result=str)
    def changeReasons(self, node_id: str) -> str:
        """選到的模組這次改動的原因(跟著介面語言)。"""
        from codereview.desktop import sentences
        from codereview.trust import change_risk

        node = next((n for n in self._graph.get("nodes", []) if n["id"] == node_id), {})
        return ";".join(sentences.ask_text(change_risk.reason_text(k, v), self._lang()) for k, v in node.get("changeReasons", []))

    @Slot(str)
    def findVariants(self, fingerprint: str) -> None:
        """找這個問題同樣寫法的其他地方(第 3 代,第 25 代轉正):在背景讀專案的程式檔(只讀)。"""
        if not self._project_path or not any(r["fingerprint"] == fingerprint for r in self._rows):
            return
        self._variants_for = (self._project_path, self._scan.get("id"), fingerprint)
        self.backgroundChanged.emit()

    def _variants_view(self) -> dict:
        chosen = getattr(self, "_variants_for", None)
        empty = {"active": False, "items": [], "total": 0, "byLevel": [], "call": "", "fingerprint": ""}
        if not chosen or chosen[:2] != (self._project_path, self._scan.get("id")):
            return empty
        row = next((r for r in self._rows if r["fingerprint"] == chosen[2]), None)
        if row is None:
            return empty
        from codereview.desktop import sentences
        from codereview.discovery import CODE_LANGUAGES
        from codereview.trust import variants

        paths = [f["path"] for f in self._files if f.get("path") and f.get("language") in CODE_LANGUAGES]
        flagged = {(d["file_path"], d["line_start"]) for d in self._rows if d["rule_id"] == row["rule_id"]}
        root = self._project_path
        result = self._background("variants", chosen, lambda: variants.find(root, paths, row, flagged), empty)
        language = self._lang()
        return {**result, "active": True, "fingerprint": chosen[2],
                "items": [{**i, "levelText": sentences.ask_text(i["levelText"], language)} for i in result.get("items", [])],
                "byLevel": [{**b, "text": sentences.ask_text(b["text"], language)} for b in result.get("byLevel", [])]}

    variants = Property("QVariantMap", _variants_view, notify=backgroundChanged)

    HISTORY_SETTLE = 0.35      # 選到一個問題停多久才去查 git(第 16 代:用方向鍵快速往下看時,不要每一列都開一個 git)

    def _settled(self, name: str, key) -> bool:
        """這個鍵(選到的問題)已經停了一下嗎?還沒的話,過一下再叫畫面重讀一次。查過的(有記住結果的)直接算。"""
        hit = self._cache.get(name)
        if hit is not None and hit[0] == key:
            return True
        waiting = getattr(self, "_settle_since", {})
        self._settle_since = waiting
        since = waiting.get(name)
        now = time.monotonic()
        if since is None or since[0] != key:
            waiting[name] = (key, now)
            QTimer.singleShot(int(self.HISTORY_SETTLE * 1000) + 30, self.backgroundChanged.emit)
            return False
        if now - since[1] < self.HISTORY_SETTLE:
            QTimer.singleShot(int((self.HISTORY_SETTLE - (now - since[1])) * 1000) + 30, self.backgroundChanged.emit)
            return False
        return True

    def _line_blame_view(self) -> dict:
        """選到的問題那一行最後是誰改的(第 6 代的突變,第 16 代轉正;git blame 在背景跑,不擋畫面)。"""
        row = self._selected or {}
        path, line = row.get("filePath") or row.get("file_path", ""), int(row.get("line") or row.get("line_start") or 0)
        if not (self._project_path and path and line):                # 第 16 代轉正(git 已經不會執行專案指定的程式)
            return {"author": "", "date": "", "summary": "", "commit": ""}
        from codereview import gitinfo

        root = Path(self._project_path)
        empty = {"author": "", "date": "", "summary": "", "commit": ""}
        if not self._settled("lineBlame", (str(root), path, line)):
            return empty
        result = self._background("lineBlame", (str(root), path, line),
                                  lambda: {**empty, **gitinfo.line_blame(root, path, line)}, empty)
        return {key: result.get(key, "") for key in empty}

    lineBlame = Property("QVariantMap", _line_blame_view, notify=backgroundChanged)

    def _file_history_view(self) -> list:
        """選到的問題所在的檔案最近五次提交(第 10 代的突變,第 16 代轉正;git log 在背景跑)。"""
        row = self._selected or {}
        path = row.get("filePath") or row.get("file_path", "")
        if not (self._project_path and path):                         # 第 16 代轉正
            return []
        from codereview import gitinfo

        root = Path(self._project_path)
        if not self._settled("fileHistory", (str(root), path)):
            return []
        result = self._background("fileHistory", (str(root), path), lambda: {"items": gitinfo.file_history(root, path)},
                                  {"items": []})
        return list(result.get("items", []))

    fileHistory = Property("QVariantList", _file_history_view, notify=backgroundChanged)

    @Slot()
    def clearComparison(self) -> None:
        self._comparison = None
        self.backgroundChanged.emit()

    def _scan_comparison(self) -> dict:
        chosen = getattr(self, "_comparison", None)
        if not chosen or chosen[0] != self._project_path:           # 換了專案:之前選的比較不算數
            return {"active": False}
        from codereview import scan_compare

        _, older, newer = chosen
        version = {h["id"]: h["version"] for h in self._history_view()}
        ids = [h["id"] for h in self._history]
        # 和總覽、歷史清單的那一列同一套數法:終點是最新一次時,標記用現在的、修改流程轉成僅供參考的不算
        latest = bool(ids) and newer == ids[-1]
        include = self._counted_rule() if latest else scan_compare.counted
        adjacent = newer in ids and ids.index(newer) > 0 and ids[ids.index(newer) - 1] == older
        store = self._store

        def run() -> dict:
            stored = (store.scan_diff(newer) or {}) if adjacent else {}
            fixed = stored.get("fixed", []) if "summary" in stored else None    # 相鄰的兩次:用檢測時存下的結果
            rows_to = store.current_findings(newer) if latest else store.findings_of(newer)
            return scan_compare.compare(store.findings_of(older), rows_to, stored_fixed=fixed, include=include)

        result = self._background("scanComparison", (*chosen, self._mark_rev, self._loop_rev), run,
            {"newCount": 0, "fixedCount": 0, "bothCount": 0, "new": [], "fixed": [], "newBySeverity": {}, "fixedBySeverity": {}})
        result = {**result, "new": self._titled(result.get("new") or []), "fixed": self._titled(result.get("fixed") or [])}
        return {**result, "active": True, "fromId": older, "toId": newer,
                "fromVersion": version.get(older, 0), "toVersion": version.get(newer, 0)}

    scanComparison = Property("QVariantMap", _scan_comparison, notify=backgroundChanged)

    def _run_steps(self, opening: str, steps, action: str) -> None:
        """一段一段執行載入的步驟,每段之間讓畫面更新(進度、正在做什麼)。出錯時收起載入畫面並說明。"""
        self._opening = opening
        self._opening_progress, self._opening_step = 0.0, "準備開啟"
        self.openingChanged.emit()

        def advance() -> None:
            try:
                self._opening_progress, self._opening_step = next(steps)
            except StopIteration:
                self._opening_progress, self._opening_step = 1.0, "完成"
                self.openingChanged.emit()
                QTimer.singleShot(260, self._end_opening)           # 讓 100% 停留一下,再收起來
                return
            except Exception as exc:  # noqa: BLE001 - 開啟失敗也要把載入的畫面收起來,不能一直擋在那裡
                import logging
                logging.getLogger(__name__).exception("%s失敗", action)
                self._end_opening()
                self._say(f"{action}時出錯:{type(exc).__name__}: {exc}。再試一次;還是不行的話,到設定的異常紀錄看細節。")
                return
            self.openingChanged.emit()
            QTimer.singleShot(16, advance)

        QTimer.singleShot(30, advance)

    def _end_opening(self) -> None:
        self._opening, self._opening_progress, self._opening_step = "", 0.0, ""
        self.openingChanged.emit()
        if self._preview_pending:                  # 預估在最後一段之後才算好:現在補通知
            self._preview_pending = False
            self.changed.emit()

    REVIEW_RISK_DAYS = 180       # 接受風險超過半年要再看一次(第 12 代的突變,第 17 代轉正)

    def _mark_review(self) -> None:
        """接受風險的問題標了多久;超過半年 reviewDue(第 17 代轉正)。風險會變:當時可以接受的,半年後不一定。
        沒有任何接受風險的問題時不讀標記時間(大型專案開專案時少一次查詢)。"""
        from datetime import datetime

        risky = self._project_path and any(d.get("mark") == "accepted_risk" for d in self._rows)
        dates = self._store.mark_dates(self._project_path) if risky else {}
        now = datetime.now()
        for d in self._rows:
            days = 0
            if d.get("mark") == "accepted_risk" and dates.get(d["fingerprint"]):
                try:
                    when = datetime.fromisoformat(dates[d["fingerprint"]])
                    days = max(0, (now - (when.astimezone().replace(tzinfo=None) if when.tzinfo else when)).days)
                except ValueError:
                    days = 0
            d.update(markDays=days, reviewDue=days > self.REVIEW_RISK_DAYS)

    def _decorate_rows(self, first_seen: dict, scans: list[dict], scan_id) -> None:
        """第 7 代:匯入的問題(第 25 代轉正,一律僅供參考)、暫緩、放了幾天。"""
        known = {d["fingerprint"] for d in self._rows}
        self._rows += [dict(d) for d in self._project_setting("imported_findings", []) or []
                       if _usable_import(d) and d["fingerprint"] not in known]
        _apply_snoozes(self._rows, self._project_setting("snoozed", {}) or {})
        self._mark_review()
        _mark_age(self._rows, first_seen, {h["id"]: h.get("finished_at", "") for h in scans}, scan_id)

    def _load_scan(self, scan_id: int, refresh_projects: bool = True) -> None:
        """refresh_projects:專案清單上的數字要不要重讀(剛檢測完要;只是點進一個專案不用)。"""
        for _step in self._load_steps(scan_id, refresh_projects):
            pass

    @staticmethod
    def _read_aside(progress: float, step: str, read):
        """在另一個執行緒讀資料庫,讀完之前每一段都把畫面還給使用者:大型專案的檢測紀錄有幾十 MB、
        三萬多筆問題,在畫面的執行緒上讀要將近一秒。一口氣開啟(openProject)也走這裡,只是不必等畫面。
        讀的時候出錯,錯誤帶回來在這裡丟出(開啟專案的流程會收起載入畫面並說明)。"""
        box: dict = {}

        def run() -> None:
            try:
                box["value"] = read()
            except BaseException as exc:  # noqa: BLE001 - 帶回畫面的執行緒再丟出來
                box["error"] = exc

        worker = threading.Thread(target=run, name="argus-open-read", daemon=True)
        with quick_handoff():                      # 讀的這段時間,畫面的執行緒不必等 GIL(見 quick_handoff)
            worker.start()
            while worker.is_alive():
                worker.join(0.004)
                if worker.is_alive():
                    yield progress, step
        if "error" in box:
            raise box["error"]
        return box["value"]

    # 開專案後第一個看到的總覽、側欄、頁首會讀的屬性
    OVERVIEW_PROPERTIES = ("grade", "healthScore", "gate", "summary", "severityCounts", "countedTotal", "topFiles",
                           "priorityList", "diffSummary", "checkSummary", "staleList", "changes", "loopCounts", "loopExplain",
                           "debtEstimate")

    def _warm(self, names: tuple[str, ...]) -> None:
        """先在這一段把這些屬性算好(結果會記住):下一段通知畫面時,同一格畫面裡要算的就少了。"""
        for name in names:
            try:
                getattr(self, name)                # 直接呼叫 Python 的計算(可以在背景執行緒),結果記在 _memo
            except Exception:  # noqa: BLE001 - 只是先算好;算不出來的等畫面要的時候照原本的方式算
                pass

    def _load_steps(self, scan_id: int, refresh_projects: bool = True):
        """載入一次檢測的每一段,每一段開始前回報 (進度, 正在做什麼)。進度的數字大約照實際花的時間分配。"""
        yield 0.08, "讀取檢測紀錄"
        gc.unfreeze()                              # 上一次凍結的資料這次會換掉:讓它們可以被回收
        if refresh_projects:
            self._project_cache = None

        want_timing = "timingRows" not in self._cache

        def read() -> tuple[dict, list[dict], list[dict], list[dict] | None]:
            scan = self._store.scan_info(scan_id)
            try:                                   # 預估檢測時間要讀每一次檢測的紀錄:第一次開專案時順便在這裡讀
                timing = self._store.timing_history() if want_timing else None
            except Exception:  # noqa: BLE001 - 讀不到就之後在畫面上照原本的方式讀
                timing = None
            rows = _share_strings(self._store.findings_of(scan_id))     # 第 20 代:重複的字串共用一份(大型專案省幾十 MB)
            return scan, rows, self._store.scans_of(scan["root_path"]), timing

        self._scan, self._rows, scans, timing = yield from self._read_aside(0.08, "讀取檢測紀錄", read)
        if timing is not None and "timingRows" not in self._cache:
            self._cache["timingRows"] = ((self._store.scan_count(), self._timing_rev), timing)
        self._project_path = self._scan["root_path"]
        if scan_id == self._store.latest_scan_id(self._project_path):
            # 檢測之後才做的標記(誤報、接受風險)存在標記表裡,檢測當時的紀錄沒有:重新打開時要補上,
            # 不然關掉再開,標記過的問題又變回沒標記,數字也跟著錯
            marks = self._store.marks(self._project_path)
            for d in self._rows:
                d["mark"] = marks.get(d["fingerprint"], "")
        self._mark_rev += 1
        grades = _share_grades(self._scan.get("extra", {}).get("trust", {}))
        shared: dict = {}
        for d in self._rows:
            grade = grades.get(d["fingerprint"], {})
            d.update(tier=shared.setdefault(grade.get("tier", ""), grade.get("tier", "")),
                     tierLabel=shared.setdefault(grade.get("label", ""), grade.get("label", "")),
                     tierBasis=grade.get("basis", []), tierSources=grade.get("sources", []))
        # 每個問題是第幾版出現的;最近三版內出現的算「最近出現」
        yield 0.24, "整理每一版的問題"
        self._scans_memo = (self._project_path, scan_id, scans)        # 下面的 _history_base 用同一份,不再讀一次
        scan_ids = [h["id"] for h in scans]
        version_of = {scan: number for number, scan in enumerate(scan_ids, 1)}
        this_version = version_of.get(scan_id, len(scan_ids))
        first_seen = self._scan.get("extra", {}).get("firstSeen", {})
        for d in self._rows:
            seen = first_seen.get(d["fingerprint"])
            version = this_version if seen in (0, None) and d.get("status") != "persisting" else version_of.get(seen, 0)
            d.update(firstVersion=version, recent=version > 1 and this_version - version < RECENT_VERSIONS)   # the first scan is the baseline, not "recent"
        self._decorate_rows(first_seen, scans, scan_id)
        self._audit_rev += 1
        yield 0.38, "讀取檔案清單與歷史"
        self._files = self._store.files_of(scan_id)
        self._history = self._history_base(scan_id)
        self._scans_memo = None
        yield 0.5, "排列架構圖"
        self._graph = insights.layout_graph(self._scan["graph"], self._files, self._rows)
        self._annotate_change_risk(self._graph)
        yield 0.58, "建立網狀圖"
        links = neuro_data.links_from_graph(self._scan["graph"])
        files, rows = self._files, self._rows
        layout = yield from self._read_aside(0.58, "建立網狀圖",
                                             lambda: neuro_data.brain_layout(files, links, rows, insights.CATEGORY_LABELS))
        self._set_neuro(files, links, rows, level=3, reveal=True, layout=layout, notify=False)   # 最後一段才通知
        self._node = {}
        yield 0.66, "整理問題清單"
        self._loop_changed()
        prepared = yield from self._read_aside(0.66, "整理問題清單", self._finding_rows)
        yield 0.7, "整理資料流與問題清單"
        dataflow, schema, symbols, calls = (self._extra("dataflow", []), self._extra("schema", {"tables": []}),
                                            self._symbols(), self._extra("calls", []))
        self._flow_rows = yield from self._read_aside(
            0.7, "整理資料流與問題清單", lambda: flowmap.enrich(flowlabels.describe(dataflow), schema, symbols, calls))
        self._flow_node = ""
        if self._trial_worker is None:
            self._trial_functions, self._trial_rows, self._trial_symbol = None, [], ""
            self._trial_database = None
        flows = self._flow_rows
        self._flow = flows[0] if flows else {}
        tables = self._extra("schema", {}).get("tables", [])
        self._table = tables[0] if tables else {}
        self._answers = []
        self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": ""}
        self._check_filter = ""
        self._findings.clear_filters()
        self._set_findings(prepared)                # 篩選已經清掉:清單只重排一次
        self._restore_filter()                      # 這個專案上次的篩選(第 4 代)
        self._batch_filter = ""
        self._select(0)
        self._state = "results"
        incidents.trail(f"載入檢測結果:第 {self._scan.get('id')} 次")
        self._recent = self._store.recent_projects()
        yield 0.76, "整理總覽的數字"
        yield from self._read_aside(0.76, "整理總覽的數字", lambda: self._warm(self.OVERVIEW_PROPERTIES))
        yield 0.82, "更新各個頁面"
        self._preview_pending = False              # 這一次通知會把已經算好的預估一起帶上
        self.changed.emit()
        yield 0.93, "畫出網狀圖"
        self.neuroChanged.emit()  # state changed: function nodes and calls depend on it
        self.neuroGrown.emit()
        yield 0.97, "完成"                         # 讓畫面先更新一格,再讓各區塊依序出現
        self.scanFinished.emit()
        # 這次檢測的資料(大型專案有幾十萬個物件)會一直用到:不要讓 Python 的垃圾回收每次都把它們全部掃一遍
        # (每次 0.1 秒以上,畫面跟著停)。下一次載入前會先解除(見上面)
        gc.freeze()

    @Slot()
    def backToSetup(self) -> None:
        self._state = "results" if self._scan else "empty"
        self.changed.emit()
        self.neuroChanged.emit()  # state changed: function nodes and calls depend on it

    # ---------- 問題清單 ----------
    def _select(self, index: int) -> None:
        row = self._findings.row_at(index)
        self._selected, self._selected_index = row, (index if row else -1)

    @Slot(str, str, str, str)
    @Slot(str, str, str, str, str)
    def setFilter(self, severity: str, text: str, status: str, source: str, author: str = "") -> None:
        self._filter = {"severity": severity, "text": text, "status": status, "source": source, "author": author}
        category = file = symbol = ""
        if text.strip():
            # 搜尋框看得懂「嚴重 新的 資安」這類說法(第 5 代的突變,第 10 代轉正);下拉選單選了的優先
            from codereview.desktop import query

            parsed = query.parse(text)
            severity, status, category, file, symbol, text = (
                severity or parsed["severity"], status or parsed["status"], parsed["category"], parsed["file"],
                parsed["symbol"], parsed["text"])
        self._findings.set_filter(severity, text, status, source, author, check=self._check_filter, category=category,
                                  file=file, symbol=symbol)
        self._select(0)
        self._view_changed()
        self._remember_filter()

    def _remember_filter(self) -> None:
        """每個專案記住問題頁上次的篩選(嚴重度、狀態、來源、作者;搜尋的字不記)。下次打開這個專案照樣套用(第 4 代)。"""
        if not self._project_path:
            return
        saved = {k: v for k, v in self._filter.items() if k != "text" and v}
        if saved != (self._project_setting("last_filter", {}) or {}):
            self._store.set_project_settings(self._project_path, last_filter=saved)

    def _restore_filter(self) -> None:
        """打開專案時套用上次的篩選;值不認得(例如舊的狀態名稱)就不套用那一項。"""
        saved = self._project_setting("last_filter", {}) or {}
        if not isinstance(saved, dict) or not saved:
            return
        known = {"severity": ("critical", "high", "medium", "low"), "status": None, "source": None, "author": None}
        wanted = {k: str(v) for k, v in saved.items() if k in known and (known[k] is None or v in known[k])}
        if not wanted:
            return
        self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": "", **wanted}
        f = self._filter
        self._findings.set_filter(f["severity"], "", f["status"], f["source"], f["author"], check=self._check_filter)
        if self._findings.rowCount() == 0:                  # 套用之後一個都沒有:不要讓人以為沒有問題,回到不篩選
            self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": ""}
            self._findings.set_filter("", "", check=self._check_filter)

    def _view_changed(self) -> None:
        """篩選或顯示方式變了:只通知篩選與選取相關的屬性。"""
        self.filterChanged.emit()
        self.selectionChanged.emit()

    @Slot(int)
    def selectFinding(self, index: int) -> None:
        if index != self._selected_index:
            self._select(index)
            self.selectionChanged.emit()

    @Slot(str)
    def showFinding(self, fingerprint: str) -> None:
        """從總覽點一個問題:清掉篩選、選到它、切到問題頁。"""
        self._filter = {"severity": "", "text": "", "status": "", "source": "", "author": ""}
        self._findings.set_filter("", "")
        self._select(max(self._findings.index_of(fingerprint), 0))
        self._page = "findings"
        self.changed.emit()

    PALETTE_LIMIT = 8                              # 命令面板每一種最多列幾筆

    @Slot(str, result="QVariantList")
    def paletteSearch(self, text: str) -> list[dict]:
        """命令面板(Ctrl+K)的跨頁搜尋:專案、這個專案的問題、檔案。比對名稱、標題、規則、路徑,不分大小寫。

        每一筆 {kind: project | finding | file, label, detail, key, severity};頁面與動作的清單在 QML 裡(要翻譯)。
        """
        words = [w for w in text.lower().split() if w]
        if not words:
            return []

        def hit(*fields: str) -> bool:
            hay = " ".join(f for f in fields if f).lower()
            return all(w in hay for w in words)

        out: list[dict] = []
        projects = [p for p in self._project_rows() if hit(p.get("name", ""), p.get("rootPath", ""))]
        out += [{"kind": "project", "label": p["name"], "detail": p["rootPath"], "key": p["rootPath"], "severity": ""}
                for p in projects[:self.PALETTE_LIMIT]]
        found = 0
        for d in self._rows:
            if found >= self.PALETTE_LIMIT:
                break
            if hit(d.get("title", ""), d.get("rule_id", ""), d.get("file_path", ""), d.get("symbol", "")):
                found += 1
                out.append({"kind": "finding", "label": d.get("title", ""), "key": d["fingerprint"],
                            "detail": f"{d.get('file_path', '')}:{d.get('line_start', 0)}", "severity": d.get("severity", "")})
        files = [f["path"] for f in self._files if hit(f.get("path", ""))]
        out += [{"kind": "file", "label": Path(path).name, "detail": path, "key": path, "severity": ""}
                for path in files[:self.PALETTE_LIMIT]]
        return out

    @Slot(str)
    def showFile(self, path: str) -> None:
        """從熱點檔案或架構圖點一個檔案:只列出那個檔案的問題。"""
        self._filter = {"severity": "", "text": path, "status": "", "source": "", "author": ""}
        self._findings.set_filter("", path)
        self._select(0)
        self._page = "findings"
        self.changed.emit()

    UNDO_LIMIT = 50                                 # 最多記幾次標記可以復原

    def _remember_mark(self, fingerprint: str, group: str = "", details: dict | None = None, trim: bool = True) -> None:
        """改標記之前先記下原本的(標記與理由),按 Ctrl+Z 可以一步一步復原。
        group:一次標記多個時的編號,Ctrl+Z 一次復原整批。details:已經讀好的全部標記(批次時只讀一次)。
        trim:記完就裁到 UNDO_LIMIT 筆;批次時傳 False,整批記完再裁(不然超過 50 個時前面的會被裁掉)。"""
        details = details if details is not None else self._store.mark_details(self._project_path)
        before = details.get(fingerprint)
        self._undo_marks.append({"root": self._project_path, "fingerprint": fingerprint, "before": before,
                                 "group": group})
        if trim:
            del self._undo_marks[:-self.UNDO_LIMIT]

    canUndo = Property(bool, lambda s: any(u["root"] == s._project_path for u in s._undo_marks), notify=changed)

    @Slot()
    def undoMark(self) -> None:
        """復原這個專案上一次的標記或取消標記(回到原本的標記與理由),並寫進稽核紀錄。"""
        index = next((i for i in range(len(self._undo_marks) - 1, -1, -1)
                      if self._undo_marks[i]["root"] == self._project_path), -1)
        if index < 0:
            self._say("沒有可以復原的標記。")
            return
        step = self._undo_marks.pop(index)
        group = step.get("group", "")
        while group and index > 0 and self._undo_marks[index - 1].get("group") == group:   # 一整批一起復原
            index -= 1
            self._undo_one(self._undo_marks.pop(index), refresh=False)   # 整批只在最後重建一次清單
        self._undo_one(step)

    def _undo_one(self, step: dict, refresh: bool = True) -> None:
        fingerprint, before = step["fingerprint"], step["before"]
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), {})
        if before:
            self._store.set_mark(self._project_path, fingerprint, before["mark"], before["reason"])
            self._audit("mark", fingerprint=fingerprint, mark=MARK_NAMES.get(before["mark"], before["mark"]),
                        reason=before["reason"], undo=True, rule=row.get("rule_id", ""))
        else:
            self._store.clear_mark(self._project_path, fingerprint)
            self._audit("unmark", fingerprint=fingerprint, undo=True, rule=row.get("rule_id", ""))
        self._apply_mark(fingerprint, before["mark"] if before else "", refresh)
        if refresh:
            self._say(f"已復原「{row.get('title', fingerprint[:8])}」的標記。")

    @Slot(str, str, str)
    def markFinding(self, fingerprint: str, mark: str, reason: str) -> None:
        if mark not in MARKS or not reason.strip():
            return
        self._remember_mark(fingerprint)
        self._store.set_mark(self._project_path, fingerprint, mark, reason.strip())
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), {})
        self._audit("mark", fingerprint=fingerprint, mark=MARK_NAMES[mark], reason=reason.strip(),
                    rule=row.get("rule_id", ""), location=f"{row.get('file_path', '')}:{row.get('line_start', '')}")
        self._apply_mark(fingerprint, mark)
        hint = self.ruleNoiseHint(fingerprint) if mark == "false_positive" else {"noisy": False}
        if hint["noisy"]:
            self._say(f"已標記為「{MARK_NAMES[mark]}」。{hint['rule']} 在這個專案已經被標誤報 {hint['falsePositive']} 次"
                      f"(共 {hint['total']} 個),問題詳情可以直接停用它。")
        else:
            self._say(f"已標記為「{MARK_NAMES[mark]}」。標錯了可以按 Ctrl+Z 復原。")

    def _similar(self, fingerprint: str) -> list[dict]:
        """同一條規則、還沒有標記的其他問題(一次標記用;第 4 代)。"""
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), None)
        if row is None:
            return []
        return [d for d in self._rows if d["rule_id"] == row["rule_id"] and not d.get("mark")
                and d["fingerprint"] != fingerprint][:MARK_BATCH_LIMIT]

    @Slot()
    def importSarif(self) -> None:
        """匯入其他工具(CodeQL、Semgrep、ESLint…)的 SARIF 結果(第 7 代的突變,第 25 代轉正)。一律僅供參考。"""
        from PySide6.QtWidgets import QFileDialog

        if not self._project_path:
            return
        source, _ = QFileDialog.getOpenFileName(None, self._dialog("匯入其他工具的 SARIF 結果"), str(Path.home()),
                                                "SARIF (*.sarif *.sarif.json *.json)")
        if source:
            self.import_sarif_file(source)

    def import_sarif_file(self, source: str) -> bool:
        from codereview.reports import sarif_import

        try:
            rows, info = sarif_import.read(source, self._project_path)
        except (OSError, ValueError) as exc:
            self._say(f"匯入失敗:{exc}")
            return False
        self._store.set_project_settings(self._project_path, imported_findings=rows,
                                         imported_from={"file": Path(source).name, "tools": info["tools"]})
        self._audit("sarif_import", self._project_path, file=Path(source).name, tools=info["tools"], count=len(rows))
        self._load_scan(self._scan["id"]) if self._scan.get("id") else None
        self._say(f"已匯入 {len(rows)} 個問題(來自 {'、'.join(info['tools']) or 'SARIF'}),都是僅供參考;"
                  f"在專案資料夾以外的 {info['outside']} 個沒有匯入。" if info["outside"]
                  else f"已匯入 {len(rows)} 個問題(來自 {'、'.join(info['tools']) or 'SARIF'}),都是僅供參考。")
        return True

    @Slot()
    def clearImported(self) -> None:
        if not self._project_path or not self._project_setting("imported_findings", []):
            return
        self._store.set_project_settings(self._project_path, imported_findings=[], imported_from={})
        self._audit("sarif_import", self._project_path, cleared=True)
        if self._scan.get("id"):
            self._load_scan(self._scan["id"])
        self._say("已清掉匯入的問題。")

    importedCount = Property(int, lambda s: len(s._project_setting("imported_findings", []) or []) if s._project_path
                             else 0, notify=changed)

    def _owner_load(self) -> list[dict]:
        """各負責人手上還有幾個待處理的問題(第 8 代的突變,第 12 代轉正)。
        負責人先看 CODEOWNERS,沒有的看 git 的最近修改者;一個問題有兩個負責人時兩邊都算。"""
        if not self._project_path:
            return []

        def compute() -> list[dict]:
            load: dict[str, dict] = {}
            for row in self._findings._all:
                if not row["counted"] or row["gone"] or row.get("snoozedUntil"):
                    continue
                for owner in (row.get("owner") or "").split() or ([row["author"]] if row.get("author") else []):
                    item = load.setdefault(owner, {"owner": owner, "open": 0, "severe": 0, "overdue": 0})
                    item["open"] += 1
                    item["severe"] += row["severity"] in ("critical", "high")
                    item["overdue"] += bool(row.get("overdue"))
            return sorted(load.values(), key=lambda i: (-i["severe"], -i["open"], i["owner"]))[:20]
        return self._memo("ownerLoad", (self._scan.get("id"), self._mark_rev, self._findings.revision()), compute)

    ownerLoad = Property("QVariantList", _owner_load, notify=changed)

    SNOOZE_LIMIT_DAYS = 365

    @Slot(str, int)
    def snoozeFinding(self, fingerprint: str, days: int) -> None:
        """暫緩一個問題到幾天後(第 7 代);days 是 0 就取消暫緩。到期自動回到清單,不用再按。"""
        from datetime import date, timedelta

        if not self._project_path or not any(d["fingerprint"] == fingerprint for d in self._rows):
            return
        today = date.today().isoformat()
        snoozed = {fp: until for fp, until in (self._project_setting("snoozed", {}) or {}).items()
                   if isinstance(until, str) and until > today}           # 順便清掉過期的
        days = max(0, min(int(days), self.SNOOZE_LIMIT_DAYS))
        if days:
            snoozed[fingerprint] = (date.today() + timedelta(days=days)).isoformat()
        else:
            snoozed.pop(fingerprint, None)
        self._store.set_project_settings(self._project_path, snoozed=snoozed)
        row = next(d for d in self._rows if d["fingerprint"] == fingerprint)
        self._audit("snooze", fingerprint=fingerprint, until=snoozed.get(fingerprint, ""),
                    location=f"{row.get('file_path', '')}:{row.get('line_start', '')}")
        _apply_snoozes(self._rows, snoozed)
        if days:
            row["overdue"] = False
        self._set_findings()
        self._select(max(0, min(self._selected_index, self._findings.rowCount() - 1)))
        self._say(f"已暫緩到 {snoozed[fingerprint]}:在那之前不列在問題清單裡(狀態選「暫緩中」看得到)。" if days
                  else "已取消暫緩,回到問題清單。")
        self.changed.emit()

    @Slot(str, result="QVariantMap")
    def ruleNoiseHint(self, fingerprint: str) -> dict:
        """這個問題的規則在這個專案常被標成誤報嗎(第 4 代):是的話,問題詳情建議停用它(要人按,不會自己停用)。"""

        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), None)
        if row is None or not self._project_path:
            return {"noisy": False}
        disabled = {d["rule"] for d in self._project_setting("disabled_rules", [])}
        key = (self._scan.get("id"), self._mark_rev, row["rule_id"], tuple(sorted(disabled)))
        cached = self._noise_hints.get(key)          # 每選一個問題都會問一次:同一條規則、標記沒變就不重算
        if cached is not None:
            return cached
        result = self._rule_noise(row, disabled)
        self._noise_hints = {key: result} if len(self._noise_hints) > 200 else {**self._noise_hints, key: result}
        return result

    def _rule_noise(self, row: dict, disabled: set) -> dict:
        from codereview.trust import feedback as trust_feedback

        same = [d for d in self._rows if d["rule_id"] == row["rule_id"]]
        stats = trust_feedback.rule_stats(same, self._store.mark_details(self._project_path))
        stat = stats[0] if stats else {}
        noisy = bool(stat.get("noisy")) and row["rule_id"] not in disabled
        return {"noisy": noisy, "rule": row["rule_id"], "falsePositive": stat.get("falsePositive", 0),
                "total": stat.get("total", 0)}

    @Slot(str, result=int)
    def similarCount(self, fingerprint: str) -> int:
        return len(self._similar(fingerprint))

    @Slot(str, str, str)
    def markSimilar(self, fingerprint: str, mark: str, reason: str) -> None:
        """這個問題和同一條規則、還沒標記的其他問題一起標記(同一個理由);Ctrl+Z 一次復原整批。"""
        if mark not in MARKS or not reason.strip() or not self._project_path:
            return
        targets = [fingerprint] + [d["fingerprint"] for d in self._similar(fingerprint)]
        group = f"batch-{time.time_ns()}"
        details = self._store.mark_details(self._project_path)
        for fp in targets:
            self._remember_mark(fp, group, details, trim=False)
            self._store.set_mark(self._project_path, fp, mark, reason.strip())
        del self._undo_marks[:-max(self.UNDO_LIMIT, len(targets))]
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), {})
        self._audit("mark", fingerprint=fingerprint, mark=MARK_NAMES[mark], reason=reason.strip(),
                    rule=row.get("rule_id", ""), count=len(targets))
        chosen = set(targets)
        for d in self._rows:
            if d["fingerprint"] in chosen:
                d["mark"] = mark
        self._apply_mark(fingerprint, mark)
        self._say(f"已把 {len(targets)} 個問題標記為「{MARK_NAMES[mark]}」(同一條規則 {row.get('rule_id', '')})。"
                  "標錯了可以按 Ctrl+Z 一次復原整批。")

    @Slot(str)
    def clearMark(self, fingerprint: str) -> None:
        self._remember_mark(fingerprint)
        self._store.clear_mark(self._project_path, fingerprint)
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), {})
        # 合併的問題(同一行兩個工具,findings/merge.py):另一個規則的指紋上的標記也要取消,
        # 不然下次檢測又從那裡把標記套回來
        from codereview.findings.merge import fingerprints_of

        for other in fingerprints_of(row.get("also_reported")):
            self._store.clear_mark(self._project_path, other)
        self._audit("unmark", fingerprint=fingerprint, rule=row.get("rule_id", ""),
                    location=f"{row.get('file_path', '')}:{row.get('line_start', '')}")
        self._apply_mark(fingerprint, "")
        self._say("已取消標記。按 Ctrl+Z 可以復原。")

    def _apply_mark(self, fingerprint: str, mark: str, refresh: bool = True) -> None:
        """refresh:改完重建清單與數字;一整批時前面幾筆傳 False,最後一筆才重建。"""
        for d in self._rows:
            if d["fingerprint"] == fingerprint:
                d["mark"] = mark
        if not refresh:
            return
        self._mark_rev += 1
        self._project_cache = None                  # 側邊欄與專案頁的數量、評級也跟著變
        self._set_findings()                        # 標記會改變這個問題在修改流程的狀態與上方的數字
        index = self._findings.index_of(fingerprint)
        self._select(index if index >= 0 else 0)
        self.changed.emit()

    @Slot()
    def openSelectedFile(self) -> None:
        if self._selected:
            self._open_file(self._selected["filePath"])

    def _open_file(self, relative: str) -> bool:
        """用系統預設的程式打開專案裡的檔案(Argus 自己不會改它)。打不開時說原因與怎麼做。"""
        target = Path(self._project_path) / relative
        if not target.is_file():
            self._say(f"找不到 {relative}:可能被移走、改名或刪除了。重新檢測一次,清單就會更新。")
            return False
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(target))):
            self._say(f"沒辦法打開 {relative}:這台電腦沒有設定開啟這種檔案的程式。可以在檔案總管對它按右鍵選「開啟方式」。")
            return False
        return True

    @Slot()
    def copySelectedLocation(self) -> None:
        if self._selected and QGuiApplication.clipboard() is not None:
            QGuiApplication.clipboard().setText(self._selected["location"])
            self._say(f"已複製 {self._selected['location']}")

    # ---------- 背景工作:資料多的匯出、修改包、備份,不能卡住畫面 ----------
    def _job_view(self) -> dict:
        from codereview.desktop import sentences

        job = getattr(self, "_job", None)
        if not job:
            return {}
        view = {k: v for k, v in job.items() if k in ("label", "detail", "expected")}
        language = self._lang()          # 進度卡的標題用介面語言(英文照 notices_en.PARTS 的樣板)
        if language == "en":
            view["label"] = sentences.to_english(view["label"], "PARTS")
        elif language == "zh_CN":
            view["label"] = sentences.translate(view["label"], language)
        return view

    job = Property("QVariantMap", _job_view, notify=jobChanged)

    @Slot(result=float)
    def jobProgress(self) -> float:
        """目前背景工作的進度 0 到 1;不知道時是 -1(畫面改用估計)。背景執行緒只寫一個數字,這裡讀。"""
        job = getattr(self, "_job", None)
        return float(job.get("progress", -1.0)) if job else -1.0

    def _run_job(self, label: str, work, finish, expected: float = 3.0) -> bool:
        """work(report) 在背景執行(只讀資料、寫檔案;report(0..1) 回報進度);finish(結果) 回到主執行緒
        (寫資料庫、說明結果、更新畫面)。同時只做一個。"""
        if getattr(self, "_job", None):
            self._say("上一個工作還在進行,請等它做完。")
            return False
        job = {"label": label, "expected": max(1.0, float(expected)), "progress": -1.0}

        def report(value: float) -> None:
            job["progress"] = max(0.0, min(1.0, float(value)))

        self._job, self._job_finish = job, finish
        worker = CallWorker("job", label, lambda: {"value": work(report)})
        worker.done.connect(self._on_job_done)
        worker.finished.connect(worker.deleteLater)
        self._job_worker = worker
        self.jobChanged.emit()
        worker.start()
        return True

    def _on_job_done(self, _name: str, _key, value) -> None:
        finish = getattr(self, "_job_finish", None)
        label = (getattr(self, "_job", None) or {}).get("label", "")
        self._job, self._job_finish, self._job_worker = None, None, None
        self.jobChanged.emit()
        _alert_if_away()
        if isinstance(value, dict) and "error" in value and "value" not in value:
            self._say(f"{label}失敗:{value['error']}")
            return
        if finish is not None:
            finish(value.get("value") if isinstance(value, dict) else value)

    def _outside_project(self, target: str) -> bool:
        if self._project_path and Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
            return False
        return True

    # ---------- 給 AI 代理的修改指令 ----------
    def _fix_index(self) -> dict:
        """一次建好的索引:依檔案找架構圖的節點、資料流、同檔案的問題。修改包一次有幾萬個問題時,
        每個問題都從頭掃一遍會變成幾萬乘幾萬(實測三萬多筆要一百多秒)。"""
        nodes: dict[str, dict] = {}
        for n in self._graph.get("nodes", []):
            nodes.setdefault(n["path"], n)
        flows: dict[str, list] = {}
        for f in self._flow_rows:
            flows.setdefault(f["path"], []).append(f)
        same: dict[str, list] = {}
        for d in self._rows:
            if d["verified"] and not d["mark"]:
                same.setdefault(d["file_path"], []).append(d)
        return {"nodes": nodes, "flows": flows, "same": same, "tables": {},
                "schema": self._extra("schema", {}).get("tables", [])}

    def _pack_lang(self) -> str:
        """修改包(工作單、回報範本、修改指令)用的語言(第 36 代):英文介面用英文;繁中、简中都用繁體中文
        (回報的欄位名稱與結論是給解析器認的,简体轉換會讓欄位對不上)。"""
        return "en" if self._lang() == "en" else "zh_TW"

    @staticmethod
    def _same_file_lines(same: list[dict], own: str, lang: str = "zh_TW") -> list[str]:
        """修改指令裡「同一個檔案還有這些問題」的每一行(英文的修改包用英文標題)。"""
        others = [d for d in same if d["fingerprint"] != own]
        if lang == "en":
            from codereview.desktop.sentences import finding_title

            return [f"{finding_title(d['title'], 'en')} (line {d['line_start']})" for d in others]
        return [f"{d['title']}(第 {d['line_start']} 行)" for d in others]

    def _fix_context(self, row: dict, index: dict | None = None, lang: str = "zh_TW") -> dict:
        """一個問題周圍的資訊:誰依賴這個檔案、這個檔案的資料流與資料表、同檔案的其他問題。"""
        if index is None:                          # 選一個問題就會讀一次:同一份清單的索引記住,不要每次重建
            index = self._memo("fixIndex", (self._rows_key(), id(self._graph), id(self._flow_rows)), self._fix_index)
        path = row["file_path"]
        node = index["nodes"].get(path)
        context: dict = {}
        if node:
            context.update(usedBy=node["usedBy"], impact=[m for m in node["impact"] if m not in node["usedBy"]],
                           dependsOn=node["dependsOn"])
        symbol = row.get("symbol", "")
        flows = index["flows"].get(path, [])
        context["flows"] = [f for f in flows if f["symbol"] == symbol] or flows[:3]
        module = node["id"] if node else ""
        if module not in index["tables"]:
            index["tables"][module] = sorted(
                t["name"] for t in index["schema"]
                if module and any(s == module or s.startswith(module + ".") for s in t["readers"] + t["writers"]))
        context["tables"] = index["tables"][module]
        context["sameFile"] = self._same_file_lines(index["same"].get(path, []), row["fingerprint"], lang)
        fix_at = fix_location(self._project_path, row)
        if fix_at:
            context["fixAt"] = fix_at
        return context

    def _raw_selected(self) -> dict:
        fingerprint = self._selected.get("fingerprint") if self._selected else None
        by_fingerprint = self._memo("rowsByFingerprint", (id(self._rows), len(self._rows)),
                                    lambda: {d["fingerprint"]: d for d in reversed(self._rows)})   # 重複的指紋取第一筆
        return by_fingerprint.get(fingerprint, {})

    def _fix_prompt(self) -> str:
        row = self._raw_selected()
        if not row:
            return ""
        lang = self._pack_lang()
        return fixprompt.fix_prompt(row, self._fix_context(row, lang=lang), self.projectName, lang=lang)

    fixPrompt = Property(str, _fix_prompt, notify=selectionChanged)

    # ---- 建議的修補:Ruff 能自動修的問題,只產生 diff,不寫回專案 ----
    @Slot()
    def suggestFix(self) -> None:
        """替選到的 Ruff 問題產生建議的修補(背景執行,結果在 fixDiff)。"""
        if self._selected and self._selected.get("source") == "ruff":
            self._fix_diff_for = self._selected["fingerprint"]
            self.backgroundChanged.emit()

    def _fix_diff(self) -> dict:
        empty = {"diff": "", "note": "", "asked": False}
        chosen = self._selected or {}
        if not chosen or getattr(self, "_fix_diff_for", "") != chosen.get("fingerprint"):
            return empty
        root, path, rule = Path(self._project_path), chosen["filePath"], chosen["ruleId"]
        target = root / path
        stamp = target.stat().st_mtime_ns if target.is_file() else 0

        def compute() -> dict:
            from codereview.analyzers.ruff_adapter import suggest_fix

            diff = suggest_fix(root, path, rule)
            note = "" if diff else (f"Ruff 對 {rule} 沒有安全的自動修補。可以複製下面「給 AI 代理的修改指令」,"
                                    "或照問題的說明自己改。")
            return {"diff": diff, "note": note, "asked": True}

        return self._background("fixDiff", (chosen["fingerprint"], str(target), stamp), compute, {**empty, "asked": True})

    fixDiff = Property("QVariantMap", _fix_diff, notify=backgroundChanged)

    @Slot()
    def copyFixDiff(self) -> None:
        diff = self._fix_diff().get("diff", "")
        if diff:
            self.copyText(diff)
            self._say("已複製建議的修補(diff)。可以用 git apply 套用,或對照著手動修改。")

    @Slot()
    def copyFixPrompt(self) -> None:
        text = self._fix_prompt()
        if text and QGuiApplication.clipboard() is not None:
            QGuiApplication.clipboard().setText(text)
            self._say("已複製修改指令,可以直接貼給 AI 代理。")

    # ---------- 修改循環(PDCA) ----------
    def _loop_threads(self) -> dict[str, list[dict]]:
        """每個問題的修改紀錄。讀一次放在記憶體;有寫入(匯出、套用、延伸指示、重新檢測對帳)才重讀。"""
        if not self._project_path:
            return {}
        return self._memo("loopThreads", (self._project_path, self._loop_rev),
                          lambda: fixloop.threads(self._store.fix_entries(self._project_path)))

    def _loop_changed(self) -> None:
        self._loop_rev += 1

    def _loop_states(self, threads: dict[str, list[dict]] | None = None) -> tuple[dict, list[dict]]:
        """(每個問題的狀態, 已經修好、不在這次清單裡的問題)。"""
        threads = self._loop_threads() if threads is None else threads
        states = {d["fingerprint"]: fixloop.state_of(threads.get(d["fingerprint"], []), True, d.get("mark", ""))
                  for d in self._rows}
        for d in self._rows:
            # 未經確認的推測:不派工,也不算進修改流程的數字。
            # 以這一次檢測為準:上一次確認過、派出去過的問題,這一次檢測不再確認時也回到僅供參考
            # (除非使用者自己按過「確認是問題」)。不然流程的數字會比清單多出幾個找不到的問題
            thread = threads.get(d["fingerprint"]) or []
            if not d.get("verified", True) and not d.get("mark") and not any(e.get("role") == "confirm" for e in thread):
                states[d["fingerprint"]].update(reference=True, waiting="僅供參考", followup=False, stuck=False)
        return states, self._resolved_states(threads, states)

    def _resolved_states(self, threads: dict[str, list[dict]], states: dict) -> list[dict]:
        """不在這次清單裡、已經修好的問題:有派工紀錄的,以及這次和上一次比消失的。會把它們的狀態補進 states。"""
        resolved: list[dict] = []
        for fp, thread in threads.items():
            if fp in states:
                continue
            snapshot = next((e.get("data") for e in thread if e["role"] == "task" and e.get("data")), None)
            if snapshot and snapshot.get("title"):
                states[fp] = fixloop.state_of(thread, False)
                resolved.append({"mark": "", "verified": False, "status": "fixed", **snapshot})
        disabled = {d["rule"] for d in self._project_setting("disabled_rules", [])} if self._project_path else set()
        for d in (self._scan.get("diff") or {}).get("fixed", []):        # 這次檢測和上一次比,消失的問題(停用規則造成的不算修好)
            if d.get("fingerprint") and d["fingerprint"] not in states and d.get("rule_id") not in disabled:
                states[d["fingerprint"]] = fixloop.state_of(threads.get(d["fingerprint"], []), False)
                resolved.append({**d, "mark": "", "verified": False, "status": "fixed"})
        return resolved

    def _finding_rows(self, threads: dict | None = None) -> tuple[dict, list[dict]]:
        """(修改循環的摘要, 清單的每一列)。只讀資料、不改畫面,開專案時在背景執行緒算。
        threads:背景匯出修改包時剛從資料庫讀好的修改紀錄(_loop_after)。"""
        threads = self._loop_threads() if threads is None else threads
        states, resolved = self._loop_states(threads)
        loop = {"states": states, "round": max((int(e.get("round", 0)) for th in threads.values() for e in th), default=0)}
        owners = self._owners()
        return loop, build_rows(self._rows, self._extra("authors", {}), self._extra("streaks", {}), states, resolved, owners)

    def _owners(self) -> dict:
        """CODEOWNERS 的負責人(第 7 代)。標記一次就會重排清單:同一次檢測、負責人檔案沒改時用上一次的結果。"""
        if not self._project_path:
            return {}
        from codereview import codeowners

        source = codeowners.find(self._project_path)
        try:
            stamp = source.stat().st_mtime_ns if source else 0
        except OSError:
            stamp = 0
        key = (self._project_path, self._scan.get("id"), stamp, len(self._rows))
        return self._memo("codeowners", key,
                          lambda: codeowners.owners_for(self._project_path, {d["file_path"] for d in self._rows}) if stamp else {})

    def _set_findings(self, prepared: tuple[dict, list[dict]] | None = None) -> None:
        if prepared is None:
            self._loop_changed()
            prepared = self._finding_rows()
        self._loop, rows = prepared
        self._findings.set_rows(rows)

    def _refresh_loop(self, ready: dict | None = None) -> None:
        """修改循環的紀錄變了:重算每個問題的狀態,保留目前的篩選與選取。
        ready:背景已經算好的結果(_loop_after;第 38 代,大專案重算要 0.7 秒)。算的期間清單或紀錄又變了
        (標記、暫緩、換專案)就不用它,當場重算。"""
        self._project_cache = None
        fingerprint = self._selected.get("fingerprint") if self._selected else None
        if ready is not None and ready["revs"] == self._loop_revs():
            self._loop_changed()
            self._cache["loopThreads"] = ((self._project_path, self._loop_rev), ready["threads"])
            self._set_findings(ready["rows"])
        else:
            self._set_findings()
        index = self._findings.index_of(fingerprint) if fingerprint else -1
        self._select(index if index >= 0 else 0)
        self.changed.emit()

    def _loop_revs(self) -> tuple:
        """清單與修改紀錄的版本:背景算好的修改流程只有在這些都沒變時才能直接換上。"""
        return self._project_path, self._scan.get("id"), self._loop_rev, self._mark_rev

    def _loop_after(self, revs: tuple) -> dict:
        """修改紀錄寫好之後,在背景重讀紀錄、重算清單的每一列(和 _refresh_loop 當場算的一樣),交給 _refresh_loop。"""
        threads = fixloop.threads(self._store.fix_entries(revs[0]))
        return {"revs": revs, "threads": threads, "rows": self._finding_rows(threads)}

    def _reconcile_loop(self, scan_id: int) -> None:
        """重新檢測完成:說已修正、等重新檢測的問題,看它還在不在,寫進紀錄。"""
        threads = self._loop_threads()
        if not threads:
            return
        before = {fp: fixloop.state_of(thread, True) for fp, thread in threads.items()}
        present = {d["fingerprint"] for d in self._rows}
        entries = fixloop.rescan_entries(before, threads, present, scan_id)
        if entries:
            self._store.add_fix_entries(self._project_path, entries)
            by_batch: dict[str, dict] = {}
            for e in entries:
                task = next((x for x in reversed(threads.get(e["fingerprint"], [])) if x["role"] == "task"), None)
                name = (task or {}).get("data", {}).get("batch", "")
                if name and e["kind"] in ("gone", "still"):
                    stats = by_batch.setdefault(name, {"gone": 0, "still": 0})
                    stats[e["kind"]] += 1
            self._batch_rev += 1
            for name, stats in by_batch.items():
                self._store.update_fix_batch(self._project_path, name, rescan={"scan": scan_id, **stats})
            gone = sum(1 for e in entries if e["kind"] == "gone")
            self._audit("fix_loop_rescan", self._project_path, solved=gone, still=len(entries) - gone)
            self._say(f"重新檢測對帳:{gone} 個問題確認修好,{len(entries) - gone} 個還在(留在需要延伸,下一步是匯出延伸修改包)。")
            self._refresh_loop()

    loopRound = Property(int, lambda s: s._loop.get("round", 0), notify=changed)
    def _loop_counts(self) -> dict:
        """修改流程的數字。大型專案有幾萬個問題,畫面一次更新會讀好幾次:同一份狀態只算一次(回傳複本)。"""
        states = self._loop.get("states", {})
        return dict(self._memo("loopCounts", (self._loop_rev, id(states)), lambda: fixloop.counts(states)))

    loopCounts = Property("QVariantMap", _loop_counts, notify=changed)
    loopExplain = Property("QVariantList", lambda s: s._memo(
        "loopExplain", (s._loop_rev, id(s._loop.get("states", {}))), lambda: fixloop.explain(s._loop_counts())), notify=changed)
    filterView = Property(str, lambda s: s._findings.view(), notify=filterChanged)
    filterPhase = Property(str, lambda s: s._findings.phase(), notify=filterChanged)
    findingsMode = Property(str, lambda s: s._findings_mode, notify=filterChanged)

    @Slot(str)
    def setView(self, view: str) -> None:
        self._findings.set_view(view)
        self._select(0)
        self._view_changed()

    @Slot(str)
    def setPhase(self, phase: str) -> None:
        """點 PDCA 的某一段:只看那一段;再點一次取消。"""
        phase = "" if phase == self._findings.phase() else phase
        self._findings.set_view("" if phase else self._findings.view(), phase)
        self._select(0)
        self._view_changed()

    @Slot(str)
    def setFindingsMode(self, mode: str) -> None:
        self._findings_mode = mode if mode in FINDINGS_MODES else "list"
        self.filterChanged.emit()

    @Slot(str)
    def openFinding(self, fingerprint: str) -> None:
        """回到清單、取消篩選,選到這個問題(從修改進程圖的彈出視窗過來)。"""
        self._findings_mode = "list"
        self._findings.set_view("", "")
        self._select(max(self._findings.index_of(fingerprint), 0))
        self._view_changed()

    @Slot(str)
    def selectFindingByFingerprint(self, fingerprint: str) -> None:
        index = self._findings.index_of(fingerprint)
        if index >= 0:
            self.selectFinding(index)

    def _orbit(self) -> list[dict]:
        return self._orbit_data()["dots"]

    def _orbit_data(self) -> dict:
        if self._findings_mode != "orbit" or self._page != "findings":
            return {"dots": [], "hidden": 0}                     # 沒在看狀態圖時不用算
        return self._memo("orbit", (self._loop_rev, self._findings.revision()), self._compute_orbit)

    def _compute_orbit(self) -> dict:
        rows = self._findings.rows()
        if self._findings.view() != "reference":
            rows = [r for r in rows if not r["reference"]]
        # 問題上萬個時,光點擠成一片也看不出什麼,畫與搬資料卻要好幾秒:只畫最要緊的 ORBIT_LIMIT 個
        # (還沒解決的排前面,越嚴重越前面),其餘的數量告訴畫面
        hidden = max(0, len(rows) - self.ORBIT_LIMIT)
        if hidden:
            rows = sorted(rows, key=lambda r: (r["phase"] == "act", fixloop.SEVERITY_RANK.get(r["severity"], 3)))[:self.ORBIT_LIMIT]
        states = {r["fingerprint"]: {"phase": r["phase"], "resolution": r["resolution"], "round": r["round"]} for r in rows}
        return {"dots": fixloop.orbit(rows, states), "hidden": hidden}

    loopDots = Property("QVariantList", _orbit, notify=filterChanged)
    loopDotsHidden = Property(int, lambda s: s._orbit_data()["hidden"], notify=filterChanged)   # 狀態圖沒畫出來的問題數

    def _selected_thread(self) -> list[dict]:
        fingerprint = self._selected.get("fingerprint") if self._selected else None
        return self._thread_view(fingerprint) if fingerprint else []

    # 代理回答的欄位名稱(R7-1:英文介面用英文)
    THREAD_FIELDS = {False: (("cause", "根本原因"), ("change", "怎麼改"), ("changes", "修改的檔案"), ("tests", "測試"),
                             ("response", "對上一輪的回應"), ("risks", "還有的風險")),
                     True: (("cause", "Root cause"), ("change", "Fix approach"), ("changes", "Files changed"), ("tests", "Tests"),
                            ("response", "Response to the last round"), ("risks", "Remaining risks"))}

    @staticmethod
    def _agent_thread_text(e: dict, english: bool) -> str:
        """代理的一次回答:結論用工具自己的標籤(跟著介面語言);代理寫的理由、改法照原文(R7-1)。"""
        from codereview.reports import fixpack_en

        data = e.get("data") or {}
        text = e.get("text", "")
        kind = e.get("kind", "")
        said = (fixpack_en.STATUSES if english else fixreport.STATUSES).get(kind) or data.get("claimedLabel") or kind
        parts = [f"Conclusion: {said}" if english else f"結論「{said}」"]
        sep = ": " if english else ":"
        parts += [f"{name}{sep}{data[key]}" for key, name in Backend.THREAD_FIELDS[english] if data.get(key)]
        if text:
            parts.append(("Reason: " if english else "理由:") + text)
        if data.get("gaps"):
            from codereview.desktop.sentences import _label

            parts.append(("Not enough evidence: " + ", ".join(_label(g, "FIXREPORT_PARTS") for g in data["gaps"])) if english
                         else "證據不足:" + "、".join(data["gaps"]))
        return "\n".join(parts)

    def _thread_view(self, fingerprint: str) -> list[dict]:
        """一個問題的修改紀錄,整理成畫面上的時間軸。"""
        if not fingerprint or not self._project_path:
            return []
        from codereview.desktop.sentences import fix_history_text

        language = self._lang()
        english = language == "en"
        out = []
        for e in self._loop_threads().get(fingerprint, []):
            data = e.get("data") or {}
            text = e.get("text", "")
            diff = ""
            if e["role"] == "agent":
                text = Backend._agent_thread_text(e, english)
                diff = data.get("diff", "")
            elif e["role"] == "task" and data.get("batch"):
                text = (f"Round {e.get('round', 1)} assigned, batch {data['batch']}, task {data.get('task', '')}" if english
                        else self._in_language(f"第 {e.get('round', 1)} 輪派工,批次 {data['batch']},任務 {data.get('task', '')}"))
            elif e["role"] != "followup":
                # 工具寫的句子(決定、重新檢測、AI 答覆、派工、確認、擱置)照介面語言的樣板,
                # 句子裡接著的上一輪回覆也一起換(第 37 代);翻不到的再查進度圖的 LOOP 表;使用者寫的延伸指示照原文
                translated = fix_history_text(text, language)
                if translated == text:
                    from codereview.desktop.sentences import loop_text

                    translated = loop_text(text, language)
                text = translated
            out.append({"role": e["role"], "roleLabel": fixloop.ROLE_LABELS.get(e["role"], e["role"]), "kind": e.get("kind", ""),
                        "round": e.get("round", 1), "text": text, "diff": diff, "at": local_time(e.get("at", ""))})
        return out

    selectedThread = Property("QVariantList", _selected_thread, notify=selectionChanged)

    # ---------- 修改進程圖、問題的彈出說明、報表 ----------
    def _progress(self) -> dict:
        if not self._project_path:
            return {"rounds": [], "groups": [], "issues": 0, "solved": 0}
        return self._memo("progress", (self._project_path, self._loop_rev, self._batch_rev), self._compute_progress)

    def _compute_progress(self) -> dict:
        rows = {d["fingerprint"]: d for d in self._rows}
        data = fixloop.progress(self._loop_threads(), self._loop.get("states", {}), rows,
                                self._store.fix_batches(self._project_path), insights.CATEGORY_LABELS)
        for r in data["rounds"]:
            r["dateText"] = local_time(r["date"]) if r["date"] else ""
        return data

    def _progress_shown(self) -> dict:
        """進程圖顯示的內容:跟著上面的篩選(狀態、嚴重度、來源、關鍵字、五格)。每一輪的統計不受篩選影響。"""
        full = self._progress()
        if not full.get("groups"):
            return full
        return self._memo("progressShown", (self._loop_rev, self._batch_rev, self._findings.revision(),
                                            tuple(self._progress_filter.values())), lambda: self._filter_progress(full))

    def _filter_progress(self, full: dict) -> dict:
        shown = {r["fingerprint"] for r in self._findings.rows()}
        chosen = self._progress_filter
        numbers = [r["round"] for r in full["rounds"]]
        groups = []
        for g in full["groups"]:
            if chosen["category"] and g["category"] != chosen["category"]:
                continue
            issues = [i for i in g["issues"] if i["fingerprint"] in shown
                      and fixloop.progress_match(i["cells"], numbers, chosen["round"], chosen["result"])]
            if issues:
                groups.append({**g, "issues": issues, "solved": sum(1 for i in issues if i["phase"] == "act")})
        return {**full, "groups": groups, "shown": sum(len(g["issues"]) for g in groups)}

    def _progress_ui(self) -> dict:
        """進程圖畫面上的字跟著介面語言(R3-1):分類、問題標題(跟清單一樣用 finding_title)、現在的狀態。
        繁體中文原樣;換一份資料或換語言才重算(問題上千個時每次讀屬性都翻一次會卡)。"""
        shown = self._progress_shown()
        language = self._lang()
        if language == "zh_TW" or not shown.get("groups"):
            return shown
        hit = self._memo("progressUi", (self._ui_lang(), id(shown)), lambda: (shown, self._progress_translated(shown, language)))
        return hit[1]

    def _ui_label(self, text: str) -> str:
        """固定的短標籤(分類、修改狀態):先照介面的翻譯檔;翻譯檔沒有(或還沒裝上)而後端用英文時,
        用 backend_en.json 的英文,不留中文。"""
        if not text or not isinstance(text, str):
            return text
        if self._ui_lang() == "en":
            from codereview.desktop.i18n import english_label

            # 英文介面:後端標籤的英文(backend_en.json)優先;介面翻譯檔裡同一個字可能是篩選用的複數(誤報 → False positives)
            out = english_label(text)
            if out != text:
                return out
        out = self._ui_text(text)
        if out == text and self._lang() == "en":
            from codereview.desktop.i18n import english_label
            from codereview.desktop.sentences import loop_text

            out = loop_text(text, "en")                 # 組出來的狀態(「需要延伸(3 輪沒解決)」)
            if out == text:
                out = english_label(text)
        return out

    def _progress_translated(self, data: dict, language: str) -> dict:
        from codereview.desktop.sentences import finding_title

        groups = [{**g, "label": self._ui_label(g["label"]),
                   "issues": [{**i, "title": finding_title(i.get("title", ""), language), "now": self._ui_label(i.get("now", ""))}
                              for i in g["issues"]]} for g in data["groups"]]
        return {**data, "groups": groups}

    progressChart = Property("QVariantMap", _progress_ui, notify=filterChanged)

    # 只給進程圖用的篩選(和上面整頁的篩選分開):第幾輪、那一輪的結果、分類
    @Slot(int, str, str)
    def setProgressFilter(self, round_no: int, result: str, category: str) -> None:
        chosen = {"round": max(0, int(round_no)), "result": result if result in fixloop.PROGRESS_RESULTS else "",
                  "category": category}
        if chosen != self._progress_filter:
            self._progress_filter = chosen
            self.filterChanged.emit()

    def _progress_options(self) -> dict:
        full = self._progress()
        return {"rounds": [{"value": 0, "text": "所有輪次"}] + [{"value": r["round"], "text": f"第 {r['round']} 輪"} for r in full["rounds"]],
                "categories": [{"value": "", "text": "所有分類"}]
                + [{"value": g["category"], "text": f"{g['label']}({len(g['issues'])})"} for g in full["groups"]],
                "results": [{"key": key, "label": label} for key, label in fixloop.PROGRESS_RESULTS.items()],
                "round": self._progress_filter["round"], "result": self._progress_filter["result"],
                "category": self._progress_filter["category"],
                "active": any(self._progress_filter.values())}

    def _progress_options_ui(self) -> dict:
        """進程圖篩選選單的字跟著介面語言(R3-1)。English 與沒有後端翻譯的介面語言用英文;简体中文整句轉換。"""
        options = self._progress_options()
        language = self._lang()
        if language == "zh_TW":
            return options
        if language != "en":
            return {**options, "rounds": self._ui_fields(options["rounds"], ("text",)),
                    "categories": self._ui_fields(options["categories"], ("text",)),
                    "results": self._ui_fields(options["results"], ("label",))}
        from codereview.reports import fixpack_en

        groups = self._progress().get("groups", [])
        return {**options,
                "rounds": [{**options["rounds"][0], "text": self._ui_label(options["rounds"][0]["text"])}]
                + [{"value": r["value"], "text": f"Round {r['value']}"} for r in options["rounds"][1:]],
                "categories": [{**options["categories"][0], "text": self._ui_label(options["categories"][0]["text"])}]
                + [{"value": g["category"], "text": f"{self._ui_label(g['label'])} ({len(g['issues'])})"} for g in groups],
                "results": [{"key": r["key"], "label": fixpack_en.PROGRESS_RESULTS.get(r["key"], r["label"])} for r in options["results"]]}

    progressFilter = Property("QVariantMap", _progress_options_ui, notify=filterChanged)

    @Slot(str, result="QVariantMap")
    def issueCard(self, fingerprint: str) -> dict:
        """點修改進程圖上的一個問題:它大概是怎樣、現在的狀態、每一輪的過程。"""
        row = next((r for r in self._findings.all_rows() if r["fingerprint"] == fingerprint), None)
        if row is None:
            return {}
        card = {"fingerprint": fingerprint, "title": row["title"], "severity": row["severity"], "severityLabel": row["severityLabel"],
                "categoryLabel": row["categoryLabel"], "location": row["location"], "symbol": row["symbol"],
                "ruleId": row["ruleId"], "sourceLabel": row["sourceLabel"], "message": row["message"], "risk": row["risk"],
                "suggestion": row["suggestion"], "snippet": row["snippet"], "phase": row["phase"], "followup": row["followup"],
                "now": (row["resolutionLabel"] or "已解決") if row["phase"] == "act" else (row["waiting"] or row["phaseLabel"]),
                "round": row["round"], "gone": row["gone"], "reply": row["reply"], "instruction": row["instruction"],
                "thread": self._thread_view(fingerprint)}
        language = self._lang()
        if language == "zh_TW":
            return card
        # 跟清單、詳細內容一樣:標題用 finding_title,說明用 finding_text,標籤與狀態用介面的翻譯(R3-1)
        from codereview.desktop.sentences import finding_text, finding_title

        card = {**card, **{key: self._ui_label(card[key]) for key in ("categoryLabel", "sourceLabel", "now")}}
        card["title"] = finding_title(card["title"], language)
        for key in ("message", "risk", "suggestion"):
            card[key] = finding_text(card[key], language)
        return card

    def loop_report_text(self, kind: str) -> str:
        """修改流程的報表跟著介面語言(第 37 代):英文整份英文,简体中文轉換,繁體中文和以前一字不差。"""
        counts = self._loop_counts()
        states = self._loop.get("states", {})
        lang = self._pack_lang()
        if kind == "progress":
            text = fixreports.progress_report(self._progress(), counts, self.projectName, lang=lang)
        elif kind == "open":
            text = fixreports.open_report(self._rows, states, counts, self.projectName, lang=lang)
        elif kind == "marks":
            text = fixreports.marks_register(self._rows, self._store.mark_details(self._project_path), counts,
                                             self.projectName, lang=lang)
        elif kind == "trace":
            text = fixreports.trace_report(self._progress(), self._loop_threads(), counts, self.projectName, local_time,
                                           lang=lang)
        elif kind == "csv":
            text = fixreports.tracking_csv(self._progress(), counts, lang=lang)
        else:
            return ""
        return self._loop_text(text)

    @Slot(str)
    def exportLoopReport(self, kind: str) -> None:
        """匯出修改流程的報表:進度總表、未解決清單、標記清冊、追蹤全紀錄(.md),或追蹤總表(.csv)。"""
        name = fixreports.KINDS.get(kind)
        if not name or not self._project_path:
            return
        suffix = "csv" if kind == "csv" else "md"
        from codereview.desktop.i18n import english_label

        target = self._ask_target(self._dialog("匯出{}", self._dialog(name)), suffix,
                                  "CSV (*.csv)" if kind == "csv" else "Markdown (*.md)",
                                  self._file_label(name, english_label(name).replace(" ", "_")))
        if not target:
            return
        if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
            return
        try:
            Path(target).write_text(self.loop_report_text(kind), encoding="utf-8")
        except OSError as exc:                    # 檔案被別的程式鎖住、資料夾唯讀、磁碟滿了
            self._say(f"存不了 {Path(target).name}({type(exc).__name__}):檔案可能正在別的程式裡開著,"
                      "或資料夾不能寫入。請關掉那個檔案,或換一個位置再匯出一次。")
            return
        self._audit("export", self._project_path, kind=name, file=target)
        self._say(f"已匯出{name}:{Path(target).name}")

    # ---------- 費用:這個專案用了多少 token、花了多少錢、下一次預計多少 ----------
    def _usage(self) -> dict:
        if not self._project_path:
            return {"scans": [], "byMode": [], "forecast": [], "tokens": 0, "cost": 0.0}
        key = (self._project_path, self._store.scan_count(), self._timing_rev, self._batch_rev, self._loop_rev,
               id(self._preview.get("hashes")), self._settings.values.get("provider"), self._settings.cost_cap)
        return self._background("usage", key, self._compute_usage,
                                {"scans": [], "byMode": [], "forecast": [], "tokens": 0, "cost": 0.0})

    def _compute_usage(self) -> dict:
        history = self._timing_rows()
        mine = [row for row in history if row.get("root") == self._project_key()]
        plans = {mode: self._timing_plan(mode) for mode in AI_MODES} if (self._preview["files"] or self._files) else {}
        resolved = self._loop_counts().get("act", 0)
        return control.usage(mine, history, self._store.fix_batches(self._project_path),
                             {mode: MODE_LABELS[mode] + "檢測" for mode in MODES}, plans, float(self._settings.cost_cap or 0.0), resolved)

    def _usage_view(self) -> dict:
        data = self._usage()
        if self._lang() == "zh_TW" or not isinstance(data, dict):
            return data
        return {**data, "forecast": self._ui_fields(data.get("forecast", []), ("label", "reason", "modeLabel")),
                "byMode": self._ui_fields(data.get("byMode", []), ("label", "modeLabel")),
                "scans": self._ui_fields(data.get("scans", []), ("modeLabel",))}

    usage = Property("QVariantMap", _usage_view, notify=backgroundChanged)

    # ---------- 專案管制表:所有專案的統計 ----------
    def _control(self) -> dict:
        if self._page != "control":
            return self._cache.get("control", ((), {"rows": [], "totals": {}, "generatedAt": ""}))[1]
        key = (self._store.scan_count(), self._timing_rev, self._loop_rev, self._batch_rev, self._audit_rev, len(self._project_rows()))
        # 開專案時已經讀過每一次檢測的耗時紀錄:還是最新的就直接用,不必在背景再解析一次整個資料庫
        timing = self._cache.get("timingRows")
        history = timing[1] if timing is not None and timing[0] == key[:2] else None
        return self._background("control", key, lambda: control.table(
            self._store, {mode: MODE_LABELS[mode] + "檢測" for mode in MODES}, AUDIT_ACTIONS, history),
            {"rows": [], "totals": {}, "generatedAt": ""})

    controlTable = Property("QVariantMap", _control, notify=backgroundChanged)

    @Slot()
    def showControl(self) -> None:
        self._page = "control"
        self.changed.emit()

    # ---------------- 知識庫:檢測方法(規則檢查與 AI 審查)----------------
    def _knowledge(self) -> dict:
        from codereview import knowledge

        path = knowledge.user_path()
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            stamp = 0
        # 同一個時間刻度裡連改兩次時修改時間不會變:自己存的另外記一個版本號(第 6 代:量測時抓到的不穩定)
        stamp = (stamp, getattr(self, "_knowledge_rev", 0), self._lang())
        return self._memo("knowledge", stamp, lambda: self._build_knowledge(path))

    def _build_knowledge(self, path) -> dict:
        from codereview import knowledge
        from codereview.desktop.sentences import knowledge_entry

        items = knowledge.entries(catalog.CATALOG, path, {k: v + "檢測" for k, v in MODE_LABELS.items()})
        language = self._lang()
        items = [knowledge_entry(entry, language) for entry in items]       # 英文介面:名稱、分類、狀態(knowledge_en.py)
        groups: dict[str, int] = {}
        for entry in items:
            groups[entry["group"]] = groups.get(entry["group"], 0) + 1
        problem = knowledge.user_file_problem(path)
        if problem:
            problem += f"。這次只顯示內建的;請修正或刪掉這個檔案({path})再打開這一頁。"
        return {"entries": items, "summary": knowledge.summary(items), "version": knowledge.version(path),
                "groups": [{"name": name, "count": count} for name, count in groups.items()], "problem": problem}

    knowledgeBase = Property("QVariantMap", _knowledge, notify=changed)

    @Slot()
    def showKnowledge(self) -> None:
        self._page = "knowledge"
        self.changed.emit()

    def _tutorial_worksheet(self) -> str:
        """教學頁「AI 代理照工作單修改」那一步顯示的工作單開頭(tools/make_tutorial_shots.py 用樣本真的匯出的)。
        有繁中、简中、英文三份,其他語言用英文的。"""
        from codereview.desktop.app import UI_DIR

        lang = self._ui_lang()
        folder = UI_DIR / "CodeReviewContent" / "images" / "tutorial"
        for code in (lang if lang in ("zh_TW", "zh_CN", "en") else "en", "en"):
            path = folder / code / "worksheet.md"
            if path.is_file():
                return path.read_text(encoding="utf-8", errors="replace")
        return ""

    tutorialWorksheet = Property(str, _tutorial_worksheet, notify=changed)

    def _tutorial_areas(self) -> dict:
        """教學每一步的標註框(tools/make_tutorial_shots.py 拍截圖時從元件的實際位置算的),和截圖同一種語言。"""
        import json

        from codereview.desktop.app import UI_DIR

        lang = self._ui_lang()
        path = UI_DIR / "CodeReviewContent" / "images" / "tutorial" / (lang if lang in ("zh_TW", "zh_CN", "en") else "en") / "areas.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {k: v for k, v in data.items() if isinstance(v, list) and len(v) == 4} if isinstance(data, dict) else {}

    tutorialAreas = Property("QVariantMap", _tutorial_areas, notify=changed)

    @Slot()
    def showTutorial(self) -> None:
        """教學頁:一步一步教怎麼用(不用先打開專案)。"""
        self._page = "tutorial"
        self.changed.emit()

    @Slot(str, str, str, str, result=str)
    def addKnowledgeMethod(self, title: str, what: str, how: str, skip: str) -> str:
        """新增一個自己的 AI 檢測方法。先放在「候選」;在知識庫按「納入檢測」之後,下一次 AI 審查才會用它。回傳錯誤訊息,成功是空字串。"""
        from codereview import knowledge

        if len(title.strip()) < 4 or len(what.strip()) < 10 or len(how.strip()) < 10:
            return "名稱至少 4 個字;「找什麼」與「怎麼判斷」各至少 10 個字,AI 才知道要怎麼檢查。"
        path = knowledge.user_path()
        methods = knowledge.user_methods(path)
        entry = knowledge.new_user_method(methods, {"title": title, "what": what, "how": how, "skip": skip})
        try:
            knowledge.save_user_methods(path, methods + [entry])
            self._knowledge_rev = getattr(self, "_knowledge_rev", 0) + 1
        except OSError as exc:
            return self._knowledge_save_failed(path, exc)
        except ValueError as exc:                    # 原本的檔案壞了:不存,免得把使用者原本的方法蓋掉
            return str(exc)
        self._audit("knowledge_add", "", id=entry["id"], title=entry["title"])
        self._say(f"已新增 {entry['id']}(候選)。看過沒問題再按「納入檢測」。")
        self.changed.emit()
        return ""

    @staticmethod
    def _knowledge_save_failed(path, exc: OSError) -> str:
        return (f"存不進去 {Path(path).name}({type(exc).__name__}):請確認這個檔案沒有被其他程式開著或設成唯讀"
                f"({path}),再試一次。")

    @Slot(str, str)
    def setKnowledgeStatus(self, method_id: str, status: str) -> None:
        """自己新增的檢測方法:納入(adopted)、停用(disabled)、退回候選(candidate)、刪除(delete)。內建的不能改。"""
        from codereview import knowledge

        path = knowledge.user_path()
        methods = knowledge.user_methods(path)
        target = next((m for m in methods if m["id"] == method_id), None)
        if target is None or status not in ("adopted", "disabled", "candidate", "delete"):
            return
        if status == "delete":
            methods = [m for m in methods if m["id"] != method_id]
        else:
            target["status"] = status
        try:
            knowledge.save_user_methods(path, methods)
            self._knowledge_rev = getattr(self, "_knowledge_rev", 0) + 1
        except OSError as exc:
            self._say(self._knowledge_save_failed(path, exc))
            return
        except ValueError as exc:                    # 原本的檔案壞了:不存,免得把使用者原本的方法蓋掉
            self._say(str(exc))
            return
        self._audit("knowledge_status", "", id=method_id, status=status)
        self._say({"adopted": "已納入。下一次 AI 審查會用這個方法;因為檢測方法變了,所有檔案會重新審查一次。",
                   "disabled": "已停用,之後的 AI 審查不會用它。", "candidate": "已退回候選。", "delete": "已刪除。"}[status])
        self.changed.emit()

    @Slot()
    def exportControlTable(self) -> None:
        """把專案管制表存成 CSV(可以用 Excel 開)。"""
        from PySide6.QtWidgets import QFileDialog

        name = self._file_label(f"Argus_專案管制表_{self._stamp()}", f"Argus_project_control_table_{self._stamp()}")
        default = str(Path.home() / "Documents" / f"{name}.csv")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("匯出專案管制表"), default, "CSV (*.csv)")
        if target:
            data = control.table(self._store, {mode: MODE_LABELS[mode] + "檢測" for mode in MODES}, AUDIT_ACTIONS)
            try:
                Path(target).write_text(control.table_csv(data), encoding="utf-8")
            except OSError as exc:            # 最常見:同名的檔案正在 Excel 裡開著
                self._say(f"存不了 {Path(target).name}({type(exc).__name__}):檔案可能正在 Excel 裡開著。"
                          "請關掉那個檔案,或換一個檔名再匯出一次。")
                return
            self._audit("export", "", kind="專案管制表", file=target)
            self._say(f"已匯出專案管制表:{Path(target).name}")

    # ---------- 側邊欄:展開或收成只有圖示 ----------
    sidebarCollapsed = Property(bool, lambda s: s._sidebar_collapsed, notify=sidebarChanged)

    @Slot(bool)
    def setSidebarCollapsed(self, collapsed: bool) -> None:
        if collapsed != self._sidebar_collapsed:
            self._sidebar_collapsed = bool(collapsed)
            self.sidebarChanged.emit()
            # 寫設定檔要碰硬碟,等收放的動畫跑完再寫,動畫的第一格才不會頓一下
            QTimer.singleShot(700, self._remember_sidebar)

    def _remember_sidebar(self) -> None:
        try:
            self._settings.update(sidebar_collapsed="1" if self._sidebar_collapsed else "0")
        except OSError:
            pass                                        # 記不住也不影響使用

    def _batches(self) -> list[dict]:
        if not self._project_path:
            return []
        return self._memo("batches", (self._project_path, self._loop_rev, self._batch_rev), self._compute_batches)

    def _compute_batches(self) -> list[dict]:
        """修改批次(新的在前):每一批派了幾個、回報確認的結果、重新檢測的結果、到現在解決了幾個。"""
        threads = self._loop_threads()
        states = self._loop.get("states", {})
        members: dict[str, set[str]] = {}
        for fp, thread in threads.items():
            for e in thread:
                if e["role"] == "task" and (e.get("data") or {}).get("batch"):
                    members.setdefault(e["data"]["batch"], set()).add(fp)
        out = []
        for b in reversed(self._store.fix_batches(self._project_path)):
            fps = members.get(b["batch"], set())
            summary = b.get("summary", {})
            out.append({"batch": b["batch"], "round": b["round"], "tasks": b["tasks"], "worksheet": b["worksheet"],
                        "exportedAt": local_time(b["exported_at"]), "importedAt": local_time(b["imported_at"]) if b["imported_at"] else "",
                        "reportFile": b["report_file"], "results": summary.get("results", {}), "rescan": summary.get("rescan", {}),
                        "ack": summary.get("ack", ""), "agent": summary.get("agent", ""),
                        "solved": sum(1 for fp in fps if states.get(fp, {}).get("phase") == "act"),
                        "followup": sum(1 for fp in fps if states.get(fp, {}).get("followup"))})
        return out

    fixBatches = Property("QVariantList", _batches, notify=changed)
    batchFilter = Property(str, lambda s: s._batch_filter, notify=filterChanged)

    @Slot(str)
    def showBatch(self, batch: str) -> None:
        """只看某一個修改批次的問題(包含已經解決的)。"""
        fps = {fp for fp, thread in self._loop_threads().items()
               if any(e["role"] == "task" and (e.get("data") or {}).get("batch") == batch for e in thread)}
        self._batch_filter = batch
        self._findings.set_only(fps)
        self._findings.set_view("", "")
        self._select(0)
        self._page = "findings"
        self.changed.emit()

    @Slot()
    def clearBatchFilter(self) -> None:
        self._batch_filter = ""
        self._findings.set_only(None)
        self._select(0)
        self._view_changed()

    def batch_report_text(self, batch: str) -> str:
        info = next((b for b in self._store.fix_batches(self._project_path) if b["batch"] == batch), None)
        if info is None:
            return ""
        rows = {d["fingerprint"]: d for d in self._rows}
        lang = self._pack_lang()
        return self._loop_text(fixloop.batch_report(info, self._loop_threads(), self._loop.get("states", {}), rows,
                                                    self.projectName, lang=lang))

    def _loop_text(self, text: str) -> str:
        """修改流程的報表:英文另外產生(fixreports_en);简体中文介面把繁體的報表整份轉換(第 37 代)。"""
        if self._lang() != "zh_CN":
            return text
        from codereview.desktop import sentences

        return sentences.translate(text, "zh_CN")

    @Slot(str)
    def exportBatchReport(self, batch: str) -> None:
        """匯出一個修改批次的「修改結果報告」(.md):每個問題怎麼改、改得怎樣、現在的狀態。"""
        text = self.batch_report_text(batch)
        if not text:
            return
        target = self._ask_target("匯出修改結果報告", "md", "Markdown (*.md)",
                                  self._file_label(f"修改結果報告_{batch}", f"fix_result_report_{batch}"))
        if target:
            if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
                self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
                return
            try:
                Path(target).write_text(text, encoding="utf-8")
            except OSError as exc:
                self._say(f"存不了 {Path(target).name}({type(exc).__name__}):檔案可能正在別的程式裡開著,"
                          "或資料夾不能寫入。請關掉那個檔案,或換一個位置再匯出一次。")
                return
            self._audit("export", self._project_path, kind="修改結果報告", file=target, batch=batch)
            self._say(f"已匯出修改結果報告:{Path(target).name}")

    def _export_snapshot(self) -> dict:
        """匯出要的畫面資料(第 38 代):在畫面的執行緒上先拿好(只複製清單,幾毫秒),背景執行緒只讀這一份,
        不會讀到做到一半被畫面改掉的清單。沒給 snapshot 的同步做法也用同一份,所以兩種做法的結果一樣。"""
        by_owner = self._by_owner()
        return {"rows": list(self._rows), "all": list(self._findings._all), "visible": self._findings.rows(),
                "states": self._loop.get("states", {}), "limit": self._batch_limit(), "byOwner": by_owner,
                "owners": self._owners() if by_owner else {}, "authors": self._extra("authors", {}) if by_owner else {}}

    def _plan_rows(self, snapshot: dict | None = None) -> list[dict]:
        """目前篩選條件下要匯出的問題。僅供參考的不匯出;使用者確認要處理的(confirm)當成確認的問題。"""
        if snapshot is None:
            shown = {row["fingerprint"] for row in self._findings.rows()}
            states, rows = self._loop.get("states", {}), self._rows
        else:
            shown = {row["fingerprint"] for row in snapshot["visible"]}
            states, rows = snapshot["states"], snapshot["rows"]
        out = []
        for d in rows:
            if d["fingerprint"] not in shown:
                continue
            if states.get(d["fingerprint"], {}).get("parked"):
                continue                                         # 擱置的不匯出
            promoted = not d.get("verified", True) and not states.get(d["fingerprint"], {}).get("reference")
            out.append({**d, "verified": True} if promoted else d)
        return out

    @Slot(str)
    def confirmFinding(self, fingerprint: str) -> None:
        """一個「僅供參考」的推測,使用者確認真的要處理:列入待處理,之後可以匯出給代理。"""
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), None)
        if row is None or not self._project_path:
            return
        round_no = max(1, fixloop.current_round(self._store.fix_entries(self._project_path)))
        self._store.add_fix_entries(self._project_path, [{"fingerprint": fingerprint, "round": round_no, "role": "confirm",
                                                          "kind": "user", "text": "使用者確認這個推測要處理,列入待處理。",
                                                          "scan_id": int(self._scan.get("id", 0) or 0)}])
        self._audit("fix_confirm", self._project_path, fingerprint=fingerprint, rule=row.get("rule_id", ""),
                    location=f"{row.get('file_path', '')}:{row.get('line_start', '')}")
        self._say("已列入待處理,下一次匯出修改包會包含它。")
        self._refresh_loop()

    def _next_round(self) -> int:
        return fixloop.current_round(self._store.fix_entries(self._project_path)) + 1 if self._project_path else 1

    def _followups(self, rows: list[dict]) -> dict[str, str]:
        """{指紋: 這一輪的要求}:使用者寫的延伸指示;沒寫的話用上一輪的確認結果或 AI 的答覆。"""
        states = self._loop.get("states", {})
        out = {}
        for d in rows:
            state = states.get(d["fingerprint"], {})
            text = state.get("instruction") or (state.get("reply") if state.get("followup") else "")
            if text:
                out[d["fingerprint"]] = text
        return out

    def report_name(self, batch: str, lang: str | None = None) -> str:
        """工作單指定代理交回的回報檔名:專案_回報_批次編號.md(批次編號裡有輪次與時間)。
        英文的修改包(第 36 代)是 專案_report_批次編號.md(檔名其餘部分是 ASCII)。"""
        if not batch:
            return ""
        word = "report" if (lang or self._pack_lang()) == "en" else "回報"
        return f"{self.projectName}_{word}_{batch}.md"

    TEMPLATE_SUFFIX = {"zh_TW": "_回報範本.md", "en": "_report-template.md"}

    def _template_path(self, target_path: Path, lang: str | None = None) -> Path:
        """工作單旁邊的回報範本:工作單檔名加上「_回報範本」(英文是 _report-template)。"""
        return target_path.with_name(target_path.stem + self.TEMPLATE_SUFFIX[lang or self._pack_lang()])

    def _written_template(self, target_path: Path) -> Path:
        """已經寫好的回報範本(匯出到一半換了介面語言也找得到):先找目前語言的,再找另一種。"""
        for lang in (self._pack_lang(), "zh_TW", "en"):
            candidate = self._template_path(target_path, lang)
            if candidate.is_file():
                return candidate
        return self._template_path(target_path)

    def _attempts(self, rows: list[dict]) -> dict[str, int]:
        states = self._loop.get("states", {})
        return {d["fingerprint"]: int(states.get(d["fingerprint"], {}).get("attempts", 0)) for d in rows}

    def fix_plan_text(self, round_no: int | None = None, rows: list[dict] | None = None, batch: str = "",
                      index: dict | None = None) -> str:
        """目前篩選條件下所有待處理問題的修改工作單(批次編號、每個任務的編號與指紋、這一輪的要求、前幾輪的紀錄、回報格式)。
        index:一次匯出好幾批時共用的索引(_fix_index;每一批都重建一次,三萬多個問題要好幾秒)。"""
        rows = self._plan_rows() if rows is None else rows
        index = self._fix_index() if index is None else index
        lang = self._pack_lang()
        text = fixreport.worksheet(rows, {d["fingerprint"]: self._fix_context(d, index, lang) for d in rows}, self.projectName,
                                   int(self._scan.get("id", 0) or 0), round_no or self._next_round(), self._loop_threads(),
                                   batch=batch, followups=self._followups(rows), attempts=self._attempts(rows),
                                   report_name=self.report_name(batch, lang), lang=lang)
        if batch:                                   # 第 16 代的突變,第 25 代轉正:建議的分支與提交訊息
            text += fixreport.git_section(batch, rows, round_no or self._next_round(), lang)
        return text

    def fix_report_template(self, round_no: int | None = None, rows: list[dict] | None = None, batch: str = "") -> str:
        rows = self._plan_rows() if rows is None else rows
        lang = self._pack_lang()
        return fixreport.report_template(rows, self.projectName, int(self._scan.get("id", 0) or 0),
                                         round_no or self._next_round(), batch=batch, history=self._loop_threads(),
                                         attempts=self._attempts(rows), report_name=self.report_name(batch, lang),
                                         lang=lang)

    def _plan_job(self, target: str, rows: list[dict], round_no: int | None = None, index: dict | None = None) -> tuple:
        """修改包要寫的東西(只讀資料,可以在背景做):(round, scan_id, batch, 工作單, 範本)。
        round_no:一次匯出好幾批時(第 14 代)每一批都是同一輪;沒給就是下一輪。"""
        round_no = round_no or self._next_round()
        scan_id = int(self._scan.get("id", 0) or 0)
        batch = fixreport.batch_id(round_no, self._project_path, scan_id)
        return (round_no, scan_id, batch, self.fix_plan_text(round_no, rows, batch, index),
                self.fix_report_template(round_no, rows, batch))

    def _write_plan_files(self, target: str, prepared: tuple) -> None:
        target_path = Path(target)
        target_path.write_text(prepared[3], encoding="utf-8")
        self._template_path(target_path).write_text(prepared[4], encoding="utf-8")

    def _record_plan(self, project: str, target_path: Path, rows: list[dict], prepared: tuple) -> Path:
        """檔案寫好之後記下批次與派工(資料庫;背景匯出時在背景執行緒做)。回傳範本的路徑。"""
        round_no, scan_id, batch = prepared[0], prepared[1], prepared[2]
        template = self._written_template(target_path)
        todo = fixreport._todo(rows)
        self._store.add_fix_batch(project, batch, round_no, scan_id, len(todo), target_path.name)
        self._store.update_fix_batch(project, batch,
                                     worksheetSha=hashlib.sha256(target_path.read_bytes()).hexdigest(),
                                     templateSha=hashlib.sha256(template.read_bytes()).hexdigest())
        self._store.add_fix_entries(project, fixloop.task_entries(todo, round_no, scan_id, batch))
        return template

    def write_fix_plan(self, target: str, rows: list[dict] | None = None, prepared: tuple | None = None,
                       round_no: int | None = None) -> str:
        """寫出修改包:工作單,旁邊再寫一份回報範本(檔名加上「_回報範本」)。記下批次與派工。回傳範本的路徑。
        prepared:已經算好並寫好檔案(_plan_job + _write_plan_files),這裡只記批次與派工。
        畫面上的匯出整段在背景做(_start_plan_job),結果和這裡當場做的一樣。"""
        rows = self._plan_rows() if rows is None else rows
        target_path = Path(target)
        if prepared is None:
            prepared = self._plan_job(target, rows, round_no)
            self._write_plan_files(target, prepared)
        template = self._record_plan(self._project_path, target_path, rows, prepared)
        self._last_batch = prepared[2]
        self._refresh_loop()
        return str(template)

    def _followup_rows(self) -> list[dict]:
        states = self._loop.get("states", {})
        return [d for d in self._rows if states.get(d["fingerprint"], {}).get("followup") and not d.get("mark")]

    @Slot()
    def exportFollowupPlan(self) -> None:
        """只匯出需要延伸的問題(上一輪沒解決、證據不足、重新檢測後還在),作為下一輪的修改包。"""
        rows = self._followup_rows()
        if not rows:
            self._say("目前沒有需要延伸的問題。")
            return
        self._findings_mode = "list"                       # 先在清單列出是哪幾個
        self._findings.set_view("followup", "")
        self._select(0)
        self._view_changed()
        target = self._ask_target(self._dialog("匯出延伸修改包(第 {} 輪,{} 個問題)", self._next_round(), len(rows)),
                                  "md", "Markdown (*.md)",
                                  f"follow-up-fix-plan_round{self._next_round()}" if self._pack_lang() == "en"
                                  else f"延伸修改包_第{self._next_round()}輪")
        if target:
            if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
                self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
                return
            def finish(result):
                self._audit("export", self._project_path, kind="延伸修改包", file=target, batch=self._last_batch, tasks=len(rows))
                self._say(f"已匯出第 {self.loopRound} 輪的延伸修改包({len(rows)} 個問題):{Path(target).name}、"
                          f"{Path(result['template']).name}。")

            self._start_plan_job(f"匯出延伸修改包({len(rows):,} 個問題)", target, lambda _snapshot: (rows, 0, ""), finish,
                                 len(rows))

    @Slot(str, str)
    def setFollowup(self, fingerprint: str, text: str) -> None:
        """寫延伸指示:下一輪的工作單會把它放在這個任務的最上面。"""
        text = text.strip()
        if not fingerprint or not text or not self._project_path:
            return
        round_no = max(1, fixloop.current_round(self._store.fix_entries(self._project_path)))
        self._store.add_fix_entries(self._project_path, [{"fingerprint": fingerprint, "round": round_no, "role": "followup",
                                                          "kind": "user", "text": text[:2000],
                                                          "scan_id": int(self._scan.get("id", 0) or 0)}])
        self._audit("fix_followup", self._project_path, fingerprint=fingerprint, length=len(text))
        self._say("已存延伸指示,下一次匯出時會放進這個任務。")
        self._refresh_loop()

    def _first_pack(self, snapshot: dict) -> tuple[list[dict], int, str]:
        """「匯出修改包」這次交出去的第 1 批、還剩幾個、批次大小不一的說明(只讀 snapshot,可以在背景算)。"""
        exportable = self._exportable(self._plan_rows(snapshot))
        batches = self._plan_batches(exportable, snapshot)
        if len(batches) <= 1:
            return exportable, 0, ""
        later = len(exportable) - len(batches[0])
        return batches[0], later, self._batch_note(batches, snapshot)

    @Slot()
    def exportFixPlan(self) -> None:
        name = (f"fix-plan_round{self._next_round()}" if self._pack_lang() == "en"
                else f"修改包_第{self._next_round()}輪")
        target = self._ask_target("匯出給 AI 代理的修改工作單", "md", "Markdown (*.md)", name)
        if target:
            if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
                self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
                return

            def finish(result):
                rows, later, note = result["rows"], result["later"], result["note"]
                self._audit("export", self._project_path, kind="修改工作單", file=target, batch=self._last_batch,
                            count=len(rows), waiting=later)
                self._say(f"已匯出修改工作單與回報範本:{Path(target).name}、{Path(result['template']).name}。"
                          "請 AI 代理改完後把結果填進回報範本,再從這裡匯入。"
                          + (f"這次是第 1 批({len(rows)} 個問題);還有 {later} 個問題,匯入回報後再匯出下一批。{note}"
                             if later and note else
                             f"這次是第 1 批({len(rows)} 個問題);還有 {later} 個問題,匯入回報後再匯出下一批。" if later else ""))

            self._start_plan_job("匯出修改包", target, self._first_pack, finish, self._batch_limit())

    @Slot()
    def exportAllBatches(self) -> None:
        """全部的批次一次匯出,每一批各一份工作單與回報範本,放在選的資料夾(第 14 代)。
        適合同時交給幾個 AI 代理,或自己排順序;每一批的回報各自匯入。第 38 代起整段在背景做(右下角的進度卡)。"""
        from PySide6.QtWidgets import QFileDialog

        if not self._project_path:
            return
        folder = QFileDialog.getExistingDirectory(None, self._dialog("選一個資料夾存放全部的修改包"), str(self._export_folder()))
        self._remember_folder(folder)
        if folder:
            self.start_all_batches(folder)

    MAX_BATCH_FILES = 200          # 一次最多寫幾批(每批兩個檔案);再多就請使用者把每批調大

    def _all_batches_work(self, folder: str, snapshot: dict, report=None) -> dict:
        """全部批次:分批、每一批寫工作單與範本、記下批次與派工,最後重算修改流程(只讀 snapshot 與資料庫,
        可以在背景執行緒做)。每一批先寫檔、寫成功才記批次與派工:失敗的那一批不會留下記錄,前面寫好的批次是完整的。"""
        rows = self._exportable(self._plan_rows(snapshot))
        if not rows:
            return {"stop": "empty", "written": []}
        batches = self._plan_batches(rows, snapshot)
        if len(batches) > self.MAX_BATCH_FILES:
            return {"stop": "tooMany", "batches": len(batches), "written": []}
        project, round_no, index = snapshot["revs"][0], self._next_round(), self._fix_index()
        written, failed = [], None
        for number, batch_rows in enumerate(batches, 1):
            target = Path(folder) / (
                f"{self.projectName}_fix-plan_round{round_no}_batch{number}-of-{len(batches)}.md" if self._pack_lang() == "en"
                else f"{self.projectName}_修改包_第{round_no}輪_第{number}批_共{len(batches)}批.md")
            try:
                prepared = self._plan_job(str(target), batch_rows, round_no, index)
                self._write_plan_files(str(target), prepared)
            except OSError as exc:
                failed = (number, type(exc).__name__)
                break
            self._record_plan(project, target, batch_rows, prepared)
            written.append((str(target), prepared[2]))
            if report is not None:
                report(number / len(batches))
        return {"written": written, "failed": failed, "batches": len(batches), "count": len(rows),
                "note": self._batch_note(batches, snapshot), "loop": self._loop_after(snapshot["revs"]) if written else None}

    def _all_batches_done(self, folder: str, result: dict) -> list[str]:
        if result.get("stop") == "empty":
            self._say("目前沒有要匯出的問題(篩選之後沒有確認、還沒處理的問題)。")
            return []
        if result.get("stop") == "tooMany":
            self._say(f"會分成 {result['batches']} 批,一次寫太多檔案了(最多 {self.MAX_BATCH_FILES} 批)。請把每批的數量調大,或先篩選要交的範圍。")
            return []
        if result["written"]:
            self._last_batch = result["written"][-1][1]
            self._refresh_loop(result["loop"])
        written = [path for path, _batch in result["written"]]
        if result["failed"]:
            number, name = result["failed"]
            self._say(f"存不了第 {number} 批({name}):檔案可能正在別的程式裡開著,或資料夾不能寫入。"
                      f"前面 {len(written)} 批已經存好;請關掉那個檔案或換一個資料夾,再匯出一次。")
            return written
        batches, count, note = result["batches"], result["count"], result["note"]
        self._audit("export", self._project_path, kind="修改工作單(全部批次)", folder=Path(folder).name,
                    batches=batches, count=count)
        if batches == 1:                            # 英文要用單數(第 37 代)
            self._say(f"已匯出 1 批修改包到 {folder}(共 {count} 個問題,每批各有工作單與回報範本)。每一批的回報各自匯入。")
        elif note:                                  # 批次大小不一:說明原因
            self._say(f"已匯出 {batches} 批修改包到 {folder}(共 {count} 個問題,每批各有工作單與回報範本)。"
                      f"每一批的回報各自匯入。{note}")
        else:
            self._say(f"已匯出 {batches} 批修改包到 {folder}(共 {count} 個問題,每批各有工作單與回報範本)。"
                      "每一批的回報各自匯入。")
        return written

    def _pack_snapshot(self) -> dict:
        return {**self._export_snapshot(), "revs": self._loop_revs()}

    def export_all_batches(self, folder: str) -> list[str]:
        """當場匯出全部批次(測試用);畫面上的按鈕在背景做(start_all_batches),寫出的檔案與紀錄一樣。"""
        if not self._outside_project(folder):
            return []
        return self._all_batches_done(folder, self._all_batches_work(folder, self._pack_snapshot()))

    def start_all_batches(self, folder: str) -> bool:
        if not self._outside_project(folder):
            return False
        snapshot = self._pack_snapshot()
        return self._run_job(f"匯出全部的修改包({len(snapshot['rows']):,} 個問題)",
                             lambda report: self._all_batches_work(folder, snapshot, report),
                             lambda result: self._all_batches_done(folder, result), expected=2 + len(snapshot["rows"]) / 1600)

    def _batch_note(self, batches: list[list[dict]], snapshot: dict | None = None) -> str:
        """批次比「每批最多幾個」少、又不是最後一批時,說明為什麼(第 37 代:使用者看到每批 25 個卻分成 12、12、4)。
        這是分批的規則(batching.plan),不是錯誤:同一個檔案放同一批、最嚴重的問題嚴重度不同的檔案不放同一批(或依負責人分)。"""
        limit = self._batch_limit() if snapshot is None else snapshot["limit"]
        if len(batches) < 2 or all(len(b) >= limit for b in batches[:-1]):
            return ""
        sizes = "/".join(str(len(b)) for b in batches[:12]) + ("/…" if len(batches) > 12 else "")
        if self._by_owner() if snapshot is None else snapshot["byOwner"]:
            return f"每批最多 {limit} 個,這次分成 {sizes} 個:同一批只放同一個負責人的問題,同一個檔案的問題也放在同一批。"
        return f"每批最多 {limit} 個,這次分成 {sizes} 個:同一個檔案的問題放在同一批,最嚴重的問題嚴重度不同的檔案也不放在同一批。"

    BATCH_ALL = 10 ** 9                          # 「全部一次匯出」:一批的上限大到不會分批
    BATCH_CHOICES = (25, 50, 100, 200, 500)       # 畫面上可以選的每批數量(第 14 代;另外可以自己填,或選全部)

    def _batch_setting(self) -> int:
        """專案設定的每批幾個:0 是全部一次匯出;沒設定或壞掉時是預設的 25。"""
        from codereview.reports import batching

        raw = self._project_setting("batch_limit", batching.DEFAULT_LIMIT)
        try:                                          # 設定值壞掉(不是數字)就用預設的 25
            value = int(raw)
        except (TypeError, ValueError):
            return batching.DEFAULT_LIMIT
        return 0 if value == 0 else max(1, value)

    def _batch_limit(self) -> int:
        value = self._batch_setting()
        return self.BATCH_ALL if value == 0 else value

    batchLimit = Property(int, lambda s: s._batch_setting(), notify=changed)

    @Slot(int)
    def setBatchLimit(self, value: int) -> None:
        """修改包每批最多幾個(第 14 代:使用者覺得 25 個太少);0 是全部一次匯出。每個專案各自記住。"""
        if not self._project_path:
            return
        value = max(0, min(int(value), 100_000))
        if value == self._batch_setting():
            return
        self._store.set_project_settings(self._project_path, batch_limit=value)
        self._audit("project_settings", changes=[f"修改包每批:{'全部一次' if value == 0 else value}"])
        total = self._export_batches_now()["total"]
        if value == 0:
            self._say(f"修改包改成一次全部匯出(目前 {total} 個)。數量很多時,AI 代理可能做不完或草草帶過,可以再改回分批。")
        else:
            self._say(f"修改包改成每批最多 {value} 個。")
        self.changed.emit()

    def _export_batches_now(self) -> dict:
        self._cache.pop("exportBatches", None)
        return self._export_batches()

    def _export_batches(self) -> dict:
        """匯出修改包會分成幾批、這次匯出的第 1 批有幾個(第 6 代:按之前就看得到)。"""
        from codereview.reports import batching

        def compute() -> dict:
            rows = self._exportable(self._plan_rows())
            batches = self._plan_batches(rows)
            first = batching.summary(batches[:1])[0] if batches else {"files": 0, "worst": ""}
            return {"total": len(rows), "count": len(batches), "first": len(batches[0]) if batches else 0,
                    "limit": self._batch_limit(), "firstFiles": first["files"],           # 第 16 代:按之前看得到第一批的內容
                    "firstWorst": SEVERITY_LABELS.get(first["worst"], "") if first["worst"] else ""}
        key = (self._scan.get("id"), self._mark_rev, self._findings.revision(), self._loop_rev, self._batch_limit(),
               self._by_owner())
        return self._memo("exportBatches", key, compute)

    exportBatches = Property("QVariantMap", _export_batches, notify=changed)

    def _by_owner(self) -> bool:
        """同一批只放同一個負責人的問題(第 14 代的突變,第 25 代轉正;每個專案自己選,預設關閉)。"""
        return bool(self._project_setting("batch_by_owner", False))

    byOwnerBatches = Property(bool, lambda s: s._by_owner(), notify=changed)

    @Slot(bool)
    def setBatchByOwner(self, on: bool) -> None:
        if not self._project_path or bool(on) == bool(self._project_setting("batch_by_owner", False)):
            return
        self._store.set_project_settings(self._project_path, batch_by_owner=bool(on))
        self._audit("project_settings", changes=[f"修改包依負責人分批:{'開' if on else '關'}"])
        self.changed.emit()

    def _plan_batches(self, rows: list[dict], snapshot: dict | None = None) -> list[list[dict]]:
        """把要交出去的問題分批:每批幾個照設定;專案選了依負責人分時,同一批只有同一個負責人。
        snapshot:背景匯出時先在畫面的執行緒拿好的設定(_export_snapshot)。"""
        from codereview.reports import batching

        if not rows:
            return []
        limit = self._batch_limit() if snapshot is None else snapshot["limit"]
        if self._by_owner() if snapshot is None else snapshot["byOwner"]:
            owners = self._owners() if snapshot is None else snapshot["owners"]
            authors = self._extra("authors", {}) if snapshot is None else snapshot["authors"]
            return batching.plan(rows, limit, owner_of=lambda d: (owners.get(d["file_path"], "").split() or
                                                                   [authors.get(d["file_path"], "")])[0])
        return batching.plan(rows, limit) if len(rows) > limit else [rows]

    @staticmethod
    def _exportable(rows: list[dict]) -> list[dict]:
        """真的會寫進修改包的問題:確認的(或使用者確認過的推測)、沒有標記的(第 14 代)。
        分批要用這些來分:不然一批 25 個裡混了已標記、僅供參考的,真的交出去的只有幾個,「共幾批」也算錯。"""
        return [d for d in rows if d.get("verified", True) and not d.get("mark")]

    def _first_batch(self, rows: list[dict]) -> tuple[list[dict], int]:
        """修改包自動分批(第 5 代):一次只交一批(同一個檔案放一起、最嚴重的先),回傳 (這一批, 還剩幾個)。"""

        batches = self._plan_batches(rows)
        if len(batches) <= 1:
            return rows, 0
        return batches[0], len(rows) - len(batches[0])

    def _start_plan_job(self, label: str, target: str, select, finish, count: int) -> bool:
        """修改包整段在背景做(第 38 代;大專案原本卡住畫面 0.7 秒以上):select(snapshot) 選出這次要交的問題
        (回傳 (問題, 還剩幾個, 說明)),組工作單與範本、寫檔、記批次與派工、重算修改流程都在背景;
        畫面的執行緒只拿清單的複本,最後換上算好的清單,再呼叫 finish({rows, later, note, template})。"""
        snapshot = self._pack_snapshot()
        project = snapshot["revs"][0]

        def work(_report):
            rows, later, note = select(snapshot)
            prepared = self._plan_job(target, rows)
            self._write_plan_files(target, prepared)
            template = self._record_plan(project, Path(target), rows, prepared)
            return {"rows": rows, "later": later, "note": note, "template": str(template), "batch": prepared[2],
                    "loop": self._loop_after(snapshot["revs"])}

        def done(result):
            self._last_batch = result["batch"]
            self._refresh_loop(result["loop"])
            finish(result)

        return self._run_job(label, work, done, expected=1 + min(count, len(snapshot["rows"])) / 1600)

    # ---------- 匯入修改回報:逐一確認代理說的是不是真的 ----------
    def _import_report_view(self) -> dict:
        """匯入回報的對話框看到的內容:英文、简体中文介面時把判定、提醒、標題、標籤換成介面語言
        (sentences.fix_report)。self._import_report 本身維持中文原句:套用、稽核、延伸指示都用它。"""
        from codereview.desktop import sentences

        language = self._lang()
        return self._import_report if language == "zh_TW" else sentences.fix_report(self._import_report, language)

    importReport = Property("QVariantMap", _import_report_view, notify=changed)

    def _match_batch_commits(self, batch: str, results: list[dict]) -> list[str]:
        """每個任務在 git 裡的提交(第 17 代的突變,第 25 代轉正):r["commits"] = [{commit, author, date, summary}]。
        代理有照建議的提交訊息提交,卻有說「已修正」的任務找不到提交時,回傳一則提醒;完全沒有提交時不說
        (代理可能沒有用 git)。"""
        from codereview import gitinfo

        from codereview.analyzers.base import run_tool

        # 第 37 代起「匯入回報」整段在背景做(_verify_fix_report);git 仍最多等 5 秒,超過就當成找不到
        found = gitinfo.batch_commits(Path(self._project_path), batch, lambda cmd, cwd: run_tool(cmd, cwd, timeout=5))
        for r in results:
            task = re.search(r"T\d+", r.get("task", ""))
            r["commits"] = found.get(task.group(0), []) if task else []
        if not found:
            return []
        missing = [r["task"] for r in results if r.get("claimed") == "fixed" and not r["commits"]]
        if not missing:
            return []
        shown = "、".join(missing[:8]) + ("…" if len(missing) > 8 else "")
        return [f"{len(missing)} 個說「已修正」的任務在 git 裡找不到對應的提交({shown});"
                "可能是合在別的提交裡,看一下修改的檔案。"]

    def _fix_report_inputs(self) -> dict:
        """匯入回報要的資料庫與畫面資料:在畫面的執行緒上先讀好(資料庫連線不跨執行緒),背景只拿這份來算。"""
        scan_id = int(self._scan.get("id", 0) or 0)
        batches = self._store.fix_batches(self._project_path)
        return {"project": self._project_path, "rows": list(self._rows), "batches": batches,
                "known": {b["batch"]: b for b in batches}, "states": dict(self._loop.get("states", {})),
                "previous": self._previous_files(scan_id) if scan_id else None}

    def _verify_fix_report(self, path: str, inputs: dict) -> dict:
        """讀回報、逐一確認、到 git 找每個任務的提交(最慢的一段,git 最多等 5 秒)。不碰資料庫與畫面,
        可以在背景執行緒跑;結果交給 load_fix_report 組成對話框的內容。"""
        try:
            data = Path(path).read_bytes()
        except OSError as exc:
            return {"readError": str(exc)}
        text, encoding_note = fixreport.decode_report(data)       # 第 17 代:UTF-16、Big5 存的回報也讀得懂
        parsed = fixreport.parse_report(text)
        if encoding_note:
            parsed["problems"].insert(0, encoding_note)
        results = fixreport.verify(parsed, inputs["rows"], Path(inputs["project"]), inputs["previous"])
        states = inputs["states"]
        for r in results:
            r["categoryLabel"] = insights.CATEGORY_LABELS.get(r.get("category", ""), r.get("category", ""))
            r["attempts"] = int(states.get(r["fingerprint"], {}).get("attempts", 0))
            r["adviceLabel"] = fixreport.ADVICE.get(r.get("advice", ""), "")
        batch = parsed.get("batch", "")
        # 第 17 代的突變,第 25 代轉正:照建議的提交訊息找這一批的提交
        commits = self._match_batch_commits(batch, results) if batch in inputs["known"] else []
        return {"sha": hashlib.sha256(data).hexdigest(), "parsed": parsed, "results": results, "commits": commits}

    def load_fix_report(self, path: str, verified: dict | None = None, inputs: dict | None = None) -> dict:
        """讀修改回報、逐一確認,結果放在 importReport(還沒有套用任何標記)。

        沒給 verified 時當場做完(測試、示範用);畫面上的「匯入回報」先在背景做 _verify_fix_report,
        做完再帶著結果回到這裡(start_fix_report_import)。"""
        if verified is None:
            inputs = self._fix_report_inputs()
            verified = self._verify_fix_report(path, inputs)
        if "readError" in verified:
            exc = verified["readError"]
            self._import_report = {"open": True, "file": path, "items": [], "counts": {}, "problems": [f"讀不到檔案:{exc}。請確認選的是代理填好的回報檔(.md)。"],
                                   "applied": False, "aiBusy": False, "aiCost": 0.0, "aiReady": False}
            self.changed.emit()
            return self._import_report
        parsed, results, report_sha = verified["parsed"], verified["results"], verified["sha"]
        # 「用 AI 檢查」要真的能用才提:選了 AI 而且有金鑰(沒有金鑰時按鈕與說明都不出現)
        provider_ready = self._settings.values.get("provider", "") not in ("", "none") and not self._ai_not_ready()
        problems = list(parsed["problems"])
        batches, known = inputs["batches"], inputs["known"]
        batch = parsed.get("batch", "")
        if batch and batch not in known:
            problems.append(f"這份回報的批次編號 {batch} 不是從這個專案匯出的,請確認沒有拿錯檔案。")
        elif batch and batches and known[batch]["round"] != batches[-1]["round"]:   # 同一輪匯出好幾批時(第 14 代),每一批都算最新
            problems.append(f"這是第 {known[batch]['round']} 輪的回報,不是最新一批(第 {batches[-1]['round']} 輪)。")
        expected = self.report_name(batch) if batch in known else ""
        # 第 36 代:中文(專案_回報_批次)與英文(專案_report_批次)兩種檔名都算照指定的存
        if expected and Path(path).name not in (self.report_name(batch, "zh_TW"), self.report_name(batch, "en")):
            problems.append(f"檔名不是工作單指定的「{expected}」。批次編號對得上,照常處理;下次請代理照指定的檔名存。")
        problems += verified["commits"]                    # 找不到提交的提醒(_match_batch_commits)
        if parsed.get("version", 0) >= 2 and not parsed.get("ack"):
            problems.append("回報沒有填「開工確認」:看不出代理是在你回覆「開始」之後才動手的。下次請代理先回覆開工確認、等你說開始。")
        self._import_report = {"open": True, "file": path, "fileName": Path(path).name, "items": results,
                               "ack": parsed.get("ack", ""), "agent": parsed.get("agent", ""), "sha": report_sha,
                               "counts": fixreport.summarize(results), "problems": problems, "applied": False,
                               "aiBusy": False, "aiCost": 0.0, "aiReady": provider_ready, "aiDone": False,
                               "batch": batch, "round": known[batch]["round"] if batch in known else parsed.get("round", 0),
                               "applying": False, "progress": 0.0, "acceptRisk": False}
        self._audit("import_fix_report", self._project_path, file=Path(path).name, items=len(results),
                    marks=self._import_report["counts"].get("marks", 0))
        self.changed.emit()
        return self._import_report

    def start_fix_report_import(self, path: str) -> bool:
        """匯入回報整段在背景做(第 37 代):讀檔、確認、到 git 找提交都不在畫面的執行緒上;
        右下角的進度卡顯示「匯入修改回報」,做完照常打開對話框。同時只做一個(_run_job)。"""
        inputs = self._fix_report_inputs()

        def finish(verified: dict) -> None:
            if inputs["project"] != self._project_path:     # 做的期間換了專案:結果屬於上一個專案,不打開
                return
            self.load_fix_report(path, verified, inputs)

        return self._run_job("匯入修改回報", lambda _report: self._verify_fix_report(path, inputs), finish, expected=1)

    @Slot()
    def importFixReport(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        if not self._project_path:
            return
        if getattr(self, "_job", None):                     # 還在匯入(或別的背景工作):連按不會再開一個
            self._say("上一個工作還在進行,請等它做完。")
            return
        path, _ = QFileDialog.getOpenFileName(None, self._dialog("匯入 AI 代理的修改回報"),
                                              str(self._export_folder()),   # 回報通常在匯出的地方
                                              f"Markdown (*.md);;{self._dialog('所有檔案')} (*)")
        if path:
            self.start_fix_report_import(path)

    APPLY_CHUNK = 25

    @Slot(bool)
    def setAcceptRisk(self, accept: bool) -> None:
        """代理提出的「接受風險」要不要照單全收。預設不要:接受風險是人的決定,代理只能建議。"""
        if self._import_report.get("open") and not self._import_report.get("applied"):
            self._import_report["acceptRisk"] = bool(accept)
            self.changed.emit()

    @Slot()
    def applyFixReport(self) -> None:
        """套用確認的結果:標記誤報與接受風險、記下每個問題的代理回答與確認結果。

        分批處理(每批 APPLY_CHUNK 個),批與批之間讓畫面更新進度條;最後才重畫一次清單。
        少量時一次做完。
        """
        report = self._import_report
        # AI 複核還在跑時不能套用:複核完會換掉 items,分批套用的後面幾批就會用到另一份清單
        if not report or report.get("applied") or report.get("applying") or report.get("aiBusy"):
            return
        report.update(applying=True, progress=0.0, done=0, marked=0, entries=[])
        self.changed.emit()
        if len(report["items"]) <= self.APPLY_CHUNK:
            self._apply_chunk(0)
        else:
            QTimer.singleShot(0, lambda: self._apply_chunk(0))

    def _apply_chunk(self, start: int) -> None:
        report = self._import_report
        if not report.get("applying"):
            return
        items = report["items"]
        present = {d["fingerprint"] for d in self._rows}
        round_no = max(1, report.get("round") or fixloop.current_round(self._store.fix_entries(self._project_path)))
        chunk = items[start:start + self.APPLY_CHUNK]
        for item in chunk:
            if item["action"] == "mark_accepted_risk" and not report.get("acceptRisk"):
                # 接受風險是人的決定:不替你標記,列進需要延伸,把代理的理由留給你看
                item.update(action="none", verdict="hold",
                            note=f"代理建議接受這個風險(理由:{item.get('reason', '').strip()[:200]})。要不要接受由你決定:"
                                 "同意的話在這個問題的詳細內容按「接受這個風險」;不同意就寫延伸指示,下一輪請代理修。")
            if item["action"] in ("mark_false_positive", "mark_accepted_risk", "mark_no_change") and item["fingerprint"] in present:
                mark = item["action"].removeprefix("mark_")
                reason = f"AI 代理的修改回報({report.get('fileName', '')}):{item['reason'].strip()}"
                if item.get("ai"):
                    reason += f"({item['ai']})"
                self._mark_quiet(item["fingerprint"], mark, reason[:900])
                item["applied"] = True
                report["marked"] += 1
        report["entries"] += fixloop.apply_entries(chunk, present, round_no, int(self._scan.get("id", 0) or 0))
        done = start + len(chunk)
        report["done"], report["progress"] = done, done / max(1, len(items))
        if done < len(items):
            self.changed.emit()
            QTimer.singleShot(0, lambda: self._apply_chunk(done))
            return
        self._finish_apply()

    def _mark_quiet(self, fingerprint: str, mark: str, reason: str) -> None:
        """標記一個問題,但先不重畫畫面(套用很多個時最後才重畫一次)。"""
        self._store.set_mark(self._project_path, fingerprint, mark, reason)
        row = next((d for d in self._rows if d["fingerprint"] == fingerprint), {})
        self._audit("mark", fingerprint=fingerprint, mark=MARK_NAMES[mark], reason=reason,
                    rule=row.get("rule_id", ""), location=f"{row.get('file_path', '')}:{row.get('line_start', '')}")
        if row:
            row["mark"] = mark
            self._mark_rev += 1

    def _finish_apply(self) -> None:
        report = self._import_report
        entries = report.pop("entries", [])
        self._store.add_fix_entries(self._project_path, entries)
        back = sum(1 for e in entries if e["role"] == "decision" and e["kind"] == "back")
        waiting = sum(1 for e in entries if e["role"] == "decision" and e["kind"] == "rescan")
        report.update(applied=True, applying=False, progress=1.0, backCount=back)
        counts = report.get("counts", {})
        if report.get("batch"):
            self._batch_rev += 1
            self._store.update_fix_batch(self._project_path, report["batch"], report_file=report.get("fileName", ""),
                                         imported=True, ack=report.get("ack", ""), agent=report.get("agent", ""),
                                         reportSha=report.get("sha", ""),
                                         results={"tasks": counts.get("total", 0), "marked": report["marked"],
                                                                 "back": back, "waiting": waiting,
                                                                 "claimedFixed": counts.get("claimedFixed", 0),
                                                                 "weak": counts.get("weak", 0), "aiCost": report.get("aiCost", 0.0)})
        self._audit("apply_fix_report", self._project_path, file=report.get("fileName", ""), batch=report.get("batch", ""),
                    marked=report["marked"], back=back, waiting=waiting)
        self._say(f"已套用:標記 {report['marked']} 個,需要延伸 {back} 個,等重新檢測 {waiting} 個。")
        self._refresh_loop()
        # 兩輪以上沒解決的:依代理的建議跳出視窗,讓使用者決定,不再一直循環
        states = self._loop.get("states", {})
        stuck = []
        for item in report["items"]:
            state = states.get(item.get("fingerprint", ""), {})
            if state.get("stuck") and not state.get("parked") and state.get("phase") != "act":
                stuck.append({"fingerprint": item["fingerprint"], "title": item.get("title", ""), "location": item.get("location", ""),
                              "severity": item.get("severity", ""), "attempts": state.get("attempts", 0),
                              "advice": item.get("advice", ""), "adviceLabel": item.get("adviceLabel", "") or "代理沒有寫建議",
                              "adviceNote": item.get("adviceNote", ""), "note": item.get("note", ""),
                              "claimedLabel": item.get("claimedLabel", ""), "outcome": item.get("outcome", "")})
        report["stuck"] = stuck
        report["stuckOpen"] = bool(stuck)
        self.changed.emit()

    @Slot(str, str, str)
    def resolveStuck(self, fingerprint: str, action: str, text: str) -> None:
        """卡住的問題,使用者的決定:again(再延伸一輪)、accept_risk、false_positive、park(先擱置)。"""
        report = self._import_report
        item = next((s for s in report.get("stuck", []) if s["fingerprint"] == fingerprint), None)
        if item is None:
            return
        basis = f"已經 {item['attempts']} 輪沒有解決。代理的建議:{item['adviceLabel']}" + (f"({item['adviceNote']})" if item["adviceNote"] else "")
        note = text.strip()
        if action in ("accept_risk", "false_positive"):
            self.markFinding(fingerprint, "accepted_risk" if action == "accept_risk" else action,
                             (note + "。" if note else "") + basis)
        elif action == "again":
            self.setFollowup(fingerprint, note or (item["adviceNote"] or item["note"] or "請換一個做法,並在回報寫出這次和上次不同的地方。"))
        elif action == "park":
            self._store.add_fix_entries(self._project_path, [{"fingerprint": fingerprint, "round": max(1, self.loopRound), "role": "park",
                                                              "kind": "user", "text": (note + "。" if note else "") + basis,
                                                              "scan_id": int(self._scan.get("id", 0) or 0)}])
            self._audit("fix_park", self._project_path, fingerprint=fingerprint, attempts=item["attempts"])
            self._refresh_loop()
        else:
            return
        report["stuck"] = [s for s in report.get("stuck", []) if s["fingerprint"] != fingerprint]
        report["stuckOpen"] = bool(report["stuck"])
        self.changed.emit()

    @Slot()
    def closeStuck(self) -> None:
        """先不決定:卡住的問題留在需要延伸。"""
        self._import_report["stuckOpen"] = False
        self.changed.emit()

    @Slot()
    def reviewFixReportWithAi(self) -> None:
        report = self._import_report
        if not report or report.get("aiBusy") or not report.get("items") or self._claim_worker is not None:
            return
        report["aiBusy"] = True
        self._claim_target = report                     # 複核的是哪一份回報:完成時要確認還是同一份
        worker = ClaimReviewWorker(report["items"], self._rows, self._project_path, self._provider_factory,
                                   self._ui_lang())
        worker.done.connect(self._on_claims_reviewed)
        worker.failed.connect(self._on_claims_failed)
        self._threads.add(worker)
        worker.finished.connect(lambda w=worker: self._threads.discard(w))
        self._claim_worker = worker
        worker.start()
        self.changed.emit()

    def _on_claims_reviewed(self, results: list, cost: float) -> None:
        self._claim_worker = None
        report, self._claim_target = getattr(self, "_claim_target", None), None
        if report is None or report is not self._import_report or report.get("applied") or report.get("applying"):
            # 複核期間換了別的回報、關掉或已經套用:這份結果屬於舊的回報,不能蓋過現在的
            if report is not None:
                report["aiBusy"] = False
            self._say("AI 複核完成時,回報已經換過或套用了,這次的複核結果沒有用上。")
            self.changed.emit()
            return
        agree = sum(1 for r in results if str(r.get("ai", "")).startswith("AI 同意"))
        disagree = sum(1 for r in results if str(r.get("ai", "")).startswith("AI 不同意"))
        report.update(items=results, counts=fixreport.summarize(results), aiBusy=False, aiCost=cost, aiDone=True,
                      aiSummary=f"AI 檢查了 {agree + disagree} 個回答:認為有解決(或理由成立){agree} 個,認為沒有 {disagree} 個。")
        self._audit("review_fix_report", self._project_path, file=report.get("fileName", ""), cost=round(cost, 4))
        self.changed.emit()

    def _on_claims_failed(self, message: str) -> None:
        self._claim_worker = None
        report, self._claim_target = getattr(self, "_claim_target", None), None
        (report if report is not None else self._import_report)["aiBusy"] = False
        self._say(f"AI 複核沒有完成:{message}")
        self.changed.emit()

    @Slot()
    def closeFixReport(self) -> None:
        keep = {"stuck": self._import_report.get("stuck", []), "stuckOpen": self._import_report.get("stuckOpen", False)}
        self._import_report = {"open": False, "items": [], "counts": {}, "problems": [], **keep}
        self.changed.emit()

    # ---------- 測試:隨機抽函式,用模擬資料在模擬環境裡實際執行 ----------
    def _trial_pool(self) -> list[dict]:
        if self._trial_functions is None:
            self._trial_functions = trial_cases.discover_functions(self._project_path, self._files) \
                if self._project_path and Path(self._project_path).is_dir() else []
        return self._trial_functions

    def _trial_db(self) -> dict:
        if self._trial_database is None:
            self._trial_database = testdb.build(self._extra("schema", {}))
        return self._trial_database

    trialDatabase = Property("QVariantList", lambda s: testdb.describe(s._trial_db()), notify=trialChanged)

    def _trial_row(self, function: dict) -> dict:
        from codereview.desktop.sentences import finding_title

        issues = trial_cases.issues_of(function, self._rows)
        flow = next((f for f in self._flow_rows if f["symbol"] == function["symbol"]), None)
        language = self._lang()
        cases = [{**case, "original": case["input"], "state": "idle", "verdict": "", "verdictLabel": "",
                  "summary": "", "returned": "", "error": "", "trace": "", "ops": [], "asked": "", "stdout": "",
                  "seconds": 0.0}
                 for case in trial_cases.generate_cases(function, flow, issues, language,
                                                        lambda title: finding_title(title, language))]
        # 函式的中文說明是從英文名稱推的(list_orders → 列出訂單):英文介面直接看名稱,不另外給說明
        title = flowlabels.title_of(function["symbol"]) if language != "en" else ""
        return {**function, "title": self._in_language(title) if title else "",
                "issues": [{"title": finding_title(d["title"], self._lang()), "severity": d["severity"], "line": d["line_start"],
                            "severityLabel": SEVERITY_LABELS.get(d["severity"], d["severity"])} for d in issues],
                "cases": cases}

    @staticmethod
    def _trial_summary(row: dict) -> dict:
        """清單上顯示的結論:最需要注意的那個判定,以及跑完幾組。"""
        order = ["reproduced", "blocked", "crash", "error", "timeout", "load_error", "bad_input", "pass"]
        done = [c for c in row["cases"] if c["state"] == "done"]
        worst = min((c["verdict"] for c in done), key=order.index, default="")
        label = next((c["verdictLabel"] for c in done if c["verdict"] == worst), "")
        return {"worst": worst, "worstLabel": label, "done": len(done), "total": len(row["cases"]),
                "running": any(c["state"] in ("running", "queued") for c in row["cases"])}

    trialRows = Property("QVariantList", lambda s: [
        {k: row[k] for k in ("symbol", "name", "title", "path", "line", "signature")}
        | {"issueCount": len(row["issues"]), **s._trial_summary(row)} for row in s._trial_rows], notify=trialChanged)
    trialSelected = Property("QVariantMap", lambda s: next(
        (row for row in s._trial_rows if row["symbol"] == s._trial_symbol), {}), notify=trialChanged)
    trialBusy = Property(bool, lambda s: s._trial_worker is not None, notify=trialChanged)
    def _trial_counts(self) -> dict:
        # 要讀完專案的每個 Python 檔才知道:進到測試頁才在背景開始找,找的時候畫面顯示轉圈
        if self._trial_functions is None:
            if self._page == "trial" and self._trial_pool_worker is None and self._project_path:
                worker = TrialPoolWorker(self._project_path, list(self._files), list(self._rows))
                worker.found.connect(self._on_trial_pool)
                worker.finished.connect(worker.deleteLater)
                self._trial_pool_worker = worker
                worker.start()
            return {"total": 0, "withIssues": 0, "loading": self._trial_pool_worker is not None}
        return {"total": len(self._trial_functions), "withIssues": self._trial_with_issues, "loading": False}

    def _on_trial_pool(self, root: str, functions: list, with_issues: int) -> None:
        self._trial_pool_worker = None
        if root != self._project_path:
            return                                        # 找的時候換了專案:丟掉,下次進測試頁再找
        self._trial_functions, self._trial_with_issues = list(functions), with_issues
        self.trialChanged.emit()

    trialPool = Property("QVariantMap", _trial_counts, notify=trialChanged)

    @Slot(int, bool)
    def sampleTrials(self, count: int, only_issues: bool) -> None:
        """隨機抽 count 個函式,並替每一個產生模擬資料。"""
        if self._trial_worker is not None:
            return
        picked = trial_cases.sample(self._trial_pool(), self._rows, max(1, count), only_issues)
        self._trial_rows = [self._trial_row(f) for f in picked]
        self._trial_symbol = self._trial_rows[0]["symbol"] if self._trial_rows else ""
        if not picked:
            self._say("沒有可以抽的函式。目前只支援 Python 檔案最上層的函式。" if not only_issues
                      else "沒有「有問題又可以直接測」的函式。")
        self.changed.emit()

    @Slot(str)
    def selectTrial(self, symbol: str) -> None:
        self._trial_symbol = symbol
        self.trialChanged.emit()

    @Slot()
    def trialSelectedFinding(self) -> None:
        """從問題頁:把這個問題所在的函式帶到測試頁,並產生針對這個問題的模擬資料。"""
        row = self._raw_selected()
        if not row:
            return
        function = next((f for f in self._trial_pool() if f["path"] == row["file_path"]
                         and (f["symbol"] == row.get("symbol") or f["line"] <= row["line_start"] <= f["endLine"])), None)
        if function is None:
            self._say("這個問題不在可以直接測的函式裡(目前只支援 Python 檔案最上層的函式)。")
            return
        if not any(r["symbol"] == function["symbol"] for r in self._trial_rows):
            self._trial_rows.insert(0, self._trial_row(function))
        self._trial_symbol = function["symbol"]
        self._page = "trial"
        self.changed.emit()

    def _trial_case(self, symbol: str, case_id: str) -> tuple[dict | None, dict | None]:
        row = next((r for r in self._trial_rows if r["symbol"] == symbol), None)
        case = next((c for c in row["cases"] if c["id"] == case_id), None) if row else None
        return row, case

    @Slot(str, str, str)
    def setTrialInput(self, symbol: str, case_id: str, text: str) -> None:
        _row, case = self._trial_case(symbol, case_id)
        if case is not None and case["input"] != text:
            case["input"] = text

    @Slot(str, str)
    def resetTrialInput(self, symbol: str, case_id: str) -> None:
        _row, case = self._trial_case(symbol, case_id)
        if case is not None:
            case["input"] = case["original"]
            self.changed.emit()

    def _start_trials(self, jobs: list[tuple[dict, dict]]) -> None:
        if self._trial_worker is not None or not jobs:
            return
        if self._needs_trust("trial", lambda: self._start_trials(jobs)):
            return
        queue = []
        for row, case in jobs:
            try:
                spec = json.loads(case["input"])
                if not isinstance(spec, dict):
                    raise ValueError("最外層必須是 { }")
            except ValueError as exc:
                english = self._lang() == "en"
                case.update(state="done", verdict="bad_input", verdictLabel="Invalid data" if english else "資料格式錯誤",
                            ops=[], returned="", error="", trace="",
                            summary=f"The mock data is not valid JSON: {exc}. Press Restore to go back to the original data."
                            if english else f"模擬資料不是正確的 JSON:{exc}。可以按「還原」回到原本的資料。")
                continue
            case.update(state="queued", verdict="", verdictLabel="", summary="")
            database = self._trial_db()
            if row.get("root"):
                spec = {**spec, "paths": [row["root"]]}
            if self._lang() == "en":
                spec = {**spec, "lang": "en"}             # 模擬環境自己寫的文字(替身、擋下的原因)用英文
            queue.append((row["symbol"], case["id"], row["module"], row["name"],
                          {**spec, "db": database} if database["tables"] and "db" not in spec else spec))
        if queue:
            self._audit("trial", cases=len(queue))
            worker = TrialWorker(self._project_path, queue)
            worker.started_case.connect(self._on_trial_started)
            worker.finished_case.connect(self._on_trial_result)
            worker.failed.connect(self._on_trial_failed)
            worker.finished.connect(self._on_trials_finished)
            self._trial_worker = worker
            worker.start()
        self.changed.emit()

    @Slot(str, str, str)
    def runTrialCase(self, symbol: str, case_id: str, text: str) -> None:
        row, case = self._trial_case(symbol, case_id)
        if case is not None:
            case["input"] = text
            self._start_trials([(row, case)])

    @Slot(str)
    def runTrial(self, symbol: str) -> None:
        row = next((r for r in self._trial_rows if r["symbol"] == symbol), None)
        if row:
            self._start_trials([(row, case) for case in row["cases"]])

    @Slot()
    def runAllTrials(self) -> None:
        self._start_trials([(row, case) for row in self._trial_rows for case in row["cases"]])

    def _on_trial_started(self, symbol: str, case_id: str) -> None:
        _row, case = self._trial_case(symbol, case_id)
        if case is not None:
            case["state"] = "running"
            self.trialChanged.emit()

    def _on_trial_result(self, symbol: str, case_id: str, result: dict) -> None:
        _row, case = self._trial_case(symbol, case_id)
        if case is None:
            return
        english = self._lang() == "en"
        verdict = trial_cases.judge(case, result, "en" if english else "zh_TW")
        exc = result.get("exception") or {}
        labels, params, sep = (TRIAL_OPS_EN, "   Parameters: ", ", ") if english else (TRIAL_OPS, "   參數:", "、")
        ops = [{"kind": op["kind"], "kindLabel": labels.get(op["kind"], op["kind"]),
                "text": op["text"] + (f"{params}{op['params']}" if op.get("params") else ""),
                "flagged": i in verdict["flagged"]}
               for i, op in enumerate(result.get("ops", [])) if op["kind"] != "stub"]
        stubs = [op["text"] for op in result.get("ops", []) if op["kind"] == "stub"]
        error = (f"{exc.get('type', '')}: {exc.get('message', '')}" if english else f"{exc.get('type', '')}:{exc.get('message', '')}") \
            if exc else ""
        case.update(state="done", verdict=verdict["verdict"], verdictLabel=verdict["label"], summary=verdict["summary"],
                    returned=result.get("returned", ""), error=error,
                    trace=exc.get("trace", ""), ops=ops[:40], opsHidden=max(0, len(ops) - 40),
                    asked=sep.join(str(a) for a in result.get("asked", [])), stdout=result.get("stdout", ""),
                    stubs=sep.join(dict.fromkeys(stubs)), seconds=float(result.get("seconds", 0.0)))
        self.changed.emit()

    def _on_trial_failed(self, message: str) -> None:
        for row in self._trial_rows:
            for case in row["cases"]:
                if case["state"] in ("queued", "running"):
                    case.update(state="done", verdict="load_error",
                                verdictLabel="Could not run" if self._lang() == "en" else "無法執行", summary=message)
        self._say(f"模擬環境準備失敗:{message}。請確認專案資料夾還在,再按「重新抽樣」。")

    def _on_trials_finished(self) -> None:
        self._trial_worker = None
        self.changed.emit()

    def trial_report(self) -> str:
        """測試紀錄(Markdown):每個抽到的函式、每組模擬資料與結果。跟著介面語言(R1-1):English 用測試頁
        同一套英文(模擬資料的名稱、判定、動作的種類在執行時已經是英文);其他語言照原本的中文。"""
        from codereview.reports import export_labels

        language = self._lang()
        words = TRIAL_REPORT_EN if language == "en" else TRIAL_REPORT
        severity = (lambda label: export_labels.EN.get(label, label)) if language == "en" else (lambda label: label)
        lines = [words["title"].format(self.projectName), "", words["intro"], ""]
        for row in self._trial_rows:
            lines += [f"## {row['title'] + '  ' if row['title'] else ''}`{row['signature']}`", "",
                      words["where"].format(f"{row['path']}:{row['line']}")]
            lines += [words["issue"].format(severity(i["severityLabel"]), i["title"], i["line"]) for i in row["issues"]]
            for case in row["cases"]:
                lines += ["", words["case"].format(case["label"], case["verdictLabel"] or words["notRun"]), "",
                          "```json", case["input"], "```"]
                if case["state"] != "done":
                    continue
                lines.append(words["summary"].format(case["summary"]))
                if case["returned"]:
                    lines.append(words["returned"].format(case["returned"][:300]))
                if case["error"]:
                    lines.append(words["error"].format(case["error"]))
                lines += [words["op"].format(words["flagged"] if op["flagged"] else "", op["kindLabel"], op["text"][:300])
                          for op in case["ops"]]
            lines.append("")
        return "\n".join(lines)

    def trial_tests(self) -> str:
        """把已經執行過的模擬資料存成 pytest 測試檔的內容(沒有執行過的不會放進去)。"""
        return trial_replay.build_test_file(self._project_path, self.projectName, self._trial_rows, self._trial_db())

    @Slot()
    def exportTrialTests(self) -> None:
        text = self.trial_tests()
        if not text:
            self._say("還沒有執行過的測試可以存。先在這一頁執行幾組模擬資料。")
            return
        target = self._ask_target("存成 pytest 測試檔", "py", "Python (*.py)")
        if not target:
            return
        path = Path(target)
        if not path.name.startswith("test_"):
            path = path.with_name("test_" + path.name)
        if path.resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("這個工具不寫入被檢測的專案。請先存在別的位置,再自己複製到專案的 tests 資料夾。")
            return
        try:
            path.write_text(text, encoding="utf-8")
        except OSError as exc:                    # 檔案被別的程式鎖住、資料夾唯讀、磁碟滿了
            self._say(f"存不了 {path.name}({type(exc).__name__}):檔案可能正在別的程式裡開著,"
                      "或資料夾不能寫入。請關掉那個檔案,或換一個位置再匯出一次。")
            return
        self._say(f"已存成測試檔:{path}。用 pytest 執行它。")

    @Slot()
    def exportTrials(self) -> None:
        target = self._ask_target("匯出測試紀錄", "md", "Markdown (*.md)")
        if target:
            if self._project_path and Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
                self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
                return
            try:
                Path(target).write_text(self.trial_report(), encoding="utf-8")
            except OSError as exc:                # 檔案被別的程式鎖住、資料夾唯讀、磁碟滿了
                self._say(f"存不了 {Path(target).name}({type(exc).__name__}):檔案可能正在別的程式裡開著,"
                          "或資料夾不能寫入。請關掉那個檔案,或換一個位置再匯出一次。")
                return
            self._say(f"已匯出測試紀錄:{target}")

    # ---------- 資料流、資料庫、問答 ----------
    @Slot(str)
    def selectFlow(self, symbol: str) -> None:
        self._flow = next((f for f in self._flow_rows if f["symbol"] == symbol), {})
        self.changed.emit()

    @Slot(str)
    def selectTable(self, name: str) -> None:
        self._table = next((t for t in self._extra("schema", {}).get("tables", []) if t["name"] == name), {})
        self.changed.emit()

    def _answer_error(self, text: str) -> str:
        from codereview.desktop import sentences

        return sentences.ask_text(text, self._lang())

    def _ai_not_ready(self) -> str:
        """問答要用的 AI 還不能用的原因(可以用時回傳空字串)。第 1 代的使用者模擬發現:沒有金鑰時按下建議的問題,
        回答的地方只出現一行程式內部的錯誤訊息。"""
        if self._provider_factory != self._settings.make_provider:        # 測試或其他地方換了 AI:由它自己決定
            return ""
        if self._settings.values.get("provider") == "claude" and self._settings.values.get("ai_policy") != "local" \
                and not claude_credentials_found():
            return "還沒有設定 Claude 的金鑰:請到「設定 → AI 審查」貼上金鑰並按「儲存金鑰」,或改用這台電腦上的 Ollama。"
        return self._other_not_ready()

    def _other_not_ready(self) -> str:
        """其他供應者:沒有金鑰、或「只用本機模型」時選了雲端的服務。"""
        from codereview.desktop.settings import provider_key_found

        info = self._settings.provider_info(self._settings.values.get("provider", ""))
        if info is None or self._settings.local_only:
            return ""
        if not provider_key_found(info):
            return f"還沒有設定 {info['name']} 的金鑰:請到「設定 → AI 審查」貼上金鑰並按「儲存金鑰」。"
        return ""

    def _ask_ready(self) -> str:
        """問答頁一打開就說 AI 能不能用(第 2 代,P23):不能用時回傳原因與下一步,可以用時回傳空字串。
        不連網路:只看金鑰有沒有設定,以及設定頁上次檢查 Ollama 的結果。"""
        from codereview.desktop import sentences

        reason = self._ai_not_ready()
        if not reason and self._provider_factory == self._settings.make_provider \
                and (self._settings.local_only or self._settings.values.get("provider") == "ollama") \
                and self._ollama_status.startswith("連不上"):
            reason = "上次檢查時連不上 Ollama:請先啟動 Ollama,或到「設定 → AI 審查」重新檢查。"
        return sentences.ask_text(reason, self._lang()) if reason else ""

    askReady = Property(str, _ask_ready, notify=changed)

    def _ask_suggestions(self) -> list[dict]:
        """問答頁的建議問題:依這次檢測挑出最值得問的事,附依據(不呼叫 AI;按下去才問)。
        問題的文字跟著介面語言:简体中文整句轉換;英文照樣板(sentences)。"""
        if not self._scan:
            return []
        from codereview import ask_suggest
        from codereview.desktop import sentences

        language = self._lang()
        def localized(s: dict) -> dict:
            question = sentences.ask_text(s["question"], language)
            if s.get("title") and language == "en":         # 問題裡引用的標題(「XX」這類問題)也要換成英文
                question = question.replace(s["title"], sentences.finding_title(s["title"], language))
            basis = s["basis"]
            top = "風險地圖第一名:"
            if language == "en" and basis.startswith(top):     # 風險地圖的理由(trust/reach)照 TRUST 表一段一段換
                basis = top + "; ".join(sentences.table_text(r, language, "TRUST", "PARTS")
                                        for r in basis[len(top):].split(";"))
            return {**s, "question": question, "basis": sentences.ask_text(basis, language)}

        has_previous = self._previous() is not None
        return self._memo("askSuggestions", (self._scan.get("id"), self._mark_rev, language, has_previous), lambda: [
            localized(s) for s in ask_suggest.suggest(self._rows, self._scan.get("extra", {}), has_previous=has_previous)])

    askSuggestions = Property("QVariantList", _ask_suggestions, notify=changed)

    @Slot(str)
    def askQuestion(self, question: str) -> None:
        question = question.strip()
        if not question or self._question_worker is not None or not self._scan:
            return
        missing = self._ai_not_ready()
        if missing:                                 # 還不能問:直接說原因與下一步,不要等送出去才出一串看不懂的錯
            self._answers = [{"question": question, "answer": "", "references": [], "error": missing, "pending": False},
                             *self._answers]
            self.changed.emit()
            return
        context = extras.build_qa_context(self._rows, self._graph["nodes"],
                                          self._extra("schema", {}).get("tables", []))
        self._answers = [{"question": question, "answer": "", "references": [], "error": "", "pending": True},
                         *self._answers]
        self._question_bytes = len(str(context).encode("utf-8"))
        worker = QuestionWorker(question, context, self._provider_factory, self._lang())
        worker.answered.connect(self._on_answer)
        worker.failed.connect(self._on_answer_failed)
        worker.finished.connect(worker.deleteLater)
        self._question_worker = worker
        self.changed.emit()
        worker.start()

    ANSWER_VERDICTS = {"useful": "有用", "wrong": "答錯了"}

    @Slot(int, str)
    def rateAnswer(self, index: int, verdict: str) -> None:
        """使用者對 AI 的一個回答按「有用」或「答錯了」(再按一次取消)。記進稽核紀錄,累積成這個專案 AI 問答的準確度。"""
        if not 0 <= index < len(self._answers) or verdict not in self.ANSWER_VERDICTS:
            return
        answer = self._answers[index]
        if answer.get("pending") or answer.get("error"):
            return
        verdict = "" if answer.get("rating") == verdict else verdict
        self._answers = [{**a, "rating": verdict} if i == index else a for i, a in enumerate(self._answers)]
        self._audit("ai_answer_feedback", question=answer["question"][:120], verdict=verdict or "cancel")
        self._say({"useful": "已記下:這個回答有用。", "wrong": "已記下:這個回答有錯。之後可以在可信度頁看 AI 問答答對的比例。",
                   "": "已取消這個回答的評價。"}[verdict])
        self.changed.emit()

    # ---------- 問答筆記(第 5 代):把一個回答存起來,附在它引用的檔案上,之後在問題詳情看得到 ----------
    @Slot(int)
    def saveAnswerNote(self, index: int) -> None:
        if not (0 <= index < len(self._answers)) or not self._project_path:
            return
        answer = self._answers[index]
        if answer.get("pending") or answer.get("error") or not answer.get("answer"):
            return
        files = sorted({r.get("file", "") for r in answer.get("references", []) if r.get("file")})
        note = {"question": answer["question"][:500], "answer": answer["answer"][:6000], "files": files[:30],
                "at": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")}
        notes = [n for n in self._project_setting("answer_notes", []) or [] if n.get("question") != note["question"]]
        notes = ([note] + notes)[:NOTES_LIMIT]
        self._store.set_project_settings(self._project_path, answer_notes=notes)
        self._answers = [{**a, "saved": True} if i == index else a for i, a in enumerate(self._answers)]
        self._audit("answer_note", question=note["question"][:120], files=len(files))
        where = "、".join(files[:3]) + ("…" if len(files) > 3 else "")
        self._say(f"已存成筆記:附在 {where} 上,問題詳情看得到。" if files
                  else "已存成筆記:這個回答沒有引用檔案,在問答頁的筆記裡看得到。")
        self.changed.emit()

    @Slot(str)
    def deleteAnswerNote(self, question: str) -> None:
        notes = self._project_setting("answer_notes", []) or []
        kept = [n for n in notes if n.get("question") != question]
        if len(kept) != len(notes):
            self._store.set_project_settings(self._project_path, answer_notes=kept)
            self._audit("answer_note", question=question[:120], deleted=True)
            self.changed.emit()

    answerNotes = Property("QVariantList", lambda s: (s._project_setting("answer_notes", []) or []) if s._project_path
                           else [], notify=changed)

    @Slot(str, result="QVariantList")
    def notesForFile(self, path: str) -> list:
        return [n for n in (self._project_setting("answer_notes", []) or []) if path and path in n.get("files", [])][:5]

    def _answer_feedback(self) -> dict:
        """這個專案 AI 問答的評價:每個問題以最後一次為準。回傳 {useful, wrong, rated}。"""
        if not self._project_path:
            return {"useful": 0, "wrong": 0, "rated": 0}
        latest: dict[str, str] = {}
        for row in reversed(self._store.audit_rows(limit=2000, target=self._project_path)):
            if row["action"] == "ai_answer_feedback":
                latest[row["detail"].get("question", "")] = row["detail"].get("verdict", "")
        useful = sum(1 for v in latest.values() if v == "useful")
        wrong = sum(1 for v in latest.values() if v == "wrong")
        return {"useful": useful, "wrong": wrong, "rated": useful + wrong}

    answerFeedback = Property("QVariantMap", lambda s: s._memo("answerFeedback", (s._project_path, s._audit_rev),
                                                               s._answer_feedback), notify=changed)

    def _finish_answer(self, question: str, **fields) -> None:
        self._question_worker = None
        self._answers = [{**a, **fields, "pending": False} if a["pending"] and a["question"] == question else a
                         for a in self._answers]
        self.changed.emit()

    def _on_answer(self, question: str, answer: dict) -> None:
        # 問答也會把這次檢測的問題清單送給 AI:和檢測時送出的程式碼一樣記進稽核紀錄(問題只記前 120 個字)
        self._audit("ai_question", question=question[:120], bytes=getattr(self, "_question_bytes", 0),
                    references=len(answer.get("references", [])))
        self._finish_answer(question, answer=answer["answer"], references=answer["references"])

    def _on_answer_failed(self, question: str, message: str) -> None:
        self._finish_answer(question, error=message)

    # ---------- 架構圖 ----------
    @Slot(str, result="QVariantList")
    def fileIssues(self, path: str) -> list[dict]:
        """一個檔案還沒處理的問題(嚴重的在前),給架構圖與網狀圖在跳轉之前先列出來。"""
        order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
        rows = [d for d in self._rows if d["file_path"] == path and d["verified"] and not d["mark"]]
        rows.sort(key=lambda d: (order[d["severity"]], d["line_start"]))
        from codereview.desktop.sentences import finding_title

        language = self._lang()            # 標題換成介面語言(和問題清單一樣;以前網狀圖的卡片顯示中文原句)
        return [{"fingerprint": d["fingerprint"], "title": finding_title(d["title"], language), "severity": d["severity"],
                 "severityLabel": SEVERITY_LABELS.get(d["severity"], d["severity"]), "line": d["line_start"]}
                for d in rows]

    @Slot(str)
    def selectNode(self, node_id: str) -> None:
        self._node = next((n for n in self._graph["nodes"] if n["id"] == node_id), {})
        self.changed.emit()

    # ---------- 報告與匯出 ----------
    @Slot(result=str)
    def openReport(self) -> str:
        """「開啟報告」(第 38 代起在背景):組報告、寫檔在背景執行緒(大專案原本卡住畫面 4 秒),右下角的進度卡
        顯示「匯出 HTML 報告」,寫好才打開瀏覽器。回傳報告會寫到的位置;沒有檢測結果或還有工作在跑時回傳空字串。"""
        if not self._scan:
            return ""
        out = self._html_target()
        if not self.start_html_report(out, lambda path: (QDesktopServices.openUrl(QUrl.fromLocalFile(path)),
                                                         self._say(f"報告已存到 {path}"))):
            return ""
        return str(out)

    def _html_target(self) -> Path:
        return data_dir() / "reports" / f"scan_{self._scan['id']}.html"

    @staticmethod
    def _html_work(store, scan_id: int, out: Path, language: str) -> str:
        """組報告、寫檔(只讀資料庫,不碰畫面):「開啟報告」在背景、冒煙測試當場都用這一段,寫出來的檔案一樣。"""
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_report(build_report_context(store, scan_id, language), language=language), encoding="utf-8")
        return str(out)

    def start_html_report(self, out: Path, done=None) -> bool:
        """在背景寫 HTML 報告;寫好之後記稽核,再呼叫 done(路徑)。同時只做一個(_run_job)。"""
        scan_id, language, count = self._scan["id"], self._lang(), len(self._rows)

        def finish(path: str) -> None:
            self._audit("export", kind="html", path=path)
            if done is not None:
                done(path)

        return self._run_job(f"匯出 HTML({count:,} 筆)",
                             lambda _report: self._html_work(self._store, scan_id, out, language), finish,
                             expected=1 + count / 8000)

    def write_html_report(self) -> str:
        """這次檢測的 HTML 報告(介面的語言)寫到資料夾的 reports 裡,回傳路徑;沒有檢測結果時回傳空字串。
        打包版的冒煙測試用這一份(當場寫完);畫面上的「開啟報告」在背景寫(start_html_report),內容一樣。"""
        if not self._scan:
            return ""
        out = self._html_work(self._store, self._scan["id"], self._html_target(), self._lang())
        self._audit("export", kind="html", path=out)
        return out

    @Slot(str)
    def copyScanCommand(self, mode: str) -> None:
        """檢測台目前的檢測方式與範圍,換成一行命令列(貼到 CI、pre-commit 或終端機)。
        命令列沒有「按模組」的範圍:那時複製全專案的命令並說明。"""
        if not self._project_path:
            return
        mode = mode if mode in MODES else self._mode
        kind = self._scope_view().get("kind", "full")
        command = f'codereview scan "{self._project_path}" --mode {mode}'
        if kind == "changed":
            command += " --changed"
        elif kind == "branch":
            command += " --since auto"
        if self._lang() != "zh_TW":
            command += f" --lang {self._lang()}"
        QGuiApplication.clipboard().setText(command)
        self._say("已複製命令列。命令列沒有按模組的範圍,複製的是檢查整個專案的命令。" if kind == "modules"
                  else "已複製命令列。放在 CI 時可以加上 --gate:品質門檻沒過就以結束碼 2 擋下。")

    @Slot(str)
    def copyCiTemplate(self, kind: str) -> None:
        """CI 設定範本(GitHub Actions 或 GitLab CI)複製到剪貼簿:快速檢測、不用 AI、品質門檻沒過就擋下。"""
        from codereview import ci_template

        kind = kind if kind in ci_template.KINDS else "github"
        QGuiApplication.clipboard().setText(ci_template.template(kind, self._lang()))
        self._say("已複製 GitHub Actions 設定。裡面安裝 Argus 那一行,請改成你們放 Argus 的位置。" if kind == "github"
                  else "已複製 GitLab CI 設定。裡面安裝 Argus 那一行,請改成你們放 Argus 的位置。")

    @Slot()
    def copyMarkdownSummary(self) -> None:
        """這次檢測的 Markdown 摘要複製到剪貼簿(貼到 PR、聊天室、CI 的工作摘要);語言跟著介面。"""
        if not self._scan:
            return
        from codereview.reports.summary_md import markdown_summary

        scan_id = self._scan["id"]
        text = markdown_summary(self._scan_of(scan_id), self._store.current_findings(scan_id),
                                self._lang(),
                                overdue=sum(1 for d in self._rows if d.get("overdue")))
        QGuiApplication.clipboard().setText(text)
        self._audit("export", kind="markdown", scan=scan_id)
        self._say("已複製 Markdown 摘要,可以貼到 PR、聊天室或 CI 的工作摘要。")

    @Slot()
    def copyWeeklyReport(self) -> None:
        """這一週的週報(第 9 代的突變,第 13 代轉正):檢測幾次、分數、新增與修好、放太久、負責人。複製到剪貼簿。"""
        if not self._project_path:
            return
        text = self.weekly_report()
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
        self._audit("export", kind="weekly", project=self._project_path)
        self._say("已複製這一週的週報(Markdown),可以貼到週會或聊天室。")
        self._store.set_project_settings(self._project_path, weekly_seen=_this_week())    # 這週看過了:總覽不再提醒
        self.changed.emit()

    def _weekly_due(self) -> bool:
        """這週還沒看過週報(第 11 代的突變,第 13 代轉正):總覽提醒一次,複製之後這週就不再出現。"""
        if not (self._project_path and self._scan):
            return False
        return self._project_setting("weekly_seen", "") != _this_week()

    weeklyDue = Property(bool, _weekly_due, notify=changed)

    def weekly_report(self) -> str:
        from codereview.models import SEVERITY_LABELS
        from codereview.reports.weekly import weekly_text

        language = self._lang()
        label = None if language == "en" else (lambda s: SEVERITY_LABELS.get(s, s))
        return weekly_text(self.projectName, self._store.scans_of(self._project_path), self._findings._all, language,
                           severity_label=label)

    @Slot()
    def exportCsv(self) -> None:
        from PySide6.QtWidgets import QFileDialog

        name = self._file_label(f"{self.projectName}_檢測_{self.scanId}", f"{self.projectName}_scan_{self.scanId}")
        default = str(self._export_folder() / f"{name}.csv")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog("匯出問題清單"), default, "CSV (*.csv)")
        if target:
            self._remember_folder(target)
            self.start_csv(target)

    def _csv_work(self, target: str, snapshot: dict, language: str) -> int:
        """算負責人與第幾批、組 CSV、寫檔(只讀 snapshot,可以在背景執行緒做)。回傳寫了幾筆。"""
        people = self._people(snapshot)
        rows = snapshot["rows"]
        Path(target).write_text(insights.findings_csv([{**d, **people.get(d["fingerprint"], {})} for d in rows],
                                                      language), encoding="utf-8-sig")
        return len(rows)

    def _csv_done(self, target: str, count: int) -> None:
        self._audit("export", kind="csv", path=str(target), count=count)
        self._say(f"已匯出 {count} 筆到 {target}")

    def write_csv(self, target: str) -> bool:
        """當場寫完 CSV(測試、冒煙測試用);畫面上的「匯出 CSV」在背景寫(start_csv),檔案一樣。"""
        if not self._outside_project(target):
            return False
        self._csv_done(target, self._csv_work(target, self._export_snapshot(), self._lang()))
        return True

    def start_csv(self, target: str) -> bool:
        """在背景匯出 CSV(第 38 代:三萬多筆原本卡住畫面 1.2 秒)。畫面的執行緒只拿清單的複本;同時只做一個。"""
        if not self._outside_project(target):
            return False
        snapshot, language = self._export_snapshot(), self._lang()
        return self._run_job(f"匯出 CSV({len(snapshot['rows']):,} 筆)",
                             lambda _report: self._csv_work(target, snapshot, language),
                             lambda count: self._csv_done(target, count), expected=1 + len(snapshot["rows"]) / 30000)

    @staticmethod
    def _stamp() -> str:
        """檔名用的時間戳記:年月日_時分秒。"""
        return datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")

    def _export_folder(self) -> Path:
        """匯出時先開哪個資料夾(第 16 代):這個專案上次存的地方;沒有或已經不在了就是「文件」。"""
        remembered = self._project_setting("export_folder", "") if self._project_path else ""
        if remembered and Path(remembered).is_dir():
            return Path(remembered)
        return Path.home() / "Documents"

    def _remember_folder(self, chosen: str) -> None:
        if self._project_path and chosen:
            folder = Path(chosen) if Path(chosen).is_dir() else Path(chosen).parent
            if folder.resolve().is_relative_to(Path(self._project_path).resolve()):
                return                                       # 專案裡面本來就不能存:不要記成下次的預設
            if str(folder) != self._project_setting("export_folder", ""):
                self._store.set_project_settings(self._project_path, export_folder=str(folder))

    def _dialog(self, text: str, *values) -> str:
        """檔案對話框的標題跟著介面語言(Backend 情境的翻譯,英文等寫在 ui/i18n/backend_<代碼>.json)。
        text 可以有 {},值另外給(例如第幾輪)。所有標題列在 FILE_DIALOG_LABELS。"""
        from codereview.desktop.i18n import backend_text

        out = backend_text(text, self._ui_lang())
        return out.format(*values) if values else out

    def _file_label(self, chinese: str, english: str) -> str:
        """匯出的預設檔名:English(以及後端文字用英文的其他語言)用英文;简体中文轉成简体;繁體中文照舊。"""
        language = self._lang()
        if language == "en":
            return english
        return self._in_language(chinese) if language == "zh_CN" else chinese

    def _ask_target(self, title: str, suffix: str, pattern: str, name: str = "") -> str:
        from PySide6.QtWidgets import QFileDialog

        label = name or self._file_label(f"檢測第{self.scanId}次", f"scan_{self.scanId}")
        default = str(self._export_folder() / f"{self.projectName}_{label}_{self._stamp()}.{suffix}")
        target, _ = QFileDialog.getSaveFileName(None, self._dialog(title), default, pattern)
        self._remember_folder(target)
        return target

    def _people(self, snapshot: dict | None = None) -> dict:
        """每個問題的負責人(CODEOWNERS,沒有的用最近修改者)與放了幾天,給匯出的 Excel 與 CSV(第 9 代)。
        snapshot:背景匯出時先拿好的畫面資料(_export_snapshot),這時可以在背景執行緒算。"""
        batches = self._batch_numbers(snapshot)
        rows = self._findings._all if snapshot is None else snapshot["all"]
        return {row["fingerprint"]: {"owner": row.get("owner") or row.get("author", ""), "ageDays": row.get("ageDays", 0),
                                     "batch": batches.get(row["fingerprint"], "")}
                for row in rows}

    def _batch_numbers(self, snapshot: dict | None = None) -> dict:
        """照現在的篩選與每批幾個,每個會交出去的問題在第幾批(第 14 代:Excel 與 CSV 的「修改包第幾批」,方便分工)。"""

        batches = self._plan_batches(self._exportable(self._plan_rows(snapshot)), snapshot)
        return {d["fingerprint"]: number for number, batch in enumerate(batches, 1) for d in batch}

    def write_export(self, kind: str, target: str) -> bool:
        """kind:xlsx / pdf / json。不會寫進被檢測的專案資料夾。"""
        if Path(target).resolve().is_relative_to(Path(self._project_path).resolve()):
            self._say("不能存在被檢測的專案資料夾裡,請選別的位置。")
            return False
        writer = {"xlsx": exports.write_xlsx, "pdf": exports.write_pdf, "json": exports.write_json}[kind]
        try:
            if kind == "xlsx":
                writer(self._store, self._scan["id"], target, language=self._lang(), people=self._people())
            elif kind == "pdf":
                writer(self._store, self._scan["id"], target, language=self._lang())
            else:
                writer(self._store, self._scan["id"], target)
        except (OSError, ImportError) as exc:
            self._say(f"匯出失敗:{exc}")
            return False
        self._audit("export", kind=kind, path=str(target))
        self._say(f"已匯出到 {target}")
        return True

    def start_export(self, kind: str, target: str) -> bool:
        """在背景匯出(畫面顯示進度,不會卡住)。Excel 有真的進度;其他依筆數估計時間。"""
        if not self._outside_project(target):
            return False
        writer = {"xlsx": exports.write_xlsx, "pdf": exports.write_pdf, "json": exports.write_json}[kind]
        scan_id, count = self._scan["id"], len(self._rows)
        names = {"xlsx": "Excel", "pdf": "PDF", "json": "JSON"}
        # 負責人與第幾批在背景算(第 38 代:三萬多筆要 0.25 秒);畫面的執行緒只拿清單的複本
        language, snapshot = self._lang(), self._export_snapshot() if kind == "xlsx" else None

        def work(report):
            if kind == "xlsx":
                writer(self._store, scan_id, target, progress=report, language=language, people=self._people(snapshot))
            elif kind == "pdf":
                writer(self._store, scan_id, target, language=language)
            else:
                writer(self._store, scan_id, target)
            return target

        def finish(_value):
            self._audit("export", kind=kind, path=str(target))
            self._say(f"已匯出到 {target}")

        per_second = {"xlsx": 2800, "pdf": 15000, "json": 15000}[kind]
        return self._run_job(f"匯出 {names[kind]}({count:,} 筆)", work, finish, expected=1 + count / per_second)

    @Slot()
    def exportXlsx(self) -> None:
        target = self._ask_target("匯出 Excel 問題清單", "xlsx", "Excel (*.xlsx)")
        if target:
            self.start_export("xlsx", target)

    @Slot()
    def exportPdf(self) -> None:
        target = self._ask_target("匯出 PDF 摘要", "pdf", "PDF (*.pdf)")
        if target:
            self.start_export("pdf", target)

    @Slot()
    def exportJson(self) -> None:
        target = self._ask_target("匯出 JSON", "json", "JSON (*.json)")
        if target:
            self.start_export("json", target)

    @Slot(str)
    def openErrorLog(self, path: str = "") -> None:
        """打開失敗時存下來的文字檔;沒有檔案時打開存放紀錄的資料夾。"""
        target = Path(path) if path else None
        if target is None or not target.is_file():
            target = data_dir() / "logs"
            target.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))

    @Slot(int)
    def copyRunDetail(self, run_id: int) -> None:
        """把「每一次執行」裡一筆紀錄的完整細節複製起來。"""
        run = next((r for r in self._scan_runs() if r["id"] == run_id), None)
        if run is None or QGuiApplication.clipboard() is None:
            return
        QGuiApplication.clipboard().setText("\n".join([f"{run['startedText']} {run['modeLabel']} {run['scopeText']}",
                                                       f"結果:{run['outcomeLabel']}", run["error"], "", run["detail"]]))
        self._say("已複製這次檢測的細節。")

    # ---------- 異常紀錄(設定頁) ----------
    incidentsChanged = Signal()
    incidentList = Property("QVariantList", lambda s: incidents.read(400), notify=incidentsChanged)

    def _mark_incident_dirty(self) -> None:
        self._incident_dirty = True

    def _incident_tick(self) -> None:
        if self._incident_dirty:
            self._incident_dirty = False
            self.incidentsChanged.emit()

    @Slot()
    def refreshIncidents(self) -> None:
        self.incidentsChanged.emit()

    @Slot()
    def clearIncidents(self) -> None:
        incidents.clear()
        self.incidentsChanged.emit()

    @Slot()
    def openIncidentFolder(self) -> None:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(incidents.folder())))

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self._notice = "已複製"
        self.changed.emit()

    @Slot()
    def openDataFolder(self) -> None:
        data_dir().mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_dir())))

    # ---------- 設定 ----------
    @Slot(str, str, str, str)
    @Slot(str, str, str, str, str, bool)
    def saveSettings(self, provider: str, claude_model: str, ollama_model: str, ollama_host: str,
                     cost_cap: str = "", adversarial: bool = True) -> None:
        before = dict(self._settings.values)
        self._settings.update(provider=provider, claude_model=claude_model, ollama_model=ollama_model,
                              ollama_host=ollama_host, cost_cap=cost_cap or "0",
                              adversarial="1" if adversarial else "0")
        changes = [f"{key}:{before[key]} → {value}" for key, value in self._settings.values.items()
                   if before.get(key) != value]
        if changes:
            self._audit("settings", "", changes=changes)
        self._say("設定已儲存,下次檢測開始使用。")

    @Slot(str, result=bool)
    def saveApiKey(self, key: str) -> bool:
        """把貼上的金鑰加密存在本機。金鑰只進不出:介面拿不回內容,也不會寫進日誌或訊息。"""
        key = key.strip()
        if not key.startswith("sk-ant-") or len(key) < 20 or any(c.isspace() for c in key):
            self._say("這看起來不是 Claude 的 API 金鑰。金鑰以 sk-ant- 開頭,中間沒有空白。")
            return False
        try:
            keystore.save(key)
        except (keystore.KeyStoreUnavailable, OSError) as exc:
            self._say(f"金鑰沒有存成功:{exc}")
            return False
        self._audit("api_key_saved", "")                     # 只記「存了」,不記金鑰內容
        self._say("金鑰已加密存在這台電腦,下次檢測開始使用。")
        return True

    @Slot()
    def clearApiKey(self) -> None:
        keystore.clear()
        self._audit("api_key_removed", "")
        self._say("已移除儲存的金鑰。")

    @Slot()
    def testOllama(self) -> None:
        models = ollama_models(self._settings.values["ollama_host"])
        if models is None:
            self._ollama_status = "連不上 Ollama。請確認 Ollama 已啟動,位址也正確。"
            self._ollama_models = []
        else:
            self._ollama_models = models
            self._ollama_status = f"已連上,找到 {len(models)} 個模型。" if models else "已連上,但還沒有下載任何模型。"
        self.changed.emit()

    @Slot()
    def dismissNotice(self) -> None:
        self._notice = ""
        self.changed.emit()

    def _say(self, message: str) -> None:
        self._notice = message
        self.changed.emit()

    # ---------- 每一次檢測的紀錄 ----------
    def _finish_run(self, outcome: str, scan_id: int | None = None, error: str = "", detail: str = "",
                    stage: str = "") -> None:
        if self._run_id is None:
            return
        try:
            self._store.finish_run(self._run_id, outcome, scan_id=scan_id, error=error, detail=detail, stage=stage)
        except Exception:  # noqa: BLE001 - 寫不進紀錄不能讓畫面卡住
            pass
        self._run_id = None
        self._runs_rev += 1
        self.changed.emit()                  # 歷史頁的「每一次執行」馬上看得到

    def _record_failure(self, detail: dict) -> None:
        """失敗:寫進這一次的紀錄,另外存一份文字檔(含檢測過程的最後幾百行),方便修正或交給別人看。"""
        lines = [f"{row.get('stage') or ''}\t{row.get('level', '')}\t{row.get('text', '')}" for row in self._log.lines()[-400:]]
        body = "\n".join([
            f"專案:{self._project_path}", f"檢測方式:{MODE_LABELS.get(self._mode, self._mode)}",
            f"錯誤:{detail.get('message', '')}", f"發生在:{detail.get('stage', '')}" + (f" / {detail['item']}" if detail.get("item") else ""),
            "", "---- 呼叫堆疊 ----", detail.get("traceback", "") or "(沒有)", "", "---- 檢測過程(最後 400 行)----", *lines])
        run_id = self._run_id
        try:
            folder = data_dir() / "logs"
            folder.mkdir(parents=True, exist_ok=True)
            log_path = folder / f"scan_run_{run_id or 'x'}_{time.strftime('%Y%m%d_%H%M%S')}.log"
            log_path.write_text(body, encoding="utf-8")
            detail["logPath"] = str(log_path)
        except OSError:
            detail["logPath"] = ""
        detail["runId"] = run_id or 0
        self._finish_run("failed", error=detail.get("message", ""), detail=body, stage=detail.get("stage", ""))

    errorDetail = Property("QVariantMap", lambda s: s._error_detail, notify=changed)

    @Slot()
    def copyErrorDetail(self) -> None:
        detail = self._error_detail
        if not detail:
            return
        text = "\n".join([f"錯誤:{detail.get('message', '')}", f"發生在:{detail.get('stage', '')} {detail.get('item', '')}".rstrip(),
                          "", detail.get("traceback", "")])
        if QGuiApplication.clipboard() is not None:
            QGuiApplication.clipboard().setText(text)
            self._say("已複製這次出錯的細節,可以貼給幫你查問題的人。")

    def _scan_runs(self) -> list[dict]:
        if not self._project_path:
            return []
        return self._memo("scanRuns", (self._project_path, self._runs_rev), lambda: [
            {**run, "startedText": local_time(run["started_at"]),
             "duration": self._duration(run["seconds"]) if run["finished_at"] else "",
             "modeLabel": MODE_LABELS.get(run["mode"], run["mode"]),
             "scopeText": ("全專案" if run["scope"] == "full" else f"按模組:{len(run['modules'])} 個")
                          + (",略過沒問題的檔案" if run["skip_clean"] else ""),
             "moduleText": "、".join(run["modules"]),
             "outcomeLabel": RUN_OUTCOMES.get(run["outcome"], run["outcome"])}
            for run in self._store.runs_of(self._project_path)])

    scanRuns = Property("QVariantList", _scan_runs, notify=changed)

    # ---------- 檢測範圍:全專案或按模組 ----------
    def _scope_state(self) -> dict:
        if self._scope["root"] != self._project_path:          # 換了專案:範圍回到全專案,勾選的模組清掉
            self._scope.update(root=self._project_path, kind="full", modules=[], files=[])
        if self._rank["root"] != self._project_path:
            self._rank.update(root=self._project_path, error="", reasons={}, order=[])
        return self._scope

    NO_SCAN_REASON = "這個專案還沒有檢測過。先做一次全專案檢測,建立所有模組的關聯之後,就可以按模組檢測。"

    def _latest_scan_id(self) -> int | None:
        """這個專案最新一次檢測的編號。畫面每次更新都會讀,所以記住,檢測完或換專案才重新查。"""
        root = self._project_path
        if not root:
            return None

        def lookup():
            try:
                return self._store.latest_scan_id(root)
            except Exception:  # noqa: BLE001 - 沒有這個專案的紀錄
                return None

        return self._memo("latestScanId", (root, self._runs_rev, self._scan.get("id") if self._scan else None), lookup)

    def _overview(self, soon: bool = False) -> dict:
        """上一次完整存下來的架構圖與檔案,加上開專案時算的雜湊(哪些檔案改過、新加的),算出每個模組的統計。

        只有真的要看模組時(按模組、打開選模組的視窗)才算;結果記住,同一次檢測、同一份雜湊、同樣的標記不重算。
        soon=True(畫圖用):還沒算好時在背景算,先回傳 loading,大型專案(讀幾萬筆問題要一兩秒)切過去不會停住。
        """
        root = self._project_path
        if not root:
            return {"available": False, "reason": "還沒開啟專案。", "modules": []}
        latest = self._latest_scan_id()
        if latest is None:
            return {"available": False, "modules": [], "reason": self.NO_SCAN_REASON}
        stored_hashes = self._preview.get("hashes")
        hashes = stored_hashes or {}
        marks = tuple((d["fingerprint"], d["mark"]) for d in self._rows if d["mark"])
        # compute 可能在背景執行緒跑:畫面上這一次的紀錄與問題先在這裡拿好,背景不去讀會被換掉的 self._scan
        loaded = bool(self._scan) and self._scan.get("id") == latest
        scan_now, rows_now = (self._scan, self._rows) if loaded else (None, None)

        def compute() -> dict:
            info = scan_now if scan_now is not None else self._store.scan_info(latest)
            stored = self._store.files_of(latest)
            previous = {f["path"]: f["sha256"] for f in stored}
            marked = self._store.marks(root)
            open_rows = [r for r in (rows_now if rows_now is not None else self._store.findings_of(latest))
                         if r.get("verified", True) and not marked.get(r["fingerprint"], r.get("mark", ""))]
            if hashes:
                files = [{"path": p, "loc": loc} for p, (_digest, loc) in hashes.items()]
                changed = {p for p, (digest, _loc) in hashes.items() if p in previous and previous[p] != digest}
                added = set(hashes) - set(previous)
            else:
                files, changed, added = [{"path": f["path"], "loc": f["loc"]} for f in stored], set(), set()
            links = module_map.file_links(info.get("graph") or {})
            python = sorted(f["path"] for f in files if f["path"].endswith(".py"))
            links = self._fuller_links(latest, links, python, start=not soon)
            return {"available": True, "reason": "", "scanId": latest, "known": bool(hashes),
                    "modules": module_map.build(files, links, open_rows, changed, added)}

        # 鍵用存在 _preview 裡的那一份雜湊本身(不是每次新建的空字典),不然每讀一次就重算一次
        key = (root, latest, id(stored_hashes) if stored_hashes else 0, marks, self._links_rev())
        if soon:
            hit = self._cache.get("moduleOverview")
            if hit is None or hit[0] != key:
                if hashes:                                      # 重讀匯入的背景工作要從畫面執行緒開始
                    self._fuller_links(latest, [], sorted(p for p in hashes if p.endswith(".py")))
                return self._background("moduleOverview", key, compute,
                                        {"available": True, "reason": "", "modules": [], "scanId": latest, "known": False})
        return self._memo("moduleOverview", key, compute)

    def _changes(self) -> dict:
        """和上一次檢測比,這次異動了哪些檔案:{known, changed, added, deleted, related}。
        related 是匯入了異動檔案的檔案(它們用到的東西變了,也要一起檢查)。開專案時算的雜湊還沒好時 known 是 False。"""
        latest = self._latest_scan_id()
        hashes = self._preview.get("hashes")
        if latest is None or not hashes:
            return {"known": False, "changed": [], "added": [], "deleted": [], "related": [], "latest": latest}

        def compute() -> dict:
            from codereview import changes as change_list

            current = {path: digest for path, (digest, _loc) in hashes.items()}
            info = change_list.compare(current, self._previous_files(latest), (self._scan_of(latest) or {}).get("graph"))
            return {"known": True, **info, "latest": latest}

        return self._memo("scanChanges", (latest, id(hashes)), compute)

    def _changed_rows(self) -> list[dict]:
        info = self._changes()
        rows = ([{"path": p, "state": "changed", "label": "改過"} for p in info["changed"]]
                + [{"path": p, "state": "added", "label": "新增"} for p in info["added"]]
                + [{"path": p, "state": "deleted", "label": "刪除"} for p in info["deleted"]]
                + [{"path": p, "state": "related", "label": "匯入了異動的檔案"} for p in info["related"]])
        return rows[:800]

    scopeChanges = Property("QVariantList", _changed_rows, notify=changed)

    def _scope_keys(self, overview: dict) -> tuple[set[str], set[str]]:
        """(勾選的模組, 加上相關模組之後實際要檢測的模組)。只檢查異動時:有異動的模組,與匯入它們的模組。"""
        scope = self._scope_state()
        if scope["kind"] == "changed":
            info = self._changes()
            core = {module_map.module_of(p) for p in info["changed"] + info["added"]}
            near = {module_map.module_of(p) for p in info["related"]} if scope["related"] else set()
            return core, core | near
        known = {m["key"] for m in overview["modules"]}
        chosen = {k for k in scope["modules"] if k in known}
        expanded = module_map.related(chosen, overview["modules"]) if scope["related"] else set(chosen)
        return chosen, expanded

    def _module_rows(self) -> list[dict]:
        overview = self._overview(soon=True)
        chosen, expanded = self._scope_keys(overview)
        reasons, order = self._rank["reasons"], self._rank["order"]
        return [{**{k: v for k, v in m.items() if k != "paths"}, "selected": m["key"] in chosen,
                 "viaRelated": m["key"] in expanded and m["key"] not in chosen,
                 "dependsText": "、".join(m["dependsOn"][:6]) + ("…" if len(m["dependsOn"]) > 6 else ""),
                 "usedByText": "、".join(m["usedBy"][:6]) + ("…" if len(m["usedBy"]) > 6 else ""),
                 "aiReason": reasons.get(m["key"], ""), "aiRank": order.index(m["key"]) + 1 if m["key"] in order else 0}
                for m in overview["modules"]]

    moduleOverview = Property("QVariantList", _module_rows, notify=scopeChanged)

    def _module_map(self) -> dict:
        """檢測範圍的結構圖:模組的位置(只跟專案的模組有關,記住)加上現在的勾選狀態。"""
        overview = self._overview(soon=True)
        if not overview["modules"]:
            return {"nodes": [], "edges": [], "hidden": 0, "layers": 0, "loading": bool(overview.get("loading"))}
        chosen, expanded = self._scope_keys(overview)
        # 位置只在「畫哪些模組」變了才重排(勾選前 300 名以內的模組不用重排,點下去馬上反應)
        top = {m["key"] for m in overview["modules"][:module_map.MAX_MAP_NODES]}
        extra = tuple(sorted(chosen - top))
        shape = self._memo("moduleMapShape", (id(overview), extra),
                           lambda: module_map.layout(overview["modules"], keep=set(extra)))
        by_key = {m["key"]: m for m in overview["modules"]}
        nodes = []
        for node in shape["nodes"]:
            m = by_key[node["key"]]
            everything = self._scope_state()["kind"] == "full"
            nodes.append({**node, "files": m["files"], "changed": m["changed"] + m["added"], "open": m["open"],
                          "severe": m["severe"], "score": m["score"], "why": m["why"],
                          "selected": everything or node["key"] in chosen,
                          "viaRelated": not everything and node["key"] in expanded and node["key"] not in chosen})
        return {"nodes": nodes, "edges": shape["edges"], "hidden": shape["hidden"], "layers": shape.get("layers", 0)}

    moduleMap = Property("QVariantMap", _module_map, notify=scopeChanged)

    def _file_graph(self, latest: int) -> dict:
        """上一次檢測的檔案與檔案之間的匯入:{files, imports, users}。舊的檢測關係太少時用重讀的匯入。"""
        hashes = self._preview.get("hashes") or {}

        def compute() -> dict:
            info = self._scan_of(latest) or {}
            links = [(a, b) for a, b in module_map.file_links(info.get("graph") or {}) if a != b]
            files = set(hashes) or {f["path"] for f in self._store.files_of(latest)}
            python = sorted(p for p in files if p.endswith(".py"))
            links = self._fuller_links(latest, links, python)
            imports: dict[str, set[str]] = {}
            users: dict[str, set[str]] = {}
            for a, b in links:
                if a in files and b in files:
                    imports.setdefault(a, set()).add(b)
                    users.setdefault(b, set()).add(a)
            return {"files": files, "imports": imports, "users": users}

        # 雜湊還沒算好時 hashes 是每次新建的空字典,不能拿 id 當鍵(每讀一次就重算一次);空的一律當 0
        return self._memo("fileGraph", (self._project_path, latest, id(hashes) if hashes else 0, self._links_rev()), compute)

    def _picked_files(self, scope: dict, latest: int | None) -> tuple[set[str], set[str]]:
        """(點選的檔案, 加上「匯入了它們的檔案」之後)。只算還存在的檔案。"""
        if not scope["files"] or latest is None:
            return set(), set()
        graph = self._file_graph(latest)
        picked = {f for f in scope["files"] if f in graph["files"]}
        near = {u for f in picked for u in graph["users"].get(f, ())} if scope["related"] else set()
        return picked, picked | near

    @staticmethod
    def _modules_summary(chosen: set, expanded: set, picked: set, picked_all: set, english: bool = False) -> str:
        """「這次檢測 3 個模組(連同相關的 2 個)、5 個檔案(連同匯入它們的 4 個)」的前半句。english:英文介面(R7-1)。"""
        parts = []
        if english:
            if chosen:
                extra = len(expanded) - len(chosen)
                parts.append(f"{len(chosen)} module(s)" + (f" (plus {extra} related)" if extra else ""))
            if picked:
                more = len(picked_all) - len(picked)
                parts.append(f"{len(picked)} file(s)" + (f" (plus {more} that import them)" if more > 0 else ""))
            return "This scan checks " + ", ".join(parts)
        if chosen:
            extra = len(expanded) - len(chosen)
            parts.append(f"{len(chosen)} 個模組" + (f"(連同相關的 {extra} 個)" if extra else ""))
        if picked:
            more = len(picked_all) - len(picked)
            parts.append(f"{len(picked)} 個檔案" + (f"(連同匯入它們的 {more} 個)" if more > 0 else ""))
        return "這次檢測 " + "、".join(parts)

    def _scope_summary(self, kind: str, overview: dict, picks: tuple, files: int, total: int, skip_clean: bool) -> str:
        """這次範圍的一句說明(依介面語言;R7-1)。picks:(選的模組, 連同相關的, 選的檔案, 連同匯入它們的)。"""
        chosen, expanded, picked, picked_all = picks
        english = self._lang() == "en"
        if kind == "modules" and overview.get("loading") and not picked:
            summary = "正在整理各個模組的檔案與問題…"
        elif kind == "modules" and not chosen and not picked:
            summary = "還沒有選:在圖上點模組或檔案(點到的就檢查),或用搜尋找檔案。"
        elif kind == "modules" and english:
            summary = (self._modules_summary(chosen, expanded, picked, picked_all, english=True)
                       + f", {files} file(s) in all ({total} in the whole project).")
        elif kind == "modules":
            summary = self._modules_summary(chosen, expanded, picked, picked_all) + f",共 {files} 個檔案(全專案 {total} 個)。"
        else:
            summary = "這次檢測整個專案。"
        summary = self._ui_text(summary)                # 英文介面:句子照 notices_en 的 SCAN 表翻
        if skip_clean:
            summary += " Files with no issues and no changes are skipped." if english \
                else self._ui_text("已經沒問題、也沒有改過的檔案會略過。")
        return summary

    def _scope_view(self) -> dict:
        scope = self._scope_state()
        if scope["kind"] == "changed":
            return self._changed_scope_view(scope)
        if scope["kind"] == "branch":
            return self._branch_scope_view(scope)
        if scope["kind"] == "modules":
            overview = self._overview(soon=True)
        else:
            # 全專案:不需要模組的統計(大型專案算一次要好幾秒),只要知道有沒有檢測過
            has_scan = self._latest_scan_id() is not None
            overview = {"available": has_scan, "reason": "" if has_scan else self.NO_SCAN_REASON, "modules": []}
        chosen, expanded = self._scope_keys(overview)
        picked, picked_all = self._picked_files(scope, self._latest_scan_id()) if scope["kind"] == "modules" else (set(), set())
        paths = sorted(set(module_map.files_in(expanded, overview["modules"])) | picked_all)
        total = sum(m["files"] for m in overview["modules"]) or self._preview["files"] or len(self._files)
        kind = scope["kind"] if overview["available"] else "full"
        summary = self._scope_summary(kind, overview, (chosen, expanded, picked, picked_all), len(paths), total,
                                      scope["skipClean"])
        return {"kind": kind, "modules": sorted(chosen), "expanded": sorted(expanded), "related": scope["related"],
                "skipClean": scope["skipClean"], "keepRelated": scope["keepRelated"], "files": len(paths), "total": total, "summary": summary,
                "available": overview["available"], "reason": self._ui_text(overview["reason"]),
                "picked": sorted(picked), "pickedFiles": len(picked), "pickedModules": len(chosen),
                "ready": kind == "full" or bool(chosen) or bool(picked), "aiBusy": self._rank["busy"], "aiError": self._rank["error"],
                "aiReady": self._settings.values.get("provider", "") not in ("", "none"),
                "aiDone": bool(self._rank["order"])}

    def _changed_scope_view(self, scope: dict) -> dict:
        info = self._changes()
        paths = self._changed_paths(info, scope)
        total = self._preview["files"] or len(self._files)
        if info["latest"] is None:
            summary, ready = self.NO_SCAN_REASON, False
        elif not info["known"]:
            summary, ready = "正在比對哪些檔案和上一次不一樣…", False
        elif not paths:
            summary, ready = "和上一次檢測比,沒有改過或新加的程式檔。", False
        else:
            summary = (f"和上一次檢測比:改過 {len(info['changed'])} 個、新增 {len(info['added'])} 個、刪除 {len(info['deleted'])} 個"
                       + (f",加上匯入了它們的 {len(info['related'])} 個" if scope["related"] and info["related"] else "")
                       + f",這次檢查 {len(paths)} 個檔案(全專案 {total} 個),其他沿用上一次的結果。")
            ready = True
        core, expanded = self._scope_keys({"modules": []})
        return {"kind": "changed", "modules": sorted(core), "expanded": sorted(expanded), "related": scope["related"],
                "skipClean": False, "keepRelated": scope["keepRelated"], "files": len(paths), "total": total,
                "summary": self._ui_text(summary), "available": info["latest"] is not None,
                "reason": "" if info["latest"] is not None else self._ui_text(self.NO_SCAN_REASON),
                "ready": ready, "aiBusy": self._rank["busy"], "aiError": self._rank["error"],
                "aiReady": self._settings.values.get("provider", "") not in ("", "none"), "aiDone": bool(self._rank["order"]),
                "changed": len(info["changed"]), "added": len(info["added"]), "deleted": len(info["deleted"]),
                "relatedFiles": len(info["related"]), "known": info["known"]}

    BRANCH_REFRESH = 10.0       # 秒:分支的異動多久重新問一次 git(畫面每次更新都會讀範圍)

    def _branch_info(self) -> dict:
        """這個分支相對主要分支改了的程式檔(第 18 代)。git 在畫面的執行緒上跑,所以最多等 5 秒、結果記 10 秒。"""
        import time as _time

        from codereview import gitinfo
        from codereview.analyzers.base import run_tool

        cached = getattr(self, "_branch_cache", None)
        if cached and cached[0] == self._project_path and _time.monotonic() - cached[1] < self.BRANCH_REFRESH:
            return cached[2]
        info = gitinfo.branch_changes(Path(self._project_path), "auto", lambda cmd, cwd: run_tool(cmd, cwd, timeout=5))
        code = {f["path"] for f in self._files} | set(self._preview.get("found") or ()) | set(self._preview.get("hashes") or {})
        if code:
            info = {**info, "paths": [p for p in info["paths"] if p in code], "all": len(info["paths"])}
        self._branch_cache = (self._project_path, _time.monotonic(), info)
        return info

    def _branch_scope_view(self, scope: dict) -> dict:
        info = self._branch_info()
        total = self._preview["files"] or len(self._files)
        paths = info["paths"]
        if info["error"]:
            summary, ready = info["error"], False
        elif not paths:
            summary, ready = f"和 {info['base']} 比,這個分支沒有改過或新加的程式檔。", False
        else:
            summary = (f"這個分支相對 {info['base']}(分岔點 {info['mergeBase']})改了 {len(paths)} 個程式檔,"
                       f"含還沒提交的修改;只檢查這些(全專案 {total} 個),其他沿用上一次的結果。")
            ready = True
        return {"kind": "branch", "modules": [], "expanded": [], "related": scope["related"], "skipClean": False,
                "keepRelated": scope["keepRelated"], "files": len(paths), "total": total, "summary": self._ui_text(summary),
                "available": True, "reason": "", "ready": ready, "base": info["base"], "aiBusy": self._rank["busy"],
                "aiError": self._rank["error"], "aiReady": self._settings.values.get("provider", "") not in ("", "none"),
                "aiDone": bool(self._rank["order"])}

    @staticmethod
    def _changed_paths(info: dict, scope: dict) -> list[str]:
        return sorted(set(info["changed"]) | set(info["added"]) | (set(info["related"]) if scope["related"] else set()))

    scanScope = Property("QVariantMap", _scope_view, notify=scopeChanged)

    # ---------- 檢測台:檔案分層圖 ----------
    LAYER_LIMIT = 240

    def _scope_layers(self) -> dict:
        """以檔案為單位的分層圖:依匯入關係分層,最左邊(第 0 層)是不匯入別人的基礎檔案,越往右越接近入口。
        畫哪些檔案:只檢查異動時是異動的檔案與它們直接的上下游;指定範圍時是勾選模組裡的檔案;
        全專案時是關係最多的檔案。最多 LAYER_LIMIT 個。
        回傳 {nodes: [{path, name, module, state, layer, row}], edges: [[i, j]](i 匯入 j), layers, hidden, total}。"""
        latest = self._latest_scan_id()
        if latest is None:
            return {"nodes": [], "edges": [], "layers": 0, "hidden": 0, "total": 0}
        scope = self._scope_state()
        changes = self._changes()
        hashes = self._preview.get("hashes") or {}
        ready = self._cache.get("moduleOverview")              # 模組統計在背景算好之後要重算
        # 雜湊還沒算好時,hashes 與「還不知道異動」的 changes 每次都是新的物件:鍵用 0,不然每讀一次就重算一次
        key = (latest, id(hashes) if hashes else 0, scope["kind"], tuple(sorted(scope["modules"])), tuple(sorted(scope["files"])),
               scope["related"], id(changes) if changes["known"] else 0, self._links_rev(),
               id(ready[1]) if ready and scope["kind"] == "modules" else 0)

        def compute() -> dict:
            graph = self._file_graph(latest)
            files, imports, users = graph["files"], graph["imports"], graph["users"]
            picked: set[str] = set()
            module_files: set[str] = set()
            touched = set(changes["changed"]) | set(changes["added"])
            related = set(changes["related"])
            if scope["kind"] == "changed":
                core = touched | (related if scope["related"] else set())
                chosen = set(core)
                for path in list(core):                                  # 上下游各一層,看得出影響到哪裡
                    chosen |= imports.get(path, set()) | users.get(path, set())
                inside = core
            elif scope["kind"] == "modules":
                overview = self._overview(soon=True)
                _chosen_modules, expanded = self._scope_keys(overview)
                picked, picked_all = self._picked_files(scope, latest)
                module_files = set(module_map.files_in(_chosen_modules, overview["modules"]))
                inside = set(module_map.files_in(expanded, overview["modules"])) | picked_all
                # 畫整個專案(要檢查的標成青色),使用者可以繼續直接點要檢查的檔案;太多時要檢查的優先畫
                chosen = set(files)
            else:
                inside = set(files)
                chosen = set(files)
            total = len(chosen)
            if len(chosen) > self.LAYER_LIMIT:                         # 太多:留異動的、要檢查的、關係多的
                rank = sorted(chosen, key=lambda p: (p not in picked, p not in touched, p not in inside,
                                                     -(len(imports.get(p, ())) + len(users.get(p, ()))), p))
                chosen = set(rank[:self.LAYER_LIMIT])
            layer, row = module_map.layered(sorted(chosen), imports, group=module_map.module_of)
            columns: dict[int, list[str]] = {}
            for p in sorted(chosen, key=lambda x: (layer[x], row[x])):
                columns.setdefault(layer[p], []).append(p)
            order = [p for level in sorted(columns) for p in columns[level]]
            index = {p: i for i, p in enumerate(order)}

            def state(p: str) -> str:
                if scope["kind"] == "modules":                   # 指定範圍:只有選到的亮,其他(包含改過、新加的)都是暗的
                    return ("related" if p not in picked and p not in module_files else "scope") if p in inside else "context"
                if p in changes["added"]:
                    return "added"
                if p in changes["changed"]:
                    return "changed"
                if p in inside:
                    return "related" if p in related else "scope"
                return "context"

            def short(p: str) -> str:                                    # __init__.py 之類的同名檔案:前面加上資料夾
                parts = p.split("/")
                return "/".join(parts[-2:]) if parts[-1] in ("__init__.py", "index.js", "index.ts", "main.py", "mod.rs") else parts[-1]

            nodes = [{"path": p, "name": short(p), "module": module_map.module_of(p), "state": state(p),
                      "picked": p in picked, "layer": layer[p], "row": row[p]} for p in order]
            edges = [[index[a], index[b]] for a in order for b in sorted(imports.get(a, ())) if b in index]
            return {"nodes": nodes, "edges": edges, "layers": (max(layer.values()) + 1) if layer else 0,
                    "hidden": max(0, total - len(order)), "total": total}

        return self._memo("scopeLayers", key, compute)

    scopeLayers = Property("QVariantMap", lambda s: s._scope_layers(), notify=scopeChanged)

    def _fuller_links(self, latest: int, links: list, python: list[str], start: bool = True) -> list:
        """比較舊的檢測沒有把 src/ 底下的匯入接起來(關係很少):檔案不多時在背景重讀一次匯入,算好之前先用存的。
        start=False:只看已經算好的(在背景執行緒裡呼叫時用,不能從那裡再開新的背景工作)。"""
        if len(links) >= len(python) // 4 or len(python) > 800 or not self._project_path:
            return links
        if not start:
            hit = self._cache.get("liveLinks")
            return (hit[1].get("links") if hit and hit[0] == (self._project_path, latest, len(python)) else None) or links
        found = self._background("liveLinks", (self._project_path, latest, len(python)),
                                 lambda: {"links": self._live_file_links(python)}, {"links": []})
        return found.get("links") or links

    def _links_rev(self) -> int:
        hit = self._cache.get("liveLinks")
        return id(hit[1]) if hit else 0

    def _live_file_links(self, python: list[str]) -> list[tuple[str, str]]:
        """直接讀 Python 檔的匯入,換成檔案之間的連結(只讀)。"""
        from codereview.graph.architecture import build_module_graph
        from codereview.parsing.python_parser import parse_python

        root = Path(self._project_path)
        parsed = []
        for path in python:
            try:
                parsed.append(parse_python(path, (root / path).read_text(encoding="utf-8", errors="replace")))
            except Exception:  # noqa: BLE001
                continue
        graph = build_module_graph(parsed)
        where = {name: attrs["path"] for name, attrs in graph.nodes(data=True)}
        return [(where[a], where[b]) for a, b in graph.edges() if a in where and b in where]

    # ---------- 檢測台:建議的範圍與開始前的檢查 ----------
    def _launch_advice(self) -> dict:
        """建議這次用哪一種範圍,以及為什麼。只看已經算好的東西(上一次的檢測、異動、規則的指紋),不會卡。"""
        latest = self._latest_scan_id()
        if latest is None:
            return {"kind": "full", "text": "還沒有檢測過:第一次請檢查整個專案,之後才能只檢查異動或指定範圍。"}
        mode = self._store.project_settings(self._project_path).get("default_mode", "standard")
        try:
            from codereview.scan import rules_signature

            stored = self._memo("rulesSignatureOf", latest,           # 讀整份檢測紀錄要零點幾秒,記住
                                lambda: ((self._scan_of(latest) or {}).get("extra") or {}).get("rulesSignature"))
            if stored not in (None, rules_signature(mode)):
                return {"kind": "full", "text": "檢查規則或知識庫和上一次不同:只檢查一部分的話,沒改過的檔案就不會用新的規則檢查,建議全專案。"}
        except Exception:  # noqa: BLE001
            pass
        changes = self._changes()
        if not changes["known"]:
            return {"kind": "", "text": "正在比對哪些檔案改過,比完就會給建議。"}
        touched = len(changes["changed"]) + len(changes["added"]) + len(changes["deleted"])
        total = max(1, self._preview["files"] or len(self._files))
        if touched == 0:
            return {"kind": "", "text": "和上一次比沒有異動。想換一種方式(例如加上 AI)再看一次,就選全專案。"}
        share = touched / total
        if share <= 0.3:
            return {"kind": "changed", "text": f"只改了 {touched} 個檔案(約 {share:.0%}),建議只檢查異動,其他沿用上一次的結果,最快。"}
        return {"kind": "full", "text": f"改了 {touched} 個檔案(約 {share:.0%}),改得多時全專案檢查比較單純,也不會漏掉跨檔案的影響。"}

    # 英文介面:建議的句子照 notices_en 的 SCAN 表翻(R7-1)
    launchAdvice = Property("QVariantMap", lambda s: s._ui_fields(s._launch_advice(), ("text",)), notify=changed)

    def _ai_launch_row(self) -> dict:
        """開始前的檢查:這次要用的 AI 能不能用。"""
        provider = self._settings.values.get("provider", "")
        if provider in ("", "none"):
            return {"level": "warn", "text": "沒有設定 AI:這個方式裡 AI 的部分會跳過。可以到「設定 → AI 審查」設定。"}
        if provider == "claude" and self._settings.values.get("ai_policy") != "local" and not claude_credentials_found():
            return {"level": "error", "text": "Claude 的金鑰還沒設定,AI 的部分沒辦法執行。請到「設定 → AI 審查」貼上金鑰。"}
        missing = self._other_not_ready()
        if missing:
            return {"level": "error", "text": missing}
        info = self._settings.provider_info(provider)
        model = info["model"] if info else self._settings.values.get(f"{provider}_model", "")
        label = info["name"] if info else "Claude" if provider == "claude" else "Ollama"
        return {"level": "ok", "text": f"AI:{label}" + (f"({model})" if model else "")}

    @Slot(str, result="QVariantList")
    def launchChecks(self, mode: str) -> list[dict]:
        """開始前的檢查(用選到的檢測方式):AI 設定、沒安裝的工具、記憶體、排除的資料夾、會不會執行專案的程式。
        每一項 {level: ok/warn/error, text}。"""
        return self._ui_fields(self._launch_check_rows(mode), ("text",))   # 英文介面:句子照 notices_en 的 SCAN 表翻

    def _launch_check_rows(self, mode: str) -> list[dict]:
        rows: list[dict] = [self._ai_launch_row() if mode in AI_MODES else {"level": "ok", "text": "這個方式不用 AI,沒有費用。"}]
        plan = self._mode_plans().get(mode, {})
        missing = [m["name"] if isinstance(m, dict) else str(m) for m in plan.get("missing") or []]
        if missing:
            # 檢查的名稱是固定的標籤:不是繁體中文時先一個一個換成介面的語言,再用那個語言的分隔接起來(R10-1)
            listed, sep, more = missing[:4], "、", "…"
            if self._lang() != "zh_TW":
                listed = [sentences.name_text(name, self._lang()) for name in listed]
                sep, more = (", ", ", …") if self._lang() == "en" else (sep, more)
            rows.append({"level": "warn", "text": f"有 {plan.get('notrun', len(missing))} 項檢查這次不會執行(工具沒安裝或沒有設定):"
                                                  + sep.join(listed) + (more if len(missing) > 4 else "") + "。「檢查項目」頁有原因與安裝方式。"})
        else:
            rows.append({"level": "ok", "text": "這個方式需要的檢查工具都裝好了。"})
        try:
            from codereview import memory

            status = memory.status()
            if status["available"] and status["available"] < 1.5 * 1024 ** 3:
                rows.append({"level": "warn", "text": f"可用記憶體只剩 {status['available'] / 1024 ** 3:.1f} GB:大型專案可能會比較慢,"
                                                      "會自動減少同時處理的數量。"})
            elif status["available"]:
                rows.append({"level": "ok", "text": f"可用記憶體 {status['available'] / 1024 ** 3:.1f} GB。"})
        except Exception:  # noqa: BLE001
            pass
        rows += _excluded_rows([e for e in self._excludes() if not str(e).startswith("!")],
                               [d["path"] for d in (getattr(self, "_preview", None) or {}).get("excludedDirs") or []])
        if mode != "quick":
            rows.append({"level": "ok", "text": "會在專案的複本上執行函式(行為基準);原本的專案不會被修改。"})
        return rows

    def _ai_usable(self) -> bool:
        """這次檢測用得到 AI 嗎(有設定供應者、金鑰也在)。只看設定與金鑰,不連網路。"""
        return self._ai_launch_row()["level"] == "ok"

    def _launch_mode(self) -> str:
        """檢測台先選哪一種方式。使用者在這個專案這次開著時自己點過的優先;沒點過就用專案的預設,
        但 AI 不能用(沒設定或沒有金鑰)時,不預選要 AI 的方式,改選快速(第 36 代:沒有金鑰的人
        一開檢測台就看到紅字、按開始也跑不了 AI)。"""
        picked = getattr(self, "_launch_picks", {}).get(self._project_path)
        if picked in MODES:
            return picked
        default = self.projectDefaultMode
        if default in AI_MODES and not self._ai_usable():
            return "quick"
        return default

    aiUsable = Property(bool, _ai_usable, notify=changed)
    launchMode = Property(str, _launch_mode, notify=changed)

    @Slot(str)
    def chooseLaunchMode(self, mode: str) -> None:
        """使用者在檢測台點了一種方式:這個專案在這次開著的期間都記住(換頁回來不會被換掉)。"""
        if mode in MODES:
            self.__dict__.setdefault("_launch_picks", {})[self._project_path] = mode
            self.changed.emit()

    @Slot(str)
    def setProjectDefaultMode(self, mode: str) -> None:
        """把這個檢測方式設成這個專案的預設(下次打開檢測台時先選它)。"""
        if self._project_path and mode in MODES:
            self._store.set_project_settings(self._project_path, default_mode=mode)
            self._project_cache = None
            self._notice = f"已把「{MODE_LABELS[mode]}檢測」設成這個專案的預設方式。"
            self.changed.emit()

    def _scope_for_run(self) -> dict:
        """按下開始時,實際要交給檢測的範圍:{kind, modules, paths, skipClean}。沒選模組時就是全專案。"""
        view = self._scope_view()
        if view["kind"] == "changed" and view["ready"]:
            paths = self._changed_paths(self._changes(), self._scope_state())
            return {"kind": "changed", "modules": view["expanded"], "paths": paths, "skipClean": False,
                    "keepRelated": view["keepRelated"]}
        if view["kind"] == "branch" and view["ready"]:
            return {"kind": "branch", "modules": [], "paths": list(self._branch_info()["paths"]), "skipClean": False,
                    "keepRelated": view["keepRelated"], "label": f"這個分支改了的(相對 {view['base']})"}
        if view["kind"] == "modules" and view["ready"]:
            overview = self._overview()
            _picked, picked_all = self._picked_files(self._scope_state(), self._latest_scan_id())
            paths = sorted(set(module_map.files_in(view["expanded"], overview["modules"])) | picked_all)
            return {"kind": "modules", "modules": view["expanded"], "paths": paths, "skipClean": view["skipClean"],
                    "keepRelated": view["keepRelated"]}
        return {"kind": "full", "modules": [], "paths": [], "skipClean": view["skipClean"], "keepRelated": view["keepRelated"]}

    @Slot(str)
    def setScanScopeKind(self, kind: str) -> None:
        if kind in ("full", "modules", "changed", "branch"):
            self._branch_cache = None if kind == "branch" else getattr(self, "_branch_cache", None)   # 切過來時重新問 git
            self._scope_state()["kind"] = kind
            self.scopeChanged.emit()

    def _remember_scope(self) -> None:
        """改範圍選取之前先記下原本的(最多 50 步),按 Ctrl+Z 可以復原。"""
        scope = self._scope_state()
        self._scope_undo.append({"root": self._project_path, "modules": list(scope["modules"]), "files": list(scope["files"])})
        del self._scope_undo[:-50]

    canUndoScope = Property(bool, lambda s: any(u["root"] == s._project_path for u in s._scope_undo), notify=scopeChanged)

    @Slot()
    def undoScopeSelection(self) -> None:
        """復原這個專案上一次的範圍選取(勾模組、點檔案、快選、框選、清除…)。"""
        index = next((i for i in range(len(self._scope_undo) - 1, -1, -1)
                      if self._scope_undo[i]["root"] == self._project_path), -1)
        if index < 0:
            self._say("沒有可以復原的範圍選取。")
            return
        step = self._scope_undo.pop(index)
        scope = self._scope_state()
        scope["modules"], scope["files"] = step["modules"], step["files"]
        self._say(f"已復原範圍選取:{len(step['modules'])} 個模組、{len(step['files'])} 個檔案。")
        self.scopeChanged.emit()

    @Slot(str)
    def toggleScanModule(self, key: str) -> None:
        self._remember_scope()
        scope = self._scope_state()
        chosen = list(scope["modules"])
        chosen.remove(key) if key in chosen else chosen.append(key)
        scope["modules"] = chosen
        self.scopeChanged.emit()

    @Slot("QVariantList")
    def setScanModules(self, keys: list) -> None:
        self._remember_scope()
        self._scope_state()["modules"] = [str(k) for k in keys]
        self.scopeChanged.emit()

    @Slot(str)
    def toggleScanFile(self, path: str) -> None:
        """指定範圍:點一個檔案加入,再點一次取消。"""
        self._remember_scope()
        scope = self._scope_state()
        files = list(scope["files"])
        files.remove(path) if path in files else files.append(path)
        scope["files"] = files
        self.scopeChanged.emit()

    @Slot("QVariantList")
    def setScanFiles(self, paths: list) -> None:
        self._remember_scope()
        self._scope_state()["files"] = [str(p) for p in paths]
        self.scopeChanged.emit()

    @Slot(str, str)
    def addScanFileNeighbours(self, path: str, direction: str) -> None:
        """加入這個檔案,連同用到它的(users)或它用到的(imports)檔案。"""
        latest = self._latest_scan_id()
        if latest is None:
            return
        graph = self._file_graph(latest)
        more = graph["users" if direction == "users" else "imports"].get(path, set())
        self._remember_scope()
        scope = self._scope_state()
        scope["files"] = sorted(set(scope["files"]) | {path} | set(more))
        self.scopeChanged.emit()

    def _quick_groups(self) -> dict[str, set[str]]:
        """快選的群組:{代號: 檔案}。新加的、改過的、匯入了改過檔案的、有還沒處理的問題、有嚴重或高的問題、刪除後還被匯入的。"""
        latest = self._latest_scan_id()
        if latest is None:
            return {}
        files = self._file_graph(latest)["files"]
        changes = self._changes()

        def compute() -> dict[str, set[str]]:
            open_rows = [d for d in self._rows if d.get("verified", True) and not d.get("mark")]
            return {"added": set(changes["added"]) & files, "changed": set(changes["changed"]) & files,
                    "related": set(changes["related"]) & files,
                    "issues": {d["file_path"] for d in open_rows} & files,
                    "severe": {d["file_path"] for d in open_rows if d["severity"] in ("critical", "high")} & files}

        # 每勾一次範圍都會讀:同一份問題清單、同樣的異動只算一次(幾萬個問題時每次要幾十毫秒)
        return self._memo("quickGroups", (self._rows_key(), id(files), id(changes)), compute)

    QUICK_LABELS = {"added": "新加的", "changed": "上一次之後改過的", "related": "匯入了改過檔案的",
                    "issues": "有還沒處理的問題", "severe": "有嚴重或高的問題"}

    def _quick_picks(self) -> list[dict]:
        scope = self._scope_state()
        picked = set(scope["files"])
        groups = self._quick_groups()
        return [{"key": key, "label": label, "count": len(groups.get(key, ())),
                 "on": bool(groups.get(key)) and groups[key] <= picked}
                for key, label in self.QUICK_LABELS.items()]

    quickPicks = Property("QVariantList", _quick_picks, notify=scopeChanged)

    @Slot(str, bool)
    def setQuickPick(self, key: str, on: bool) -> None:
        """快選:勾起來就把這一群檔案加入檢查,取消就把它們拿掉(別的群組也有的檔案一起拿掉)。"""
        group = self._quick_groups().get(key, set())
        self._remember_scope()
        scope = self._scope_state()
        files = set(scope["files"])
        scope["files"] = sorted(files | group if on else files - group)
        self.scopeChanged.emit()

    @Slot("QVariantList")
    def addScanFiles(self, paths: list) -> None:
        """框選:一次加入好幾個檔案。"""
        self._remember_scope()
        scope = self._scope_state()
        scope["files"] = sorted(set(scope["files"]) | {str(p) for p in paths})
        self.scopeChanged.emit()

    @Slot()
    def clearScanSelection(self) -> None:
        self._remember_scope()
        scope = self._scope_state()
        scope["modules"], scope["files"] = [], []
        self.scopeChanged.emit()

    @Slot(str, result="QVariantList")
    def searchScopeFiles(self, text: str) -> list[dict]:
        """在專案全部的檔案裡找(不只是圖上畫出來的):檔名開頭相符的在前,再來是路徑裡有這段字的。最多 30 筆。"""
        latest = self._latest_scan_id()
        needle = text.strip().lower().replace("\\", "/")
        if latest is None or not needle:
            return []
        graph = self._file_graph(latest)
        picked = set(self._scope_state()["files"])
        hits = []
        for path in graph["files"]:
            lower = path.lower()
            name = lower.rsplit("/", 1)[-1]
            if needle in lower:
                hits.append((0 if name.startswith(needle) else 1 if needle in name else 2, len(path), path))
        hits.sort()
        return [{"path": path, "name": path.rsplit("/", 1)[-1], "folder": path.rsplit("/", 1)[0] if "/" in path else "",
                 "picked": path in picked, "uses": len(graph["imports"].get(path, ())), "usedBy": len(graph["users"].get(path, ()))}
                for _rank, _size, path in hits[:30]]

    @Slot(bool)
    def setScanRelated(self, on: bool) -> None:
        self._scope_state()["related"] = bool(on)
        self.scopeChanged.emit()

    @Slot(bool)
    def setSkipClean(self, on: bool) -> None:
        self._scope_state()["skipClean"] = bool(on)
        self.scopeChanged.emit()

    @Slot(bool)
    def setKeepRelated(self, on: bool) -> None:
        self._scope_state()["keepRelated"] = bool(on)
        self.scopeChanged.emit()

    @Slot(int)
    def selectTopModules(self, count: int) -> None:
        """勾選最需要檢測的幾個模組:有 AI 的建議時照 AI 的順序,沒有時照算出來的優先順序。"""
        overview = self._overview()
        keys = self._rank["order"][:count] or module_map.top(overview["modules"], count)
        self._remember_scope()
        self._scope_state()["modules"] = list(keys)
        self.scopeChanged.emit()

    @Slot()
    def suggestModulesWithAi(self) -> None:
        overview = self._overview()
        if self._rank_worker is not None or not overview["modules"]:
            return
        if self._settings.values.get("provider", "") in ("", "none"):
            self._rank.update(error="還沒有設定 AI:請到設定頁選擇 AI 服務,或直接用算出來的優先順序。")
            self.changed.emit()
            return
        self._scope_state()
        self._rank.update(busy=True, error="")
        worker = ModuleRankWorker([{k: v for k, v in m.items() if k != "paths"} for m in overview["modules"]],
                                  self._provider_factory)
        worker.ranked.connect(self._on_ranked)
        worker.failed.connect(self._on_rank_failed)
        worker.finished.connect(worker.deleteLater)
        self._rank_worker = worker
        self.changed.emit()
        worker.start()

    def _on_ranked(self, ranking: list) -> None:
        self._rank_worker = None
        order = [item["module"] for item in ranking]
        self._rank.update(busy=False, error="" if order else "AI 認為目前沒有特別需要先檢測的模組。",
                          order=order, reasons={item["module"]: item["reason"] for item in ranking})
        if order:
            self._remember_scope()
            self._scope_state()["modules"] = order[:3]
        self.changed.emit()

    def _on_rank_failed(self, message: str) -> None:
        self._rank_worker = None
        self._rank.update(busy=False, error="AI 建議失敗:" + message + "。可以改用算出來的優先順序。")
        self.changed.emit()

    # ---------- 功能地圖:從介面出發,找出它牽涉到的程式、資料表與資料流 ----------
    def _feature_graph_data(self) -> dict | None:
        """整張關聯圖(在背景建好;還沒好時是 None)。只有打開功能地圖那一頁時才開始建。"""
        if not self._project_path or not self._scan:
            return None
        key = (self._project_path, self._scan.get("id"))
        hit = self._cache.get("featureGraph")
        if hit is not None and hit[0] == key:
            return hit[1] if "nodes" in hit[1] else None          # 建圖失敗:{"error": 原因}
        if self._page != "features":
            return None
        root = Path(self._project_path)
        excludes = self._scan_excludes()
        files = [{"path": f["path"], "language": f.get("language", "")} for f in self._files]
        symbols, calls = self._symbols(), self._extra("calls", [])
        tables, flows = self._extra("schema", {}).get("tables", []), self._extra("dataflow", [])

        def build() -> dict:
            listed = list(files)
            if not any(f["language"] == "qml" for f in listed):
                # 比較舊的檢測沒有記 QML 檔:直接到專案資料夾找(備份資料夾不算)
                from codereview.discovery import Scope

                # 邊走邊略過不要的資料夾(備份、隱藏的工作副本、打包出來的),數量上限才不會被複本用光。
                # 第 38 代:和檢測同一套範圍(預設略過的、專案設定排除的、巢狀的 worktree)
                found = 0
                for _base, rel_base, names, _state in Scope(excludes).walk(
                        root, also_skip=lambda d: featuremap.bundled(d + "/x")):
                    for name in sorted(names):
                        if name.endswith(".qml") and found < 3000:
                            listed.append({"path": name if rel_base == "." else f"{rel_base}/{name}", "language": "qml"})
                            found += 1
            # 在另一個行程裡建圖(大型專案不會卡住畫面),結果存在工具自己的資料夾,下次直接讀
            folder = data_dir() / "featuremaps" / hashlib.sha1(str(root).encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
            cache = folder / f"{featurejob.signature(root, listed, key[1])}.pickle"
            if folder.is_dir():
                for old in folder.glob("*.pickle"):                  # 同一個專案只留最新的一份
                    if old != cache:
                        old.unlink(missing_ok=True)
            self._feature_cache = cache                              # 進度條讀這個檔案旁邊的進度
            return featurejob.build(root, listed, symbols, calls, tables, flows, cache)

        self._background("featureGraph", key, build, {})
        if not self._feature_timer.isActive():
            self._feature_timer.start()
        return None

    def _feature_tick(self) -> None:
        """建圖時每 0.3 秒更新進度條;建好(或失敗)就停。"""
        hit = self._cache.get("featureGraph")
        if hit is not None and hit[0] == (self._project_path, (self._scan or {}).get("id")):
            self._feature_timer.stop()
        self.featureChanged.emit()

    def _feature_map(self) -> dict:
        graph = self._feature_graph_data()
        if not graph:
            hit = self._cache.get("featureGraph")
            failed = hit[1].get("error", "") if hit is not None and hit[0] == (self._project_path, (self._scan or {}).get("id")) else ""
            step = featurejob.read_progress(self._feature_cache) if self._feature_cache and not failed else {}
            return {"ready": False, "busy": self._page == "features" and bool(self._scan) and not failed, "hasUi": False,
                    "screens": [], "modules": [], "total": 0,
                    "progress": float(step.get("fraction", -1)), "step": step.get("text", ""),
                    "reason": ("整理程式之間的關係失敗:" + failed + "。可以到「設定 → 異常紀錄」看原因,或重新打開這一頁再試一次。") if failed
                    else "" if self._scan else "這個專案還沒有檢測過:檢測之後才知道程式之間的關係。"}
        screens = [{**{k: v for k, v in graph["nodes"][sid].items() if k != "texts"},
                    "count": sum(1 for _b, kind in graph["out"].get(sid, ()) if kind == "contains")}
                   for sid in graph["screens"]]
        screens.sort(key=lambda s: (-s["count"], s["label"]))
        modules = sorted((n for n in graph["nodes"].values() if n["kind"] == "module"),
                         key=lambda n: -(len(graph["into"].get(n["id"], ()))))[:200]
        return {"ready": True, "busy": False, "hasUi": graph["hasUi"], "screens": screens,
                "modules": [{"id": m["id"], "label": m["label"], "sub": m["sub"],
                             "count": len(graph["into"].get(m["id"], ()))} for m in modules],
                "total": len(graph["nodes"]), "reason": ""}

    # 功能地圖自己的通知:選一個節點、換階數時只重算這一頁,不讓整個程式(大型專案時幾百毫秒)跟著重算
    featureChanged = Signal()
    featureMap = Property("QVariantMap", _feature_map, notify=featureChanged)

    @Slot(str, result="QVariantList")
    def featureItems(self, owner: str) -> list[dict]:
        """左邊:一個畫面上的按鈕與選項;或一個模組裡的函式。"""
        graph = self._feature_graph_data()
        if not graph or owner not in graph["nodes"]:
            return []
        if owner.startswith("screen:"):
            return featuremap.screen_actions(graph, owner)
        items = [graph["nodes"][a] for a, kind in graph["into"].get(owner, ()) if kind == "belongs"]
        items.sort(key=lambda n: n["line"])
        return [featuremap._public(n, graph) for n in items[:300]]

    @Slot(str, str, str, result="QVariantList")
    def featureBrowse(self, kind: str, text: str, expanded: str) -> list[dict]:
        """「從程式查」的清單(用選的)。kind:modules(依資料夾分組的模組,展開看函式)、tables(資料表)、data(資料來源與去向)。
        text 是篩選字;函式名稱符合時,它所在的模組會自動展開。最多 1,500 列。"""
        graph = self._feature_graph_data()
        if not graph:
            return []
        needle = text.strip().lower()
        if kind == "modules":
            return _browse_modules(graph, needle, expanded)
        return _browse_items(graph, "table" if kind == "tables" else "data", needle)

    @Slot(str, result="QVariantMap")
    def featureCode(self, node_id: str) -> dict:
        """一個節點的原始碼(只讀):函式或方法看整個函式、按鈕看整個元件、畫面或模組看檔案開頭。
        回傳 {ok, title, path, focus, lines: [{n, t}], more, reason}。"""
        graph = self._feature_graph_data()
        node = graph["nodes"].get(node_id) if graph else None
        if not node:
            return {"ok": False, "reason": "找不到這個項目,請重新搜尋,或從左邊的清單選一個。", "lines": []}
        if not node.get("path"):
            return {"ok": False, "title": node["label"], "reason": "這是資料表或資料的來源與去向,不是程式碼;查它和哪些函式有關,就以它為中心。",
                    "lines": []}
        try:
            text = (Path(self._project_path) / node["path"]).read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return {"ok": False, "title": node["label"], "reason": f"讀不到檔案:{exc}。檔案可能被移走了,可以重新檢測一次。", "lines": []}
        rows = text.splitlines()
        line = int(node.get("line") or 0)
        if line > len(rows):                    # 檢測之後檔案變短了:關聯圖的行號已經不在檔案裡
            return {"ok": False, "title": node["label"], "reason": "檔案在檢測之後改過,請重新檢測。", "lines": []}
        limit = 400
        if node["kind"] in ("module", "screen") or line <= 0:
            start, end = 1, min(len(rows), limit)
        elif node["path"].endswith(".py"):
            start, end = _python_span(rows, line)
        else:
            start, end = _qml_span(rows, line)
        first = max(1, start - 2)
        last = min(len(rows), end, first + limit - 1)
        return {"ok": True, "title": node["label"], "path": node["path"], "focus": line,
                "lines": [{"n": i, "t": rows[i - 1].replace("\t", "    ")} for i in range(first, last + 1)],
                "more": max(0, end - last), "reason": ""}

    @Slot(str)
    def openInEditor(self, path: str) -> None:
        """用系統預設的程式打開這個檔案(Argus 自己不會改它)。"""
        if self._project_path and path:
            self._open_file(path)

    @Slot(str, result="QVariantList")
    def searchFeatures(self, text: str) -> list[dict]:
        graph = self._feature_graph_data()
        return featuremap.search(graph, text) if graph else []

    @Slot(str)
    def selectFeature(self, node_id: str) -> None:
        self._feature["selected"] = node_id
        self._live_send("select " + (node_id[len("action:"):] if node_id.startswith("action:") else ""))
        self.featureChanged.emit()

    @Slot(int)
    def setFeatureDepth(self, depth: int) -> None:
        self._feature["depth"] = max(1, min(5, int(depth)))
        self.featureChanged.emit()

    def _feature_view(self) -> dict:
        graph = self._feature_graph_data()
        selected, depth = self._feature["selected"], self._feature["depth"]
        if not graph or selected not in graph["nodes"]:
            return {"centre": "", "depth": depth, "nodes": [], "edges": [], "hidden": 0}
        view = self._memo("featureView", (id(graph), selected, depth), lambda: featuremap.neighbourhood(graph, selected, depth))
        return {**view, "centre": selected, "depth": depth, "label": graph["nodes"][selected]["label"],
                "kind": graph["nodes"][selected]["kind"]}

    featureGraph = Property("QVariantMap", _feature_view, notify=featureChanged)

    @Slot(str)
    def showFeatureScreen(self, screen_id: str) -> None:
        """左邊要顯示哪一個畫面的真正樣子。"""
        if self._feature["screen"] != screen_id:
            self._feature["screen"] = screen_id
            self.featureChanged.emit()

    def _feature_shot(self) -> dict:
        """左邊那個畫面真正的樣子:在背景、另一個行程、專案的複本裡畫成圖片(存在工具自己的資料夾),
        加上每個按鈕在圖上的位置。畫過的畫面只要 QML 沒改,就直接用存起來的圖。"""
        sid = self._feature["screen"]
        empty = {"screen": sid, "ready": False, "busy": False, "image": "", "hotspots": [], "reason": "", "width": 0,
                 "height": 0}
        graph = self._feature_graph_data()
        if not graph or not sid.startswith("screen:") or sid not in graph["nodes"]:
            return empty
        if not self._trusted():                                        # 畫畫面也要載入專案的 QML(會執行裡面的 JavaScript)
            return {**empty, "reason": "還沒信任這個專案:不會載入它的介面。按「操作」並確認信任之後才會畫。", "untrusted": True}
        root = Path(self._project_path)
        rel = graph["nodes"][sid]["path"]
        actions = {a["line"]: a for a in featuremap.screen_actions(graph, sid)}
        context = list(graph.get("context", []))
        folder = data_dir() / "uishots" / hashlib.sha1(str(root).encode("utf-8"), usedforsecurity=False).hexdigest()[:12]

        def draw() -> dict:
            key = uishot.cache_key(root, rel)
            png, meta = folder / f"{key}.png", folder / f"{key}.json"
            if png.is_file() and meta.is_file():
                try:
                    return {**json.loads(meta.read_text(encoding="utf-8")), "screen": sid}
                except (OSError, ValueError):
                    pass
            result = uishot.render(root, rel, sorted(actions), context, png)
            result["image"] = png.as_uri() if result.get("ok") and png.is_file() else ""
            if result["image"]:
                meta.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
            return {**result, "screen": sid}

        shot = self._background("featureShot", (self._project_path, sid, id(graph)), draw, {})
        if shot.get("screen") != sid:                                  # 還在畫,手上的是上一個畫面的圖
            return {**empty, "busy": True}
        spots = [{"id": f"action:{rel}:{h['line']}", "label": actions[h["line"]]["label"],
                  "x": h["x"], "y": h["y"], "w": h["w"], "h": h["h"]}
                 for h in shot.get("hotspots", []) if h.get("line") in actions]
        return {"screen": sid, "ready": bool(shot.get("image")), "busy": bool(shot.get("loading")),
                "image": shot.get("image", ""), "hotspots": spots, "reason": shot.get("reason", ""),
                "width": shot.get("width", 0), "height": shot.get("height", 0),
                "hidden": max(0, len(actions) - len({s["id"] for s in spots}))}

    featureShot = Property("QVariantMap", _feature_shot, notify=featureChanged)

    # ---------- 功能地圖:可以操作的專案介面 ----------
    # 在另一個行程裡跑專案真正的介面(專案的複本,接預覽用的假後端),嵌進左欄。
    # 按下會呼叫程式或打開畫面的按鈕,子行程就回報是哪一顆,這裡把它設成 3D 圖的中心。
    liveChanged = Signal()

    def _live_set(self, **values) -> None:
        self._liveui.update(values)
        self.liveChanged.emit()

    liveUi = Property("QVariantMap", lambda s: dict(s._liveui), notify=liveChanged)
    liveWindow = Property(QObject, lambda s: s._live_window, notify=liveChanged)

    @Slot(str)
    def startLiveUi(self, start_screen: str = "") -> None:
        """開始(或重新開始)可以操作的介面。start_screen 是要先顯示的畫面 id;空的就從專案的主畫面開始。"""
        if self._needs_trust("ui", lambda: self.startLiveUi(start_screen)):
            return
        graph = self._feature_graph_data()
        self.stopLiveUi()
        if not graph or not graph.get("hasUi"):
            self._live_set(state="failed", reason="這個專案沒有 QML 介面。")
            return
        root = Path(self._project_path)
        actions: dict[str, list[int]] = {}
        for node in graph["nodes"].values():
            if node["kind"] == "action":
                actions.setdefault(node["path"], []).append(node["line"])
        start = graph["nodes"][start_screen]["path"] if start_screen in graph["nodes"] else ""
        context = list(graph.get("context", []))
        self._live_set(state="starting", reason="", width=0, height=0)
        worker = CallWorker("live", (self._project_path, start_screen),
                            lambda: uilive.prepare(root, start, actions, context))
        worker.done.connect(self._on_live_prepared)
        worker.finished.connect(worker.deleteLater)
        self._live_worker = worker
        worker.start()

    def _on_live_prepared(self, _name: str, key, value) -> None:
        if self._live_worker is None or self._live_worker.key != key or self._liveui["state"] != "starting"                 or self._page != "features":                     # 準備好之前已經離開功能地圖:不要再開
            if isinstance(value, tuple):                    # 已經不要了(換了專案或關掉)
                shutil.rmtree(value[0], ignore_errors=True)
            return
        self._live_worker = None
        if isinstance(value, dict) and "error" in value:
            self._live_set(state="failed", reason="準備介面失敗:" + value["error"] + "。可以改看截圖,或到「設定 → 異常紀錄」看原因。")
            return
        work, _job = value
        self._live_work = work
        command = uilive.command(work)
        process = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        for name, item in uilive.environment().items():
            env.insert(name, item)
        # 介面的設計尺寸通常是 1440 寬,左欄只有六、七百:整個介面用 Qt 的縮放比例縮小(字一樣清楚,對話框也跟著縮)
        env.insert("QT_SCALE_FACTOR", f"{max(0.3, min(1.0, self._live_width / 1200)):.3f}")
        process.setProcessEnvironment(env)
        process.readyReadStandardOutput.connect(self._on_live_output)
        process.finished.connect(self._on_live_finished)
        self._live_process = process
        self._live_buffer = b""
        process.start(command[0], command[1:])

    def _on_live_output(self) -> None:
        process = self._live_process
        if process is None:
            return
        self._live_buffer += bytes(process.readAllStandardOutput())
        while b"\n" in self._live_buffer:
            raw, self._live_buffer = self._live_buffer.split(b"\n", 1)
            line = raw.decode("utf-8", errors="replace").strip()
            if not line.startswith("ARGUS-LIVE "):
                continue
            parts = line.split(" ", 2)
            kind, rest = parts[1], parts[2] if len(parts) > 2 else ""
            if kind == "READY":
                win_id, width, height = (int(v) for v in rest.split()[:3])
                old = self._live_window                       # 換了視窗(主畫面 ↔ 單一畫面):舊的先放開再刪
                self._live_window = None
                if old is not None:
                    self.liveChanged.emit()
                    old.setParent(None)
                    self._live_retired.append(old)
                    QTimer.singleShot(1500, lambda w=old: (self._live_retired.remove(w), w.deleteLater())
                                      if w in self._live_retired else None)
                self._live_window = QWindow.fromWinId(win_id)
                self._live_set(state="ready", reason="", width=width, height=height)
                centre = self._feature["selected"]
                if centre.startswith("action:"):
                    self._live_send("select " + centre[len("action:"):])
            elif kind == "CLICK":
                node_id = "action:" + rest.strip()
                graph = self._feature_graph_data()
                if graph and node_id in graph["nodes"]:
                    self.selectFeature(node_id)
            elif kind == "FAIL":
                self._live_set(state="failed", reason="介面載入失敗:" + rest[:400] + "。可以改看截圖。")

    def _on_live_finished(self, *_args) -> None:
        clean = False
        if self._liveui["state"] in ("starting", "ready") and self._live_process is not None:
            process = self._live_process
            clean = process.exitStatus() == QProcess.ExitStatus.NormalExit and process.exitCode() == 0
            if not clean:                                # 結束代碼 0:介面自己正常結束(例如按了介面裡的「結束」),不是異常
                errors = bytes(process.readAllStandardError()).decode("utf-8", errors="replace")[-3000:]
                incidents.record("error", "可以操作的介面(另一個行程)異常結束",
                                 f"結束代碼 {process.exitCode()}\n{errors}", "功能地圖")
        if self._liveui["state"] in ("starting", "ready"):
            self._live_set(state="failed", reason="專案的介面自己結束了(可能按了介面裡的結束或關閉)。可以按「重新開始」。" if clean
                           else "介面的行程結束了(專案的介面可能在操作時出錯)。可以按「重新開始」。")
        self._drop_live()

    def _live_send(self, text: str) -> None:
        process = self._live_process
        if process is not None and process.state() == QProcess.ProcessState.Running:
            process.write((text + "\n").encode("utf-8"))

    def _drop_live(self) -> None:
        window, self._live_window = self._live_window, None
        if window is not None:
            # 先讓畫面放開這個視窗(WindowContainer 改成沒有視窗),下一輪再刪;直接刪會讓畫面拿到已經刪掉的視窗
            self.liveChanged.emit()
            window.setParent(None)
            self._live_retired.append(window)
            QTimer.singleShot(1500, lambda w=window: (self._live_retired.remove(w), w.deleteLater())
                              if w in self._live_retired else None)
        process, self._live_process = self._live_process, None
        if process is not None:
            try:
                process.finished.disconnect(self._on_live_finished)
                process.readyReadStandardOutput.disconnect(self._on_live_output)
            except (RuntimeError, TypeError):
                pass
            if process.state() != QProcess.ProcessState.NotRunning:
                process.write(b"quit\n")
                if not process.waitForFinished(800):
                    process.kill()
                    process.waitForFinished(1500)
            process.deleteLater()
        if self._live_work is not None:
            shutil.rmtree(self._live_work, ignore_errors=True)
            self._live_work = None

    # ---------- 功能地圖:畫面清單的小縮圖 ----------
    # 每個畫面在另一個行程裡畫一次(專案的複本),存在工具自己的資料夾;畫面上看得到哪些就先畫哪些,一次畫一個。
    thumbChanged = Signal()
    thumbRev = Property(int, lambda s: s._thumb_rev, notify=thumbChanged)

    @Slot(str, result=str)
    def screenThumb(self, screen_id: str) -> str:
        graph = self._feature_graph_data()
        if not graph or screen_id not in graph["nodes"] or not self._trusted():
            return ""                                                  # 還沒信任:不載入專案的 QML
        rel = graph["nodes"][screen_id]["path"]
        root = Path(self._project_path)
        try:
            stat = (root / rel).stat()
        except OSError:
            return ""
        key = hashlib.sha1(f"{root}|{rel}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8"), usedforsecurity=False).hexdigest()[:20]
        png = data_dir() / "uishots" / hashlib.sha1(str(root).encode("utf-8"), usedforsecurity=False).hexdigest()[:12] / "thumbs" / f"{key}.png"
        if png.is_file():
            return png.as_uri()
        with self._thumb_lock:
            if png not in self._thumb_failed and all(job[2] != png for job in self._thumb_queue):
                self._thumb_queue.append((root, rel, png, list(graph.get("context", []))))
            if self._thumb_thread is None or not self._thumb_thread.is_alive():
                self._thumb_thread = threading.Thread(target=self._thumb_loop, daemon=True)
                self._thumb_thread.start()
        return ""

    def _thumb_loop(self) -> None:
        while True:
            with self._thumb_lock:
                if not self._thumb_queue:
                    self._thumb_thread = None
                    return
                root, rel, png, context = self._thumb_queue.pop()          # 最後要的(畫面上看得到的)先畫
            try:
                result = uishot.render(root, rel, [], context, png, timeout=30)
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
                # 一個畫面畫不出來(讀檔、開子行程失敗):其他縮圖照樣處理;記進異常紀錄,也記成失敗不再重排
                incidents.record("error", f"縮圖畫不出來({rel})", f"{type(exc).__name__}: {exc}", "縮圖")
                result = {"ok": False}
            if not result.get("ok"):
                self._thumb_failed.add(png)
            self._thumb_rev += 1
            self.thumbChanged.emit()

    @Slot(int)
    def setLiveWidth(self, width: int) -> None:
        """左欄放介面的地方有多寬(決定介面縮小的比例;下一次啟動時用)。"""
        self._live_width = max(300, int(width))

    @Slot(str)
    def openLiveScreen(self, screen_id: str) -> None:
        """可以操作的介面換到另一個畫面(不用重開)。"""
        graph = self._feature_graph_data()
        if graph and screen_id in graph["nodes"]:
            self._live_send("open " + graph["nodes"][screen_id]["path"])

    @Slot()
    def stopLiveUi(self) -> None:
        self._live_worker = None
        self._drop_live()
        if self._liveui["state"] != "off":
            self._live_set(state="off", reason="", width=0, height=0)

    # ---------- 背景執行緒回呼 ----------
    def _on_batch(self, events: list) -> None:
        for kind, payload in events:
            if kind == "stage":
                self._on_progress(payload)
            else:
                self._on_detail(payload)

    def _on_progress(self, stage: str) -> None:
        self._stage = stage
        index = stage_index(stage)
        ai_index = STAGES.index("AI 審查")
        if self._scan_started:
            elapsed = time.monotonic() - self._scan_started
            if index == ai_index and self._ai_clock["started"] is None:
                self._ai_clock["started"] = elapsed
            elif index > ai_index and self._ai_clock["started"] is not None and self._ai_clock["finished"] is None:
                self._ai_finish_current()
                self._ai_clock["finished"] = elapsed
        if 0 <= index < len(self._stages) and self._stages[index]["state"] == "waiting":
            self._close_running_stage()
            self._stages[index]["state"] = "running"
            self._stage_started = time.monotonic()
            self._log.append(STAGES[index], "stage", f"開始:{STAGES[index]}")
        self.scanTick.emit()

    def _ai_finish_current(self) -> None:
        clock = self._ai_clock
        if clock.get("current") and clock.get("fresh"):
            clock["doneLines"] += int(self._scan_plan.get("loc", {}).get(clock["current"], 0))
        clock.update(current="", fresh=False)

    def _on_detail(self, event: dict) -> None:
        index = next((i for i, st in enumerate(self._stages) if st["state"] == "running"), -1)
        if index < 0:
            return
        st, kind, text = self._stages[index], event.get("type"), event.get("text", "")
        target = event.get("path", "")
        if kind == "files":
            self._set_neuro(event.get("files", []), [], None, level=0, reveal=False)
        elif kind == "graph":
            self._connect_neuro(event.get("links", []))
        elif kind == "item" and target and st["name"] == "AI 審查":
            self._ai_finish_current()
            self._ai_clock.update(current=target, fresh="沿用" not in text)
        if kind == "item" and target:
            self._focus_neuro(target, st["name"])
        elif kind == "note" and target and event.get("level") == "found":
            self._neuro.update(target, hot=True)
        self._update_stage(st, kind, text, event)
        if not self._refresh.isActive():
            self._refresh.start()

    def _focus_neuro(self, target: str, stage: str) -> None:
        """目前在處理的那個節點:解析完亮到 1,資料流分析完 2,AI 審查完 3。"""
        level = {"解析程式": 1, "資料流與資料庫分析": 2, "AI 審查": 3}.get(stage, 0)
        if self._neuro_focus and self._neuro_focus != target:
            self._neuro.update(self._neuro_focus, focus=False)
        self._neuro_focus = target
        self._neuro.update(target, focus=True, level=max(level, self._neuro.block(target).get("level", 0)))
        self.neuroGrown.emit()

    def _update_stage(self, st: dict, kind: str, text: str, event: dict) -> None:
        """把檢測的細節寫進這個階段:進度、找到幾個、結果,以及檢測過程的紀錄。"""
        if kind == "item":
            total = max(int(event.get("total") or 0), 1)
            done = int(event.get("done") or 0)
            st.update(detail=text, done=done, total=total, fraction=min(max((done - 1) / total, 0.0), 1.0))
            self._log.append(st["name"], "item", f"({done}/{total}) {text}")
        elif kind == "note":
            level = event.get("level", "info")
            if level == "found":
                st["found"] += 1
            self._log.append(st["name"], level, text)
        elif kind == "result":
            st.update(result=text, state="skipped" if event.get("skipped") else "done", fraction=1.0,
                      seconds=round(time.monotonic() - self._stage_started, 1))
            self._log.append(st["name"], "result", text)

    def _on_success(self, scan_id: int) -> None:
        self._cancelling = False             # 按取消的同時剛好做完了:照常顯示結果
        self._worker = None
        self._scan_root = ""
        self._close_running_stage()
        self._log.append("", "result", "檢測完成。")
        self._page = "overview"
        try:
            seconds = {st["name"]: float(st.get("seconds", 0.0)) for st in self._stages if st["state"] == "done"}
            if seconds:
                self._store.patch_scan_extra(scan_id, stageSeconds=seconds, purpose=self._scan_purpose)
            self._timing_rev += 1
            self.loadScan(scan_id)
            self._finish_run("partial" if self._extra("analysisErrors", []) else "succeeded", scan_id=scan_id)
            self._reconcile_loop(scan_id)
            self._remember_away_result(scan_id)
            _alert_if_away()
            if self._scan_purpose == "verify":
                self._page = "findings"                  # 確認修改的檢測:做完直接回到問題頁看結果
                self._findings_mode = "progress"
                self.changed.emit()
        except Exception as exc:                               # noqa: BLE001 - never leave the UI stuck on "scanning"
            self._fail(f"{type(exc).__name__}: {exc}")

    def _remember_away_result(self, scan_id: int, away: bool | None = None) -> None:
        """使用者在別的程式時檢測做完了(工作列在閃):記下這次的結果,點回來時用一句話說(第 17 代)。"""
        if away is None:
            away = QGuiApplication.instance() is not None and not _app_active()
        if not away:
            return
        rows = [r for r in self._history_base(scan_id) if r["id"] == scan_id]
        self._away_result = rows[-1] if rows else None

    def _on_app_state(self, state) -> None:
        """回到 Argus 時,說離開時做完的那次檢測的結果(只說一次)。"""
        if state != Qt.ApplicationState.ApplicationActive or not self._away_result:
            return
        r, self._away_result = self._away_result, None
        self._say(f"你離開時檢測做完了:新出現 {r['newCount']} 個、修好 {r['fixedCount']} 個,評級 {r['grade'] or '-'}。")

    def _on_cancelled(self) -> None:
        self._worker = None
        self._cancelling = False
        self._scan_root = ""
        self._grow.stop()
        if self._scan:
            self._set_neuro(self._files, neuro_data.links_from_graph(self._scan["graph"]), self._rows, level=3,
                            reveal=True)
        self._audit("scan_cancelled", mode=self._mode)
        self._finish_run("cancelled", error="使用者取消了檢測,沒有儲存這次的結果。")
        self._log.append("", "warn", "檢測已取消,沒有儲存結果。")
        self._state = "results" if self._scan else "empty"
        self._say("已取消檢測,沒有儲存這次的結果。")

    def _fail(self, message: str) -> None:
        _alert_if_away()
        worker = self._worker
        detail = dict(getattr(worker, "failure", {}) or {}) if worker is not None else {}
        detail.setdefault("message", message)
        detail.setdefault("stage", self._stage)
        self._error_detail = detail
        self._record_failure(detail)
        self._worker = None
        self._cancelling = False
        self._scan_root = ""
        self._grow.stop()
        self._log.append("", "warn", f"檢測失敗:{message}")
        self._state, self._error = "error", message
        self.changed.emit()

    def wait_for_scan(self, timeout_ms: int = 60_000) -> None:
        """測試用:等背景工作結束。"""
        if self._worker is not None:
            self._worker.wait(timeout_ms)
        if self._preview_worker is not None and self._preview["busy"]:
            self._preview_worker.wait(timeout_ms)
        if self._question_worker is not None:
            self._question_worker.wait(timeout_ms)
        if self._trial_worker is not None:
            self._trial_worker.wait(timeout_ms)
