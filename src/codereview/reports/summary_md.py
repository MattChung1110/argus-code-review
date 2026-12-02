"""一次檢測的 Markdown 摘要:貼到 PR、聊天室,或 CI 的工作摘要(GitHub 的 $GITHUB_STEP_SUMMARY)。

內容:健康分數與門檻(含原因)、和上一次比、各嚴重度的數量、最需要先看的問題(新的、嚴重的排前面,
依審查意見的標籤分組:必須修、應該修、小地方)、這次沒有跑的檢查,以及請人看的地方(自動檢查判斷不了的審查面向)。只用檢測紀錄與問題清單,不讀專案的檔案。語言跟著介面:English 用英文標籤與標題,
简体中文整篇轉換,其他用繁體中文。
"""
from __future__ import annotations

from pathlib import Path

from codereview.models import SEVERITY_LABELS
from codereview.reports.export_labels import english_of

SEVERITIES = ("critical", "high", "medium", "low")
TOP = 10
LABELS = {
    "zh_TW": {"sep": ":", "title": "Argus 檢測摘要", "scan": "第 {0} 次檢測", "mode": "檢測方式", "health": "健康分數",
              "gate": "品質門檻", "diff": "和上一次比", "diff_text": "新增 {0}、還沒處理 {1}、復發 {2}、已修好 {3}",
              "first": "這是第一次檢測", "counts": "還沒處理的問題", "severity": "嚴重度", "count": "數量",
              "top": "最需要先看的問題", "none": "沒有還沒處理的問題。", "new": "新", "skipped": "這次沒有執行的檢查",
              "more": "另外還有 {0} 個,完整清單在 HTML 報告或 Argus 裡。",
              "others": "另有 {0} 個待確認(不計入分數)、{1} 個已標記(誤報、接受風險或不值得修改)。",
              "overdue": "放太久沒處理的有 {0} 個(嚴重超過 7 天、高風險超過 30 天)。",
              "sev": SEVERITY_LABELS,
              "result": {"pass": "通過", "warn": "警告", "fail": "未通過"}},
    "en": {"sep": ": ", "title": "Argus scan summary", "scan": "Scan #{0}", "mode": "Mode", "health": "Health score",
           "gate": "Quality gate", "diff": "Since last scan", "diff_text": "{0} new, {1} still open, {2} reappeared, {3} fixed",
           "first": "This is the first scan", "counts": "Open findings", "severity": "Severity", "count": "Count",
           "top": "Look at these first", "none": "No open findings.", "new": "new", "skipped": "Checks that did not run",
           "more": "{0} more; the full list is in the HTML report or in Argus.",
           "others": "Plus {0} unconfirmed (not counted in the score) and {1} marked (false positive, accepted risk or not worth fixing).",
           "overdue": "{0} are overdue (critical open more than 7 days, high more than 30).",
           "sev": english_of(SEVERITY_LABELS),
           "result": {"pass": "Passed", "warn": "Warning", "fail": "Failed"}},
}


def _open(rows: list[dict]) -> list[dict]:
    """還沒處理的:確認過、沒有被標記(誤報、接受風險、不值得修改)。"""
    return [r for r in rows if r.get("verified") and not r.get("mark")]


def _cell(text: str) -> str:
    """表格裡的文字:不能有直線與換行。"""
    return str(text).replace("|", "\\|").replace("\n", " ").strip()


def _header(info: dict, words: dict, language: str) -> list[str]:
    """標題、第幾次檢測與方式、健康分數、門檻(含原因)、和上一次比。"""
    from codereview.desktop.sentences import finding_text
    from codereview.scan import MODE_LABELS

    sep = words["sep"]
    gate = (info.get("extra") or {}).get("gate") or {}
    mode = info.get("mode", "")
    mode_text = mode if language == "en" else MODE_LABELS.get(mode, mode) + "檢測"
    lines = [f"## {words['title']}{sep}{Path(info.get('root_path', '')).name}", "",
             f"- {words['scan'].format(info.get('id', ''))}{'; ' if language == 'en' else ','}{words['mode']}{sep}{mode_text}",
             f"- {words['health']}{sep}**{info.get('health_score', 0):g}**"]
    result = gate.get("result", "")
    if result:
        lines.append(f"- {words['gate']}{sep}**{words['result'].get(result, result)}**")
        # 先挑出警告與未通過的原因再取前 5 筆:前面幾筆是通過的時候,後面的未通過原因不能被擠掉
        for reason in [r for r in gate.get("reasons", []) if r.get("level") in ("warn", "fail")][:5]:
            if reason:
                text = reason.get("text", "")
                lines.append(f"  - {_cell(finding_text(text, language) if language == 'en' else text)}")
    summary = (info.get("diff") or {}).get("summary")
    if summary:
        lines.append(f"- {words['diff']}{sep}" + words["diff_text"].format(
            summary.get("new", 0), summary.get("persisting", 0), summary.get("reappeared", 0), summary.get("fixed", 0)))
    else:
        lines.append(f"- {words['first']}")
    return lines


def _counts(rows: list[dict], open_rows: list[dict], words: dict, overdue: int = 0) -> list[str]:
    """各嚴重度還沒處理的數量;放太久的有幾個(第 10 代);另外有幾個待確認、幾個已標記。"""
    lines = ["", f"### {words['counts']}", "", f"| {words['severity']} | {words['count']} |", "| --- | ---: |"]
    for severity in SEVERITIES:
        lines.append(f"| {words['sev'][severity]} | {sum(1 for r in open_rows if r['severity'] == severity)} |")
    if overdue:
        lines += ["", words["overdue"].format(overdue)]
    marked = sum(1 for r in rows if r.get("mark"))
    unconfirmed = sum(1 for r in rows if not r.get("mark") and not r.get("verified"))
    if marked or unconfirmed:
        lines += ["", words["others"].format(unconfirmed, marked)]
    return lines


def _top(open_rows: list[dict], words: dict, language: str) -> list[str]:
    """最需要先看的問題:新的排前面,再依嚴重度、檔案、行號,取前 TOP 個;再依審查意見的標籤分組列出。"""
    from codereview.desktop.sentences import finding_title
    from codereview.reports import review_guide

    lines = ["", f"### {words['top']}", ""]
    if not open_rows:
        lines.append(words["none"])
    rank = {s: i for i, s in enumerate(SEVERITIES)}
    order = sorted(open_rows, key=lambda r: (r.get("status") != "new", rank.get(r.get("severity"), len(rank)),
                                              r["file_path"], r["line_start"]))
    shown = order[:TOP]
    why = review_guide.LABEL_WHY_EN if language == "en" else review_guide.LABEL_WHY
    for key in review_guide.ORDER:
        group = [r for r in shown if review_guide.label_of(r) == key]
        if not group:
            continue
        lines += [f"**{review_guide.label_text(key, language)}**{words['sep']}{why[key]}", ""]
        for r in group:
            title = finding_title(r["title"], language) if language in ("en", "zh_CN") else r["title"]
            badge = f" ({words['new']})" if r.get("status") == "new" else ""
            lines.append(f"- **{words['sev'].get(r['severity'], r['severity'])}**{badge} `{r['file_path']}:{r['line_start']}` {_cell(title)}")
        lines.append("")
    if lines[-1] == "":
        lines.pop()
    if len(order) > TOP:
        lines += ["", words["more"].format(len(order) - TOP)]
    return lines


CHANGE_WORDS = {
    "zh_TW": {"title": "這一版的改動", "tiers": "改過的程式檔依風險:高 {0}、中 {1}、低 {2}", "new": "新出現的問題:{0}",
              "high": "高風險的改動", "lines": "改了 {0} 行"},
    "en": {"title": "Changes in this version", "tiers": "Changed code files by risk: high {0}, medium {1}, low {2}",
           "new": "New findings: {0}", "high": "High-risk changes", "lines": "{0} lines changed"},
}


def _change_files(info: dict) -> tuple[dict, list[dict]]:
    from codereview.trust import change_risk

    tiers = (((info.get("extra") or {}).get("changes") or {}).get("riskTiers")) or {}
    files = [f for f in tiers.get("files", []) if isinstance(f, dict) and f.get("tier") in change_risk.TIER_ORDER]
    return tiers, files


def _fresh_by_severity(rows: list[dict], language: str) -> str:
    fresh = [r for r in rows if r.get("status") in ("new", "reappeared") and r.get("verified") and not r.get("mark")]
    sev = LABELS["en" if language == "en" else "zh_TW"]["sev"]
    parts = [f"{sev[s]} {n}" for s in SEVERITIES if (n := sum(1 for r in fresh if r.get("severity") == s))]
    return (", " if language == "en" else "、").join(parts) or "0"


def _high_changes(files: list[dict], words: dict, language: str) -> list[str]:
    from codereview.desktop import sentences
    from codereview.trust import change_risk

    high = [f for f in files if f["tier"] == "high"][:8]
    if not high:
        return []
    lines = ["", f"**{words['high']}**", ""]
    for f in high:
        reasons = ("; " if language == "en" else ";").join(sentences.ask_text(change_risk.reason_text(k, v), language) for k, v in f.get("reasons", []))
        lines.append(f"- `{_cell(f['path'])}` {_cell(reasons)}")
    return lines


def _changes(info: dict, rows: list[dict], language: str) -> list[str]:
    """和上一版比(第 4 代):改過的檔案依風險分級、高風險的是哪幾個與原因、新出現的問題依嚴重度。沒有上一版就不寫。"""
    tiers, files = _change_files(info)
    if not files:
        return []
    words = CHANGE_WORDS["en" if language == "en" else "zh_TW"]
    counts = {t: sum(1 for f in files if f["tier"] == t) for t in ("high", "medium", "low")}
    lines = ["", f"### {words['title']}", "", "- " + words["tiers"].format(counts["high"], counts["medium"], counts["low"])]
    if tiers.get("lines"):
        lines.append("- " + words["lines"].format(tiers["lines"]))
    lines.append("- " + words["new"].format(_fresh_by_severity(rows, language)))
    return lines + _high_changes(files, words, language)


def _not_run(extra: dict, words: dict) -> list[str]:
    """這次執行失敗的工具,以及上次有做、這次沒做的檢查。"""
    failed = {name for name, state in (extra.get("tools") or {}).items() if state == "failed"}
    names = sorted(failed | set(extra.get("lostChecks") or []))
    return ["", f"### {words['skipped']}", ""] + [f"- {_cell(name)}" for name in names] if names else []


def markdown_summary(info: dict, rows: list[dict], language: str = "zh_TW", praise: bool = True, overdue: int = 0) -> str:
    """info 是 Store.scan_info 的結果,rows 是 Store.findings_of(或 current_findings)的結果。
    praise:加上「做得好的地方」(第 2 代的突變,第 25 代轉正:畫面與命令列都預設加上;只寫有根據的事,沒有就不寫)。
    overdue:放太久沒處理的有幾個(畫面上算好的;第 10 代)。"""
    words = LABELS["en" if language == "en" else "zh_TW"]
    open_rows = _open(rows)
    from codereview.reports.review_guide import checklist_markdown, strengths_markdown

    lines = (_header(info, words, language) + _counts(rows, open_rows, words, overdue) + _top(open_rows, words, language)
             + _changes(info, rows, language)
             + (strengths_markdown(info, rows, language) if praise else [])
             + _not_run(info.get("extra") or {}, words) + checklist_markdown(open_rows, language))
    text = "\n".join(lines) + "\n"
    if language == "zh_CN":
        from codereview.desktop.sentences import _simplified

        convert = _simplified()
        text = convert(text) if convert else text
    return text
