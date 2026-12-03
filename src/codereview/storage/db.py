"""本系統自己的資料庫(SQLite)。存放位置在使用者資料夾,不寫入被檢測專案。"""
from __future__ import annotations

import getpass
import hashlib
import json
import threading
import os
import sys
import socket
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import (Boolean, Float, ForeignKey, Integer, String, Text, UniqueConstraint, case, null,
                        create_engine, func, inspect, select, text)
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, defer, mapped_column

from codereview.models import Finding, SourceFile

_AUDIT_LOCK = threading.RLock()     # 稽核鏈:同一個行程裡讀上一筆與寫新的一筆不能交錯


def _compacted_column():
    """「只留摘要」的欄位:這一筆的 extra_json 是合法 JSON 才讀(舊紀錄可能不是),不合法的只有那一筆當成沒有;
    不會因為一筆壞掉就讓整個專案都改走不看 compacted 的查詢。"""
    return case((func.json_valid(Scan.extra_json) == 1, func.json_extract(Scan.extra_json, "$.compacted")), else_=null())


def _now() -> datetime:
    return datetime.now(timezone.utc)


def data_dir() -> Path:
    if os.environ.get("CODEREVIEW_HOME"):
        return Path(os.environ["CODEREVIEW_HOME"])
    if os.environ.get("LOCALAPPDATA"):                                          # Windows
        return Path(os.environ["LOCALAPPDATA"]) / "CodeReviewApp"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "CodeReviewApp"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "CodeReviewApp"


def _json_atom(kind: str, value):
    """SQLite 的 json_each 交回來的一個值換回 Python:物件與陣列是 JSON 文字,true/false 是 1/0。"""
    if kind in ("object", "array"):
        return json.loads(value)
    if kind in ("true", "false"):
        return kind == "true"
    return None if kind == "null" else value


def _key(root: Path | str) -> str:
    return str(Path(root).resolve())


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    root_path: Mapped[str] = mapped_column(String(1024), unique=True)
    name: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(default=_now)
    settings_json: Mapped[str] = mapped_column(Text, default="{}")   # 顯示名稱、預設檢測方式、排除的資料夾


class Scan(Base):
    __tablename__ = "scans"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    started_at: Mapped[datetime]
    finished_at: Mapped[datetime] = mapped_column(default=_now)
    mode: Mapped[str] = mapped_column(String(16))
    health_score: Mapped[float] = mapped_column(Float)
    loc: Mapped[int] = mapped_column(Integer)
    file_count: Mapped[int] = mapped_column(Integer)
    readonly_ok: Mapped[bool] = mapped_column(Boolean)
    changed_files: Mapped[str] = mapped_column(Text, default="[]")
    ai_input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    ai_output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)
    graph_json: Mapped[str] = mapped_column(Text, default="{}")
    diff_json: Mapped[str] = mapped_column(Text, default="null")
    extra_json: Mapped[str] = mapped_column(Text, default="{}")   # 資料流、資料庫結構、門檻、摘要等


class FileRow(Base):
    __tablename__ = "files"
    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    path: Mapped[str] = mapped_column(String(1024))
    language: Mapped[str] = mapped_column(String(32))
    sha256: Mapped[str] = mapped_column(String(64))
    loc: Mapped[int] = mapped_column(Integer)


# 一次檢測的問題分成哪幾種(歷史頁用)
# fresh:這次新出現(含復發)而且算進數字的(確認的、沒有標記的),和總覽「新出現」同一批(第 38 代 R8-1)
EMPTY_TALLY = {"open": 0, "open_critical": 0, "open_high": 0, "marked": 0, "reference": 0, "fresh": 0}


class FindingRow(Base):
    __tablename__ = "findings"
    id: Mapped[int] = mapped_column(primary_key=True)
    scan_id: Mapped[int] = mapped_column(ForeignKey("scans.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    rule_id: Mapped[str] = mapped_column(String(64))
    source: Mapped[str] = mapped_column(String(32))
    category: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(16))
    confidence: Mapped[float] = mapped_column(Float)
    title: Mapped[str] = mapped_column(Text)
    message: Mapped[str] = mapped_column(Text)
    risk: Mapped[str] = mapped_column(Text, default="")
    suggestion: Mapped[str] = mapped_column(Text, default="")
    cwe: Mapped[str] = mapped_column(String(32), default="")
    file_path: Mapped[str] = mapped_column(String(1024))
    line_start: Mapped[int] = mapped_column(Integer)
    line_end: Mapped[int] = mapped_column(Integer)
    symbol: Mapped[str] = mapped_column(String(512), default="")
    snippet: Mapped[str] = mapped_column(Text, default="")
    verified: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[str] = mapped_column(String(16), default="new")
    mark: Mapped[str] = mapped_column(String(32), default="")
    also_reported: Mapped[str] = mapped_column(Text, default="")      # findings/merge.py:同一行另一個工具也回報了的規則


class AuditRow(Base):
    """稽核紀錄。每一筆帶著前一筆的雜湊,串成一條鏈:改掉或刪掉中間任何一筆,後面的雜湊都會對不上。"""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[str] = mapped_column(String(40))          # ISO 時間(UTC)。存字串,雜湊才不受資料庫時間格式影響
    actor: Mapped[str] = mapped_column(String(255))      # 作業系統的使用者名稱@電腦名稱
    action: Mapped[str] = mapped_column(String(64))
    target: Mapped[str] = mapped_column(String(1024), default="")
    detail_json: Mapped[str] = mapped_column(Text, default="{}")
    prev_hash: Mapped[str] = mapped_column(String(64), default="")
    hash: Mapped[str] = mapped_column(String(64))


AUDIT_ACTIONS = {
    "scan": "完成檢測", "scan_cancelled": "取消檢測", "mark": "標記問題", "unmark": "取消標記",
    "project_settings": "變更專案設定", "settings": "變更程式設定", "api_key_saved": "儲存 AI 金鑰",
    "api_key_removed": "移除 AI 金鑰", "export": "匯出", "diagnostics_export": "匯出診斷包", "backup": "備份檢測紀錄", "retention_cleanup": "清理舊紀錄", "restore_staged": "準備從備份還原",
    "project_added": "新增專案", "project_removed": "移除專案",
    "ai_egress": "送出程式碼給 AI", "ai_question": "AI 問答", "trial": "用模擬資料執行", "benchmark": "執行準確度題庫",
    "audit_export": "匯出稽核紀錄", "seedtest": "執行植入測試", "import_fix_report": "匯入修改回報",
    "review_fix_report": "AI 答覆修改回報", "fix_loop_rescan": "重新檢測對帳",
    "knowledge_add": "新增檢測方法", "knowledge_status": "變更檢測方法的狀態", "ai_answer_feedback": "評價 AI 的回答", "scheduled_scan": "定時檢測", "auto_scan": "檔案改了自動檢測", "answer_note": "問答筆記", "snooze": "暫緩問題", "sarif_import": "匯入其他工具的結果",
}


def local_time(value: str, length: int = 16) -> str:
    """資料庫裡的時間是 UTC;顯示給人看的時候換成這台電腦的當地時間。回傳「2026-11-23 13:10」這樣的文字。"""
    if not value:
        return ""
    try:
        moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return value.replace("T", " ")[:length]
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone().strftime("%Y-%m-%d %H:%M:%S")[:length]


_DURATION_UNITS = {"zh_TW": ("秒", "分", "小時"), "zh_CN": ("秒", "分", "小时"), "en": ("sec", "min", "hr")}


def duration_text(seconds: float, language: str = "zh_TW") -> str:
    """把秒數寫成人看的:「45 秒」「3 分 05 秒」「1 小時 12 分」。
    language 是介面的內容語言(zh_TW、zh_CN、en):English 是「45 sec」「3 min 05 sec」「1 hr 12 min」。"""
    sec, minute, hour = _DURATION_UNITS.get(language, _DURATION_UNITS["en"] if language else _DURATION_UNITS["zh_TW"])
    seconds = int(round(seconds))
    if seconds < 60:
        return f"{seconds} {sec}"
    if seconds < 3600:
        return f"{seconds // 60} {minute} {seconds % 60:02d} {sec}"
    return f"{seconds // 3600} {hour} {seconds % 3600 // 60:02d} {minute}"


def _actor() -> str:
    try:
        return f"{getpass.getuser()}@{socket.gethostname()}"
    except Exception:  # noqa: BLE001 - 取不到名稱時仍然要能記錄
        return "unknown"


def _audit_hash(prev_hash: str, at: str, actor: str, action: str, target: str, detail_json: str) -> str:
    raw = "\x1f".join((prev_hash, at, actor, action, target, detail_json))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class FixEntry(Base):
    """修改循環的一筆紀錄。一個問題從派工、代理回答、確認、回覆到重新檢測,每一步一筆,依序排下來就是它的對話。

    role:task(派給代理)、agent(代理的回答)、ai(AI 的答覆)、decision(套用後的決定)、rescan(重新檢測的結果)。
    """
    __tablename__ = "fix_entries"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    round: Mapped[int] = mapped_column(Integer, default=1)
    role: Mapped[str] = mapped_column(String(16))
    kind: Mapped[str] = mapped_column(String(32), default="")
    text: Mapped[str] = mapped_column(Text, default="")
    data_json: Mapped[str] = mapped_column(Text, default="{}")
    scan_id: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(default=_now)


class FixBatch(Base):
    """一次匯出的修改包(修改批次):批次編號、第幾輪、任務數、匯出與匯入的檔案與時間、確認與重新檢測的結果。"""
    __tablename__ = "fix_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    batch_id: Mapped[str] = mapped_column(String(64), index=True)
    round: Mapped[int] = mapped_column(Integer, default=1)
    scan_id: Mapped[int] = mapped_column(Integer, default=0)
    tasks: Mapped[int] = mapped_column(Integer, default=0)
    worksheet: Mapped[str] = mapped_column(String(1024), default="")
    exported_at: Mapped[datetime] = mapped_column(default=_now)
    report_file: Mapped[str] = mapped_column(String(1024), default="")
    imported_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    summary_json: Mapped[str] = mapped_column(Text, default="{}")


class FindingMark(Base):
    __tablename__ = "finding_marks"
    __table_args__ = (UniqueConstraint("project_id", "fingerprint"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"))
    fingerprint: Mapped[str] = mapped_column(String(64))
    mark: Mapped[str] = mapped_column(String(32))
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=_now)


class ScanRun(Base):
    """每一次按下開始檢測就有一筆,不管成功、失敗、取消,或是程式被關掉而中斷。

    scan_id 只有成功時才有(那一次存下來的檢測結果)。scope 是 full(全專案)或 modules(按模組);
    modules 是這次檢測的模組;files 是實際檢查的檔案數;error 是一行的錯誤說明,detail 是完整的細節
    (出錯的步驟、檔案、呼叫堆疊)。
    """
    __tablename__ = "scan_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    started_at: Mapped[datetime] = mapped_column(default=_now)
    finished_at: Mapped[datetime | None] = mapped_column(nullable=True, default=None)
    mode: Mapped[str] = mapped_column(String(16))
    scope: Mapped[str] = mapped_column(String(16), default="full")
    modules_json: Mapped[str] = mapped_column(Text, default="[]")
    files: Mapped[int] = mapped_column(Integer, default=0)
    skip_clean: Mapped[bool] = mapped_column(Boolean, default=False)
    outcome: Mapped[str] = mapped_column(String(16), default="running")      # running/succeeded/partial/failed/cancelled/interrupted
    scan_id: Mapped[int | None] = mapped_column(Integer, nullable=True, default=None)
    stage: Mapped[str] = mapped_column(String(64), default="")
    error: Mapped[str] = mapped_column(Text, default="")
    detail: Mapped[str] = mapped_column(Text, default="")


class AICacheRow(Base):
    __tablename__ = "ai_cache"
    cache_key: Mapped[str] = mapped_column(String(64), primary_key=True)
    response_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(default=_now)


def _row_dict(row) -> dict:
    return {c.key: getattr(row, c.key) for c in row.__table__.columns if c.key not in ("id", "scan_id")}


class _AICacheView:
    def __init__(self, engine):
        self.engine = engine

    def get(self, key: str):
        with Session(self.engine) as session:
            row = session.get(AICacheRow, key)
            return json.loads(row.response_json) if row else None

    def set(self, key: str, value) -> None:
        with Session(self.engine) as session:
            session.merge(AICacheRow(cache_key=key, response_json=json.dumps(value, ensure_ascii=False)))
            session.commit()


class Store:
    def __init__(self, url: str | None = None):
        url = url or os.environ.get("CODEREVIEW_DB_URL") or None
        if url is None:
            home = data_dir()
            home.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{(home / 'codereview.db').as_posix()}"
        connect_args = {"check_same_thread": False} if url.startswith("sqlite") else {}
        self.engine = create_engine(url, connect_args=connect_args)
        Base.metadata.create_all(self.engine)
        self._migrate()
        self.ai_cache = _AICacheView(self.engine)
        self._settings_cache: dict[str, str] = {}

    def _migrate(self) -> None:
        """舊版資料庫補上後來新增的欄位。"""
        columns = {c["name"] for c in inspect(self.engine).get_columns("scans")}
        if "extra_json" not in columns:
            with self.engine.begin() as connection:
                connection.execute(text("ALTER TABLE scans ADD COLUMN extra_json TEXT DEFAULT '{}'"))
        if "settings_json" not in {c["name"] for c in inspect(self.engine).get_columns("projects")}:
            with self.engine.begin() as connection:
                connection.execute(text("ALTER TABLE projects ADD COLUMN settings_json TEXT DEFAULT '{}'"))
        if "also_reported" not in {c["name"] for c in inspect(self.engine).get_columns("findings")}:
            # 第 38 代 R4-1:同一行另一個工具也回報了的規則。舊的紀錄是空字串;舊版程式讀不到這一欄也不影響
            with self.engine.begin() as connection:
                connection.execute(text("ALTER TABLE findings ADD COLUMN also_reported TEXT DEFAULT ''"))

    def _project_id(self, session: Session, root, create: bool) -> int | None:
        key = _key(root)
        project = session.scalar(select(Project).where(Project.root_path == key))
        if project is None and create:
            project = Project(root_path=key, name=Path(key).name)
            session.add(project)
            session.flush()
        return project.id if project else None

    # ---------- 每一次檢測的紀錄 ----------
    def start_run(self, root, *, mode: str, scope: str = "full", modules: list[str] | None = None, files: int = 0,
                  skip_clean: bool = False) -> int:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            run = ScanRun(project_id=project_id, mode=mode, scope=scope, modules_json=json.dumps(modules or [], ensure_ascii=False),
                          files=files, skip_clean=skip_clean)
            session.add(run)
            session.commit()
            return run.id

    def finish_run(self, run_id: int, outcome: str, *, scan_id: int | None = None, error: str = "", detail: str = "",
                   stage: str = "", files: int | None = None) -> None:
        with Session(self.engine) as session:
            run = session.get(ScanRun, run_id)
            if run is None:
                return
            run.outcome, run.finished_at, run.scan_id = outcome, _now(), scan_id
            run.error, run.detail, run.stage = error[:4000], detail[:200_000], stage[:64]
            if files is not None:
                run.files = files
            session.commit()

    def close_interrupted_runs(self) -> int:
        """還標著「執行中」的紀錄:那次檢測沒有正常結束(程式被關掉或當掉)。開程式時呼叫一次。"""
        with Session(self.engine) as session:
            runs = list(session.scalars(select(ScanRun).where(ScanRun.outcome == "running")))
            for run in runs:
                run.outcome, run.finished_at = "interrupted", run.finished_at or _now()
                run.error = run.error or "檢測沒有正常結束:程式在檢測途中被關掉,或檢測行程當掉了。"
            session.commit()
            return len(runs)

    def runs_of(self, root, limit: int = 200) -> list[dict]:
        """這個專案每一次檢測的紀錄,新的在前。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            if project_id is None:
                return []
            runs = session.scalars(select(ScanRun).where(ScanRun.project_id == project_id)
                                   .order_by(ScanRun.id.desc()).limit(limit))
            return [{"id": r.id, "started_at": r.started_at.isoformat(timespec="seconds"),
                     "finished_at": r.finished_at.isoformat(timespec="seconds") if r.finished_at else "",
                     "seconds": int((r.finished_at - r.started_at).total_seconds()) if r.finished_at else 0,
                     "mode": r.mode, "scope": r.scope, "modules": json.loads(r.modules_json or "[]"), "files": r.files,
                     "skip_clean": r.skip_clean, "outcome": r.outcome, "scan_id": r.scan_id, "stage": r.stage,
                     "error": r.error, "detail": r.detail} for r in runs]

    def save_scan(self, root, *, mode: str, files: list[SourceFile], findings: list[Finding],
                  health: float, readonly_changed: list[str], usage, graph: dict,
                  diff_summary: dict | None, fixed: list[dict], started_at: datetime,
                  extra: dict | None = None) -> int:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            diff = None if diff_summary is None else {"summary": diff_summary, "fixed": fixed}
            scan = Scan(
                project_id=project_id, started_at=started_at, mode=mode, health_score=health,
                loc=sum(f.loc for f in files), file_count=len(files),
                readonly_ok=not readonly_changed, changed_files=json.dumps(readonly_changed),
                ai_input_tokens=usage.input_tokens, ai_output_tokens=usage.output_tokens,
                cost_usd=usage.cost_usd, graph_json=json.dumps(graph, ensure_ascii=False),
                diff_json=json.dumps(diff, ensure_ascii=False),
                extra_json=json.dumps(extra or {}, ensure_ascii=False),
            )
            session.add(scan)
            session.flush()
            session.add_all(FileRow(scan_id=scan.id, path=f.path, language=f.language,
                                    sha256=f.sha256, loc=f.loc) for f in files)
            session.add_all(FindingRow(scan_id=scan.id, **f.to_dict()) for f in findings)
            session.commit()
            return scan.id

    def latest_scan_id(self, root) -> int | None:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            if project_id is None:
                return None
            return session.scalar(select(func.max(Scan.id)).where(Scan.project_id == project_id))

    def findings_of(self, scan_id: int) -> list[dict]:
        """一次檢測的全部問題(dict)。直接讀欄位,不建立 ORM 物件:大型專案有三萬多筆,
        建立物件再轉 dict 要一秒半,而且開專案時是在畫面的執行緒上。"""
        table = FindingRow.__table__
        columns = [c for c in table.columns if c.key not in ("id", "scan_id")]
        keys = [c.key for c in columns]
        with self.engine.connect() as connection:
            result = connection.execute(select(*columns).where(table.c.scan_id == scan_id).order_by(table.c.id))
            return [dict(zip(keys, row, strict=True)) for row in result]

    SCORE_COLUMNS = ("fingerprint", "rule_id", "severity", "verified", "confidence")

    def score_rows(self, scan_id: int) -> list[dict]:
        """算分數與各級數量只要的幾個欄位(scoring.live 用得到的)。所有專案的清單用這個:
        整份問題有標題、說明、程式片段,大型專案三萬多筆要上百 MB,讀完釋放了也不會還給系統。"""
        table = FindingRow.__table__
        columns = [table.c[name] for name in self.SCORE_COLUMNS]
        with self.engine.connect() as connection:
            result = connection.execute(select(*columns).where(table.c.scan_id == scan_id))
            return [dict(zip(self.SCORE_COLUMNS, row, strict=True)) for row in result]

    def score_trend(self, root) -> list[float]:
        """這個專案每一次檢測當時的健康分數(舊的在前)。scans_of 也有,但它要逐次統計全部問題,大型專案要零點幾秒。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            return [float(v) for v in session.scalars(select(Scan.health_score).where(Scan.project_id == project_id)
                                                      .order_by(Scan.id))]

    def scan_brief(self, scan_id: int) -> dict:
        """一次檢測的行數、完成時間與品質門檻,不讀整份紀錄(大型專案的紀錄將近 30 MB)。"""
        try:
            with Session(self.engine) as session:
                row = session.execute(select(Scan.loc, Scan.finished_at, func.json_extract(Scan.extra_json, "$.gate"))
                                      .where(Scan.id == scan_id)).first()
        except OperationalError:                   # 舊紀錄不是合法的 JSON:照原本的方式整段讀
            info = self.scan_info(scan_id)
            return {"loc": info["loc"], "finished_at": info["finished_at"], "gate": info["extra"].get("gate", {})}
        if row is None:
            raise KeyError(scan_id)
        loc, finished, gate = row
        return {"loc": loc, "finished_at": finished.isoformat(timespec="seconds"),
                "gate": json.loads(gate) if isinstance(gate, str) else {}}

    def current_findings(self, scan_id: int) -> list[dict]:
        """一次檢測的問題,標記用「現在」的(只有最新一次檢測才套用;舊的檢測保留當時的樣子)。

        檢測之後才做的標記(誤報、接受風險)存在標記表,檢測當時的紀錄沒有。畫面與匯出要看現在的標記,
        不然剛標記完匯出的報表還把它們列成沒處理。
        """
        rows = self.findings_of(scan_id)
        root = self.scan_root(scan_id)
        if rows is not None and self.latest_scan_id(root) == scan_id:
            marks = self.marks(root)
            for d in rows:
                d["mark"] = marks.get(d["fingerprint"], "")
        return rows

    def historic_fingerprints(self, root, before_scan_id: int) -> set[str]:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            query = (select(FindingRow.fingerprint).join(Scan, Scan.id == FindingRow.scan_id)
                     .where(Scan.project_id == project_id, Scan.id < before_scan_id).distinct())
            return set(session.scalars(query))

    def marks(self, root) -> dict[str, str]:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            rows = session.scalars(select(FindingMark).where(FindingMark.project_id == project_id))
            return {r.fingerprint: r.mark for r in rows}

    def mark_dates(self, root) -> dict[str, str]:
        """每個標記是什麼時候做的(ISO 時間;第 12 代:接受風險太久要複查)。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            rows = session.scalars(select(FindingMark).where(FindingMark.project_id == project_id))
            return {r.fingerprint: r.created_at.isoformat(timespec="seconds") if r.created_at else "" for r in rows}

    # ---------- 稽核紀錄 ----------
    def audit(self, action: str, target: str = "", **detail) -> None:
        """記一筆。detail 只放說明用的資料,不要放金鑰或程式碼內容。記錄失敗不能讓原本的操作失敗。"""
        try:
            # 讀最後一筆與寫入要一起做:畫面與背景檢測的執行緒同時記稽核時,鏈才不會分岔
            with _AUDIT_LOCK, Session(self.engine) as session:
                last = session.scalar(select(AuditRow).order_by(AuditRow.id.desc()).limit(1))
                prev_hash = last.hash if last else ""
                at = _now().isoformat(timespec="seconds")
                actor = _actor()
                detail_json = json.dumps(detail, ensure_ascii=False, sort_keys=True, default=str)
                session.add(AuditRow(at=at, actor=actor, action=action, target=str(target), detail_json=detail_json,
                                     prev_hash=prev_hash,
                                     hash=_audit_hash(prev_hash, at, actor, action, str(target), detail_json)))
                session.commit()
        except Exception:  # noqa: BLE001 - 稽核紀錄寫不進去不能擋住使用者的操作
            # 但不能無聲無息:稽核紀錄少一筆是要讓人知道的事
            import logging

            logging.getLogger("codereview.audit").warning("稽核紀錄寫入失敗:%s %s", action, target, exc_info=True)

    def audit_rows(self, limit: int = 300, target: str | None = None) -> list[dict]:
        """最新的在前。target:只看和這個專案有關的。"""
        with Session(self.engine) as session:
            query = select(AuditRow).order_by(AuditRow.id.desc()).limit(limit)
            if target:
                query = select(AuditRow).where(AuditRow.target == str(target)).order_by(AuditRow.id.desc()).limit(limit)
            return [{"id": r.id, "at": local_time(r.at, 19), "actor": r.actor, "action": r.action,
                     "actionLabel": AUDIT_ACTIONS.get(r.action, r.action), "target": r.target,
                     "detail": json.loads(r.detail_json or "{}"), "hash": r.hash}
                    for r in session.scalars(query)]

    def verify_audit(self) -> dict:
        """重新計算整條雜湊鏈。回傳 {ok, count, brokenAt(第一筆不對的編號,0 表示沒有), head(最後一筆的雜湊)}。

        能發現:改了某一筆的內容、刪掉中間的紀錄。不能發現:有資料庫權限的人把整條鏈重新計算;
        所以 head 可以抄下來或匯出存到別的地方,之後拿來比對。
        """
        with Session(self.engine) as session:
            prev_hash, count, broken = "", 0, 0
            for row in session.scalars(select(AuditRow).order_by(AuditRow.id)):
                count += 1
                expected = _audit_hash(prev_hash, row.at, row.actor, row.action, row.target, row.detail_json)
                if not broken and (row.prev_hash != prev_hash or row.hash != expected):
                    broken = row.id
                prev_hash = row.hash
            return {"ok": broken == 0, "count": count, "brokenAt": broken, "head": prev_hash}

    # ---------- 專案 ----------
    def add_project(self, root) -> None:
        with Session(self.engine) as session:
            self._project_id(session, root, create=True)
            session.commit()

    def project_settings(self, root) -> dict:
        """專案設定。畫面每次更新會讀幾十次,所以把讀到的文字留在記憶體,有改才重讀(每次回傳新的一份,改它不會影響別人)。"""
        key = str(root)
        text_value = self._settings_cache.get(key)
        if text_value is None:
            with Session(self.engine) as session:
                project = session.scalar(select(Project).where(Project.root_path == _key(root)))
                text_value = (project.settings_json or "{}") if project else "{}"
            self._settings_cache[key] = text_value
        return json.loads(text_value)

    def set_project_settings(self, root, **changes) -> dict:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            project = session.get(Project, project_id)
            settings = {**json.loads(project.settings_json or "{}"), **changes}
            project.settings_json = json.dumps(settings, ensure_ascii=False)
            session.commit()
            self._settings_cache.clear()
            return settings

    def list_projects(self) -> list[dict]:
        """所有專案,最近檢測過的在前;還沒檢測過的排最後。"""
        with Session(self.engine) as session:
            last = func.max(Scan.id).label("last_scan_id")
            total = func.count(Scan.id).label("scan_count")
            query = (select(Project, last, total).outerjoin(Scan, Scan.project_id == Project.id)
                     .group_by(Project.id).order_by(last.desc().nulls_last(), Project.id.desc()))
            rows = []
            for project, last_scan_id, scan_count in session.execute(query):
                settings = json.loads(project.settings_json or "{}")
                rows.append({"root_path": project.root_path, "name": settings.get("display_name") or project.name,
                             "created_at": project.created_at.isoformat() if project.created_at else "",
                             "last_scan_id": last_scan_id, "scan_count": scan_count, "settings": settings})
            return rows

    def delete_project(self, root) -> None:
        """刪除這個專案在本工具裡的所有紀錄(檢測、問題、標記)。不會碰專案資料夾裡的任何檔案。"""
        self._settings_cache.clear()
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            if project_id is None:
                return
            scan_ids = list(session.scalars(select(Scan.id).where(Scan.project_id == project_id)))
            if scan_ids:
                session.execute(FindingRow.__table__.delete().where(FindingRow.scan_id.in_(scan_ids)))
                session.execute(FileRow.__table__.delete().where(FileRow.scan_id.in_(scan_ids)))
                session.execute(Scan.__table__.delete().where(Scan.id.in_(scan_ids)))
            session.execute(FindingMark.__table__.delete().where(FindingMark.project_id == project_id))
            session.execute(FixEntry.__table__.delete().where(FixEntry.project_id == project_id))
            session.execute(FixBatch.__table__.delete().where(FixBatch.project_id == project_id))
            session.execute(ScanRun.__table__.delete().where(ScanRun.project_id == project_id))   # 每一次執行的紀錄
            session.execute(Project.__table__.delete().where(Project.id == project_id))
            session.commit()

    def mark_details(self, root) -> dict[str, dict]:
        """{指紋: {"mark": 標記, "reason": 理由}}。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            rows = session.scalars(select(FindingMark).where(FindingMark.project_id == project_id))
            return {r.fingerprint: {"mark": r.mark, "reason": r.reason} for r in rows}

    def set_mark(self, root, fingerprint: str, mark: str, reason: str) -> None:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            row = session.scalar(select(FindingMark).where(
                FindingMark.project_id == project_id, FindingMark.fingerprint == fingerprint))
            if row is None:
                session.add(FindingMark(project_id=project_id, fingerprint=fingerprint,
                                        mark=mark, reason=reason))
            else:
                row.mark, row.reason, row.created_at = mark, reason, _now()
            session.commit()

    def add_fix_entries(self, root, entries: list[dict]) -> None:
        """寫入修改循環的紀錄。entries:[{fingerprint, round, role, kind, text, data, scan_id}]。"""
        if not entries:
            return
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            for e in entries:
                session.add(FixEntry(project_id=project_id, fingerprint=e["fingerprint"], round=int(e.get("round", 1)),
                                     role=e["role"], kind=e.get("kind", ""), text=e.get("text", ""),
                                     data_json=json.dumps(e.get("data", {}), ensure_ascii=False),
                                     scan_id=int(e.get("scan_id", 0) or 0)))
            session.commit()

    def add_fix_batch(self, root, batch_id: str, round_no: int, scan_id: int, tasks: int, worksheet: str) -> None:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=True)
            session.add(FixBatch(project_id=project_id, batch_id=batch_id, round=round_no, scan_id=scan_id, tasks=tasks,
                                 worksheet=worksheet))
            session.commit()

    def update_fix_batch(self, root, batch_id: str, report_file: str | None = None, imported: bool = False,
                         **summary) -> None:
        """記下匯入的回報、確認與重新檢測的結果(summary 會合併進原本的內容)。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            row = session.scalar(select(FixBatch).where(FixBatch.project_id == project_id, FixBatch.batch_id == batch_id))
            if row is None:
                return
            if report_file is not None:
                row.report_file = report_file
            if imported:
                row.imported_at = _now()
            merged = json.loads(row.summary_json or "{}")
            for key, value in summary.items():
                if isinstance(value, dict) and isinstance(merged.get(key), dict):
                    merged[key] = {**merged[key], **value}
                else:
                    merged[key] = value
            row.summary_json = json.dumps(merged, ensure_ascii=False)
            session.commit()

    def fix_batches(self, root) -> list[dict]:
        """這個專案的修改批次,依匯出順序。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            if project_id is None:
                return []
            rows = session.scalars(select(FixBatch).where(FixBatch.project_id == project_id).order_by(FixBatch.id))
            return [{"batch": r.batch_id, "round": r.round, "scan_id": r.scan_id, "tasks": r.tasks, "worksheet": r.worksheet,
                     "exported_at": r.exported_at.isoformat() if r.exported_at else "", "report_file": r.report_file,
                     "imported_at": r.imported_at.isoformat() if r.imported_at else "",
                     "summary": json.loads(r.summary_json or "{}")} for r in rows]

    def fix_entries(self, root) -> list[dict]:
        """這個專案修改循環的所有紀錄,依寫入順序。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            if project_id is None:
                return []
            rows = session.scalars(select(FixEntry).where(FixEntry.project_id == project_id).order_by(FixEntry.id))
            return [{"fingerprint": r.fingerprint, "round": r.round, "role": r.role, "kind": r.kind, "text": r.text,
                     "data": json.loads(r.data_json or "{}"), "scan_id": r.scan_id,
                     "at": r.created_at.isoformat() if r.created_at else ""} for r in rows]

    def clear_mark(self, root, fingerprint: str) -> None:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            row = session.scalar(select(FindingMark).where(
                FindingMark.project_id == project_id, FindingMark.fingerprint == fingerprint))
            if row is not None:
                session.delete(row)
                session.commit()

    def files_of(self, scan_id: int) -> list[dict]:
        """一次檢測的全部檔案。跟 findings_of 一樣直接讀欄位:大型專案有六千個檔案,開專案時在畫面的執行緒上讀。"""
        table = FileRow.__table__
        query = (select(table.c.path, table.c.language, table.c.loc, table.c.sha256)
                 .where(table.c.scan_id == scan_id).order_by(table.c.path))
        with self.engine.connect() as connection:
            return [{"path": path, "language": language, "loc": loc, "sha256": sha256}
                    for path, language, loc, sha256 in connection.execute(query)]

    def scan_root(self, scan_id: int) -> str:
        """這次檢測是哪個專案(只讀這一欄;整份紀錄有好幾 MB,解析要零點幾秒)。"""
        with Session(self.engine) as session:
            root = session.scalar(select(Project.root_path).join(Scan, Scan.project_id == Project.id).where(Scan.id == scan_id))
            if root is None:
                raise KeyError(scan_id)
            return root

    def scan_diff(self, scan_id: int):
        """這次檢測和上一次比的結果(只讀這一欄)。"""
        with Session(self.engine) as session:
            text = session.scalar(select(Scan.diff_json).where(Scan.id == scan_id))
            if text is None:
                raise KeyError(scan_id)
            return json.loads(text)

    def scan_info(self, scan_id: int, line_hashes: bool = False) -> dict:
        """一次檢測的紀錄。line_hashes:要不要帶每個檔案每一行的雜湊(只有下一次檢測比對改了哪些行時用得到)。

        大型專案的紀錄有將近 30 MB,其中一半是行的雜湊。json.loads 解一次的整段時間都不放 GIL:
        開專案時在背景讀,畫面的執行緒就停住 0.2 秒。不要雜湊時由 SQLite 先拿掉(SQLite 做事時會放 GIL)。"""
        with Session(self.engine) as session:
            scan = session.get(Scan, scan_id, options=[defer(Scan.extra_json)])
            if scan is None:
                raise KeyError(scan_id)
            project = session.get(Project, scan.project_id)
            return {
                "id": scan.id, "root_path": project.root_path, "mode": scan.mode,
                "started_at": scan.started_at.isoformat(timespec="seconds"),
                "finished_at": scan.finished_at.isoformat(timespec="seconds"),
                "health_score": scan.health_score, "loc": scan.loc, "file_count": scan.file_count,
                "readonly_ok": scan.readonly_ok, "changed_files": json.loads(scan.changed_files),
                "ai_input_tokens": scan.ai_input_tokens, "ai_output_tokens": scan.ai_output_tokens,
                "cost_usd": scan.cost_usd, "graph": json.loads(scan.graph_json),
                "diff": json.loads(scan.diff_json),
                "extra": self._scan_extra(session, scan_id, line_hashes),
            }

    @staticmethod
    def _scan_extra(session, scan_id: int, line_hashes: bool) -> dict:
        # 一個欄位一個欄位解(最大的「可信度」約 10 MB,解 0.04 秒),中間會放 GIL
        query = text("SELECT key, type, value FROM scans, json_each(scans.extra_json)"
                     " WHERE scans.id = :id AND (:skip IS NULL OR key != :skip)")
        values = {"id": scan_id, "skip": None if line_hashes else "lineHashes"}
        try:
            return {key: _json_atom(kind, value) for key, kind, value in session.execute(query, values)}
        except OperationalError:                   # 舊紀錄不是合法的 JSON 時 SQLite 不肯處理:照原本的方式整段解
            session.rollback()
        extra = json.loads(session.scalar(select(Scan.extra_json).where(Scan.id == scan_id)) or "{}")
        if not line_hashes:
            extra.pop("lineHashes", None)
        return extra

    def fingerprint_history(self, root, limit: int = 30) -> list[tuple[int, datetime, set[str]]]:
        """這個專案最近幾次檢測各自有哪些問題指紋,新的在前:[(檢測編號, 完成時間, 指紋集合)]。"""
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            scans = session.execute(select(Scan.id, Scan.finished_at).where(Scan.project_id == project_id)
                                    .order_by(Scan.id.desc()).limit(limit)).all()
            result = []
            for scan_id, finished_at in scans:
                rows = session.scalars(select(FindingRow.fingerprint).where(FindingRow.scan_id == scan_id))
                result.append((scan_id, finished_at, set(rows)))
            return result

    def scans_of(self, root) -> list[dict]:
        with Session(self.engine) as session:
            project_id = self._project_id(session, root, create=False)
            counts = (select(FindingRow.scan_id, func.count(FindingRow.id).label("n"))
                      .group_by(FindingRow.scan_id).subquery())
            # 不讀整份紀錄與圖(大型專案每一次將近 30 MB);只讀「只留摘要」時存下的數量
            def query(kept):
                return (select(Scan, counts.c.n, kept)
                        .options(defer(Scan.extra_json), defer(Scan.graph_json))
                        .outerjoin(counts, counts.c.scan_id == Scan.id)
                        .where(Scan.project_id == project_id).order_by(Scan.id))
            rows, compacted = [], {}
            for s, n, kept in self._rows_or_plain(session, query(_compacted_column()),
                                                  query(null())):
                summary = (json.loads(s.diff_json or "null") or {}).get("summary") or {}
                rows.append({"id": s.id, "finished_at": s.finished_at.isoformat(timespec="seconds"),
                             "health_score": s.health_score, "finding_count": n or 0, "mode": s.mode,
                             "seconds": max(0, int((s.finished_at - s.started_at).total_seconds())),
                             "new": summary.get("new", 0), "reappeared": summary.get("reappeared", 0),
                             "fixed": summary.get("fixed", 0), "first": not summary, "loc": s.loc, "compacted": False})
                if kept:
                    compacted[s.id] = json.loads(kept)
            tallies = self._scan_tallies(session, project_id, rows[-1]["id"] if rows else None)
            for row in rows:
                row.update(tallies.get(row["id"], dict(EMPTY_TALLY)))
                if row["id"] in compacted:                       # 只留摘要的那幾次:數量用清理前存下來的
                    row.update(compacted[row["id"]], compacted=True)
                    if "fresh" not in compacted[row["id"]]:     # 第 38 代以前清理的:沒有存,用當時的新增加復發
                        row["fresh"] = row["new"] + row["reappeared"]
            return rows

    @staticmethod
    def _rows_or_plain(session, query, plain):
        """舊紀錄不是合法的 JSON 時 SQLite 不肯做 json_extract:那就改跑 plain(同一個查詢,json_extract 換成 NULL),
        不看「只留摘要」(那種紀錄本來就不會被清理過)。plain 由呼叫端照原本的寫法組:用 selected_columns 切的話,
        ORM 實體(Scan)會被展開成一個個欄位,拿回來的就不是 Scan 了。"""
        try:
            return session.execute(query).all()
        except OperationalError:
            session.rollback()
            return session.execute(plain).all()

    @staticmethod
    def _scan_tallies(session, project_id, latest_id) -> dict[int, dict]:
        """每一次檢測:確認的問題幾個、其中還沒處理的幾個(以及嚴重、高各幾個)、已經標記的幾個、僅供參考的幾個。

        舊的檢測用當時存下來的標記;最新一次用現在的標記(檢測之後才標記的也算),所以和總覽、問題頁的數字一致。
        """
        out: dict[int, dict] = {}
        query = (select(FindingRow.scan_id, FindingRow.fingerprint, FindingRow.severity, FindingRow.verified, FindingRow.mark,
                        FindingRow.status)
                 .join(Scan, Scan.id == FindingRow.scan_id).where(Scan.project_id == project_id))
        marks = None
        for scan_id, fingerprint, severity, verified, stored_mark, status in session.execute(query):
            mark = stored_mark
            tally = out.setdefault(scan_id, dict(EMPTY_TALLY))
            if scan_id == latest_id:
                if marks is None:
                    marks = {r.fingerprint: r.mark for r in
                             session.scalars(select(FindingMark).where(FindingMark.project_id == project_id))}
                mark = marks.get(fingerprint, "")
            if not verified:
                tally["reference"] += 1
            elif mark:
                tally["marked"] += 1
            else:
                tally["open"] += 1
                if status in ("new", "reappeared"):
                    tally["fresh"] += 1
                if severity in ("critical", "high"):
                    tally["open_" + severity] += 1
        return out

    # ---- 保存與清理規則(數據管控 DG7):舊的檢測只留摘要 ----
    COMPACT_KEEP = ("gate", "summary", "stageSeconds", "context", "aiReviewed", "reusedAi", "aiModel", "scoreBreakdown",
                    "metrics", "languages")

    def compactable_scans(self, keep: int) -> list[dict]:
        """每個專案最新的 keep 次之外、還留著完整紀錄的檢測(由舊到新)。keep < 1 時不清理。
        修改流程用到的檢測(修改包、回報、確認)不算:那幾次的問題要留著對照。"""
        if keep < 1:
            return []
        with Session(self.engine) as session:
            used = set(session.scalars(select(FixBatch.scan_id))) | set(session.scalars(select(FixEntry.scan_id)))
            sizes = dict(session.execute(
                select(FindingRow.scan_id, func.sum(func.length(FindingRow.title) + func.length(FindingRow.message)
                                                    + func.length(FindingRow.snippet) + func.length(FindingRow.suggestion)
                                                    + func.length(FindingRow.risk) + 200))
                .group_by(FindingRow.scan_id)).all())
            counts = dict(session.execute(select(FindingRow.scan_id, func.count(FindingRow.id)).group_by(FindingRow.scan_id)).all())
            out = []
            for project in session.scalars(select(Project)):
                def query(kept, project_id=project.id):
                    return (select(Scan.id, Scan.finished_at, func.length(Scan.extra_json) + func.length(Scan.graph_json),
                                   kept).where(Scan.project_id == project_id).order_by(Scan.id.desc()))
                # 舊紀錄的 extra_json 不是合法 JSON 時 json_extract 會出錯:和 scans_of 一樣改用不看 compacted 的查詢
                scans = self._rows_or_plain(session, query(_compacted_column()),
                                            query(null()))
                for scan_id, finished, record_size, compacted in scans[keep:]:
                    if compacted is not None or scan_id in used:
                        continue
                    out.append({"id": scan_id, "root": project.root_path, "name": project.name,
                                "finishedAt": finished.isoformat(timespec="seconds"), "findings": counts.get(scan_id, 0),
                                "bytes": int(sizes.get(scan_id, 0) or 0) + int(record_size or 0)})
            return sorted(out, key=lambda r: r["id"])

    def compact_scan(self, scan_id: int) -> int:
        """把一次檢測改成只留摘要:分數、時間、各類數量、門檻與幾個小欄位留著(歷史、走勢、版本編號都不變),
        問題、檔案清單、圖與大的紀錄拿掉。回傳拿掉幾個問題。不能復原,畫面上要先確認。"""
        root = self.scan_root(scan_id)
        row = next((r for r in self.scans_of(root) if r["id"] == scan_id), None) if root else None
        if row is None:
            return 0
        extra = self.scan_info(scan_id)["extra"]
        if extra.get("compacted"):                    # 已經只留摘要了:再清一次會把保存的數量蓋成 0
            return 0
        slim = {key: extra[key] for key in self.COMPACT_KEEP if key in extra}
        slim["compacted"] = {key: row[key] for key in ("finding_count", *EMPTY_TALLY)}
        with Session(self.engine) as session:
            removed = session.execute(FindingRow.__table__.delete().where(FindingRow.scan_id == scan_id)).rowcount
            session.execute(FileRow.__table__.delete().where(FileRow.scan_id == scan_id))
            scan = session.get(Scan, scan_id)
            scan.extra_json = json.dumps(slim, ensure_ascii=False)
            scan.graph_json = json.dumps({"nodes": [], "edges": []})
            session.commit()
        return int(removed or 0)

    def vacuum(self) -> None:
        """清理之後把資料庫檔案縮小(SQLite 刪掉的空間要整理才會還給系統)。大型資料庫要幾秒,在背景做。"""
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            connection.exec_driver_sql("VACUUM")

    def patch_scan_extra(self, scan_id: int, **values) -> None:
        """在一次檢測的紀錄裡補上幾個欄位(例如每個步驟實際花的秒數)。"""
        with Session(self.engine) as session:
            scan = session.get(Scan, scan_id)
            if scan is None:
                return
            extra = json.loads(scan.extra_json or "{}")
            extra.update(values)
            scan.extra_json = json.dumps(extra, ensure_ascii=False)
            session.commit()

    def scan_count(self) -> int:
        with Session(self.engine) as session:
            return int(session.scalar(select(func.count(Scan.id))) or 0)

    def timing_history(self) -> list[dict]:
        """所有專案每一次檢測的耗時與 AI 審查的量,拿來推算這台電腦的速度(預估檢測時間用)。"""
        with Session(self.engine) as session:
            rows = []
            roots = {p.id: p.root_path for p in session.scalars(select(Project))}
            for s, extra in self._timing_extras(session):
                ai_paths = extra.get("aiReviewed") or []
                rows.append({"id": s.id, "project": s.project_id, "root": roots.get(s.project_id, ""), "mode": s.mode,
                             "loc": s.loc, "files": s.file_count, "stages": extra.get("stageSeconds") or {},
                             "inputTokens": s.ai_input_tokens or 0, "outputTokens": s.ai_output_tokens or 0,
                             "cost": float(s.cost_usd or 0.0), "finishedAt": s.finished_at.isoformat() if s.finished_at else "",
                             "seconds": max(0, int((s.finished_at - s.started_at).total_seconds())),
                             "aiRan": extra.get("ai") == "ran",
                             "aiReviewed": len(ai_paths), "reusedAi": int(extra.get("reusedAi") or 0),
                             "aiModel": extra.get("aiModel") or "", "aiPaths": ai_paths})
            return rows

    @staticmethod
    def _timing_extras(session):
        """每一次檢測,連同紀錄裡預估時間用得到的幾個欄位。由 SQLite 從紀錄裡挑出來:
        每一次的紀錄最大將近 30 MB,整段 json.loads 的時間都不放 GIL,開專案時在背景讀會讓畫面停住 0.2 秒。"""
        keys = ("stageSeconds", "ai", "aiReviewed", "reusedAi", "aiModel")
        picked = func.json_extract(Scan.extra_json, "$.stageSeconds", "$.context.tools.ai", "$.aiReviewed",
                                   "$.reusedAi", "$.aiModel")
        query = select(Scan, picked).options(defer(Scan.extra_json)).order_by(Scan.id)
        try:
            return [(s, dict(zip(keys, json.loads(values), strict=True)) if values else {})
                    for s, values in session.execute(query)]
        except OperationalError:                   # 舊紀錄不是合法的 JSON 時 SQLite 不肯處理:照原本的方式整段讀
            session.rollback()
        out = []
        for s in session.scalars(select(Scan).order_by(Scan.id)):
            extra = json.loads(s.extra_json or "{}")
            out.append((s, {"stageSeconds": extra.get("stageSeconds"), "ai": extra.get("context", {}).get("tools", {}).get("ai"),
                            "aiReviewed": extra.get("aiReviewed"), "reusedAi": extra.get("reusedAi"),
                            "aiModel": extra.get("aiModel")}))
        return out

    def recent_projects(self, limit: int = 10) -> list[dict]:
        with Session(self.engine) as session:
            last = func.max(Scan.id).label("last_scan_id")
            query = (select(Project.root_path, Project.name, last)
                     .outerjoin(Scan, Scan.project_id == Project.id)
                     .group_by(Project.id).order_by(last.desc()).limit(limit))
            return [{"root_path": r, "name": n, "last_scan_id": s} for r, n, s in session.execute(query)]
