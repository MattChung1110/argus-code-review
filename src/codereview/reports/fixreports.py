"""修改流程的報表(Markdown 與 CSV)。都由問題清單與修改紀錄算出來,不碰被檢測的專案。

    progress_report   修改進度總表:每一輪派了幾個、解決幾個;每個分類的進度;每個問題每一輪的結果。
    open_report       未解決問題清單:還沒解決的問題,依嚴重度排,附上試過幾輪、最後的確認結果、延伸指示。
    marks_register    標記清冊:所有被標記為誤報或接受風險的問題與理由(稽核時用)。
    trace_report      問題追蹤全紀錄:每個問題從派工到解決的每一步(誰說了什麼、何時)。
    tracking_csv      追蹤總表(CSV):一個問題一列,可以用 Excel 篩選、做樞紐分析。

每個函式的 lang="en" 用英文(第 37 代,fixreports_en.py);其他照舊用繁體中文。
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

from codereview.reports.fixloop import CELL_LABELS, PHASE_LABELS, ROLE_LABELS
from codereview.reports.fixprompt import SEVERITY_NAMES, code, escape, fence

CELL_MARKS = {"sent": "修改中", "answered": "已回報", "waiting": "等檢測", "back": "未解決", "solved": "解決", "done": "✓", "": "—"}
KINDS = {"progress": "修改進度總表", "open": "未解決問題清單", "marks": "標記清冊", "trace": "問題追蹤全紀錄", "csv": "追蹤總表"}


def _cellsafe(text: str) -> str:
    return escape(str(text)).replace("|", "\\|")


def _stamp() -> str:
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M")


def _header(title: str, project: str, counts: dict) -> list[str]:
    return [f"# {title}:{escape(project or '專案')}", "",
            f"- 產生時間:{_stamp()}",
            f"- 確認的問題:{counts.get('total', 0)} 個;已解決 {counts.get('act', 0)} 個({counts.get('percent', 0)}%),"
            f"未解決 {counts.get('open', 0)} 個",
            f"- 未解決的分布:待處理 {counts.get('fresh', 0)}、修改中 {counts.get('do', 0)}、需要延伸 {counts.get('followup', 0)}、"
            f"等重新檢測 {counts.get('check', 0)}",
            f"- 已解決的來源:重新檢測後確認修好 {counts.get('fixed', 0)}、標記為誤報或接受風險 {counts.get('marked', 0)}",
            f"- 僅供參考(未經確認的推測,不列入):{counts.get('reference', 0)} 個", ""]


def progress_report(progress: dict, counts: dict, project: str = "", lang: str = "zh_TW") -> str:
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.progress_report(progress, counts, project)
    out = _header("修改進度總表", project, counts)
    rounds = progress.get("rounds", [])
    out += ["## 每一輪的結果", ""]
    if not rounds:
        out += ["還沒有匯出過修改包。", ""]
    else:
        out += ["| 輪次 | 批次編號 | 開始時間 | 派出 | 這一輪解決 | 沒解決 | 等重新檢測 | 還沒回報 | 累計解決 |",
                "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for r in rounds:
            out.append(f"| 第 {r['round']} 輪 | {code(r['batch']) if r['batch'] else '(舊版,沒有編號)'} | {r.get('dateText', '')} | {r['sent']} | "
                       f"{r['solved']} | {r['back']} | {r['waiting']} | {r['pending']} | {r['solvedTotal']} |")
        out.append("")
    out += ["## 每個分類的進度", "", "| 分類 | 問題數 | 已解決 | 未解決 | 解決比例 |", "| --- | --- | --- | --- | --- |"]
    for g in progress.get("groups", []):
        n = len(g["issues"])
        out.append(f"| {_cellsafe(g['label'])} | {n} | {g['solved']} | {n - g['solved']} | {round(100 * g['solved'] / n) if n else 0}% |")
    out += ["", "## 每個問題每一輪的結果", "",
            "格子的意思:解決 = 這一輪解決;未解決 = 這一輪沒解決,需要延伸;等檢測 = 說已修正,等重新檢測;"
            "修改中 = 派出去了還沒回報;✓ = 之前已經解決;— = 這一輪沒有派工。", ""]
    head = "| " + " | ".join(["嚴重度", "問題", "位置", *(f"第 {r['round']} 輪" for r in rounds), "現在"]) + " |"
    for g in progress.get("groups", []):
        out += [f"### {escape(g['label'])}({g['solved']} / {len(g['issues'])} 已解決)", "", head,
                "|" + " --- |" * (len(rounds) + 4)]     # 沒有任何輪次時也不會多一個空欄
        for i in g["issues"]:
            cells = " | ".join(CELL_MARKS.get(c, c) for c in i["cells"])
            out.append(f"| {SEVERITY_NAMES.get(i['severity'], i['severity'])} | {_cellsafe(i['title'])} | {code(i['location'])} | "
                       f"{cells} | {_cellsafe(i['now'])} |")
        out.append("")
    return "\n".join(out)


def open_report(rows: list[dict], states: dict[str, dict], counts: dict, project: str = "", lang: str = "zh_TW") -> str:
    """rows:這次檢測的問題(dict)。只列確認的、還沒解決的。"""
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    todo = [d for d in rows if states.get(d["fingerprint"], {}).get("phase") != "act"
            and not states.get(d["fingerprint"], {}).get("reference")]
    todo.sort(key=lambda d: (order.get(d["severity"], 9), d["file_path"], d["line_start"]))
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.open_report(todo, states, counts, project)
    out = _header("未解決問題清單", project, counts)
    if not todo:
        return "\n".join(out + ["確認的問題都已經解決。", ""])
    out += ["| # | 嚴重度 | 問題 | 位置 | 狀態 | 試過幾輪 |", "| --- | --- | --- | --- | --- | --- |"]
    for n, d in enumerate(todo, 1):
        s = states.get(d["fingerprint"], {})
        out.append(f"| {n} | {SEVERITY_NAMES.get(d['severity'], d['severity'])} | {_cellsafe(d['title'])} | "
                   f"{code(d['file_path'] + ':' + str(d['line_start']))} | {_cellsafe(s.get('waiting') or PHASE_LABELS.get(s.get('phase', 'plan'), ''))} | "
                   f"{s.get('round', 0)} |")
    out += ["", "## 需要延伸的問題:上一輪的結果與下一輪的要求", ""]
    follow = [d for d in todo if states.get(d["fingerprint"], {}).get("followup")]
    if not follow:
        out += ["沒有需要延伸的問題。", ""]
    for d in follow:
        s = states.get(d["fingerprint"], {})
        out += [f"### {escape(d['title'])}", "",
                f"- 位置:{code(d['file_path'] + ':' + str(d['line_start']))};嚴重度:{SEVERITY_NAMES.get(d['severity'], d['severity'])};"
                f"已經試過 {s.get('round', 0)} 輪",
                f"- 上一輪的確認結果:{escape(s.get('reply', '') or '(沒有)')}",
                f"- 下一輪的延伸指示:{escape(s.get('instruction', '') or '(還沒有寫,匯出時會用上一輪的確認結果)')}", ""]
    return "\n".join(out)


def marks_register(rows: list[dict], marks: dict[str, dict], counts: dict, project: str = "", lang: str = "zh_TW") -> str:
    """marks:{指紋: {mark, reason}}。"""
    marked = [d for d in rows if d.get("mark")]
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.marks_register(marked, marks, counts, project)
    out = _header("標記清冊(誤報與接受風險)", project, counts)
    if not marked:
        return "\n".join(out + ["沒有被標記的問題。", ""])
    for kind, name in (("false_positive", "誤報"), ("accepted_risk", "接受風險"), ("no_change", "不值得修改")):
        part = [d for d in marked if d["mark"] == kind]
        out += [f"## {name}({len(part)} 個)", ""]
        if not part:
            out += ["沒有。", ""]
            continue
        out += ["| 嚴重度 | 問題 | 位置 | 規則 | 理由 |", "| --- | --- | --- | --- | --- |"]
        for d in sorted(part, key=lambda d: (d["file_path"], d["line_start"])):
            reason = marks.get(d["fingerprint"], {}).get("reason", "")
            out.append(f"| {SEVERITY_NAMES.get(d['severity'], d['severity'])} | {_cellsafe(d['title'])} | "
                       f"{code(d['file_path'] + ':' + str(d['line_start']))} | {_cellsafe(d['rule_id'])} | {_cellsafe(reason)} |")
        out.append("")
    out += ["每一筆標記的時間與操作的人記在稽核紀錄(可信度頁可以匯出),改掉或刪掉任何一筆都驗得出來。", ""]
    return "\n".join(out)


def trace_report(progress: dict, threads_by_fp: dict[str, list[dict]], counts: dict, project: str = "", local_time=None,
                 lang: str = "zh_TW") -> str:
    """每個問題的完整過程。local_time:把資料庫時間換成當地時間的函式。"""
    when = local_time or (lambda v: str(v)[:16].replace("T", " "))
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.trace_report(progress, threads_by_fp, counts, project, when)
    out = _header("問題追蹤全紀錄", project, counts)
    if not progress.get("groups"):
        return "\n".join(out + ["還沒有修改紀錄。", ""])
    for g in progress["groups"]:
        out += [f"## {escape(g['label'])}", ""]
        for i in g["issues"]:
            out += [f"### {escape(i['title'])}", "",
                    f"- 指紋:{code(i['fingerprint'])};位置:{code(i['location'])};嚴重度:{SEVERITY_NAMES.get(i['severity'], i['severity'])}",
                    f"- 現在:{escape(i['now'])};經過 {i['rounds']} 輪", ""]
            for e in threads_by_fp.get(i["fingerprint"], []):
                data = e.get("data") or {}
                label = ROLE_LABELS.get(e["role"], e["role"])
                text = e.get("text", "")
                if e["role"] == "agent":
                    parts = [f"結論「{data.get('claimedLabel', '')}」"]
                    for key, name in (("cause", "根本原因"), ("change", "怎麼改"), ("changes", "修改的檔案"), ("tests", "測試"),
                                      ("response", "對上一輪的回應"), ("risks", "還有的風險")):
                        if data.get(key):
                            parts.append(f"{name}:{data[key]}")
                    if text:
                        parts.append(f"理由:{text}")
                    text = ";".join(parts)
                out.append(f"- {when(e.get('at', ''))} 第 {e.get('round', 1)} 輪 {label}:{escape(text)}")
                if e["role"] == "agent" and data.get("diff"):
                    out += ["", *fence(data["diff"], "diff"), ""]
            out.append("")
    return "\n".join(out)


def _csv_safe(value):
    """標題與位置來自被檢測的專案。以 =、+、-、@ 開頭的字 Excel 會當成公式執行,前面加一個單引號讓它只是文字。"""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def tracking_csv(progress: dict, counts: dict, lang: str = "zh_TW") -> str:
    """一個問題一列。欄位:分類、嚴重度、問題、位置、指紋、現在的狀態、是否已解決、需要延伸、試過幾輪、每一輪的結果。"""
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.tracking_csv(progress, counts)
    rounds = progress.get("rounds", [])
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["分類", "嚴重度", "問題", "位置", "指紋", "現在的狀態", "已解決", "需要延伸", "試過幾輪"]
                    + [f"第{r['round']}輪" for r in rounds])
    for g in progress.get("groups", []):
        for i in g["issues"]:
            writer.writerow([_csv_safe(v) for v in (
                [g["label"], SEVERITY_NAMES.get(i["severity"], i["severity"]), i["title"], i["location"], i["fingerprint"],
                 i["now"], "是" if i["phase"] == "act" else "否", "是" if i["followup"] else "否", i["rounds"]]
                + [CELL_LABELS.get(c, c) for c in i["cells"]])])
    return chr(0xFEFF) + buffer.getvalue()          # 加 BOM,Excel 才會用 UTF-8 開
