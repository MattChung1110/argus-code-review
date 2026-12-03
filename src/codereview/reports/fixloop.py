"""修改循環:一個問題從派工到解決的每一步,以及它現在的狀態。對應使用者的流程:
匯出修改包 → 代理修改 → 匯入回報 → 看結果、寫延伸指示 → 匯出下一輪。

    待處理 (plan)      還沒派工;或上一輪沒解決、退回來了(這種叫「需要延伸」,等使用者寫延伸指示、匯出下一輪)。
    修改中 (do)        已經匯出修改包,等代理改完回報。
    等重新檢測 (check) 代理說已修正,程式也改了,等重新檢測確認。
    已解決 (act)       重新檢測後問題消失,或確認是誤報、接受風險(標記)。

紀錄存在資料庫 fix_entries(storage.db.FixEntry),每一步一筆:
    task      匯出工作單,派給代理(data 存這個問題當時的內容,問題修好、從清單消失後還看得到)
    agent     代理在回報裡的回答(結論、理由、修改的檔案、測試)
    ai        AI 對代理回答的答覆
    decision  套用後的決定:marked(標記,已解決)、rescan(等重新檢測)、back(退回,帶著回覆進下一輪)
    rescan    重新檢測的結果:gone(問題消失,已解決)、still(問題還在,退回)
    followup  使用者寫的延伸指示:下一輪的工作單會放在這個任務的最上面
    confirm   使用者確認一個「僅供參考」的推測真的要處理:從此列入待處理,可以匯出給代理
    park      使用者把卡住的問題先擱置:不再匯出給代理,等使用者自己決定(寫延伸指示就會回到需要延伸)

這裡都是純函式:不碰資料庫,也不碰被檢測的專案。
"""
from __future__ import annotations

import math

from codereview.reports.fixprompt import escape

PHASES = ("plan", "do", "check", "act")
PHASE_LABELS = {"plan": "待處理", "do": "修改中", "check": "等重新檢測", "act": "已解決"}
RESOLUTION_LABELS = {"fixed": "已修好", "false_positive": "誤報", "accepted_risk": "接受風險", "no_change": "不值得修改"}
ROLE_LABELS = {"task": "派工", "agent": "代理回答", "ai": "AI 答覆", "decision": "確認結果", "rescan": "重新檢測",
               "followup": "延伸指示", "confirm": "確認要處理", "park": "擱置"}
SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3}


def threads(entries: list[dict]) -> dict[str, list[dict]]:
    """{指紋: [這個問題的紀錄,依時間]}。"""
    out: dict[str, list[dict]] = {}
    for entry in entries:
        out.setdefault(entry["fingerprint"], []).append(entry)
    return out


def current_round(entries: list[dict]) -> int:
    return max((int(e.get("round", 0)) for e in entries), default=0)


def last_reply(thread: list[dict], skip_seen: bool = False) -> str:
    """最近一次給代理的回覆(下一輪工作單會附上)。

    skip_seen:跳過「重新檢測後還在」的確認紀錄(kind=seen),拿它前面那一則原本的回覆。
    """
    for entry in reversed(thread):
        if entry["role"] == "task":
            return ""
        if skip_seen and entry["role"] == "rescan" and entry.get("kind") == "seen":
            continue
        if entry["role"] in ("decision", "rescan", "followup") and entry.get("text"):
            return entry["text"]
    return ""


def attempts(thread: list[dict]) -> int:
    """這個問題派出去幾輪還沒解決(每一輪最後是「退回」或「重新檢測後還在」算一次)。"""
    return sum(1 for e in thread if (e["role"] == "decision" and e.get("kind") == "back")
               or (e["role"] == "rescan" and e.get("kind") == "still"))


STUCK_AFTER = 2          # 幾輪沒解決就算卡住:下一輪代理要寫建議,匯入時跳出視窗讓使用者決定


def state_of(thread: list[dict], present: bool, mark: str = "") -> dict:
    """一個問題現在的狀態。present:這次檢測的清單裡還有沒有它;mark:誤報、接受風險的標記。"""
    rounds = max((int(e.get("round", 0)) for e in thread), default=0)
    tries = attempts(thread)
    base = {"round": rounds, "reply": last_reply(thread), "steps": len(thread), "waiting": "", "followup": False,
            "instruction": "", "attempts": tries, "stuck": False, "parked": False}
    if mark:
        return {**base, "phase": "act", "resolution": mark}
    if not present:
        return {**base, "phase": "act", "resolution": "fixed"}
    last = thread[-1] if thread else None
    if last is None:
        return {**base, "phase": "plan", "resolution": "", "waiting": "還沒派工"}
    role, kind = last["role"], last.get("kind", "")
    if role == "task":
        return {**base, "phase": "do", "resolution": "", "waiting": "等代理回報"}
    if role == "decision" and kind == "rescan":
        weak = bool((last.get("data") or {}).get("gaps"))
        return {**base, "phase": "check", "resolution": "", "followup": weak,
                "waiting": "等重新檢測(證據不足)" if weak else "等重新檢測"}
    if role in ("agent", "ai"):
        return {**base, "phase": "check", "resolution": "", "waiting": "等套用"}
    if role == "confirm":
        return {**base, "phase": "plan", "resolution": "", "waiting": "還沒派工"}
    if role == "park":
        return {**base, "phase": "plan", "resolution": "", "parked": True, "stuck": True,
                "waiting": f"已擱置({tries} 輪沒解決,等你決定)"}
    if role == "followup":
        return {**base, "phase": "plan", "resolution": "", "followup": True, "instruction": last.get("text", ""),
                "stuck": tries >= STUCK_AFTER,
                "waiting": "已寫延伸指示,等匯出"}
    # decision back / marked(標記被取消了)、rescan still / gone(又出現了):退回,需要延伸
    stuck = tries >= STUCK_AFTER
    return {**base, "phase": "plan", "resolution": "", "followup": True, "stuck": stuck,
            "waiting": f"需要延伸({tries} 輪沒解決)" if stuck else "需要延伸"}


def counts(states: dict[str, dict]) -> dict:
    """修改流程的數字。只算「確認的問題」;未經確認的推測(reference)不派工,另外算。"""
    reference = sum(1 for s in states.values() if s.get("reference"))
    states = {fp: s for fp, s in states.items() if not s.get("reference")}
    out = {phase: sum(1 for s in states.values() if s["phase"] == phase) for phase in PHASES}
    out["reference"] = reference
    for key, counts_it in COUNT_RULES:
        out[key] = sum(1 for s in states.values() if counts_it(s))
    out["total"] = len(states)
    out["resolved"] = out["act"]
    out["open"] = out["total"] - out["act"]
    out["percent"] = round(100 * out["act"] / out["total"]) if out["total"] else 0
    return out


# 修改流程的其他數字:(名稱, 這個問題算不算)
COUNT_RULES = (
    ("marked", lambda s: s["phase"] == "act" and s.get("resolution") != "fixed"),
    ("fixed", lambda s: s["phase"] == "act" and s.get("resolution") == "fixed"),
    ("followup", lambda s: bool(s.get("followup"))),
    ("fresh", lambda s: s["phase"] == "plan" and not s.get("followup") and not s.get("parked")),
    ("parked", lambda s: bool(s.get("parked"))),
    ("stuck", lambda s: bool(s.get("stuck")) and not s.get("parked") and s["phase"] != "act"),
    ("followup_plan", lambda s: s["phase"] == "plan" and bool(s.get("followup"))),
)


def explain(c: dict) -> list[str]:
    """畫面上那幾個數字是怎麼算出來的(一行一句)。"""
    return [
        f"修改流程只算「確認的問題」,共 {c.get('total', 0)} 個 = 待處理 {c.get('fresh', 0)} + 修改中 {c.get('do', 0)}"
        f" + 需要延伸 {c.get('followup_plan', 0)} + 已擱置 {c.get('parked', 0)} + 等重新檢測 {c.get('check', 0)} + 已解決 {c.get('act', 0)}。",
        f"待處理 {c.get('fresh', 0)}:確認的問題裡,還沒有匯出給代理的。",
        f"修改中 {c.get('do', 0)}:已經匯出修改包,還沒有匯入回報的。",
        f"需要延伸 {c.get('followup', 0)}:匯入回報後沒解決的(說法不成立、代理沒處理、重新檢測後還在"
        + (f";另含 {c.get('followup', 0) - c.get('followup_plan', 0)} 個證據不足、同時在等重新檢測的" if c.get('followup', 0) != c.get('followup_plan', 0) else "") + ")。",
        f"等重新檢測 {c.get('check', 0)}:代理說已修正、程式也改了,要重新檢測才確定的。",
        f"已解決 {c.get('act', 0)} = 重新檢測後確認修好 {c.get('fixed', 0)} + 標記為誤報或接受風險 {c.get('marked', 0)}。",
        f"已擱置 {c.get('parked', 0)}:兩輪以上沒解決、你決定先放著的。不會再匯出給代理;在詳細內容寫延伸指示,就會回到需要延伸。",
        f"另外有 {c.get('reference', 0)} 個「僅供參考」:工具只是推測、沒有確認的問題(清單裡顏色較淡)。"
        "它們不會匯出給代理,也不算進上面的數字;確認是問題的話,先在詳細內容處理或標記。",
    ]


# ---------------------------------------------------------------- 寫入的紀錄
def task_entries(findings: list[dict], round_no: int, scan_id: int, batch: str = "") -> list[dict]:
    keep = ("fingerprint", "rule_id", "severity", "category", "cwe", "title", "message", "risk", "suggestion",
            "file_path", "line_start", "line_end", "symbol", "snippet", "source", "confidence", "verified", "also_reported")
    return [{"fingerprint": d["fingerprint"], "round": round_no, "role": "task", "kind": "",
             "text": f"第 {round_no} 輪派工" + (f"(批次 {batch})" if batch else ""), "scan_id": scan_id,
             "data": {**{k: d.get(k) for k in keep}, "batch": batch, "task": f"T{i:03d}"}} for i, d in enumerate(findings, 1)]


def reply_text(result: dict) -> str:
    """給代理的回覆:這一輪的回答被怎麼處理、下一輪要做什麼。"""
    if result.get("reply"):
        return result["reply"]
    verdict = result["verdict"]
    ai = result.get("ai", "")
    if verdict == "rejected":
        return f"上一輪的回答不採用:{result.get('note', '')}{(' ' + ai) if ai else ''} 請重新處理,並在回報寫出證據。".strip()
    if verdict == "skip" and result.get("claimed") in ("open", ""):
        return "上一輪沒有處理這個問題,這一輪請處理。做不到的話,在理由寫出卡在哪裡。"
    if verdict == "recheck":
        if result.get("gaps"):
            return f"已收到修改,等重新檢測確認。證據不足:{'、'.join(result['gaps'])},下一輪請補上。"
        return "已收到修改,等重新檢測確認。"
    return ""


def apply_entries(results: list[dict], present: set[str], round_no: int, scan_id: int) -> list[dict]:
    """套用一份回報時要寫入的紀錄:每個任務的代理回答、AI 答覆、決定。"""
    out = []
    for r in results:
        fp = r.get("fingerprint", "")
        if not fp or r["verdict"] == "invalid" or fp not in present:
            continue
        if r["verdict"] == "skip" and r.get("claimed") not in ("open", ""):
            continue                                       # 已經標記過的,不更動
        common = {"fingerprint": fp, "round": round_no, "scan_id": scan_id}
        out.append({**common, "role": "agent", "kind": r.get("claimed", ""), "text": r.get("reason", ""),
                    "data": {"claimedLabel": r.get("claimedLabel", ""), "changes": r.get("changes", ""),
                             "tests": r.get("tests", ""), "task": r.get("task", ""), "verdict": r["verdict"],
                             "note": r.get("note", ""), "cause": r.get("cause", ""), "change": r.get("change", ""),
                             "diff": r.get("diff", ""), "response": r.get("response", ""), "risks": r.get("risks", ""),
                             "batch": r.get("batch", ""), "outcome": r.get("outcome", ""), "gaps": r.get("gaps", []),
                             "advice": r.get("advice", ""), "adviceText": r.get("adviceText", ""),
                             "adviceNote": r.get("adviceNote", "")}})
        if r.get("ai"):
            out.append({**common, "role": "ai", "kind": "disagree" if "不同意" in r["ai"] else "agree", "text": r["ai"]})
        if r["verdict"] == "hold":
            kind, text = "back", r.get("note", "")
        elif r["action"] != "none":
            kind, text = "marked", f"採用:{r.get('note', '')}"
        elif r["verdict"] == "recheck":
            kind, text = "rescan", reply_text(r)
        else:
            kind, text = "back", reply_text(r)
        out.append({**common, "role": "decision", "kind": kind, "text": text,
                    "data": {"verdict": r["verdict"], "gaps": r.get("gaps", []), "note": r.get("note", "")}})
    return out


def rescan_entries(states_before: dict[str, dict], threads_by_fp: dict[str, list[dict]], present: set[str],
                   scan_id: int) -> list[dict]:
    """重新檢測完:等重新檢測的問題,看它還在不在。

    已經在「需要延伸」的問題(代理沒處理、或說法不成立)如果這次檢測還在,也記一筆「這次檢測確認過、還在」(kind=seen)。
    狀態不變、不算多卡一輪,但時間軸上看得到這個問題是重新檢測之後的結果,不是停在上一輪。
    """
    out = []
    for fp, state in states_before.items():
        thread = threads_by_fp.get(fp, [])
        if thread and thread[-1].get("scan_id", 0) >= scan_id:
            continue
        last = thread[-1] if thread else {}
        plain_followup = (last.get("role") == "decision" and last.get("kind") == "back") or last.get("role") == "rescan"
        if plain_followup and fp in present and state.get("followup") and not state.get("parked"):
            out.append({"fingerprint": fp, "round": state["round"], "role": "rescan", "kind": "seen", "scan_id": scan_id,
                        # 接在後面的是原本的回覆,不是上一筆確認紀錄:連續重新檢測幾次,文字也不會越疊越長
                        "text": f"重新檢測(第 {scan_id} 次檢測)後問題還在。" + last_reply(thread, skip_seen=True)})
            continue
        if not str(state.get("waiting", "")).startswith("等重新檢測"):          # 包含證據不足的
            continue
        round_no = state["round"]
        if fp in present:
            out.append({"fingerprint": fp, "round": round_no, "role": "rescan", "kind": "still", "scan_id": scan_id,
                        "text": "重新檢測後問題還在。上一輪的修改沒有解決它,請找出真正的成因再改一次。"})
        else:
            out.append({"fingerprint": fp, "round": round_no, "role": "rescan", "kind": "gone", "scan_id": scan_id,
                        "text": "重新檢測後問題消失,已解決。"})
    return out


# ---------------------------------------------------------------- 工作單裡的前幾輪紀錄
def _history_markdown_en(rows: list[dict], h: str) -> list[str]:
    """英文的修改包(第 36 代):工具寫的說明用介面的英文樣板翻(翻不到的照原文);代理與使用者寫的照原文。"""
    from codereview.desktop.sentences import fix_history_text
    from codereview.reports import fixpack_en as en

    out = [f"{h} Earlier rounds (reply to the last message first this round)", ""]
    for e in rows[-8:]:
        label = en.ROLE_LABELS.get(e["role"], e["role"])
        if e["role"] == "agent":
            data = e.get("data", {})
            said = en.STATUSES.get(e.get("kind", "")) or data.get("claimedLabel") or e.get("kind", "")
            body = f"conclusion \"{escape(said)}\""
            for key, name in (("cause", "root cause"), ("change", "fix approach"), ("changes", "files changed"),
                              ("tests", "tests")):
                if data.get(key):
                    body += f"; {name}: {escape(data[key])}"
            if e.get("text"):
                body += f"; reason: {escape(e['text'])}"
        elif e["role"] == "followup":
            body = escape(e.get("text", ""))
        else:
            body = escape(fix_history_text(e.get("text", ""), "en"))      # 決定、重新檢測、AI 答覆(第 37 代補齊)
        out.append(f"- Round {e.get('round', 1)} {label}: {body}")
    out.append("")
    return out


def history_markdown(thread: list[dict], level: int = 3, lang: str = "zh_TW") -> list[str]:
    """下一輪工作單裡,附在任務裡的「前幾輪的紀錄」。lang:"en" 用英文(第 36 代)。"""
    rows = [e for e in thread if e["role"] in ("agent", "ai", "decision", "rescan", "followup")]
    if not rows:
        return []
    h = "#" * level
    if lang == "en":
        return _history_markdown_en(rows, h)
    out = [f"{h} 前幾輪的紀錄(這一輪請先回應最後一則回覆)", ""]
    for e in rows[-8:]:
        label = ROLE_LABELS.get(e["role"], e["role"])
        if e["role"] == "agent":
            data = e.get("data", {})
            said = data.get("claimedLabel") or e.get("kind", "")
            body = f"結論「{escape(said)}」"
            for key, name in (("cause", "根本原因"), ("change", "怎麼改"), ("changes", "修改的檔案"), ("tests", "測試")):
                if data.get(key):
                    body += f";{name}:{escape(data[key])}"
            if e.get("text"):
                body += f";理由:{escape(e['text'])}"
        else:
            body = escape(e.get("text", ""))
        out.append(f"- 第 {e.get('round', 1)} 輪 {label}:{body}")
    out.append("")
    return out


# ---------------------------------------------------------------- 循環圖的位置
def orbit(rows: list[dict], states: dict[str, dict]) -> list[dict]:
    """循環圖上每個問題的位置。四個象限是 PDCA 四段(順時針:計畫在左上),離中心越近越嚴重。

    回傳 [{fingerprint, phase, severity, title, location, angle(度,0 在上方、順時針), radius(0~1), resolution}]。
    """
    groups: dict[tuple[str, int], list[dict]] = {}
    for row in rows:
        state = states.get(row["fingerprint"], {"phase": "plan"})
        rank = SEVERITY_RANK.get(row["severity"], 3)
        groups.setdefault((state["phase"], rank), []).append(row)
    start = {"plan": 270.0, "do": 0.0, "check": 90.0, "act": 180.0}          # 左上、右上、右下、左下
    out = []
    for (phase, rank), members in groups.items():
        band_inner, band_outer = 0.36 + rank * 0.16, 0.36 + (rank + 1) * 0.16
        span, gap = 90.0, 7.0
        rings = max(1, math.ceil(len(members) / 26))
        per_ring = math.ceil(len(members) / rings)
        for i, row in enumerate(members):
            ring, slot = divmod(i, per_ring)
            count = min(per_ring, len(members) - ring * per_ring)
            angle = start[phase] + gap + (span - 2 * gap) * ((slot + 0.5) / count)
            radius = band_inner + (band_outer - band_inner) * ((ring + 0.5) / rings)
            state = states.get(row["fingerprint"], {})
            out.append({"fingerprint": row["fingerprint"], "phase": phase, "severity": row["severity"],
                        "title": row["title"], "location": row["location"], "angle": angle % 360, "radius": radius,
                        "resolution": state.get("resolution", ""), "round": state.get("round", 0)})
    return out


# ---------------------------------------------------------------- 修改結果報告
def batch_report(info: dict, threads_by_fp: dict[str, list[dict]], states: dict[str, dict], rows: dict[str, dict],
                 project: str = "", lang: str = "zh_TW") -> str:
    """一個修改批次的「修改結果報告」(Markdown):每個問題怎麼改、改得怎樣、現在的狀態。可以當作變更紀錄的附件。
    lang:"en" 用英文(第 37 代,fixreports_en.batch_report)。"""
    tasks = _batch_tasks(threads_by_fp, info["batch"])
    if lang == "en":
        from codereview.reports import fixreports_en

        return fixreports_en.batch_report(info, tasks, states, project)
    out = _batch_header(info, tasks, states, project)
    out += ["", "## 總覽", "", "| 編號 | 問題 | 位置 | 代理的結論 | 現在 |", "| --- | --- | --- | --- | --- |"]
    out += [_overview_row(task, steps, states.get(fp, {})) for task, steps, fp in tasks]
    for task, steps, fp in tasks:
        out += _task_section(task, steps, fp, states.get(fp, {}))
    out.append("")
    return "\n".join(out)


def _batch_tasks(threads_by_fp: dict[str, list[dict]], batch: str) -> list[tuple[dict, list[dict], str]]:
    """這個批次的每個任務:(派工的紀錄, 之後到下一次派工之前的紀錄, 指紋),照任務編號排。"""
    tasks = []
    for fp, thread in threads_by_fp.items():
        start = next((i for i, e in enumerate(thread) if e["role"] == "task" and (e.get("data") or {}).get("batch") == batch), None)
        if start is None:
            continue
        end = next((i for i in range(start + 1, len(thread)) if thread[i]["role"] == "task"), len(thread))
        tasks.append((thread[start], thread[start + 1:end], fp))
    tasks.sort(key=lambda t: (t[0].get("data") or {}).get("task", ""))
    return tasks


def _batch_header(info: dict, tasks: list, states: dict[str, dict], project: str) -> list[str]:
    from codereview.reports.fixprompt import code
    from codereview.storage.db import local_time

    batch = info["batch"]
    summary = info.get("summary", {})
    results, rescan = summary.get("results", {}), summary.get("rescan", {})
    solved = sum(1 for _, _, fp in tasks if states.get(fp, {}).get("phase") == "act")
    out = [f"# 修改結果報告:{escape(project or '專案')}", "",
           f"<!-- argus-batch-report batch={batch} round={info['round']} -->", "",
           f"- 批次編號:{code(batch)}",
           f"- 第幾輪:{info['round']}",
           f"- 匯出時間:{local_time(info.get('exported_at', ''))}(工作單 {escape(info.get('worksheet', ''))})",
           f"- 匯入的回報:{escape(info.get('report_file') or '還沒有匯入')}"
           + (f"({local_time(info['imported_at'])})" if info.get("imported_at") else ""),
           f"- 任務數:{len(tasks)};到現在已解決 {solved} 個",
           f"- 開工確認:{escape(summary.get('ack') or '沒有')};代理:{escape(summary.get('agent') or '沒有填')}",
           f"- 檔案雜湊(SHA-256,可以核對檔案有沒有被改過):工作單 {code(summary.get('worksheetSha', '')[:16] or '-')}、"
           f"回報 {code(summary.get('reportSha', '')[:16] or '-')}", ""]
    if results:
        out += [f"- 套用時:標記 {results.get('marked', 0)} 個(誤報、接受風險),需要延伸 {results.get('back', 0)} 個,"
                f"等重新檢測 {results.get('waiting', 0)} 個(其中證據不足 {results.get('weak', 0)} 個)"]
    if rescan:
        out += [f"- 重新檢測:確認修好 {rescan.get('gone', 0)} 個,還在 {rescan.get('still', 0)} 個"]
    return out


def _overview_row(task: dict, steps: list[dict], state: dict) -> str:
    """總覽表的一列:任務編號、問題、位置、代理的結論、現在的狀態。"""
    from codereview.reports.fixprompt import code

    data = task.get("data") or {}
    agent = next((e for e in steps if e["role"] == "agent"), None)
    said = (agent or {}).get("data", {}).get("claimedLabel", "") if agent else "沒有回報"
    if state.get("phase") == "act":
        now = RESOLUTION_LABELS.get(state.get("resolution", ""), "")
    else:
        now = state.get("waiting") or PHASE_LABELS.get(state.get("phase", "plan"), "")
    title = escape(data.get("title", "")).replace("|", "\\|")
    return (f"| {data.get('task', '')} | {title} | "
            f"{code(str(data.get('file_path', '')) + ':' + str(data.get('line_start', '')))} | {escape(said)} | {escape(now)} |")


def _task_section(task: dict, steps: list[dict], fp: str, state: dict) -> list[str]:
    """一個任務的段落:問題、代理怎麼說、確認的結果。"""
    from codereview.reports.fixprompt import code

    data = task.get("data") or {}
    out = ["", f"## {data.get('task', '')} {escape(data.get('title', ''))}", "",
           f"- 指紋:{code(fp)}",
           f"- 位置:{code(str(data.get('file_path', '')) + ':' + str(data.get('line_start', '')))}",
           f"- 嚴重度:{escape(str(data.get('severity', '')))};規則:{escape(str(data.get('rule_id', '')))}",
           f"- 現在的狀態:{escape(PHASE_LABELS.get(state.get('phase', 'plan'), ''))}"
           + (f"({escape(RESOLUTION_LABELS.get(state.get('resolution', ''), ''))})" if state.get("resolution") else "")]
    agent = next((e for e in steps if e["role"] == "agent"), None)
    if agent is None:
        return out + ["", "代理沒有回報這個任務。"]
    return out + _agent_said(agent) + _checked(steps, agent.get("data") or {})


def _agent_said(agent: dict) -> list[str]:
    from codereview.reports.fixprompt import fence

    a = agent.get("data") or {}
    out = ["", "### 代理怎麼說", "", f"- 結論:{escape(a.get('claimedLabel', ''))}"]
    for key, name in (("cause", "根本原因"), ("change", "怎麼改"), ("changes", "修改的檔案"), ("tests", "測試"),
                      ("response", "對上一輪的回應"), ("risks", "還有的風險")):
        if a.get(key):
            out.append(f"- {name}:{escape(a[key])}")
    if agent.get("text"):
        out.append(f"- 理由:{escape(agent['text'])}")
    if a.get("diff"):
        out += ["", "修改前後:", "", *fence(a["diff"], "diff")]
    return out


def _checked(steps: list[dict], said: dict) -> list[str]:
    from codereview.storage.db import local_time

    out = ["", "### 確認的結果", ""]
    for e in steps:
        if e["role"] in ("ai", "decision", "rescan", "followup"):
            out.append(f"- {ROLE_LABELS.get(e['role'], e['role'])}({local_time(e.get('at', ''))}):{escape(e.get('text', ''))}")
    if said.get("note"):
        out.append(f"- 匯入時的檢查:{escape(said['note'])}")
    return out


# ---------------------------------------------------------------- 修改進程(每一輪誰解決了、誰沒解決)
CELL_LABELS = {"sent": "修改中(還沒回報)", "answered": "已回報(還沒套用)", "waiting": "等重新檢測", "back": "沒解決,需要延伸",
               "solved": "這一輪解決", "done": "之前已解決", "": "這一輪沒有派工"}


def _cell(entries: list[dict]) -> str:
    """一個問題在某一輪的結果。"""
    status = ""
    for e in entries:
        role, kind = e["role"], e.get("kind", "")
        if role == "task":
            status = "sent"
        elif role in ("agent", "ai"):
            status = "answered"
        elif role == "decision":
            status = {"marked": "solved", "rescan": "waiting"}.get(kind, "back")
        elif role == "rescan":
            status = "solved" if kind == "gone" else "back"
        elif role in ("followup", "park") and status in ("", "answered"):
            status = "back"
    return status


# 進程圖自己的篩選:看某一輪(或最近一次有紀錄的那一輪)的結果
PROGRESS_RESULTS = {"": "全部", "solved": "解決", "back": "未解決", "waiting": "等檢測", "sent": "修改中"}


def progress_match(cells: list[str], numbers: list[int], round_no: int = 0, result: str = "") -> bool:
    """進程圖的一列要不要顯示。

    round_no:只看這一輪有派出去的問題(0 表示不限)。result:那一輪的結果要是這一種;
    沒有指定哪一輪時,看這個問題最近一次有紀錄的那一輪。「修改中」包含已回報、還沒套用的。
    """
    if round_no:
        if round_no not in numbers:
            return False
        cell = cells[numbers.index(round_no)] if numbers.index(round_no) < len(cells) else ""
        if not cell or cell == "done":
            return False                       # 這一輪沒有派這個問題
    else:
        cell = next((c for c in reversed(cells) if c and c != "done"), "")
    if not result:
        return True
    return cell in ("sent", "answered") if result == "sent" else cell == result


def _round_cells(thread: list[dict], numbers: list[int], rounds: list[dict]) -> list[str]:
    """一個問題在每一輪的結果;同時把每一輪的派出、解決、退回、等待數加上去。"""
    cells, resolved = [], False
    for index, n in enumerate(numbers):
        entries = [e for e in thread if int(e.get("round", 1)) == n]
        status = _cell(entries)
        if not status and resolved:
            status = "done"
        if status == "solved":
            resolved = True
        elif status in ("sent", "answered", "waiting", "back"):
            resolved = False
        cells.append(status)
        if entries:
            _count_round(rounds[index], entries, status)
    return cells


def _count_round(round_row: dict, entries: list[dict], status: str) -> None:
    stamp = min((e.get("at", "") for e in entries if e.get("at")), default="")
    if stamp and (not round_row["date"] or stamp < round_row["date"]):
        round_row["date"] = stamp
    round_row["sent"] += 1
    round_row[{"solved": "solved", "back": "back", "waiting": "waiting"}.get(status, "pending")] += 1


def _settle_cells(cells: list[str], state: dict, rounds: list[dict]) -> list[str]:
    """最後一輪等重新檢測、後來檢測完問題消失的:算在最後一輪解決。解決之後的每一輪都標成「之前已解決」。"""
    # 看「最後一個有紀錄的格子」是不是已解決:之前解決過、後來又派工的(solved, sent),最後一輪也要補記
    last = max((i for i, c in enumerate(cells) if c and c != "done"), default=None)
    if state.get("phase") == "act" and last is not None and cells[last] != "solved":
        moved = {"back": "back", "waiting": "waiting"}.get(cells[last], "pending")
        rounds[last][moved] -= 1
        rounds[last]["solved"] += 1
        cells[last] = "solved"
    # 最後一個有紀錄的格子是已解決,之後沒派工的輪次才標「之前已解決」;中間重新開啟(back、sent)的不算
    last = max((i for i, c in enumerate(cells) if c and c != "done"), default=None)
    if last is not None and cells[last] == "solved":
        cells = cells[:last + 1] + ["done" if not c else c for c in cells[last + 1:]]
    return cells


def _progress_issue(fp: str, info: dict, state: dict, cells: list[str]) -> dict:
    """進程圖上的一列。"""
    if state.get("phase") == "act":
        now = RESOLUTION_LABELS.get(state.get("resolution", ""), "已解決")
    else:
        now = state.get("waiting") or PHASE_LABELS.get(state.get("phase", "plan"), "")
    return {"fingerprint": fp, "title": info.get("title", ""), "severity": info.get("severity", "low"),
            "location": f"{info.get('file_path', '')}:{info.get('line_start', '')}", "cells": cells, "now": now,
            "phase": state.get("phase", "plan"), "followup": bool(state.get("followup")),
            "rounds": sum(1 for c in cells if c and c != "done")}


def progress(threads_by_fp: dict[str, list[dict]], states: dict[str, dict], rows: dict[str, dict],
             batches: list[dict] | None = None, category_labels: dict[str, str] | None = None) -> dict:
    """修改進程:每一輪(每一次匯出修改包)每個問題的結果。

    回傳 {rounds: [{round, batch, date, sent, solved, back, waiting, pending, solvedTotal}],
           groups: [{category, label, issues: [{fingerprint, title, severity, location, cells: [...], now, phase, followup, rounds}]}],
           issues: 總數, solved: 已解決}。
    rows:{指紋: 問題內容}(這次檢測的問題;已經消失的用派工時存的內容)。
    """
    labels = category_labels or {}
    numbers = sorted({int(e.get("round", 1)) for thread in threads_by_fp.values() for e in thread if int(e.get("round", 0)) > 0})
    by_round = {b["round"]: b for b in batches or []}
    rounds = [{"round": n, "batch": by_round.get(n, {}).get("batch", ""), "date": "", "sent": 0, "solved": 0, "back": 0,
               "waiting": 0, "pending": 0, "solvedTotal": 0} for n in numbers]
    groups: dict[str, dict] = {}
    solved_now = 0
    first_solved = [0] * len(rounds)                 # 每一輪「第一次解決」的問題數:累計解決數一個問題只算一次
    for fp, thread in threads_by_fp.items():
        info = rows.get(fp) or next((e.get("data") for e in thread if e["role"] == "task" and (e.get("data") or {}).get("title")), None)
        if not info:
            continue
        state = states.get(fp, {})
        cells = _settle_cells(_round_cells(thread, numbers, rounds), state, rounds)
        if "solved" in cells:
            first_solved[cells.index("solved")] += 1
        solved_now += state.get("phase") == "act"
        category = str(info.get("category", "") or "other")
        group = groups.setdefault(category, {"category": category, "label": labels.get(category, category), "issues": []})
        group["issues"].append(_progress_issue(fp, info, state, cells))
    ordered = _ordered_groups(rounds, groups)
    total = 0
    for row, first in zip(rounds, first_solved, strict=True):   # 解決過又重新派工、後來再解決的,不重複算
        total += first
        row["solvedTotal"] = total
    return {"rounds": rounds, "groups": ordered, "issues": sum(len(g["issues"]) for g in ordered), "solved": solved_now}


def _ordered_groups(rounds: list[dict], groups: dict[str, dict]) -> list[dict]:
    """補上累計解決數;每一類裡沒解決的排前面,還有問題沒解決的分類排前面。"""
    total = 0
    for row in rounds:
        total += row["solved"]
        row["solvedTotal"] = total
    for group in groups.values():
        group["issues"].sort(key=lambda i: (i["phase"] == "act", SEVERITY_RANK.get(i["severity"], 3), i["title"]))
        group["solved"] = sum(1 for i in group["issues"] if i["phase"] == "act")
    return sorted(groups.values(), key=lambda g: (-(len(g["issues"]) - g["solved"]), -len(g["issues"])))
