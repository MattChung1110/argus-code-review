"""週報(第 9 代的突變,已轉正):這一週這個專案發生了什麼,用 Markdown 寫,貼到週會、聊天室。

只用已經有的資料:每一次檢測的分數與新增、修好、復發的數量(歷史頁同一份),以及現在清單上的問題
(放太久、暫緩中、負責人)。不用 AI、不連網。

第 25 代移除了「這一版修好最多的人」(第 13 代的突變):把修好的數量算在人身上排名,容易變成績效比較,
而且修好的問題常常是一起改的、或是規則調整後消失的,數字不公平。週報只列「誰手上還有多少」,方便分工。
"""
from __future__ import annotations

from datetime import datetime, timedelta

WORDS = {
    "zh_TW": {"title": "週報:{name}({start} 到 {end})", "none": "這一週沒有檢測。",
              "scans": "這一週檢測 {count} 次;健康分數 {first} → {last}({delta})。",
              "moves": "新出現 {new} 個、修好 {fixed} 個、復發 {back} 個。",
              "open": "現在待處理 {open} 個(嚴重 {critical}、高 {high});放太久 {overdue} 個、暫緩中 {snoozed} 個。",
              "owners": "負責人(待處理最多的五位)", "owner": "- {owner}:{open} 個(嚴重與高 {severe})",
              "overdue": "放太久的問題", "item": "- [{severity}] {title}({location},已放 {days} 天)",
              "prev": "上一週:檢測 {count} 次、新出現 {new} 個、修好 {fixed} 個;這週修好的{trend}。",
              "more": "比上週多", "less": "比上週少", "same": "和上週一樣多"},
    "en": {"title": "Weekly report: {name} ({start} to {end})", "none": "No scans this week.",
           "scans": "{count} scans this week; health score {first} → {last} ({delta}).",
           "moves": "{new} new, {fixed} fixed, {back} reappeared.",
           "open": "{open} open now ({critical} critical, {high} high); {overdue} overdue, {snoozed} snoozed.",
           "owners": "Owners (top five by open findings)", "owner": "- {owner}: {open} open ({severe} critical or high)",
           "overdue": "Overdue findings", "item": "- [{severity}] {title} ({location}, open {days} days)",
           "prev": "Last week: {count} scans, {new} new, {fixed} fixed; this week fixed {trend}.",
           "more": "more than last week", "less": "fewer than last week", "same": "as many as last week"},
}
def _english_severity(severity: str) -> str:
    """嚴重度的英文只從匯出的標籤表來(不另寫一份)。"""
    from codereview.models import SEVERITY_LABELS
    from codereview.reports.export_labels import EN

    return EN.get(SEVERITY_LABELS.get(severity, ""), severity)


def _when(text: str) -> datetime | None:
    try:
        value = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return value.astimezone().replace(tzinfo=None) if value.tzinfo else value


def _owners(rows: list[dict], words: dict) -> list[str]:
    load: dict[str, list[int]] = {}
    for row in rows:
        for owner in (row.get("owner") or "").split() or ([row["author"]] if row.get("author") else []):
            item = load.setdefault(owner, [0, 0])
            item[0] += 1
            item[1] += row["severity"] in ("critical", "high")
    top = sorted(load.items(), key=lambda kv: (-kv[1][1], -kv[1][0], kv[0]))[:5]
    if not top:
        return []
    return ["", f"## {words['owners']}", *[words["owner"].format(owner=o, open=n, severe=s) for o, (n, s) in top]]


def _previous_week(scans: list[dict], start: datetime, fixed_now: int, words: dict) -> list[str]:
    """和上一週比(第 12 代):上一週檢測幾次、新出現與修好幾個;這週修好的比上週多還是少。"""
    begin = start - timedelta(days=7)
    week = [s for s in scans if begin <= (_when(s.get("finished_at", "")) or datetime.min) < start]
    if not week:
        return []
    fixed = sum(s.get("fixed", 0) for s in week)
    trend = words["more"] if fixed_now > fixed else words["less"] if fixed_now < fixed else words["same"]
    return [words["prev"].format(count=len(week), new=sum(s.get("new", 0) for s in week), fixed=fixed, trend=trend)]


def _scan_lines(scans: list[dict], start: datetime, words: dict, end: datetime | None = None) -> list[str]:
    # 指定過去的 now(重新產生某一週)時,now 之後的檢測不算這一週
    week = [s for s in scans if start <= (_when(s.get("finished_at", "")) or datetime.min) <= (end or datetime.max)]
    if not week:
        return [words["none"]]
    before = [s for s in scans if (_when(s.get("finished_at", "")) or start) < start]     # 時間讀不懂的不算
    first = before[-1]["health_score"] if before else week[0]["health_score"]
    last = week[-1]["health_score"]
    fixed = sum(s.get("fixed", 0) for s in week)
    return [words["scans"].format(count=len(week), first=f"{first:.1f}", last=f"{last:.1f}", delta=f"{last - first:+.1f}"),
            words["moves"].format(new=sum(s.get("new", 0) for s in week), fixed=fixed,
                                  back=sum(s.get("reappeared", 0) for s in week))] + _previous_week(scans, start, fixed, words)


def _open_line(rows: list[dict], open_rows: list[dict], words: dict) -> str:
    return words["open"].format(open=len(open_rows), critical=sum(r["severity"] == "critical" for r in open_rows),
                                high=sum(r["severity"] == "high" for r in open_rows),
                                overdue=sum(bool(r.get("overdue")) for r in open_rows),
                                snoozed=sum(bool(r.get("snoozedUntil")) for r in rows if not r.get("gone")))


def _late_lines(open_rows: list[dict], words: dict, label) -> list[str]:
    late = sorted((r for r in open_rows if r.get("overdue")), key=lambda r: -int(r.get("ageDays", 0)))[:10]
    if not late:
        return []
    return ["", f"## {words['overdue']}",
            *[words["item"].format(severity=label(r["severity"]), title=str(r.get("title", "")).replace("\n", " ")[:120],
                                   location=r.get("location", ""), days=r.get("ageDays", 0)) for r in late]]


def weekly_text(name: str, scans: list[dict], rows: list[dict], language: str = "zh_TW", now: datetime | None = None,
                severity_label=None) -> str:
    """scans:歷史頁的每一次檢測(finished_at、health_score、new、fixed、reappeared);rows:問題清單的每一列。"""
    words = WORDS["en" if language == "en" else "zh_TW"]
    label = severity_label or (_english_severity if language == "en" else (lambda s: s))
    now = now or datetime.now()
    if now.tzinfo is not None:                     # 和 _when 一樣:換成本地時間、拿掉時區,才能和檢測時間比
        now = now.astimezone().replace(tzinfo=None)
    start = now - timedelta(days=7)
    lines = [f"# {words['title'].format(name=name, start=f'{start:%Y-%m-%d}', end=f'{now:%Y-%m-%d}')}", ""]
    lines += _scan_lines(scans, start, words, now)
    open_rows = [r for r in rows if r.get("counted") and not r.get("gone") and not r.get("snoozedUntil")]
    lines.append(_open_line(rows, open_rows, words))
    lines += _owners(open_rows, words)
    lines += _late_lines(open_rows, words, label)
    return "\n".join(lines) + "\n"
