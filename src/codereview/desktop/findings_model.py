"""問題清單的 Qt 資料模型,支援依嚴重度與關鍵字篩選。"""
from __future__ import annotations

from PySide6.QtCore import QAbstractListModel, QByteArray, QModelIndex, Qt, Signal, Property

from codereview.checks.catalog import check_for
from codereview.desktop.insights import CATEGORY_LABELS
from codereview.findings.merge import label as also_label
from codereview.models import SEVERITY_LABELS
from codereview.reports.review_guide import label_of, label_text

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
STATUS_LABELS = {"new": "新增", "persisting": "還沒處理", "reappeared": "復發"}
MARK_LABELS = {"false_positive": "已標記誤報", "accepted_risk": "已接受風險", "no_change": "不值得修改,已結案"}
SOURCE_LABELS = {"ruff": "Ruff", "bandit": "Bandit", "radon": "複雜度", "architecture": "架構",
                 "ai": "AI", "parser": "解析器", "behaviour": "行為比對", "tests": "專案測試", "taint": "資料流分析", "logic": "邏輯檢查", "deep": "結構檢查", "supply": "套件宣告", "quality": "結構推測", "custom": "專案自訂規則", "import": "匯入"}

ROLES = ["fingerprint", "severity", "severityLabel", "ruleId", "title", "message", "risk",
         "suggestion", "cwe", "filePath", "line", "location", "symbol", "source", "sourceLabel",
         "confidence", "status", "statusLabel", "mark", "markLabel", "snippet", "counted",
         "category", "categoryLabel", "lineEnd", "author", "owner", "streak", "ageDays", "overdue", "snoozedUntil", "markDays", "reviewDue",
         "phase", "phaseLabel", "round", "resolution", "resolutionLabel", "reply", "waiting", "gone",
         "followup", "instruction", "reference", "attempts", "stuck", "parked"]
TRANSLATED = ("title", "message", "risk", "suggestion")      # 跟著介面語言顯示的欄位(規則產生的有英文與简体中文)
PHASE_LABELS = {"plan": "待處理", "do": "修改中", "check": "等重新檢測", "act": "已解決"}
RESOLUTION_LABELS = {"fixed": "已修好", "false_positive": "誤報", "accepted_risk": "接受風險", "no_change": "不值得修改"}


def _row(d: dict, authors: dict | None = None, streaks: dict | None = None, owners: dict | None = None) -> dict:
    counted = bool(d["verified"]) and not d["mark"]
    return {
        "fingerprint": d["fingerprint"], "severity": d["severity"],
        "severityLabel": SEVERITY_LABELS[d["severity"]], "ruleId": d["rule_id"],
        # 同一行另一個工具也回報、合進這一個的規則,例如「Bandit B602」(第 38 代 R4-1;工具名稱與代號不分語言)
        "alsoReported": also_label(d.get("also_reported")),
        "reviewLabel": label_text(label_of(d)),
        "title": d["title"], "message": d["message"], "risk": d.get("risk", ""),
        "suggestion": d.get("suggestion", ""), "cwe": d.get("cwe", ""),
        "filePath": d["file_path"], "line": d["line_start"],
        "location": f"{d['file_path']}:{d['line_start']}", "symbol": d.get("symbol", ""),
        "source": d["source"], "sourceLabel": SOURCE_LABELS.get(d["source"], d["source"]),
        "confidence": float(d.get("confidence", 1.0)), "status": d.get("status", "new"),
        "statusLabel": STATUS_LABELS.get(d.get("status", "new"), d.get("status", "")),
        "mark": d["mark"], "markLabel": MARK_LABELS.get(d["mark"], ""),
        "snippet": d.get("snippet", ""), "counted": counted,
        "category": d["category"], "categoryLabel": CATEGORY_LABELS.get(d["category"], d["category"]),
        "lineEnd": d.get("line_end", d["line_start"]), "verified": bool(d["verified"]),
        "author": (authors or {}).get(d["file_path"], ""), "owner": (owners or {}).get(d["file_path"], ""), "streak": (streaks or {}).get(d["fingerprint"], 1),
        "check": check_for(d),
        "firstVersion": d.get("firstVersion", 0), "recent": bool(d.get("recent", False)),
        "ageDays": int(d.get("ageDays", 0)), "overdue": bool(d.get("overdue", False)),
        "snoozedUntil": d.get("snoozedUntil", ""),
        "markDays": int(d.get("markDays", 0)), "reviewDue": bool(d.get("reviewDue", False)),
        "tier": d.get("tier", ""), "tierLabel": d.get("tierLabel", ""), "tierBasis": d.get("tierBasis", []),
        "tierSources": d.get("tierSources", []),
        "phase": "plan", "phaseLabel": PHASE_LABELS["plan"], "round": 0, "resolution": "", "resolutionLabel": "",
        "reply": "", "waiting": "", "gone": bool(d.get("gone", False)), "followup": False, "instruction": "", "reference": False, "attempts": 0, "stuck": False, "parked": False,
    }


def _with_state(row: dict, state: dict | None) -> dict:
    if state:
        row.update(phase=state["phase"], phaseLabel=PHASE_LABELS[state["phase"]], round=state.get("round", 0),
                   resolution=state.get("resolution", ""),
                   resolutionLabel=RESOLUTION_LABELS.get(state.get("resolution", ""), ""),
                   reply=state.get("reply", ""), waiting=state.get("waiting", ""),
                   followup=bool(state.get("followup", False)), instruction=state.get("instruction", ""),
                   reference=bool(state.get("reference", False)), attempts=int(state.get("attempts", 0)),
                   stuck=bool(state.get("stuck", False)), parked=bool(state.get("parked", False)))
    return row


def build_rows(findings: list[dict], authors: dict | None = None, streaks: dict | None = None,
               states: dict | None = None, resolved: list[dict] | None = None, owners: dict | None = None) -> list[dict]:
    """清單的每一列,排好順序。只用到傳進來的資料,可以在背景執行緒算(大型專案有幾萬個問題)。"""
    states = states or {}
    rows = [_with_state(_row(d, authors, streaks, owners), states.get(d["fingerprint"])) for d in findings]
    rows += [_with_state(_row({**d, "gone": True, "mark": "", "verified": False}, authors, streaks, owners),
                         states.get(d["fingerprint"], {"phase": "act", "resolution": "fixed"})) for d in resolved or []]
    rows.sort(key=lambda r: (r["gone"], not r["counted"], SEVERITY_ORDER[r["severity"]], r["filePath"], r["line"]))
    return rows


class FindingsModel(QAbstractListModel):
    countChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._all: list[dict] = []
        self._options: dict[str, list[dict]] = {}
        self._visible: list[dict] = []
        self._severity = ""
        self._text = ""
        self._category = self._file = self._symbol = ""
        self._status = ""
        self._source = ""
        self._author = ""
        self._check = ""
        self._view = ""          # "":全部;"open":未解決;"resolved":已解決
        self._phase = ""         # 只看某一個狀態
        self._revision = 0
        self._only: set[str] | None = None   # 只看某一個修改批次的問題
        self.language = "zh_TW"              # 介面語言:標題依它顯示(規則產生的標題有英文與简体中文)

    # --- Qt model API ---
    def rowCount(self, parent: QModelIndex | None = None) -> int:
        return 0 if parent is not None and parent.isValid() else len(self._visible)

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._visible):
            return None
        name = ROLES[role - Qt.UserRole - 1] if role > Qt.UserRole else "title"
        value = self._visible[index.row()][name]
        if name in TRANSLATED and self.language != "zh_TW":
            from codereview.desktop import sentences

            if name == "title":
                return sentences.finding_title(value, self.language)
            return sentences.finding_text(value, self.language)
        return value

    def set_language(self, code: str) -> None:
        """換介面語言:已經在畫面上的列,標題跟著換。給介面代碼(ja、de…)也可以:換成後端句子的語言(英文),
        和右邊的詳細內容一樣(R7-1)。"""
        from codereview.desktop.i18n import content_language, resolve

        code = content_language(resolve(code))
        if code == self.language:
            return
        self.language = code
        if self._text:                              # 關鍵字也比對翻譯過的標題:換語言要重新篩選
            self._refresh()
        elif self._visible:
            roles = [Qt.UserRole + 1 + ROLES.index(name) for name in TRANSLATED]
            self.dataChanged.emit(self.index(0), self.index(len(self._visible) - 1), roles)

    def roleNames(self):
        return {Qt.UserRole + 1 + i: QByteArray(name.encode()) for i, name in enumerate(ROLES)}

    def _get_count(self) -> int:
        return len(self._visible)

    count = Property(int, _get_count, notify=countChanged)

    # --- 給 Backend 使用 ---
    def set_findings(self, findings: list[dict], authors: dict | None = None,
                     streaks: dict | None = None, states: dict | None = None, resolved: list[dict] | None = None,
                     owners: dict | None = None) -> None:
        """findings:這次檢測的問題;states:每個問題在修改循環的狀態;resolved:已經修好、不在清單裡的問題;
        owners:每個檔案的負責人(CODEOWNERS),和 build_rows 一樣往下傳。"""
        self.set_rows(build_rows(findings, authors, streaks, states, resolved, owners))

    def set_rows(self, rows: list[dict]) -> None:
        """換上 build_rows 算好的列(清單只重排一次)。"""
        self._all = rows
        self._options: dict[str, list[dict]] = {}       # 來源、負責人的選單:換一份清單才重算
        self._refresh()

    def clear_filters(self) -> None:
        """篩選、檢視、批次全部回到預設,但先不重排:接著換上新的列時才一起重排一次。"""
        self._severity = self._text = self._status = self._source = self._author = self._check = ""
        self._category = self._file = self._symbol = ""
        self._view = self._phase = ""
        self._only = None

    def set_filter(self, severity: str, text: str, status: str = "", source: str = "",
                   author: str = "", check: str = "", category: str = "", file: str = "", symbol: str = "") -> None:
        self._category, self._file, self._symbol = category, file.lower(), symbol.lower()
        self._severity, self._text = severity, text.strip().lower()
        self._status, self._source, self._author, self._check = status, source, author, check
        self._refresh()

    def set_view(self, view: str, phase: str | None = None) -> None:
        self._view = view if view in ("", "open", "fresh", "followup", "resolved", "reference", "parked") else ""
        if phase is not None:
            self._phase = phase if phase in PHASE_LABELS else ""
        self._refresh()

    def set_only(self, fingerprints: set[str] | None) -> None:
        self._only = fingerprints
        self._refresh()

    def only(self) -> bool:
        return self._only is not None

    def revision(self) -> int:
        """清單每次重排、重篩就加一;用來判斷依清單算出來的東西要不要重算。"""
        return self._revision

    def view(self) -> str:
        return self._view

    def phase(self) -> str:
        return self._phase

    def all_rows(self) -> list[dict]:
        return list(self._all)

    def update_states(self, states: dict) -> None:
        for row in self._all:
            _with_state(row, states.get(row["fingerprint"]))
        self._refresh()

    def index_of(self, fingerprint: str) -> int:
        for i, row in enumerate(self._visible):
            if row["fingerprint"] == fingerprint:
                return i
        return -1

    def authors(self) -> list[dict]:
        if "authors" not in self._options:
            self._options["authors"] = self._authors()
        return list(self._options["authors"])

    def _authors(self) -> list[dict]:
        names = sorted({row["author"] for row in self._all if row["author"]}
                       | {owner for row in self._all for owner in row.get("owner", "").split()})   # 第 7 代:CODEOWNERS 的負責人
        return [{"value": "", "text": "所有負責人"}] + [{"value": n, "text": n} for n in names]

    def sources(self) -> list[dict]:
        if "sources" not in self._options:
            self._options["sources"] = self._sources()
        return list(self._options["sources"])

    def _sources(self) -> list[dict]:
        seen = {}
        for row in self._all:
            seen.setdefault(row["source"], row["sourceLabel"])
        return [{"value": "", "text": "所有來源"}] + [{"value": k, "text": v} for k, v in sorted(seen.items())]

    def rows(self) -> list[dict]:
        """目前篩選條件下看得到的問題。"""
        return list(self._visible)

    def row_at(self, index: int) -> dict:
        return self._visible[index] if 0 <= index < len(self._visible) else {}

    def apply_mark(self, fingerprint: str, mark: str) -> None:
        for row in self._all:
            if row["fingerprint"] == fingerprint:
                row["mark"], row["markLabel"] = mark, MARK_LABELS.get(mark, "")
                row["counted"] = not mark and row["verified"]
                if mark:
                    _with_state(row, {**row, "phase": "act", "resolution": mark, "round": row["round"], "followup": False})
                elif row["phase"] == "act" and not row["gone"]:
                    _with_state(row, {**row, "phase": "plan", "resolution": "", "round": row["round"]})
        self._refresh()

    def _refresh(self) -> None:
        def keep(r: dict) -> bool:
            if self._view == "open" and (r["phase"] == "act" or r["reference"]):
                return False
            if self._view == "reference" and not r["reference"]:
                return False
            if self._view == "parked" and not r["parked"]:
                return False
            if self._view == "fresh" and (r["phase"] != "plan" or r["followup"] or r["parked"] or r["reference"]):
                return False                                     # 待處理:還沒派給代理的確認問題
            if self._phase and r["reference"]:
                return False
            if self._view == "resolved" and r["phase"] != "act":
                return False
            if self._view == "followup" and not r["followup"]:
                return False
            if self._only is not None and r["fingerprint"] not in self._only:
                return False
            if self._phase and r["phase"] != self._phase:
                return False
            if self._status and r["gone"]:
                return False
            if self._severity and r["severity"] != self._severity:
                return False
            if self._category and r["category"] != self._category:
                return False
            if self._file and self._file not in r["filePath"].lower():
                return False
            if self._symbol and self._symbol not in (r["symbol"] or "").lower():
                return False
            if self._source and r["source"] != self._source:
                return False
            if self._author and r["author"] != self._author and self._author not in r.get("owner", "").split():
                return False
            if self._check and r["check"] != self._check:
                return False
            if self._status == "marked" and not r["mark"]:
                return False
            if self._status == "recent" and (not r["recent"] or r["mark"]):
                return False
            if (self._status == "snoozed") != bool(r["snoozedUntil"]):
                return False                                  # 暫緩中的只在「暫緩中」看得到(第 7 代)
            if self._status == "overdue" and not r["overdue"]:
                return False
            if self._status == "review" and not r["reviewDue"]:
                return False
            if self._status not in ("", "marked", "recent", "overdue", "snoozed", "review") and (r["status"] != self._status or r["mark"]):
                return False
            if self._text:
                title = r["title"]
                if self.language != "zh_TW":       # 畫面上看到的是翻譯過的標題:照著輸入的關鍵字也要找得到
                    from codereview.desktop import sentences

                    title = f"{title} {sentences.finding_title(title, self.language)}"
                haystack = f"{title} {r['location']} {r['symbol']} {r['ruleId']}".lower()
                return self._text in haystack
            return True

        self._revision += 1
        self.beginResetModel()
        self._visible = [r for r in self._all if keep(r)]
        self.endResetModel()
        self.countChanged.emit()
