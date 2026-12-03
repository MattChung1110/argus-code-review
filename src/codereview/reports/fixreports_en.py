"""修改流程報表的英文版(第 37 代):英文介面匯出的進度總表、未解決清單、標記清冊、追蹤全紀錄、追蹤總表(CSV)
與修改結果報告整份用英文。

做法和第 36 代的修改包一樣:版面與欄位名稱在這裡寫成英文;資料裡工具寫的句子(狀態、確認結果、重新檢測、派工)
用介面同一套樣板翻(sentences.fix_history_text,翻不到的照原文);問題標題用 finding_title;
代理與使用者自己寫的內容(理由、怎麼改、延伸指示)是資料,照原文。繁體中文版在 fixreports.py、fixloop.py,完全沒動。
"""
from __future__ import annotations

import csv
import io

from codereview.reports.fixpack_en import ROLE_LABELS, SEVERITY_NAMES, STATUSES
from codereview.reports.fixprompt import code, escape, fence

CATEGORY_NAMES = {"security": "Security", "bug": "Bugs", "logic": "Logic errors", "error-handling": "Error handling",
                  "resource": "Resource management", "concurrency": "Concurrency", "data-consistency": "Data consistency",
                  "performance": "Performance", "maintainability": "Maintainability", "architecture": "Architecture",
                  "other": "Other"}
CELL_MARKS = {"sent": "Fixing", "answered": "Answered", "waiting": "Rescan", "back": "Unsolved", "solved": "Solved",
              "done": "✓", "": "—"}
CELL_LABELS = {"sent": "Being fixed (no report yet)", "answered": "Answered (not applied yet)", "waiting": "Waiting for a rescan",
               "back": "Not solved, needs follow-up", "solved": "Solved this round", "done": "Solved earlier",
               "": "Not assigned this round"}
MARK_NAMES = (("false_positive", "False positives"), ("accepted_risk", "Accepted risks"), ("no_change", "Not worth fixing"))
AGENT_FIELDS = (("cause", "root cause"), ("change", "fix approach"), ("changes", "files changed"), ("tests", "tests"),
                ("response", "reply to last round"), ("risks", "remaining risk"))


def said(text: str) -> str:
    """工具寫的句子(狀態、確認結果、重新檢測、派工)換成英文;代理或使用者寫的照原文。"""
    from codereview.desktop.sentences import fix_history_text

    return fix_history_text(str(text or ""), "en")


def title(text: str) -> str:
    from codereview.desktop.sentences import finding_title

    return finding_title(str(text or ""), "en")


def severity(key: str) -> str:
    return SEVERITY_NAMES.get(key, key)


def category(group: dict) -> str:
    """分類的英文名稱;沒有列在表上的(例如 reliability)用分類代號本身,第一個字大寫。"""
    key = str(group.get("category", "") or "other")
    return CATEGORY_NAMES.get(key) or key.replace("-", " ").capitalize()


def _cellsafe(text: str) -> str:
    return escape(str(text)).replace("|", "\\|")


def _header(name: str, project: str, counts: dict) -> list[str]:
    from codereview.reports import fixreports

    return [f"# {name}: {escape(project or 'project')}", "",
            f"- Generated: {fixreports._stamp()}",
            f"- Confirmed findings: {counts.get('total', 0)}; resolved {counts.get('act', 0)} ({counts.get('percent', 0)}%), "
            f"unresolved {counts.get('open', 0)}",
            f"- Unresolved: to do {counts.get('fresh', 0)}, being fixed {counts.get('do', 0)}, "
            f"needs follow-up {counts.get('followup', 0)}, waiting for a rescan {counts.get('check', 0)}",
            f"- Resolved by: confirmed fixed by a rescan {counts.get('fixed', 0)}, marked as false positive or accepted risk "
            f"{counts.get('marked', 0)}",
            f"- For reference only (unconfirmed guesses, not counted): {counts.get('reference', 0)}", ""]


def progress_report(progress: dict, counts: dict, project: str = "") -> str:
    out = _header("Fix progress", project, counts)
    rounds = progress.get("rounds", [])
    out += ["## Results of each round", ""]
    if not rounds:
        out += ["No fix pack has been exported yet.", ""]
    else:
        out += ["| Round | Batch ID | Started | Sent | Solved this round | Unsolved | Waiting for a rescan | No report yet | "
                "Solved in total |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in rounds:
            out.append(f"| Round {r['round']} | {code(r['batch']) if r['batch'] else '(older version, no ID)'} | "
                       f"{r.get('dateText', '')} | {r['sent']} | {r['solved']} | {r['back']} | {r['waiting']} | {r['pending']} | "
                       f"{r['solvedTotal']} |")
        out.append("")
    out += ["## Progress by category", "", "| Category | Findings | Resolved | Unresolved | Resolved share |",
            "| --- | --- | --- | --- | --- |"]
    for g in progress.get("groups", []):
        n = len(g["issues"])
        out.append(f"| {_cellsafe(category(g))} | {n} | {g['solved']} | {n - g['solved']} | "
                   f"{round(100 * g['solved'] / n) if n else 0}% |")
    out += ["", "## Each finding in each round", "",
            "What the cells mean: Solved = solved this round; Unsolved = not solved this round, needs follow-up; "
            "Rescan = reported fixed, waiting for a rescan; Fixing = sent out, no report yet; ✓ = solved earlier; "
            "— = not assigned this round.", ""]
    head = "| " + " | ".join(["Severity", "Finding", "Location", *(f"Round {r['round']}" for r in rounds), "Now"]) + " |"
    for g in progress.get("groups", []):
        out += [f"### {escape(category(g))} ({g['solved']} / {len(g['issues'])} resolved)", "", head,
                "|" + " --- |" * (len(rounds) + 4)]
        for i in g["issues"]:
            cells = " | ".join(CELL_MARKS.get(c, c) for c in i["cells"])
            out.append(f"| {severity(i['severity'])} | {_cellsafe(title(i['title']))} | {code(i['location'])} | "
                       f"{cells} | {_cellsafe(said(i['now']))} |")
        out.append("")
    return "\n".join(out)


def open_report(todo: list[dict], states: dict[str, dict], counts: dict, project: str = "") -> str:
    """todo:已經挑好、排好的未解決問題(fixreports.open_report 挑的)。"""
    out = _header("Unresolved findings", project, counts)
    if not todo:
        return "\n".join(out + ["All confirmed findings are resolved.", ""])
    out += ["| # | Severity | Finding | Location | Status | Rounds tried |", "| --- | --- | --- | --- | --- | --- |"]
    from codereview.reports.fixloop import PHASE_LABELS

    for n, d in enumerate(todo, 1):
        s = states.get(d["fingerprint"], {})
        status = s.get("waiting") or PHASE_LABELS.get(s.get("phase", "plan"), "")
        out.append(f"| {n} | {severity(d['severity'])} | {_cellsafe(title(d['title']))} | "
                   f"{code(d['file_path'] + ':' + str(d['line_start']))} | {_cellsafe(said(status))} | {s.get('round', 0)} |")
    out += ["", "## Findings that need a follow-up: last round's result and next round's request", ""]
    follow = [d for d in todo if states.get(d["fingerprint"], {}).get("followup")]
    if not follow:
        out += ["No finding needs a follow-up.", ""]
    for d in follow:
        s = states.get(d["fingerprint"], {})
        out += [f"### {escape(title(d['title']))}", "",
                f"- Location: {code(d['file_path'] + ':' + str(d['line_start']))}; severity: {severity(d['severity'])}; "
                f"rounds tried: {s.get('round', 0)}",
                f"- Last round's result: {escape(said(s.get('reply', '')) or '(none)')}",
                f"- Next round's follow-up instruction: "
                f"{escape(said(s.get('instruction', '')) or '(not written yet; the export uses last round’s result)')}", ""]
    return "\n".join(out)


def marks_register(marked: list[dict], marks: dict[str, dict], counts: dict, project: str = "") -> str:
    out = _header("Marks register (false positives and accepted risks)", project, counts)
    if not marked:
        return "\n".join(out + ["No finding is marked.", ""])
    for kind, name in MARK_NAMES:
        part = [d for d in marked if d["mark"] == kind]
        out += [f"## {name} ({len(part)})", ""]
        if not part:
            out += ["None.", ""]
            continue
        out += ["| Severity | Finding | Location | Rule | Reason |", "| --- | --- | --- | --- | --- |"]
        for d in sorted(part, key=lambda d: (d["file_path"], d["line_start"])):
            reason = said(marks.get(d["fingerprint"], {}).get("reason", ""))
            out.append(f"| {severity(d['severity'])} | {_cellsafe(title(d['title']))} | "
                       f"{code(d['file_path'] + ':' + str(d['line_start']))} | {_cellsafe(d['rule_id'])} | {_cellsafe(reason)} |")
        out.append("")
    out += ["Each mark's time and the person who made it are in the audit log (export it from the Trust page); changing or "
            "deleting any entry can be detected.", ""]
    return "\n".join(out)


def agent_text(e: dict) -> str:
    """代理回答的一行:結論、根本原因、怎麼改…、理由。"""
    data = e.get("data") or {}
    conclusion = STATUSES.get(e.get("kind", "")) or said(data.get("claimedLabel", "")) or e.get("kind", "")
    parts = [f"conclusion \"{conclusion}\""]
    parts += [f"{name}: {data[key]}" for key, name in AGENT_FIELDS if data.get(key)]
    if e.get("text"):
        parts.append(f"reason: {e['text']}")
    return "; ".join(parts)


def trace_report(progress: dict, threads_by_fp: dict[str, list[dict]], counts: dict, project: str, when) -> str:
    out = _header("Full trace of each finding", project, counts)
    if not progress.get("groups"):
        return "\n".join(out + ["No fix history yet.", ""])
    for g in progress["groups"]:
        out += [f"## {escape(category(g))}", ""]
        for i in g["issues"]:
            out += [f"### {escape(title(i['title']))}", "",
                    f"- Fingerprint: {code(i['fingerprint'])}; location: {code(i['location'])}; severity: {severity(i['severity'])}",
                    f"- Now: {escape(said(i['now']))}; rounds: {i['rounds']}", ""]
            for e in threads_by_fp.get(i["fingerprint"], []):
                data = e.get("data") or {}
                label = ROLE_LABELS.get(e["role"], e["role"])
                text = agent_text(e) if e["role"] == "agent" else said(e.get("text", ""))
                out.append(f"- {when(e.get('at', ''))} round {e.get('round', 1)} {label}: {escape(text)}")
                if e["role"] == "agent" and data.get("diff"):
                    out += ["", *fence(data["diff"], "diff"), ""]
            out.append("")
    return "\n".join(out)


def tracking_csv(progress: dict, counts: dict) -> str:
    from codereview.reports.fixreports import _csv_safe

    rounds = progress.get("rounds", [])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["Category", "Severity", "Finding", "Location", "Fingerprint", "Status now", "Resolved",
                     "Needs follow-up", "Rounds tried"] + [f"Round {r['round']}" for r in rounds])
    for g in progress.get("groups", []):
        for i in g["issues"]:
            writer.writerow([_csv_safe(v) for v in (
                [category(g), severity(i["severity"]), title(i["title"]), i["location"], i["fingerprint"], said(i["now"]),
                 "Yes" if i["phase"] == "act" else "No", "Yes" if i["followup"] else "No", i["rounds"]]
                + [CELL_LABELS.get(c, c) for c in i["cells"]])])
    return chr(0xFEFF) + buffer.getvalue()


# ---------------------------------------------------------------- 修改結果報告(fixloop.batch_report 的英文版)
def batch_report(info: dict, tasks: list, states: dict[str, dict], project: str = "") -> str:
    out = _batch_header(info, tasks, states, project)
    out += ["", "## Overview", "", "| ID | Finding | Location | Agent's conclusion | Now |", "| --- | --- | --- | --- | --- |"]
    out += [_overview_row(task, steps, states.get(fp, {})) for task, steps, fp in tasks]
    for task, steps, fp in tasks:
        out += _task_section(task, steps, fp, states.get(fp, {}))
    out.append("")
    return "\n".join(out)


def _batch_header(info: dict, tasks: list, states: dict[str, dict], project: str) -> list[str]:
    from codereview.storage.db import local_time

    batch = info["batch"]
    summary = info.get("summary", {})
    results, rescan = summary.get("results", {}), summary.get("rescan", {})
    solved = sum(1 for _, _, fp in tasks if states.get(fp, {}).get("phase") == "act")
    out = [f"# Fix results: {escape(project or 'project')}", "",
           f"<!-- argus-batch-report batch={batch} round={info['round']} -->", "",
           f"- Batch ID: {code(batch)}",
           f"- Round: {info['round']}",
           f"- Exported: {local_time(info.get('exported_at', ''))} (worksheet {escape(info.get('worksheet', ''))})",
           f"- Imported report: {escape(info.get('report_file') or 'not imported yet')}"
           + (f" ({local_time(info['imported_at'])})" if info.get("imported_at") else ""),
           f"- Tasks: {len(tasks)}; resolved so far {solved}",
           f"- Start confirmed: {escape(summary.get('ack') or 'none')}; agent: {escape(summary.get('agent') or 'not filled in')}",
           f"- File hashes (SHA-256, to check the files were not changed): worksheet "
           f"{code(summary.get('worksheetSha', '')[:16] or '-')}, report {code(summary.get('reportSha', '')[:16] or '-')}", ""]
    if results:
        out += [f"- When applied: marked {results.get('marked', 0)} (false positive, accepted risk), needs follow-up "
                f"{results.get('back', 0)}, waiting for a rescan {results.get('waiting', 0)} (of which not enough evidence "
                f"{results.get('weak', 0)})"]
    if rescan:
        out += [f"- Rescan: confirmed fixed {rescan.get('gone', 0)}, still there {rescan.get('still', 0)}"]
    return out


def _now(state: dict) -> str:
    from codereview.reports.fixloop import PHASE_LABELS, RESOLUTION_LABELS

    if state.get("phase") == "act":
        return said(RESOLUTION_LABELS.get(state.get("resolution", ""), ""))
    return said(state.get("waiting") or PHASE_LABELS.get(state.get("phase", "plan"), ""))


def _overview_row(task: dict, steps: list[dict], state: dict) -> str:
    data = task.get("data") or {}
    agent = next((e for e in steps if e["role"] == "agent"), None)
    conclusion = (STATUSES.get(agent.get("kind", "")) or said((agent.get("data") or {}).get("claimedLabel", ""))) if agent \
        else "No report"
    return (f"| {data.get('task', '')} | {_cellsafe(title(data.get('title', '')))} | "
            f"{code(str(data.get('file_path', '')) + ':' + str(data.get('line_start', '')))} | {escape(conclusion)} | "
            f"{escape(_now(state))} |")


def _task_section(task: dict, steps: list[dict], fp: str, state: dict) -> list[str]:
    from codereview.reports.fixloop import PHASE_LABELS, RESOLUTION_LABELS

    data = task.get("data") or {}
    phase = said(PHASE_LABELS.get(state.get("phase", "plan"), ""))
    out = ["", f"## {data.get('task', '')} {escape(title(data.get('title', '')))}", "",
           f"- Fingerprint: {code(fp)}",
           f"- Location: {code(str(data.get('file_path', '')) + ':' + str(data.get('line_start', '')))}",
           f"- Severity: {escape(severity(str(data.get('severity', ''))))}; rule: {escape(str(data.get('rule_id', '')))}",
           f"- Status now: {escape(phase)}"
           + (f" ({escape(said(RESOLUTION_LABELS.get(state.get('resolution', ''), '')))})" if state.get("resolution") else "")]
    agent = next((e for e in steps if e["role"] == "agent"), None)
    if agent is None:
        return out + ["", "The agent did not report on this task."]
    return out + _agent_said(agent) + _checked(steps, agent.get("data") or {})


def _agent_said(agent: dict) -> list[str]:
    a = agent.get("data") or {}
    conclusion = STATUSES.get(agent.get("kind", "")) or said(a.get("claimedLabel", ""))
    out = ["", "### What the agent said", "", f"- Conclusion: {escape(conclusion)}"]
    out += [f"- {name[0].upper() + name[1:]}: {escape(a[key])}" for key, name in AGENT_FIELDS if a.get(key)]
    if agent.get("text"):
        out.append(f"- Reason: {escape(agent['text'])}")
    if a.get("diff"):
        out += ["", "Before and after:", "", *fence(a["diff"], "diff")]
    return out


def _checked(steps: list[dict], data: dict) -> list[str]:
    from codereview.storage.db import local_time

    out = ["", "### What was confirmed", ""]
    for e in steps:
        if e["role"] in ("ai", "decision", "rescan", "followup"):
            out.append(f"- {ROLE_LABELS.get(e['role'], e['role'])} ({local_time(e.get('at', ''))}): {escape(said(e.get('text', '')))}")
    if data.get("note"):
        out.append(f"- Check on import: {escape(said(data['note']))}")
    return out
