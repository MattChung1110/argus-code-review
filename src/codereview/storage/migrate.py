"""把舊的檢測紀錄補成現在的格式,新舊才能放在一起比。

做兩件事,每一次檢測只做一次(做過的會在紀錄裡標上 scoreVersion):
  1. 健康分數用現在的算法重算。舊的分數留在 scoreV1,不會遺失。
     舊算法在問題多的專案會卡在 0 分;不重算的話,歷史走勢會在換算法的那一次突然跳動,看起來像程式變好了。
  2. 每個問題「第幾次檢測出現」。加入這個機制之前的檢測沒有記;這裡從第一次檢測開始,
     用和平常一樣的比對規則一路往後接,重建每個問題的來歷(包含 AI 換過說法的問題)。

只改這個工具自己的資料庫,不會碰任何專案。
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from codereview.findings.diff import compare
from codereview.findings.scoring import health_score
from codereview.models import Finding

SCORE_VERSION = 2


def _rebuild_first_seen(scan_id: int, rows: list[dict], previous_rows: list[dict], previous_first: dict[str, int],
                        previous_id: int | None, historic: set[str]) -> dict[str, int]:
    """舊的檢測沒有記「每個問題是哪一次出現的」:和前一次比對補回來(第一次檢測就是它自己)。"""
    if previous_id is None:
        return {d["fingerprint"]: scan_id for d in rows}
    result = compare([Finding.from_dict(d) for d in rows], previous_rows, historic)
    first_seen = {}
    for d in rows:
        before = result.lineage.get(d["fingerprint"])
        first_seen[d["fingerprint"]] = previous_first.get(before, previous_id) if before else scan_id
    return first_seen


def _rescore(scan, extra: dict, rows: list[dict]) -> None:
    """用現在的評分方式重算這一次的健康分數(舊的分數留在 scoreV1)。"""
    findings = [Finding.from_dict(d) for d in rows]
    breakdown = extra.get("scoreBreakdown") or {}
    cycles = int(breakdown.get("cyclePenalty", 0) // 2) if breakdown else sum(1 for d in rows if d["rule_id"] == "ARCH001")
    complex_count = sum(1 for d in rows if d["rule_id"] == "CPLX002")
    extra.setdefault("scoreV1", scan.health_score)      # 第 1 版的原始分數只記一次:之後再改版重算不能蓋掉它
    extra["scoreVersion"] = SCORE_VERSION
    scan.health_score = health_score(findings, scan.loc, cycles, complex_count)


def upgrade(store) -> dict:
    """回傳 {"scans": 補了幾次檢測, "projects": 幾個專案}。沒有東西要補時很快就結束。"""
    from codereview.storage.db import Project, Scan

    touched_scans, touched_projects = 0, 0
    with Session(store.engine) as session:
        projects = list(session.scalars(select(Project)))
    for project in projects:
        with Session(store.engine) as session:
            scans = list(session.scalars(select(Scan).where(Scan.project_id == project.id).order_by(Scan.id)))
            pending = [s for s in scans if json.loads(s.extra_json or "{}").get("scoreVersion") != SCORE_VERSION]
            if not pending:
                continue
            touched_projects += 1
            previous_rows: list[dict] = []
            previous_first: dict[str, int] = {}
            previous_id = None
            historic: set[str] = set()
            for scan in scans:
                extra = json.loads(scan.extra_json or "{}")
                rows = store.findings_of(scan.id)
                first_seen = extra.get("firstSeen")
                if first_seen is None:
                    first_seen = _rebuild_first_seen(scan.id, rows, previous_rows, previous_first, previous_id, historic)
                    extra["firstSeen"] = first_seen
                    extra["firstSeenRebuilt"] = True
                resolved = {fp: (scan.id if value in (0, None) else value) for fp, value in first_seen.items()}
                if extra.get("scoreVersion") != SCORE_VERSION:
                    _rescore(scan, extra, rows)
                    touched_scans += 1
                scan.extra_json = json.dumps(extra, ensure_ascii=False)
                historic |= {d["fingerprint"] for d in previous_rows}
                previous_rows, previous_first, previous_id = rows, resolved, scan.id
            session.commit()
    return {"scans": touched_scans, "projects": touched_projects}
