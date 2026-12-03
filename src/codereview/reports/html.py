"""產生 HTML 報告(單一檔案,架構圖是內嵌的 SVG,可以離線開啟與分享)。"""
from __future__ import annotations

import re
from collections import Counter

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from codereview.analyzers.external import TOOL_LABELS
from codereview.desktop.insights import layout_graph
from codereview.findings.merge import rule_text
from codereview.models import SEVERITY_LABELS
from codereview.desktop.insights import CATEGORY_LABELS
from codereview.desktop.neuro import brain_layout, links_from_graph
from codereview.reports.exports import graph_svg, neuro_svg
from codereview.storage.db import Store
from codereview.reports.review_guide import label_of, label_text

_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
STATUS_LABELS = {"new": "新增", "persisting": "還沒處理", "reappeared": "復發"}
MARK_LABELS = {"false_positive": "已標記誤報", "accepted_risk": "已接受風險", "no_change": "不值得修改,已結案"}

_env = Environment(
    loader=PackageLoader("codereview.reports", "templates"),
    autoescape=select_autoescape(enabled_extensions=("html", "jinja")),
)


def build_report_context(store: Store, scan_id: int, language: str = "zh_TW") -> dict:
    """報告要用的資料。language 是 en 時,標籤與問題的文字換成英文(繁體中文、简体中文用同一份資料)。"""
    scan = store.scan_info(scan_id)
    extra = scan["extra"]
    rows = store.findings_of(scan_id)
    findings = sorted(rows, key=lambda d: (_ORDER[d["severity"]], d["file_path"], d["line_start"]))
    counts = Counter(d["severity"] for d in findings if d["verified"] and not d["mark"])
    files = store.files_of(scan_id)
    layout = layout_graph(scan["graph"], files, rows)
    web = brain_layout(files, links_from_graph(scan["graph"]), rows, CATEGORY_LABELS)
    tools = extra.get("tools", {})
    from codereview.storage.db import local_time

    scan = {**scan, "finished_at": local_time(scan["finished_at"]), "started_at": local_time(scan["started_at"])}
    light = len(findings) > LIGHT_AT
    if light:
        findings = lighten(findings)
    context = {
        "light": light, "snippet_lines": SNIPPET_LINES, "rule_notes": [],
        # 兩張圖是 Argus 自己畫的 SVG,裡面的檔名與標籤都先 escape 過(exports.graph_svg / neuro_svg)
        "scan": scan, "findings": findings, "counts": counts,
        "graph_svg": Markup(graph_svg(layout, language)),  # argus: ignore[B704] 自己產生、標籤已跳脫的 SVG
        "neuro_svg": Markup(neuro_svg(web, language)),  # argus: ignore[B704] 自己產生、標籤已跳脫的 SVG
        "neuro_hidden": web["hidden"],
        "diff": scan["diff"],
        "history": [{**row, "finished_at": local_time(row["finished_at"])} for row in store.scans_of(scan["root_path"])],
        "severity_labels": SEVERITY_LABELS, "status_labels": STATUS_LABELS, "mark_labels": MARK_LABELS,
        "gate": extra.get("gate", {}), "summary": extra.get("summary", {}), "stale": extra.get("stale", []),
        "schema": extra.get("schema", {"tables": [], "relations": []}),
        "tainted_flows": [f for f in extra.get("dataflow", []) if f["tainted"]],
        "skipped_tools": [TOOL_LABELS.get(name, name) for name, state in tools.items()
                          if state != "ran" and name != "ai"],
        "trust": _trust_context(extra, tools),
        "tiers": {fp: g.get("label", "") for fp, g in extra.get("trust", {}).items()},
        "review_labels": {d.get("fingerprint", ""): label_text(label_of(d)) for d in findings},
        "people": _people(scan, findings, store.scans_of(scan["root_path"]), extra),
        # 規則欄:同一行另一個工具也回報、合進這一個的規則也列出來(TAINT-CMD + B602;第 38 代 R4-1)
        "rule_text": rule_text,
    }
    context = _english(context) if language == "en" else context
    if light:
        context["findings"] = [{**f, "snippet": _pre_text(f["snippet"])} if f.get("snippet") else f
                               for f in context["findings"]]
        context["rule_notes"] = rule_notes(context["findings"])
    return context


def _pre_text(text: str) -> Markup:
    """放在 <pre> 裡的程式碼只跳脫 & < >(引號在元素的文字裡不用跳脫;大報告裡 &#39; 與 &#34; 會讓片段大三成)。"""
    return Markup(text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))  # argus: ignore[B704] 已跳脫 & < >,只放在元素文字裡


def rule_notes(findings: list[dict]) -> list[dict]:
    """大報告的「規則說明」:每個規則的風險、修正建議、參考寫一次(lighten 標了 shared 的問題就不再重複)。"""
    notes: dict[str, dict] = {}
    for f in findings:
        if f.get("shared") and f["rule_id"] not in notes:
            notes[f["rule_id"]] = {key: f.get(key) or "" for key in ("rule_id", "risk", "suggestion", "cwe")}
    return sorted(notes.values(), key=lambda n: n["rule_id"])


# 第 38 代:大專案的報告變輕(三萬多個問題的報告原本 41 MB,一半是程式碼片段;複雜度的問題把整個函式放進片段)。
# 問題超過 LIGHT_AT 個時才會這樣做:一般專案(樣本專案)的報告一個字都不變。
LIGHT_AT = 2000
SNIPPET_LINES = 20             # 片段最多列幾行
LINE_CHARS = 300               # 一行最多幾個字(一行很長的壓縮檔)


def lighten(findings: list[dict]) -> list[dict]:
    """大報告:同一個規則的風險、建議、參考只寫一次(標 shared,列在「規則說明」);
    同一個檔案裡一模一樣的片段只放第一次,後面的寫「和 檔案:行 的問題相同」;太長的片段只列前 SNIPPET_LINES 行、每行最多 LINE_CHARS 個字(並寫明共幾行,完整的在 JSON 匯出與 Argus 的問題頁)。
    其他欄位不動。"""
    seen: dict[tuple[str, str], str] = {}
    rules: dict[str, tuple] = {}
    out = []
    for f in findings:
        note = (f.get("risk") or "", f.get("suggestion") or "", f.get("cwe") or "")
        if any(note) and rules.setdefault(f["rule_id"], note) == note:
            f = {**f, "shared": True}           # 風險、建議、參考和這個規則的第一個問題一樣:寫在「規則說明」一次
        snippet = f.get("snippet") or ""
        if not snippet or snippet == WHOLE_PROJECT:
            out.append(f)
            continue
        key = (f["file_path"], snippet)
        first = seen.get(key)
        if first is not None:
            out.append({**f, "snippet": "", "snippet_same": first})
            continue
        seen[key] = f"{f['file_path']}:{f['line_start']}"
        lines = snippet.split("\n")
        shown = [line if len(line) <= LINE_CHARS else line[:LINE_CHARS] + "…" for line in lines[:SNIPPET_LINES]]
        if shown != lines:
            out.append({**f, "snippet": "\n".join(shown), "snippet_cut": len(lines)})
        else:
            out.append(f)
    return out


def _people(scan: dict, findings: list[dict], history: list[dict], extra: dict) -> dict:
    """每個問題的負責人(CODEOWNERS)與放了幾天(第 10 代)。舊的檢測、找不到專案資料夾時是空的。"""
    from codereview import aging, codeowners

    try:
        owners = codeowners.owners_for(scan["root_path"], {d["file_path"] for d in findings})
    except OSError:
        owners = {}
    days = aging.days_open([d["fingerprint"] for d in findings], extra.get("firstSeen", {}),
                           {h["id"]: h["finished_at"] for h in history}, scan["id"])
    return {d["fingerprint"]: {"owner": owners.get(d["file_path"], ""), "days": days[d["fingerprint"]],
                               "overdue": aging.is_overdue(d, days[d["fingerprint"]])} for d in findings}


def _trust_context(extra: dict, tools: dict) -> dict:
    """報告最後一段「這份結果可以相信到什麼程度」要用的資料。舊的檢測沒有這些資料時回傳空的。"""
    if "selfCheck" not in extra:
        return {}
    from codereview.ai.redact import MASK_LABELS
    from codereview.trust import coverage

    egress = extra.get("aiEgress", {})
    info = extra.get("provenance", {})
    return {
        "counts": extra.get("trustCounts", {}), "self_check": extra["selfCheck"], "egress": egress,
        "masked": "、".join(f"{MASK_LABELS.get(k, k)} {v} 處" for k, v in egress.get("masked", {}).items()),
        "provenance": info, "provenance_diff": extra.get("provenanceDiff", []),
        "tool_versions": [(TOOL_LABELS.get(k, k), v) for k, v in info.get("tools", {}).items()],
        "disabled": extra.get("disabledRules", []), "score": extra.get("scoreBreakdown", {}),
        "units": extra.get("units", {}), "coverage": coverage.matrix(tools, extra.get("context", {}).get("mode", "")),
        "policy": extra.get("gate", {}).get("policyText", ""),
        "toolStates": tools, "mode": extra.get("context", {}).get("mode", ""),
    }


def render_report(context: dict, standalone: bool = True, language: str = "zh_TW") -> str:
    """English 用英文的樣板(和中文的樣板結構一樣,測試核對);简体中文把繁體的報告整份轉換。"""
    name = "report.en.html.jinja" if language == "en" else "report.html.jinja"
    html = _env.get_template(name).render(**context, standalone=standalone)
    if language == "zh_CN":
        from codereview.desktop.sentences import _simplified

        convert = _simplified()
        if convert:
            # 逐字引用的程式碼(<pre>、<code>)不轉:那是使用者的原始碼,改了字就不是原文
            parts = re.split(r"(<pre\b.*?</pre>|<code\b.*?</code>)", html, flags=re.S)
            html = "".join(part if i % 2 else convert(part) for i, part in enumerate(parts))
            html = html.replace('lang="zh-Hant"', 'lang="zh-Hans"')
    return html


EN_TIER = {"已確認": "Confirmed", "很可能": "Likely", "需要人看": "Needs a human look"}


def _english(context: dict) -> dict:
    """報告的資料換成英文:標籤查表,問題與門檻原因、摘要用畫面同一套翻譯;查不到的照原文。"""
    from codereview.desktop.sentences import by_sentence
    from codereview.reports.export_labels import Localizer, english_of

    local = Localizer("en")
    texts = ("message", "risk", "suggestion")
    findings = [{**f, "title": local.title(f["title"]), **{k: local.text(f.get(k) or "") for k in texts},
                 "snippet": WHOLE_PROJECT_EN if f.get("snippet") == WHOLE_PROJECT else f.get("snippet")}
                for f in context["findings"]]
    gate = context["gate"]
    if gate:
        gate = {**gate, "label": local.label(gate.get("label", "")),
                "reasons": [{**r, "text": local.text(r.get("text", ""))} for r in gate.get("reasons", [])]}
    summary = local.summary(context["summary"]) if context["summary"] else context["summary"]
    if summary and not summary.get("by_ai"):
        summary = {**summary, "diff_note": by_sentence(summary.get("diff_note", ""), "en")}
    diff = context["diff"]
    if diff and diff.get("fixed"):
        diff = {**diff, "fixed": [{**f, "title": local.title(f.get("title", ""))} for f in diff["fixed"]]}
    trust = context["trust"]
    if trust:
        from codereview.reports.export_labels import TOOL_EN
        from codereview.trust import coverage

        trust = {**trust, "policy": by_sentence(trust.get("policy", ""), "en", "POLICY", "POLICY_PARTS"),
                 "coverage": coverage.matrix(trust.get("toolStates"), trust.get("mode", ""), "en"),
                 "tool_versions": [(TOOL_EN.get(name, name), _report_en(version))
                                   for name, version in trust.get("tool_versions", [])],
                 **_trust_english(trust)}
    return {**context, "findings": findings, "gate": gate, "summary": summary, "diff": diff, "trust": trust,
            "stale": [{**s, "title": local.title(s.get("title", ""))} for s in context["stale"]],
            "skipped_tools": [_tool_en(name) for name in context["skipped_tools"]],
            "severity_labels": english_of(SEVERITY_LABELS), "status_labels": english_of(STATUS_LABELS),
            "mark_labels": english_of(MARK_LABELS),
            "tiers": {fp: EN_TIER.get(label, label) for fp, label in context["tiers"].items()},
            "review_labels": {fp: local.label(label) for fp, label in context["review_labels"].items()}}


# 「整個專案」的問題(沒有測試、沒有 CI)沒有程式碼片段,片段欄放的是這句說明,不是使用者的程式碼
WHOLE_PROJECT, WHOLE_PROJECT_EN = "(整個專案)", "(whole project)"


def _report_en(text: str) -> str:
    from codereview.desktop.sentences import to_english

    return to_english(text, "REPORT", "REPORT_PARTS") if text else text


def _trust_english(trust: dict) -> dict:
    """「可以相信到什麼程度」那一段裡程式組出來的中文:算分方式、送到哪裡、遮掉什麼、架構圖的限制、和上次的差別。"""
    from codereview.desktop.report_en import FORMULA, MASK_EN

    changed = {}
    if trust.get("score"):
        changed["score"] = {**trust["score"], "formula": FORMULA}
    egress = trust.get("egress") or {}
    if egress:
        changed["egress"] = {**egress, "destination": _report_en(egress.get("destination", ""))}
        changed["masked"] = ", ".join(f"{MASK_EN.get(k, k)} {v}" for k, v in egress.get("masked", {}).items())
    units = trust.get("units") or {}
    if units:
        changed["units"] = {**units, "styleLabel": _report_en(units.get("styleLabel", "")),
                            "limits": [" ".join(_report_en(text) for text in units["limits"])] if units.get("limits") else []}
    # 中文的句子直接接在一起;英文的一句一句之間要空一格(樣板和中文的一樣,所以在這裡先接好)
    notes = [_report_en(note) for note in trust.get("provenance_diff", [])]
    changed["provenance_diff"] = [" ".join(notes)] if notes else []
    return changed


def _tool_en(name: str) -> str:
    from codereview.reports.export_labels import TOOL_EN

    return TOOL_EN.get(name, name)
