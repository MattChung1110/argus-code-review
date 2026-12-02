"""產生 HTML 報告(單一檔案,架構圖是內嵌的 SVG,可以離線開啟與分享)。"""
from __future__ import annotations

import re
from collections import Counter

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from codereview.analyzers.external import TOOL_LABELS
from codereview.desktop.insights import layout_graph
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
    context = {
        "scan": scan, "findings": findings, "counts": counts, "graph_svg": Markup(graph_svg(layout)),
        "neuro_svg": Markup(neuro_svg(web)), "neuro_hidden": web["hidden"],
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
    }
    return _english(context) if language == "en" else context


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
    findings = [{**f, "title": local.title(f["title"]), **{k: local.text(f.get(k) or "") for k in texts}}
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
                 "tool_versions": [(TOOL_EN.get(name, name), version) for name, version in trust.get("tool_versions", [])]}
    return {**context, "findings": findings, "gate": gate, "summary": summary, "diff": diff, "trust": trust,
            "stale": [{**s, "title": local.title(s.get("title", ""))} for s in context["stale"]],
            "skipped_tools": [_tool_en(name) for name in context["skipped_tools"]],
            "severity_labels": english_of(SEVERITY_LABELS), "status_labels": english_of(STATUS_LABELS),
            "mark_labels": english_of(MARK_LABELS),
            "tiers": {fp: EN_TIER.get(label, label) for fp, label in context["tiers"].items()},
            "review_labels": {fp: local.label(label) for fp, label in context["review_labels"].items()}}


def _tool_en(name: str) -> str:
    from codereview.reports.export_labels import TOOL_EN

    return TOOL_EN.get(name, name)
