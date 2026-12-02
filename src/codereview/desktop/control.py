"""費用頁與專案管制表的資料。都由檢測紀錄、修改紀錄、稽核紀錄算出來,不碰被檢測的專案。

usage(...)   一個專案用了多少 token、花了多少錢:每一次檢測的明細、依檢測方式的小計、下一次檢測預計的費用。
table(store) 所有專案的管制表:每個專案一列(評級、未解決的問題、修改流程的進度、檢測次數、AI 用量、最後的操作)。
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from statistics import median

from codereview.findings import scoring
from codereview.reports import fixloop
from codereview.storage.db import local_time

AI_MODES = ("standard", "deep", "full")


def _fresh_lines(row: dict) -> int:
    """這一次檢測實際送給 AI 審查的行數(沿用上次結果的不算)。"""
    if row.get("mode") not in AI_MODES or not row.get("aiRan"):
        return 0
    reviewed = row.get("aiReviewed") or row.get("files") or 0
    return int(row.get("loc", 0) * max(0, reviewed - (row.get("reusedAi") or 0)) / max(1, row.get("files") or reviewed or 1))


def _reuse_savings(scans: list[dict], scan_cost: float) -> tuple[float, int]:
    """沿用上次結果省下來的:沒有重新送 AI 的行數 × 這個專案每行的平均費用。回傳 (省下的錢, 沿用的行數)。"""
    paid_lines = sum(s["freshLines"] for s in scans)
    per_line = scan_cost / paid_lines if paid_lines else 0.0
    reused = sum(max(0, s["loc"] - s["freshLines"]) for s in scans if s["mode"] in AI_MODES and s["reviewedFiles"])
    return round(per_line * reused, 2), reused


def _spent_since(rows: list[dict], days: int) -> float:
    """最近幾天花了多少。"""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    return sum(r.get("cost", 0.0) for r in rows if _when(r.get("finishedAt", "")) >= since)


def _by_mode(scans: list[dict], mode_labels: dict[str, str]) -> list[dict]:
    """每種檢測方式做了幾次、用了多少 token、花了多少錢、平均一次多少。"""
    by_mode = []
    for mode in ("quick", "dynamic", "standard", "deep", "full"):
        part = [s for s in scans if s["mode"] == mode]
        if part:
            by_mode.append({"mode": mode, "label": mode_labels.get(mode, mode), "scans": len(part),
                            "tokens": sum(s["tokens"] for s in part), "cost": round(sum(s["cost"] for s in part), 4),
                            "average": round(sum(s["cost"] for s in part) / len(part), 4)})
    return by_mode


def _forecast(mode: str, all_rows: list[dict], plan: dict, mode_labels: dict[str, str], cost_cap: float) -> dict:
    """這種檢測方式這次大約要花多少:每送 AI 一行的費用(所有專案量到的,送了 800 行以上的那幾次)× 這次要送的行數。"""
    samples = [r.get("cost", 0.0) / _fresh_lines(r) for r in all_rows
               if r.get("mode") == mode and _fresh_lines(r) >= 800 and r.get("cost", 0.0) > 0]
    fresh = int(plan.get("fresh", 0) or 0)
    base = {"mode": mode, "label": mode_labels.get(mode, mode), "freshLines": fresh, "reason": plan.get("reason", "")}
    if not samples:
        return {**base, "cost": -1.0, "perKloc": 0.0, "samples": 0, "overCap": False}
    rate = median(samples)
    return {**base, "cost": round(rate * fresh, 2), "perKloc": round(rate * 1000, 3), "samples": len(samples),
            "overCap": bool(cost_cap and rate * fresh > cost_cap)}


def usage(project_rows: list[dict], all_rows: list[dict], batches: list[dict], mode_labels: dict[str, str],
          plans: dict[str, dict] | None = None, cost_cap: float = 0.0, resolved: int = 0) -> dict:
    """一個專案的 AI 用量與費用。

    project_rows:這個專案每一次檢測(storage.timing_history 的列,含 inputTokens、outputTokens、cost);
    all_rows:所有專案的(推算每行的費用用);batches:修改批次(AI 檢查回報的費用記在這裡);
    plans:{檢測方式: 這次預估(含 fresh:要送 AI 的行數)};resolved:到現在解決了幾個問題。
    """
    scans = []
    for number, row in enumerate(project_rows, 1):
        fresh = _fresh_lines(row)
        scans.append({"id": row["id"], "version": number, "at": local_time(row.get("finishedAt", "")), "mode": row["mode"],
                      "modeLabel": mode_labels.get(row["mode"], row["mode"]), "inputTokens": row.get("inputTokens", 0),
                      "outputTokens": row.get("outputTokens", 0), "tokens": row.get("inputTokens", 0) + row.get("outputTokens", 0),
                      "cost": round(row.get("cost", 0.0), 4), "freshLines": fresh, "loc": row.get("loc", 0),
                      "seconds": row.get("seconds", 0),
                      "reusedFiles": row.get("reusedAi", 0), "reviewedFiles": row.get("aiReviewed", 0)})
    review_cost = round(sum(float((b.get("summary", {}).get("results") or {}).get("aiCost", 0.0) or 0.0) for b in batches), 4)
    total_in = sum(s["inputTokens"] for s in scans)
    total_out = sum(s["outputTokens"] for s in scans)
    scan_cost = round(sum(s["cost"] for s in scans), 4)
    by_mode = _by_mode(scans, mode_labels)
    forecast = [_forecast(mode, all_rows, (plans or {}).get(mode) or {}, mode_labels, cost_cap) for mode in AI_MODES]
    saved, reused_lines = _reuse_savings(scans, scan_cost)
    recent, month = _spent_since(project_rows, 7), _spent_since(project_rows, 30)
    total = round(scan_cost + review_cost, 4)
    return {"scans": list(reversed(scans)), "byMode": by_mode, "forecast": forecast,
            "inputTokens": total_in, "outputTokens": total_out, "tokens": total_in + total_out,
            "scanCost": scan_cost, "reviewCost": review_cost, "cost": total,
            "aiScans": sum(1 for s in scans if s["tokens"] > 0), "scanCount": len(scans),
            "saved": saved, "reusedLines": reused_lines,
            "perResolved": round(total / resolved, 3) if resolved else 0.0, "resolved": resolved,
            "last7": round(recent, 2), "last30": round(month, 2), "monthPace": round(recent * 30 / 7, 2),
            "costCap": cost_cap, "highest": max((s["cost"] for s in scans), default=0.0)}


def _when(value: str) -> datetime:
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return datetime(1970, 1, 1, tzinfo=timezone.utc)
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def project_states(store, root: str, scan_id: int) -> tuple[list[dict], dict[str, dict], list[dict]]:
    """一個專案現在的問題與修改流程的狀態(和問題頁同一套規則)。回傳 (問題, {指紋: 狀態}, 修改紀錄)。"""
    rows = store.current_findings(scan_id)
    entries = store.fix_entries(root)
    threads = fixloop.threads(entries)
    states = {d["fingerprint"]: fixloop.state_of(threads.get(d["fingerprint"], []), True, d.get("mark", "")) for d in rows}
    for d in rows:
        if not d.get("verified", True) and not d.get("mark") and not threads.get(d["fingerprint"]):
            states[d["fingerprint"]].update(reference=True)
    for fp, thread in threads.items():
        if fp not in states and any(e["role"] == "task" and (e.get("data") or {}).get("title") for e in thread):
            states[fp] = fixloop.state_of(thread, False)
    disabled = {d["rule"] for d in store.project_settings(root).get("disabled_rules", [])}
    for d in (store.scan_diff(scan_id) or {}).get("fixed", []):
        if d.get("fingerprint") and d["fingerprint"] not in states and d.get("rule_id") not in disabled:
            states[d["fingerprint"]] = fixloop.state_of(threads.get(d["fingerprint"], []), False)
    return rows, states, entries


def table(store, mode_labels: dict[str, str], action_labels: dict[str, str], history: list[dict] | None = None) -> dict:
    """專案管制表。回傳 {rows: [每個專案一列], totals: {...}, generatedAt}。

    history:已經讀好的每一次檢測的耗時紀錄(要解析每一次檢測的整份紀錄,很慢);沒有給才重讀。
    """
    history = store.timing_history() if history is None else history
    by_project: dict[str, list[dict]] = {}
    for row in history:
        by_project.setdefault(row.get("root", ""), []).append(row)
    rows = []
    for project in store.list_projects():
        root = project["root_path"]
        scans = by_project.get(root, [])
        line = _blank_line(project, scans)
        line.update(trend_of(store.score_trend(root) if scans else []))
        audit = store.audit_rows(limit=1, target=root)
        if audit:
            line.update(lastAction=action_labels.get(audit[0]["action"], audit[0]["actionLabel"]), lastActionAt=audit[0]["at"][:16])
        if scans:
            _fill_scanned(line, store, root, scans[-1], mode_labels)
        line["totalCost"] = round(line["cost"] + line["reviewCost"], 4)
        rows.append(line)
    totals = _totals(rows)
    return {"rows": rows, "totals": totals, "generatedAt": datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")}


def trend_of(scores: list) -> dict:
    """走勢(第 4 代):最近 8 次檢測當時的健康分數,以及和上一次比差多少(負的代表變差)。"""
    trend = [round(float(s), 1) for s in scores][-8:]
    return {"trend": trend, "delta": round(trend[-1] - trend[-2], 1) if len(trend) >= 2 else 0.0}


def _blank_line(project: dict, scans: list[dict]) -> dict:
    """一個專案在管制表上的一列,先放還沒檢測時的值與歷次檢測的用量。"""
    root = project["root_path"]
    line = {"rootPath": root, "name": project["name"], "createdAt": local_time(project.get("created_at", "")),
            "scanCount": len(scans), "scanned": bool(scans), "grade": "", "score": 0.0,
            "critical": 0, "high": 0, "medium": 0, "low": 0, "open": 0, "fresh": 0, "doing": 0, "followup": 0, "check": 0,
            "parked": 0, "resolved": 0, "fixed": 0, "marked": 0, "reference": 0, "total": 0, "percent": 0, "round": 0,
            "roundSent": 0, "roundSolved": 0, "lastMode": "", "lastScanAt": "", "lastAction": "", "lastActionAt": "",
            "inputTokens": sum(r.get("inputTokens", 0) for r in scans), "outputTokens": sum(r.get("outputTokens", 0) for r in scans),
            "cost": round(sum(r.get("cost", 0.0) for r in scans), 4), "reviewCost": 0.0, "loc": 0, "files": 0,
            "seconds": sum(r.get("seconds", 0) for r in scans)}
    line["tokens"] = line["inputTokens"] + line["outputTokens"]
    return line


def _fill_scanned(line: dict, store, root: str, last: dict, mode_labels: dict[str, str]) -> None:
    """有檢測過的專案:最新一次的評級、問題數、修改流程的進度與費用。"""
    findings, states, entries = project_states(store, root, last["id"])
    counts = fixloop.counts(states)
    open_rows = [d for d in findings if d.get("verified", True) and not d.get("mark")
                 and not states.get(d["fingerprint"], {}).get("reference")]
    severity = Counter(d["severity"] for d in open_rows)
    live = scoring.live(findings, int(last.get("loc", 0) or 0))
    batches = store.fix_batches(root)
    progress = fixloop.progress(fixloop.threads(entries), states, {d["fingerprint"]: d for d in findings}, batches)
    current = progress["rounds"][-1] if progress["rounds"] else {}
    line.update(grade=live["grade"]["letter"], score=live["score"], critical=severity.get("critical", 0),
                high=severity.get("high", 0), medium=severity.get("medium", 0), low=severity.get("low", 0),
                open=counts["open"], fresh=counts["fresh"], doing=counts["do"], followup=counts["followup"],
                check=counts["check"], parked=counts["parked"], resolved=counts["act"], fixed=counts["fixed"],
                marked=counts["marked"], reference=counts["reference"], total=counts["total"], percent=counts["percent"],
                round=fixloop.current_round(entries), roundSent=current.get("sent", 0), roundSolved=current.get("solved", 0),
                lastMode=mode_labels.get(last["mode"], last["mode"]), lastScanAt=local_time(last.get("finishedAt", "")),
                loc=last.get("loc", 0), files=last.get("files", 0),
                reviewCost=round(sum(float((b.get("summary", {}).get("results") or {}).get("aiCost", 0.0) or 0.0)
                                     for b in batches), 4))


def _totals(rows: list[dict]) -> dict:
    """管制表最下面的合計。"""
    summed = {key: sum(r[key] for r in rows) for key in ("scanCount", "open", "critical", "high", "resolved", "total",
                                                          "followup", "check", "tokens", "inputTokens", "outputTokens",
                                                          "totalCost", "loc")}
    grades = Counter(r["grade"] for r in rows if r["scanned"])
    confirmed = summed["total"]
    return {"projects": len(rows), "scanned": sum(1 for r in rows if r["scanned"]), "scans": summed["scanCount"],
            "open": summed["open"], "critical": summed["critical"], "high": summed["high"],
            "resolved": summed["resolved"], "total": confirmed,
            "percent": round(100 * summed["resolved"] / confirmed) if confirmed else 0,
            "followup": summed["followup"], "check": summed["check"],
            "tokens": summed["tokens"], "inputTokens": summed["inputTokens"],
            "outputTokens": summed["outputTokens"], "cost": round(summed["totalCost"], 2),
            "loc": summed["loc"], "grades": [{"letter": g, "count": grades.get(g, 0)} for g in "ABCDE"],
            "lastActionAt": max((r["lastActionAt"] for r in rows if r["lastActionAt"]), default="")}


COLUMNS = [("name", "專案"), ("grade", "評級"), ("score", "分數"), ("open", "未解決"), ("critical", "嚴重"), ("high", "高"),
           ("medium", "中"), ("low", "低"), ("fresh", "待處理"), ("doing", "修改中"), ("followup", "需要延伸"),
           ("check", "等重新檢測"), ("parked", "已擱置"), ("resolved", "已解決"), ("percent", "解決率%"), ("reference", "僅供參考"),
           ("scanCount", "檢測次數"), ("round", "修改輪數"), ("roundSent", "這一輪派出"), ("roundSolved", "這一輪解決"),
           ("lastMode", "最後檢測方式"), ("lastScanAt", "最後檢測時間"), ("lastAction", "最後操作"), ("lastActionAt", "最後操作時間"),
           ("inputTokens", "AI 輸入 token"), ("outputTokens", "AI 輸出 token"), ("totalCost", "AI 金額(美元)"),
           ("loc", "程式行數"), ("files", "檔案數"), ("createdAt", "建立時間"), ("rootPath", "資料夾")]


def table_csv(data: dict) -> str:
    """管制表的 CSV(可以用 Excel 開)。欄位順序和畫面一樣。"""
    import csv
    import io

    from codereview.reports.exports import _plain

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([label for _, label in COLUMNS])
    for row in data["rows"]:
        # 第 15 代:專案名稱與路徑來自資料夾名稱,= + - @ 開頭時試算表會當成公式(和問題清單的 CSV 一樣擋)
        writer.writerow([_plain(row.get(key, "")) for key, _ in COLUMNS])
    return chr(0xFEFF) + buffer.getvalue()
