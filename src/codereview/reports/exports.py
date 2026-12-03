"""匯出:JSON(給 CI 與其他工具)、Excel 問題清單、PDF 摘要、架構圖 SVG(讓 HTML 報告可以離線開啟)。"""
from __future__ import annotations

import json
import math
from html import escape
from pathlib import Path

from codereview.models import SEVERITY_LABELS
from codereview.storage.db import Store

_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
STATUS_LABELS = {"new": "新增", "persisting": "還沒處理", "reappeared": "復發"}
MARK_LABELS = {"false_positive": "誤報", "accepted_risk": "接受風險", "no_change": "不值得修改", "": ""}
COLUMNS = [("嚴重度", 8), ("規則", 16), ("問題", 44), ("檔案", 30), ("行號", 7), ("所屬函式", 28), ("類型", 14),
           ("來源", 10), ("狀態", 9), ("標記", 10), ("說明", 60), ("風險", 60), ("修正建議", 60), ("CWE", 10),
           ("審查意見", 10), ("負責人", 16), ("放了幾天", 9),       # 第 9 代:負責人與放了幾天
           ("修改包第幾批", 10)]                                    # 第 14 代:照現在的每批幾個,這個問題會在第幾批


def _sorted(findings: list[dict]) -> list[dict]:
    return sorted(findings, key=lambda d: (_ORDER[d["severity"]], d["file_path"], d["line_start"]))


def _plain(value):
    """寫進試算表的文字:開頭是 = + - @(或 Tab、換行)的,前面加一個單引號,試算表就會當成文字而不是公式。

    問題的標題、說明、檔名來自檢測工具、AI 與被檢測的程式,不能讓它們變成會執行的公式。數字不動。
    """
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r", "\n"):
        return "'" + value
    return value


def _row(d: dict, local=None) -> list:
    """問題清單的一列。local 是 export_labels.Localizer(跟著介面語言;沒給就是繁體中文原文)。"""
    from codereview.findings.merge import rule_text
    from codereview.reports.export_labels import Localizer
    from codereview.reports.review_guide import label_of, label_text

    local = local or Localizer()
    return [_plain(v) for v in (
        # 規則欄:同一行合進來的另一個工具的規則也列出(TAINT-CMD + B602;第 38 代 R4-1)
        local.label(SEVERITY_LABELS[d["severity"]]), rule_text(d), local.title(d["title"]), d["file_path"], d["line_start"],
        d.get("symbol", ""), d["category"], d["source"], local.label(STATUS_LABELS.get(d.get("status", ""), "")),
        local.label(MARK_LABELS.get(d.get("mark", ""), "")), local.text(d["message"]), local.text(d.get("risk", "")),
        local.text(d.get("suggestion", "")), d.get("cwe", ""), local.label(label_text(label_of(d))),
        d.get("owner", ""), d.get("ageDays", ""), d.get("batch", ""))]


def localized_finding(d: dict, local) -> dict:
    """一個問題給人看的文字(標題、說明、風險、建議)換成 local 的語言;規則代號、路徑、程式碼片段、指紋照原樣。"""
    if local.language == "zh_TW":
        return d
    from codereview.reports.html import WHOLE_PROJECT, WHOLE_PROJECT_EN

    out = {**d, "title": local.title(d.get("title") or ""),
           **{key: local.text(d.get(key) or "") for key in ("message", "risk", "suggestion") if key in d}}
    if d.get("snippet") == WHOLE_PROJECT:              # 「整個專案」的問題:片段欄是說明,不是使用者的程式碼
        out["snippet"] = WHOLE_PROJECT_EN if local.language == "en" else local.label(WHOLE_PROJECT)
    return out


def localize_scan_json(data: dict, language: str) -> dict:
    """JSON 匯出跟著語言(第 38 代,命令列的 --lang):給人看的文字換成那個語言,用的是和 HTML 報告同一套翻譯
    (finding_title、finding_text、門檻規則與摘要的句型)。鍵、規則代號、嚴重度等代碼、路徑都不變;繁體中文原樣回傳。"""
    from codereview.reports.export_labels import Localizer

    local = Localizer(language)
    if local.language == "zh_TW":
        return data
    from codereview.desktop.sentences import by_sentence

    gate = data.get("gate") or {}
    if gate:
        gate = {**gate, "label": local.label(gate.get("label", "")),
                "reasons": [{**r, "text": local.text(r.get("text", ""))} for r in gate.get("reasons", [])],
                **({"policyText": by_sentence(gate["policyText"], local.language, "POLICY", "POLICY_PARTS")}
                   if gate.get("policyText") else {})}
    summary = data.get("summary") or {}
    if summary:
        summary = local.summary(summary)
        if not summary.get("by_ai") and summary.get("diff_note"):
            summary = {**summary, "diff_note": by_sentence(summary["diff_note"], local.language)}
    diff = data.get("diff")
    if isinstance(diff, dict):
        diff = {key: [localized_finding(f, local) if isinstance(f, dict) else f for f in value]
                if isinstance(value, list) else value for key, value in diff.items()}
    scan = data["scan"]
    if "grade_title" in scan:
        scan = {**scan, "grade_title": local.label(scan["grade_title"])}
    return {**data, "scan": scan, "gate": gate, "summary": summary, "diff": diff,
            "stale": [{**s, "title": local.title(s.get("title") or "")} for s in data.get("stale", [])],
            "findings": [localized_finding(d, local) for d in data["findings"]]}


def scan_json(store: Store, scan_id: int, language: str = "zh_TW") -> dict:
    """一次檢測的完整結果。CI 可以讀 gate.result 決定要不要擋下合併。
    language:給人看的文字用的語言(localize_scan_json);預設繁體中文,和以前一模一樣。"""
    scan = store.scan_info(scan_id)
    extra = scan["extra"]
    findings = _sorted(store.current_findings(scan_id))
    from codereview.findings import scoring

    at_scan = scan["health_score"]
    if store.latest_scan_id(scan["root_path"]) == scan_id:
        # 最新一次檢測:分數與評級用現在的標記重算,和畫面上看到的一樣;檢測當時的分數另外留著
        now = scoring.live(findings, int(scan.get("loc", 0) or 0))
        scan = {**scan, "health_score": now["score"]}
        grade = now["grade"]
    else:
        open_now = [d for d in findings if d["verified"] and not d["mark"]]
        grade = scoring.grade(at_scan, sum(1 for d in open_now if d["severity"] == "critical"),
                              sum(1 for d in open_now if d["severity"] == "high"))
    return localize_scan_json({
        "scan": {**{key: scan[key] for key in ("id", "root_path", "mode", "started_at", "finished_at", "health_score",
                                                "loc", "file_count", "readonly_ok", "changed_files", "cost_usd")},
                 "health_score_at_scan": at_scan, "grade": grade["letter"], "grade_title": grade["title"]},
        "gate": extra.get("gate", {}), "summary": extra.get("summary", {}),
        "diff": scan["diff"], "tools": extra.get("tools", {}), "stale": extra.get("stale", []),
        "findings": findings,
    }, language)


def write_json(store: Store, scan_id: int, target: Path | str, language: str = "zh_TW") -> None:
    Path(target).write_text(json.dumps(scan_json(store, scan_id, language), ensure_ascii=False, indent=2),
                            encoding="utf-8")


def write_xlsx(store: Store, scan_id: int, target: Path | str, progress=None, language: str = "zh_TW",
               people: dict | None = None) -> None:
    """Excel:第一張是摘要,第二張是問題清單(可篩選)。需要 openpyxl。language 是標籤與問題文字的語言。
    people:{問題: {owner, ageDays}}(畫面上算好的負責人與放了幾天;命令列沒有時這兩欄是空的)。"""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    from codereview.reports.export_labels import Localizer

    local = Localizer(language)
    data = scan_json(store, scan_id)
    book = Workbook()
    summary = book.active
    summary.title = local.label("摘要")
    scan = data["scan"]
    counts = {level: sum(1 for d in data["findings"] if d["severity"] == level and d["verified"] and not d["mark"])
              for level in _ORDER}
    brief = local.summary(data["summary"])
    rows = [("專案", scan["root_path"]), ("檢測編號", scan["id"]), ("完成時間", scan["finished_at"]),
            ("檢測方式", scan["mode"]), ("健康分數", scan["health_score"]),
            ("品質門檻", local.label(data["gate"].get("label", ""))),
            ("門檻原因", "\n".join(local.text(r["text"]) for r in data["gate"].get("reasons", []))),
            *[(f"{SEVERITY_LABELS[level]}問題", counts[level]) for level in _ORDER],
            ("檔案數", scan["file_count"]), ("程式行數", scan["loc"]),
            ("原始碼未被修改", local.label("是" if scan["readonly_ok"] else "否")),
            ("摘要", brief.get("summary", "")),
            ("建議優先處理", "\n".join(brief.get("priorities", [])))]
    for label, value in rows:
        summary.append([local.label(label), _plain(value)])
    summary.column_dimensions["A"].width = 18
    summary.column_dimensions["B"].width = 90
    for row in summary.iter_rows():
        row[0].font = Font(bold=True)
        row[1].alignment = Alignment(wrap_text=True, vertical="top")

    sheet = book.create_sheet(local.label("問題清單"))
    sheet.append([local.label(name) for name, _ in COLUMNS])
    colors = {"critical": "F8B4B4", "high": "FBD0A6", "medium": "FBE7A1", "low": "CFE0F5"}
    fills = {level: PatternFill("solid", fgColor=color) for level, color in colors.items()}
    # 不能每列都讀 sheet.max_row:它每次都要掃過全部的格子,三萬列時會變成好幾分鐘
    total = max(1, len(data["findings"]))
    people = people or {}
    for row_number, d in enumerate(data["findings"], 2):
        sheet.append(_row({**d, **people.get(d["fingerprint"], {})}, local))
        sheet.cell(row=row_number, column=1).fill = fills[d["severity"]]
        if progress is not None and row_number % 500 == 0:
            progress(0.85 * row_number / total)                  # 寫入列約佔八成五,存檔佔剩下的
    for index, (_, width) in enumerate(COLUMNS, 1):
        sheet.column_dimensions[get_column_letter(index)].width = width
        sheet.cell(row=1, column=index).font = Font(bold=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    book.save(str(target))


PDF_ZH = {
    "title": "<h1>程式碼檢測摘要</h1>", "scan": "<p>{0}<br>第 {1} 次檢測,{2} 完成</p>",
    "grade": "<h2>健康評級 {0}({1},{2} 分),品質門檻:{3}</h2>", "sep": "、", "files": ";{0} 個檔案,{1} 行。",
    "same": "原始碼在檢測前後完全相同。", "changed": "檢測期間有檔案被其他程式修改。", "summary": "<h2>摘要</h2>",
    "priorities": "<h2>建議優先處理</h2>", "stale": "<h2>拖了三次以上還沒處理</h2>", "stale_item": "<li>{0}({1},連續 {2} 次)</li>",
    "worst": "<h2>最嚴重的問題</h2>", "head": "<tr><th>嚴重度</th><th>問題</th><th>位置</th></tr>",
}
PDF_EN = {
    "title": "<h1>Code review summary</h1>", "scan": "<p>{0}<br>Scan #{1}, finished {2}</p>",
    "grade": "<h2>Health grade {0} ({1}, {2} points), quality gate: {3}</h2>", "sep": ", ", "files": "; {0} files, {1} lines. ",
    "same": "The source was identical before and after the scan.", "changed": "Some files were changed by another program during the scan.",
    "summary": "<h2>Summary</h2>", "priorities": "<h2>Deal with these first</h2>", "stale": "<h2>Open for three scans or more</h2>",
    "stale_item": "<li>{0} ({1}, {2} scans in a row)</li>", "worst": "<h2>Most severe findings</h2>",
    "head": "<tr><th>Severity</th><th>Finding</th><th>Location</th></tr>",
}


def _pdf_header(scan: dict, gate: dict, counted: list[dict], local, words: dict) -> list[str]:
    """PDF 摘要的開頭:標題、哪一次檢測、評級與門檻、門檻原因、各嚴重度數量與規模、原始碼有沒有被改。"""
    counts = {level: sum(1 for d in counted if d["severity"] == level) for level in _ORDER}
    return [
        words["title"],
        words["scan"].format(escape(scan["root_path"]), scan["id"], escape(scan["finished_at"])),
        words["grade"].format(scan.get("grade", ""), escape(local.label(scan.get("grade_title", ""))),
                              f"{scan['health_score']:g}", escape(local.label(gate.get("label", "")))),
        "<ul>" + "".join(f"<li>{escape(local.text(r['text']))}</li>" for r in gate.get("reasons", [])) + "</ul>",
        "<p>" + words["sep"].join(f"{local.label(SEVERITY_LABELS[level])} {counts[level]}" for level in _ORDER)
        + words["files"].format(scan["file_count"], scan["loc"])
        + (words["same"] if scan["readonly_ok"] else words["changed"]) + "</p>",
    ]


def summary_html(store: Store, scan_id: int, language: str = "zh_TW") -> str:
    """給 PDF 用的一頁式摘要(簡單的 HTML,Qt 的 QTextDocument 可以直接排版)。
    language:繁體中文(預設,和原本一字不差)、English、简体中文(整份轉換)。"""
    from codereview.reports.export_labels import Localizer

    data = scan_json(store, scan_id)
    local = Localizer("en" if language == "en" else "zh_TW")
    words = PDF_EN if language == "en" else PDF_ZH
    scan, gate, summary = data["scan"], data["gate"], local.summary(data["summary"])
    if language == "en" and not summary.get("by_ai") and summary.get("diff_note"):
        from codereview.desktop.sentences import by_sentence

        summary = {**summary, "diff_note": by_sentence(summary["diff_note"], "en")}
    counted = [d for d in data["findings"] if d["verified"] and not d["mark"]]
    parts = _pdf_header(scan, gate, counted, local, words) + [
        f"{words['summary']}<p>{escape(summary.get('summary', ''))}</p>"]
    if summary.get("diff_note"):
        parts.append(f"<p>{escape(summary['diff_note'])}</p>")
    if summary.get("priorities"):
        parts.append(words["priorities"] + "<ol>" + "".join(f"<li>{escape(p)}</li>" for p in summary["priorities"]) + "</ol>")
    if data["stale"]:
        parts.append(words["stale"] + "<ul>" + "".join(
            words["stale_item"].format(escape(local.title(s["title"])), escape(s["location"]), s["streak"])
            for s in data["stale"][:10]) + "</ul>")
    parts.append(words["worst"] + "<table border='1' cellspacing='0' cellpadding='4' width='100%'>" + words["head"])
    for d in counted[:25]:
        parts.append(f"<tr><td>{local.label(SEVERITY_LABELS[d['severity']])}</td><td>{escape(local.title(d['title']))}</td>"
                     f"<td>{escape(d['file_path'])}:{d['line_start']}</td></tr>")
    parts.append("</table>")
    html = "\n".join(parts)
    if language == "zh_CN":
        convert = Localizer("zh_CN")._convert
        html = convert(html) if convert else html
    return html


def write_pdf(store: Store, scan_id: int, target: Path | str, language: str = "zh_TW") -> None:
    """PDF 摘要。需要已經有 QGuiApplication(桌面介面與命令列都會先建立)。language 是摘要的語言。"""
    from PySide6.QtCore import QMarginsF
    from PySide6.QtGui import QFont, QPageLayout, QPageSize, QPdfWriter, QTextDocument

    writer = QPdfWriter(str(target))
    writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
    writer.setPageMargins(QMarginsF(15, 15, 15, 15), QPageLayout.Unit.Millimeter)
    document = QTextDocument()
    from codereview.desktop import fonts

    document.setDefaultFont(QFont(fonts.family("text"), 10))
    document.setHtml(summary_html(store, scan_id, language))
    document.print_(writer)


def _svg_words(language: str) -> dict:
    """SVG 裡給人看的字:English 用英文,其他語言用中文(简体中文由報告整份轉換)。"""
    if language == "en":
        from codereview.desktop.report_en import SVG_EN

        return {**SVG_EN, "no_modules": "No modules to draw.",
                "issues": lambda n: f"{n} finding(s)", "lines": lambda n: f"{n} lines", "sep": ", ",
                "clean": "no findings", "used_by": lambda n: f"imported by {n} file(s)"}
    return {"arch": "模組架構圖", "neuro": "立體網狀圖:節點是檔案,連線是匯入關係", "empty": "沒有可以畫的檔案。",
            "no_modules": "沒有可以畫的模組。", "issues": lambda n: f"{n} 個問題", "lines": lambda n: f"{n} 行",
            "sep": ",", "clean": "沒有問題", "used_by": lambda n: f"{n} 個檔案匯入它"}


def graph_svg(layout: dict, language: str = "zh_TW") -> str:
    """把分層後的架構圖畫成 SVG(內嵌在 HTML 報告裡,不需要連網)。"""
    words = _svg_words(language)
    nodes, edges = layout.get("nodes", []), layout.get("edges", [])
    if not nodes:
        return f"<p>{words['no_modules']}</p>"
    node_w, node_h, col_gap, row_gap, margin = 170, 46, 110, 18, 24
    width = margin * 2 + layout["columns"] * (node_w + col_gap) - col_gap + 60
    height = margin * 2 + layout["rows"] * (node_h + row_gap) - row_gap

    def position(n: dict) -> tuple[float, float]:
        return margin + n["col"] * (node_w + col_gap), margin + n["row"] * (node_h + row_gap)

    def tone(risk: float) -> str:
        return "#c62828" if risk >= 10 else "#e65100" if risk >= 5 else "#b28704" if risk >= 2 \
            else "#5d7fa8" if risk > 0 else "#2e7d32"

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
           f'height="{height}" font-family="Microsoft JhengHei, PingFang TC, Noto Sans CJK TC, sans-serif" role="img" aria-label="{words["arch"]}">',
           '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
           'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="context-stroke"/></marker></defs>']
    for e in edges:
        a, b = nodes[e["source"]], nodes[e["target"]]
        (ax, ay), (bx, by) = position(a), position(b)
        x1, y1 = ax + node_w, ay + node_h / 2
        if b["col"] > a["col"]:
            x2, y2 = bx, by + node_h / 2
            mid = (x2 - x1) / 2
            path = f"M{x1},{y1} C{x1 + mid},{y1} {x2 - mid},{y2} {x2},{y2}"
        else:
            shift = -8 if e["source"] < e["target"] else 8
            x2, y2, y1 = bx + node_w, by + node_h / 2 + shift, y1 - shift
            bulge = 44 + abs(y2 - y1) * 0.18
            path = f"M{x1},{y1} C{x1 + bulge},{y1} {x2 + bulge},{y2} {x2},{y2}"
        color = "#FF5148" if e["cycle"] else "#5B626C"
        out.append(f'<path d="{path}" fill="none" stroke="{color}" stroke-width="{2 if e["cycle"] else 1.3}" '
                   'marker-end="url(#arrow)"/>')
    for n in nodes:
        x, y = position(n)
        label = escape(n["label"])
        lines = words["lines"](n["loc"])
        note = f"{words['issues'](n['issues'])}{words['sep']}{lines}" if n["issues"] else lines
        out.append(f'<g><title>{escape(n["id"])}({escape(n["path"])})</title>'
                   f'<rect x="{x}" y="{y}" width="{node_w}" height="{node_h}" rx="8" fill="#17191C" stroke="#2A2D33"/>'
                   f'<rect x="{x}" y="{y + 6}" width="4" height="{node_h - 12}" rx="2" fill="{tone(n["risk"])}"/>'
                   f'<text x="{x + 12}" y="{y + 19}" font-size="13" font-weight="700" fill="#F2F3F5">{label}</text>'
                   f'<text x="{x + 12}" y="{y + 36}" font-size="11" fill="#9AA0A8">{note}</text></g>')
    out.append("</svg>")
    return "\n".join(out)


NODE_TONES = {"critical": "#FF5148", "high": "#FF9838", "medium": "#F2C230", "low": "#7F97B5", "": "#2F93A6"}
LINK_TONES = {"cycle": "#FF4FB6", "risk": "#A98BFF", "normal": "#3FB6CC"}


def neuro_svg(layout: dict, language: str = "zh_TW") -> str:
    """立體網狀圖的靜態版本(SVG,內嵌在 HTML 報告裡,不需要連網)。

    和桌面程式同一張圖、同一組位置,從固定的角度投影成平面:節點是檔案(越大行數越多,顏色是最嚴重的問題),
    連線是匯入關係(桃紅是循環依賴,紫色是依賴到有高風險問題的檔案)。滑鼠停在節點上會顯示檔案與問題數。
    """
    words = _svg_words(language)
    nodes = layout.get("nodes", [])
    if not nodes:
        return f"<p>{words['empty']}</p>"
    yaw, pitch, unit = math.radians(24), math.radians(18), 46.0

    def project(n: dict) -> tuple[float, float, float]:
        x, y, z = n["sx"], n["sy"], n["sz"]
        x, z = x * math.cos(yaw) + z * math.sin(yaw), -x * math.sin(yaw) + z * math.cos(yaw)
        y, z = y * math.cos(pitch) - z * math.sin(pitch), y * math.sin(pitch) + z * math.cos(pitch)
        return x * unit, -y * unit, z                      # 畫面座標(y 向下)與深度(越大越靠近)

    spots = [project(n) for n in nodes]
    depths = [s[2] for s in spots]
    near, far = max(depths), min(depths)
    span = (near - far) or 1.0
    pad = 40
    min_x, max_x = min(s[0] for s in spots) - pad, max(s[0] for s in spots) + pad
    min_y, max_y = min(s[1] for s in spots) - pad, max(s[1] for s in spots) + pad
    width, height = round(max_x - min_x), round(max_y - min_y)

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="100%" '
           f'style="max-width:{width}px" role="img" aria-label="{words["neuro"]}">',
           '<defs><filter id="glow" x="-80%" y="-80%" width="260%" height="260%">'
           '<feGaussianBlur stdDeviation="5" result="b"/><feMerge><feMergeNode in="b"/>'
           '<feMergeNode in="SourceGraphic"/></feMerge></filter></defs>']
    for e in sorted(layout.get("edges", []), key=lambda e: e["kind"] != "normal"):       # 有問題的連線畫在上面
        (x1, y1, _), (x2, y2, _) = spots[e["a"]], spots[e["b"]]
        problem = e["kind"] != "normal"
        out.append(f'<line x1="{x1 - min_x:.1f}" y1="{y1 - min_y:.1f}" x2="{x2 - min_x:.1f}" y2="{y2 - min_y:.1f}" '
                   f'stroke="{LINK_TONES[e["kind"]]}" stroke-width="{1.8 if problem else 1}" '
                   f'stroke-opacity="{0.9 if problem else 0.38}"/>')
    for i in sorted(range(len(nodes)), key=lambda i: spots[i][2]):                        # 由遠到近
        n, (x, y, depth) = nodes[i], spots[i]
        closeness = (depth - far) / span
        radius = (4 + 16 * n["size"]) * (0.8 + 0.4 * closeness)
        tone = NODE_TONES.get(n["severity"] if n["issues"] else "", NODE_TONES[""])
        sep = words["sep"]
        note = f'{n["path"]}:{words["lines"](n["loc"])}' \
            + sep + (words["issues"](n["issues"]) if n["issues"] else words["clean"]) \
            + (sep + words["used_by"](n["usedBy"]) if n["usedBy"] else "")
        ring = (f'<circle cx="{x - min_x:.1f}" cy="{y - min_y:.1f}" r="{radius * 1.7:.1f}" fill="{tone}" '
                'fill-opacity="0.14"/>') if n["core"] else ""
        glow = ' filter="url(#glow)"' if n["issues"] else ""
        out.append(f'<g><title>{escape(note)}</title>{ring}<circle cx="{x - min_x:.1f}" cy="{y - min_y:.1f}" '
                   f'r="{radius:.1f}" fill="{tone}" fill-opacity="{0.55 + 0.45 * closeness:.2f}"{glow}/></g>')
    out.append("</svg>")
    return "\n".join(out)


def write_audit_csv(store: Store, target: Path | str, limit: int = 100000) -> int:
    """Audit log as CSV (oldest first), ending with the chain check so the file can be compared later."""
    import csv

    rows = list(reversed(store.audit_rows(limit=limit)))
    check = store.verify_audit()
    with open(target, "w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "time", "actor", "action", "target", "detail", "hash"])
        for row in rows:
            # 第 15 代:目標與細節來自專案路徑、規則與使用者寫的理由,= + - @ 開頭時試算表會當成公式(AI 深度檢測找到的)
            writer.writerow([_plain(v) for v in (row["id"], row["at"], row["actor"], row["actionLabel"], row["target"],
                                                  json.dumps(row["detail"], ensure_ascii=False), row["hash"])])
        writer.writerow([])
        writer.writerow(["chain", "ok" if check["ok"] else f"broken at {check['brokenAt']}", "", "", "", "", check["head"]])
    return len(rows)


SARIF_LEVELS = {"critical": "error", "high": "error", "medium": "warning", "low": "note", "info": "note"}


def scan_sarif(store: Store, scan_id: int, language: str = "zh_TW") -> dict:
    """SARIF 2.1.0。被標記為誤報的不輸出;可信度分級與第幾版出現放在 properties 裡。
    language:規則的說明與每個結果的訊息用的語言(第 38 代,命令列的 --lang);ruleId、指紋、位置不變。"""
    from codereview import __version__
    from codereview.reports.export_labels import Localizer

    local = Localizer(language)
    from codereview.findings.merge import parse as parse_also

    info = store.scan_info(scan_id)
    grades = info["extra"].get("trust", {})
    first = info["extra"].get("firstSeen", {})
    marks = store.marks(info["root_path"])
    rules: dict[str, dict] = {}
    results = []
    for d in _sorted(store.current_findings(scan_id)):
        if marks.get(d["fingerprint"]) == "false_positive":
            continue
        d = localized_finding(d, local)
        rules.setdefault(d["rule_id"], {
            "id": d["rule_id"], "name": d["rule_id"], "shortDescription": {"text": d["title"]},
            "fullDescription": {"text": d.get("risk") or d["title"]}, "help": {"text": d.get("suggestion") or ""},
            "properties": {"category": d["category"], "source": d["source"], **({"cwe": d["cwe"]} if d.get("cwe") else {})}})
        grade = grades.get(d["fingerprint"], {})
        # 同一行另一個工具也回報了的規則(合成這一個結果,不另外輸出;第 38 代 R4-1)
        also = {"alsoReportedBy": [f"{a['source']}:{a['rule_id']}" for a in parse_also(d.get("also_reported"))]}
        also = also if also["alsoReportedBy"] else {}
        results.append({
            "ruleId": d["rule_id"], "level": SARIF_LEVELS.get(d["severity"], "warning"),
            "message": {"text": d["message"] or d["title"]},
            "locations": [{"physicalLocation": {
                "artifactLocation": {"uri": d["file_path"], "uriBaseId": "SRCROOT"},
                "region": {"startLine": max(1, d["line_start"]), "endLine": max(1, d.get("line_end") or d["line_start"])}}}],
            "partialFingerprints": {"codereview/v1": d["fingerprint"]},
            "properties": {"severity": d["severity"], "tier": grade.get("tier", "") if isinstance(grade, dict) else str(grade),
                           "firstSeenVersion": first.get(d["fingerprint"], 0), "status": d.get("status", ""), **also}})
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {"name": "CodeReviewApp", "version": __version__, "rules": list(rules.values())}},
            "originalUriBaseIds": {"SRCROOT": {"uri": Path(info["root_path"]).as_uri() + "/"}},
            "results": results,
            "properties": {"mode": info["mode"], "healthScore": info["health_score"],
                           "gate": info["extra"].get("gate", {}).get("result", "")}}]}


def write_sarif(store: Store, scan_id: int, target: Path | str, language: str = "zh_TW") -> None:
    Path(target).write_text(json.dumps(scan_sarif(store, scan_id, language), ensure_ascii=False, indent=2),
                            encoding="utf-8")

