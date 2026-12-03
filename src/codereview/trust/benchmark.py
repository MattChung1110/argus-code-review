"""用已知答案的題庫量這套工具自己的準確度。

做法:把題庫(corpus.py)寫成一個暫時的專案,用和平常一樣的流程做一次快速檢測(不用 AI,結果才固定),
再拿結果和答案比對。

  召回率 = 有問題的題目裡,抓到幾題        (漏掉的越少越高)
  精確率 = 報出來的裡面,真的有問題的比例  (誤報越少越高)

比對規則:
  - 只看「這一題要考的那一類」的規則(類型與規則前綴的對應在 corpus.FAMILIES)。
  - 有問題的題目:在答案那一行的前後 2 行內報了這一類的問題,就算抓到。
  - 安全的題目:只要報了這一類的問題,就算誤報。
  - 有問題的題目裡,離答案很遠的同類問題也算誤報。

這個數字是「在題庫上的表現」。題庫是小而清楚的例子;真實專案的漏洞常常跨好幾個函式,實際的召回率會比較低。
"""
from __future__ import annotations

import json
import shutil
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from codereview.trust.corpus import CASES, FAMILIES

LINE_TOLERANCE = 2
# 自動測試用的下限:低於這個數字代表檢查能力退步了(數字是實際量到的結果再留一點餘裕)
MIN_RECALL = 0.85
MIN_PRECISION = 0.90


def _family_of(rule_id: str, family: str) -> bool:
    return rule_id.startswith(FAMILIES[family][1])


def _in_family(d: dict, family: str) -> bool:
    """這個問題屬不屬於這一類:主規則,或同一行合進來的另一個工具的規則(findings/merge.py)。"""
    from codereview.findings.merge import rules_of

    return any(_family_of(rule, family) for rule in (d["rule_id"], *rules_of(d.get("also_reported"))))


def _scan_cases(cases: list[dict], store, runner, run_scan) -> tuple[list[dict], dict, dict]:
    """把題目寫成暫存的專案,用快速檢測跑一次。回傳 (問題, 各工具的狀態, 可信度分級);暫存的專案用完就刪。"""
    workspace = Path(tempfile.mkdtemp(prefix="codereview_benchmark_"))
    project = workspace / "benchmark"
    try:
        for case in cases:
            for relative, code in ((case["path"], case["code"]), *case.get("extra", {}).items()):
                target = project / relative                        # 第 29 代:跨檔案的題目另外需要的檔案
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(code, encoding="utf-8")
        kwargs = {"runner": runner} if runner is not None else {}
        result = run_scan(project, store, mode="quick", **kwargs)
        return ([f.to_dict() for f in result.findings], result.extra.get("provenance", {}).get("tools", {}),
                result.extra.get("trust", {}))
    finally:
        shutil.rmtree(workspace, ignore_errors=True)


def _grade_case(case: dict, related: list[dict], stats: dict) -> tuple[list[dict], list[dict], str]:
    """一題的結果:(抓對的問題, 報錯位置或報在安全寫法上的問題, caught | missed | clean | false_alarm),並更新統計。"""
    if not case["line"]:
        stats["safe"] += 1
        return [], related, "clean" if not related else "false_alarm"
    stats["vulnerable"] += 1
    answers = (case["line"], *case.get("also", ()))
    hits = [d for d in related if any(abs(d["line_start"] - a) <= LINE_TOLERANCE for a in answers)]
    stray = [d for d in related if d not in hits]
    stats["caught" if hits else "missed"] += 1
    return hits, stray, "caught" if hits else "missed"


def _rates(stats: dict) -> dict:
    """召回率(有問題的題目抓到幾成)與精確率(報出來的有幾成是對的);沒有分母時是 None。"""
    # 精確率的分子與分母都以「報出來的問題」為單位:抓對的問題數 ÷(抓對的問題數 + 誤報的問題數)
    right = stats.get("hitFindings", stats["caught"])
    reported = right + stats["falseAlarms"]
    return {**stats,
            "recall": round(stats["caught"] / stats["vulnerable"], 3) if stats["vulnerable"] else None,
            "precision": round(right / reported, 3) if reported else None}


def _count_tier(tier_stats: dict, grades: dict, d: dict, correct: bool) -> None:
    """分級準不準:這個問題被分到哪一級,以及它是不是題目要考的問題。"""
    tier = grades.get(d["fingerprint"], {}).get("tier")
    if tier in tier_stats:
        tier_stats[tier]["reported"] += 1
        tier_stats[tier]["correct"] += int(correct)


def run(store=None, cases: list[dict] | None = None, runner=None) -> dict:
    """執行題庫。回傳整體與各類型的精確率、召回率,以及漏掉與誤報的題目。"""
    from codereview.scan import run_scan
    from codereview.storage.db import Store

    cases = cases if cases is not None else CASES
    findings, tools, grades = _scan_cases(cases, store or Store("sqlite://"), runner, run_scan)
    by_path: dict[str, list[dict]] = {}
    for d in findings:
        by_path.setdefault(d["file_path"], []).append(d)
    per_family = {name: {"family": name, "label": label, "cases": 0, "vulnerable": 0, "safe": 0,
                         "caught": 0, "missed": 0, "falseAlarms": 0}
                  for name, (label, _prefixes) in FAMILIES.items()}
    missed, false_alarms, rows = [], [], []
    tier_stats = {tier: {"tier": tier, "label": label, "reported": 0, "correct": 0}
                  for tier, label in (("confirmed", "已確認"), ("likely", "很可能"), ("review", "需要人看"))}

    def count_tier(d: dict, correct: bool) -> None:
        _count_tier(tier_stats, grades, d, correct)

    for case in cases:
        stats = per_family[case["family"]]
        stats["cases"] += 1
        related = [d for d in by_path.get(case["path"], []) if _in_family(d, case["family"])]
        hits, stray, outcome = _grade_case(case, related, stats)
        if outcome == "missed":
            missed.append({"name": case["name"], "path": case["path"], "family": stats["label"], "note": case.get("note", "")})
        for d in hits:
            count_tier(d, True)
            stats["hitFindings"] = stats.get("hitFindings", 0) + 1
        for d in stray:
            count_tier(d, False)
            stats["falseAlarms"] += 1
            false_alarms.append({"name": case["name"], "path": case["path"], "family": stats["label"],
                                 "rule": d["rule_id"], "line": d["line_start"], "note": case.get("note", "")})
        rows.append({"name": case["name"], "path": case["path"], "family": stats["label"],
                     "vulnerable": bool(case["line"]), "outcome": outcome,
                     "rules": sorted({d["rule_id"] for d in hits + stray})})

    families = [_rates(s) for s in per_family.values() if s["cases"]]
    total = {key: sum(s[key] for s in families) for key in ("cases", "vulnerable", "safe", "caught", "missed", "falseAlarms")}
    overall = _rates({"family": "all", "label": "全部", **total})
    from codereview import __version__
    return {
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "app": __version__, "tools": tools,
        "overall": overall, "families": families, "missed": missed, "falseAlarms": false_alarms, "cases": rows,
        # 分級準不準:每一級報出來的問題裡,有幾個真的是題目要考的問題
        "byTier": [{**t, "precision": round(t["correct"] / t["reported"], 3) if t["reported"] else None}
                   for t in tier_stats.values()],
        "note": "這是在內建題庫上的表現。題庫是小而清楚的例子,真實專案的召回率通常比較低。",
    }


def summary_text(result: dict) -> str:
    """給命令列看的文字報告。"""
    def pct(value) -> str:
        return "—" if value is None else f"{value:.0%}"

    overall = result["overall"]
    lines = [f"準確度題庫:{overall['cases']} 題({overall['vulnerable']} 題有問題、{overall['safe']} 題安全)",
             f"召回率 {pct(overall['recall'])}(抓到 {overall['caught']} 題,漏掉 {overall['missed']} 題)",
             f"精確率 {pct(overall['precision'])}(誤報 {overall['falseAlarms']} 個)", "",
             f"{'類型':<14}{'題數':>4}{'召回率':>8}{'精確率':>8}{'漏掉':>5}{'誤報':>5}"]
    for row in result["families"]:
        lines.append(f"{row['label']:<14}{row['cases']:>4}{pct(row['recall']):>8}{pct(row['precision']):>8}"
                     f"{row['missed']:>5}{row['falseAlarms']:>5}")
    if result.get("byTier"):
        lines += ["", "各級可信度的實際準確率:"] + [
            f"  {t['label']}:報出 {t['reported']} 個,其中 {t['correct']} 個是對的({pct(t['precision'])})"
            for t in result["byTier"]]
    if result["missed"]:
        lines += ["", "漏掉的題目:"] + [f"  - {m['name']}({m['path']})" + (f":{m['note']}" if m["note"] else "")
                                       for m in result["missed"]]
    if result["falseAlarms"]:
        lines += ["", "誤報:"] + [f"  - {m['name']}({m['path']} 第 {m['line']} 行,{m['rule']})"
                                  for m in result["falseAlarms"]]
    lines += ["", result["note"]]
    return "\n".join(lines)


def result_path() -> Path:
    from codereview.storage.db import data_dir
    return data_dir() / "benchmark.json"


def save(result: dict) -> Path:
    path = result_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def load() -> dict:
    try:
        return json.loads(result_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
