"""行為基準:沒有測試也能發現「同樣的輸入,結果和以前不一樣」。

規則式的檢查看得出危險的寫法,看不出邏輯錯誤(條件寫反、迴圈多跑一圈、回傳值反了)。
這裡的做法是直接執行:替每個函式準備三組固定的模擬資料(一般、空值、極端值),在專案的副本裡、
隔離的環境中呼叫它,把結果(回傳值、丟出的例外、它做了哪些資料庫與檔案操作)記下來當成基準。
之後每次檢測,改過的檔案(以及匯入它們的檔案)裡的函式會重新執行;結果和基準不一樣,就是「行為改變」。

基準什麼時候更新:
  - 第一次看到這個函式,或它的參數改了(模擬資料跟著變,新舊不能比):現在的結果成為基準。
  - 你把「行為改變」這個問題標記為接受風險或誤報(代表這個改變是故意的):現在的結果成為新的基準。
  其他情況基準不動,所以問題會一直在,直到程式改回來、或你確認這是故意的。

它同時記下每次執行走過哪些行。檢測會拿這個去對「這次改了哪些行」:改過的行如果沒有被任何一組模擬資料
走到,行為比對對那幾行就沒有意義,畫面上會明講是哪幾行。

它不是測試:它不知道什麼才是「對的」,只知道「和以前不一樣」。故意的修改也會被報出來,確認之後就不再報。
每次執行的結果不固定的函式(回傳現在時間、亂數)比不出來,會標成「不穩定」而略過。
涵蓋模組最上層的函式(包含底線開頭的)與最上層類別的方法;方法的 self 是模擬環境給的替身,
所以依賴物件內部狀態的方法常常只能比出「有沒有丟例外」。只支援 Python。
執行的是專案副本裡的程式,資料庫、網路、系統指令都換成記錄器,檔案只能動副本(見 trial/harness.py);
原本的專案不會被更動。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from codereview.models import Finding, Severity

CASE_IDS = ("normal", "empty", "extreme")
CASE_LABELS = {"normal": "一般資料", "empty": "空值與零", "extreme": "極端值"}
TIME_BUDGET = 300.0          # 一次檢測最多花多少秒建立與比對基準;超過的函式留到下一次
CASE_TIMEOUT = 6.0
INCOMPARABLE = ("timeout", "crash", "load_error")
_VOLATILE = [
    (re.compile(r"0x[0-9A-Fa-f]{6,}"), "0x…"),
    (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:\.\d+)?)?(?:[+-]\d\d:?\d\d|Z)?"), "<時間>"),
    (re.compile(r"\b1[5-9]\d{8}(?:\.\d+)?\b"), "<時間>"),
    (re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
    (re.compile(r"(?i)[A-Z]:[\\/][^\s'\"]*codereview_trial_[^\s'\"\\/]*[\\/]?"), "<副本>/"),
    (re.compile(r"/[^\s'\"]*codereview_trial_[^\s'\"/]*/?"), "<副本>/"),
]


def _clean(text: str) -> str:
    for pattern, token in _VOLATILE:
        text = pattern.sub(token, text)
    return text


def signature(result: dict) -> dict:
    """把一次執行的結果整理成可以比對的樣子。回傳 {h: 雜湊, st: 狀態, say: 給人看的一句話}。"""
    status = result.get("status", "error")
    exc = result.get("exception") or {}
    returned = _clean(str(result.get("returned", "")))
    ops = [f"{op.get('kind', '')}:{_clean(str(op.get('text', '')))[:200]}" for op in result.get("ops", [])[:25]]
    error = f"{exc.get('type', '')}:{_clean(str(exc.get('message', '')))[:200]}" if status == "error" else ""
    raw = json.dumps([status, returned[:2000], error, ops], ensure_ascii=False)
    if status == "error":
        say = f"丟出 {exc.get('type', '例外')}:{_clean(str(exc.get('message', '')))[:90]}"
    elif status in INCOMPARABLE:
        say = {"timeout": "逾時", "crash": "行程當掉", "load_error": "檔案載入失敗"}[status]
    else:
        say = "回傳 " + (returned[:110] + ("…" if len(returned) > 110 else "") if returned else "(沒有回傳值)")
        if ops:
            say += f",做了 {len(ops)} 個操作(第一個:{ops[0][:60]})"
    return {"h": hashlib.sha1(raw.encode("utf-8"), usedforsecurity=False).hexdigest()[:16], "st": status, "say": say}


def _digest(parts) -> str:
    return hashlib.sha1(json.dumps(parts, ensure_ascii=False).encode("utf-8"), usedforsecurity=False).hexdigest()[:10]


def _cases(function: dict, flow: dict | None, extra: dict | None = None) -> list[dict]:
    """三組固定的資料,加上 AI 替這個函式設計的資料(有的話,而且參數沒有變)。"""
    from codereview.trial.cases import generate_cases

    cases = [c for c in generate_cases(function, flow, []) if c["id"] in CASE_IDS]
    mine = (extra or {}).get(function["symbol"])
    if cases and mine and mine.get("params") == [p["name"] for p in function["params"]]:
        base = json.loads(cases[0]["input"])
        for position, item in enumerate(mine.get("cases", [])[:3], 1):
            cases.append({"id": f"ai{position}", "label": "AI:" + item["label"], "kind": "edge", "expect": [], "why": "",
                          "input": json.dumps({**base, "args": item["args"]}, ensure_ascii=False, indent=2)})
    return cases


def wanted_inputs(root: Path | str, files: list[dict], known: dict, prefer: set[str], limit: int) -> list[dict]:
    """哪些函式還沒有 AI 設計的資料(或參數變了)。改過的檔案優先,再來是比較長的函式。"""
    from codereview.trial.cases import discover_functions

    todo = []
    for function in discover_functions(root, files, everything=True):
        names = [p["name"] for p in function["params"]]
        if names and (known.get(function["symbol"]) or {}).get("params") != names \
                and function["endLine"] - function["line"] >= 4:
            todo.append(function)
    todo.sort(key=lambda f: (f["path"] not in prefer, -(f["endLine"] - f["line"]), f["symbol"]))
    return todo[:limit]


def ranges(numbers) -> str:
    """[3, 4, 5, 9] → "3-5、9"。"""
    out, start, last = [], None, None
    for n in sorted(set(numbers)):
        if start is None:
            start = last = n
        elif n == last + 1:
            last = n
        else:
            out.append(str(start) if start == last else f"{start}-{last}")
            start = last = n
    if start is not None:
        out.append(str(start) if start == last else f"{start}-{last}")
    return "、".join(out)


def _restore(root: Path, sandbox: Path, written: list[str]) -> None:
    """把一組資料動過的檔案還原成專案原本的樣子,下一組資料才不會受它影響。暫存資料夾整個清掉。"""
    import shutil

    for relative in written:
        if relative.startswith(".."):
            continue
        target, original = sandbox / relative, root / relative
        try:
            if original.is_file():
                shutil.copyfile(original, target)
            elif target.is_dir() and not original.exists():
                shutil.rmtree(target, ignore_errors=True)
            elif target.exists() and not original.exists():
                target.unlink()
        except OSError:
            pass
    scratch = sandbox.parent / "tmp"
    if scratch.is_dir():
        shutil.rmtree(scratch, ignore_errors=True)


def check(root: Path | str, files: list[dict], flows: list[dict], previous: dict | None, rerun_paths: set[str] | None,
          accepted: set[str] | None = None, budget: float = TIME_BUDGET, progress=None,
          extra_cases: dict | None = None) -> tuple[list[Finding], dict]:
    """建立或比對行為基準。

    files:[{path, language}];flows:資料流分析的結果(決定要不要模擬請求);
    previous:上一次檢測存下來的狀態(沒有就是第一次);rerun_paths:這些檔案裡的函式要重新執行(None 表示全部);
    accepted:使用者標記為接受或誤報的問題指紋(代表那個行為改變是故意的)。
    回傳 (問題, 狀態)。狀態存進這次檢測,下一次當成 previous 傳進來。
    狀態裡的 covered 是 {檔案: 被執行到的行號},給檢測對「改過的行」用。
    """
    from codereview.trial.cases import discover_functions

    previous = previous or {}
    accepted = accepted or set()
    baseline: dict[str, dict] = dict(previous.get("baseline", {}))
    observed: dict[str, dict] = dict(previous.get("observed", {}))
    # 上次執行到的行:改過的檔案行號已經不一樣了,丟掉重記
    covered: dict[str, set[int]] = {path: set(lines) for path, lines in previous.get("covered", {}).items()
                                    if rerun_paths is not None and path not in rerun_paths}
    functions = discover_functions(root, files, everything=True)
    # 先決定這次用哪一份 AI 案例(沒有給就沿用上一次的),再規劃:不然 AI 案例的基準每次都會被當成過時而刪掉
    ai_cases = extra_cases if extra_cases is not None else previous.get("aiCases", {})
    jobs, live = _plan_jobs(functions, {f["symbol"]: f for f in flows}, ai_cases, baseline, rerun_paths)
    for key in [k for k in baseline if k not in live]:
        baseline.pop(key, None)
        observed.pop(key, None)
    state = {"baseline": baseline, "observed": observed, "functions": len(functions), "cases": len(live),
             "ran": 0, "pending": 0, "unstable": 0, "changed": 0, "seconds": 0.0, "covered": {},
             "aiCases": ai_cases, "aiFunctions": len(ai_cases)}
    started = time.monotonic()
    by_symbol = {f["symbol"]: f for f in functions}
    if jobs:
        results, again = _run_jobs(Path(root), jobs, baseline, budget, started)
        _record(results, again, baseline, observed, covered, state, progress)
    differing = _differing(live, baseline, observed, by_symbol, state)
    unloadable, findings = _load_failures(differing, by_symbol, baseline, accepted, state)
    findings += _changed_functions(differing, by_symbol, unloadable, baseline, accepted, state)
    state["covered"] = {path: sorted(lines) for path, lines in covered.items() if lines}
    state["seconds"] = round(time.monotonic() - started, 1)
    return findings, state


def _plan_jobs(functions: list[dict], flow_of: dict, extra_cases: dict | None, baseline: dict, rerun_paths: set[str] | None):
    """要執行的 (函式, 案例, 鍵, 模擬資料的雜湊),與這次所有案例的鍵。"""
    jobs: list[tuple[dict, dict, str, str]] = []
    live: set[str] = set()
    for function in functions:
        for case in _cases(function, flow_of.get(function["symbol"]), extra_cases):
            key = f"{function['symbol']}|{case['id']}"
            live.add(key)
            inp = hashlib.sha1(case["input"].encode("utf-8"), usedforsecurity=False).hexdigest()[:12]
            fresh = key not in baseline or baseline[key].get("inp") != inp
            if fresh or rerun_paths is None or function["path"] in rerun_paths:
                jobs.append((function, case, key, inp))
    # 改過的檔案先跑:時間不夠時,寧可晚一點替沒改的函式建立基準,也不能漏掉這次修改的比對
    if rerun_paths is not None:
        jobs.sort(key=lambda job: job[0]["path"] not in rerun_paths)
    return jobs, live


class _Runner:
    """把工作分給幾個執行緒;每個執行緒有自己的一份副本,一組資料跑完就把它動過的檔案還原。"""

    def __init__(self, root: Path, workers: int, started: float, limit: float):
        self.root, self.workers, self.started, self.limit = root, workers, started, limit

    def execute(self, todo: list) -> list:
        grouped: dict[str, list] = {}
        for job in todo:
            grouped.setdefault(job[0]["symbol"], []).append(job)
        buckets = [list(grouped.values())[i::self.workers] for i in range(self.workers)]
        with ThreadPoolExecutor(max_workers=self.workers) as pool:
            return [item for chunk in pool.map(self._work, buckets) for item in chunk]

    def _work(self, bucket: list) -> list:
        from codereview.trial.runner import prepare_sandbox, remove_sandbox

        if not bucket:
            return []
        sandbox = prepare_sandbox(self.root)
        out = []
        try:
            for group in bucket:
                out += self._run_group(sandbox, group)
        finally:
            remove_sandbox(sandbox)
        return out

    def _run_group(self, sandbox: Path, group: list) -> list:
        from codereview import memory
        from codereview.trial.runner import run_case

        out, first = [], None
        for job in group:
            function, case, _key, _inp = job
            if time.monotonic() - self.started > self.limit or memory.low():
                # 時間到了,或系統剩下的記憶體低於保留值:這一組先不跑,記成「還沒執行」(不是失敗)
                out.append((job, None, {}))
                continue
            if first is not None and first["st"] == "timeout":
                # 第一組就逾時,其餘多半也是,不白等。但只能算「還沒執行」,不能把逾時當成它們的結果:
                # 重測時順序相反,只有極端值會逾時的函式,正常的案例會被記成兩次結果不同(永久不穩定)
                out.append((job, None, {}))
                continue
            spec = {**json.loads(case["input"]), "trace": True}
            if function.get("root"):
                spec["paths"] = [function["root"]]
            result = run_case(sandbox, function["module"], function["name"], spec, timeout=CASE_TIMEOUT)
            _restore(self.root, sandbox, result.get("written", []))
            sig = signature(result)
            first = first or sig
            out.append((job, sig, result.get("lines", {})))
        return out


def _run_jobs(root: Path, jobs: list, baseline: dict, budget: float, started: float):
    """執行一次;和基準不一樣的(或第一次建立基準的)再反過來執行一次,看是不是本來就不固定。
    回傳 (結果, {鍵: 第二次的結果})。"""
    from codereview import memory

    # 每個在副本上執行程式的子行程大約 600 MB;記憶體不夠時少開幾個
    workers = 1 if len(jobs) <= 12 else memory.safe_workers(max(2, min(4, (os.cpu_count() or 4) - 1)), 600 * memory.MB)
    runner = _Runner(root, workers, started, budget)
    results = runner.execute(jobs)
    recheck = [job for job, sig, _lines in results if sig is not None and not baseline.get(job[2], {}).get("unstable")
               and (job[2] not in baseline or baseline[job[2]].get("inp") != job[3] or baseline[job[2]]["h"] != sig["h"])]
    again = {}
    if recheck:
        runner.limit = budget * 2 + 60
        again = {job[2]: sig for job, sig, _lines in runner.execute(list(reversed(recheck)))}
    return results, again


def _record(results: list, again: dict, baseline: dict, observed: dict, covered: dict, state: dict, progress) -> None:
    """記下這次的結果:執行到的行、不固定的、新的基準、這次看到的。"""
    for (function, _case, key, inp), found, lines in results:
        if found is None:
            state["pending"] += 1
            continue
        state["ran"] += 1
        for path, numbers in lines.items():
            covered.setdefault(path, set()).update(numbers)
        sig = {**found, "inp": inp}
        if progress:
            progress(function["path"])
        if key in again and again[key] is not None and again[key]["h"] != sig["h"]:
            baseline[key] = {**baseline.get(key, sig), "inp": inp, "unstable": True}
            observed.pop(key, None)
            continue
        stale = key in baseline and baseline[key].get("st") in INCOMPARABLE and sig["st"] not in INCOMPARABLE
        if key not in baseline or baseline[key].get("inp") != inp or stale:
            # 第一次看到,或參數改了:現在的結果就是基準。
            # 基準是逾時、當掉或載入失敗(沒辦法比),這次正常跑完了:也換成這次的,不然永遠停在沒辦法比
            baseline[key] = sig
        observed[key] = sig


def _differing(live: set[str], baseline: dict, observed: dict, by_symbol: dict, state: dict) -> dict:
    """和基準不同的:{函式: [(案例, 基準, 這次)]}。不固定的、參數改了的、基準沒辦法比的不算。"""
    differing: dict[str, list[tuple[str, dict, dict]]] = {}
    for key in sorted(live):
        base, now = baseline.get(key), observed.get(key)
        if not base or not now:
            continue
        if base.get("unstable"):
            state["unstable"] += 1
            continue
        if base["h"] == now["h"] or base.get("inp") != now.get("inp") or base["st"] in INCOMPARABLE:
            continue
        symbol, case_id = key.rsplit("|", 1)
        if symbol in by_symbol:
            differing.setdefault(symbol, []).append((case_id, base, now))
    return differing


def _load_failures(differing: dict, by_symbol: dict, baseline: dict, accepted: set[str], state: dict):
    """整個檔案載入不了只報一次(BEH003)。回傳 ({檔案: [函式]}, 問題)。"""
    unloadable: dict[str, list[str]] = {}
    for symbol, cases in differing.items():
        if all(now["st"] == "load_error" for _case, _base, now in cases):
            unloadable.setdefault(by_symbol[symbol]["path"], []).append(symbol)
    findings = []
    for path, symbols in sorted(unloadable.items()):
        finding = Finding(
            rule_id="BEH003", source="behaviour", category="bug", severity=Severity.HIGH,
            title=f"{path} 現在載入就失敗",
            message=f"上一次這個檔案可以正常載入、裡面的 {len(symbols)} 個函式都能執行;現在一載入就出錯,"
                    "所以這些函式全部無法執行。",
            risk="檔案載入失敗時,匯入它的程式會全部跟著壞掉。常見原因是最上層的程式用到了被改名或刪掉的東西。",
            suggestion="直接執行這個檔案(python 檔名)看完整的錯誤訊息;如果同時有「未定義的名稱」之類的問題,先修那一個。",
            file_path=path, line_start=1, line_end=1, symbol=path,
            snippet=f"{path} [load {_digest([(s, c, b['h']) for s in sorted(symbols) for c, b, _n in differing[s]])}]")
        if finding.fingerprint in accepted:
            for symbol in symbols:
                for case_id, _base, now in differing[symbol]:
                    baseline[f"{symbol}|{case_id}"] = now
        else:
            state["changed"] += 1
            findings.append(finding)
    return unloadable, findings


def _case_label(case_id: str) -> str:
    return CASE_LABELS.get(case_id, "AI 設計的資料" if case_id.startswith("ai") else case_id)


def _changed_functions(differing: dict, by_symbol: dict, unloadable: dict, baseline: dict, accepted: set[str],
                       state: dict) -> list[Finding]:
    """同一個函式的幾組資料合成一個問題(BEH001 行為不同、BEH002 原本正常結束現在不行)。"""
    findings = []
    for symbol, cases in differing.items():
        function = by_symbol[symbol]
        if function["path"] in unloadable:
            continue
        broke = any(base["st"] == "pass" and now["st"] != "pass" for _case, base, now in cases)
        detail = ";".join(f"{_case_label(case_id)}:基準是「{base['say']}」,現在是「{now['say']}」"
                          for case_id, base, now in cases)
        finding = Finding(
            rule_id="BEH002" if broke else "BEH001", source="behaviour", category="bug",
            severity=Severity.HIGH if broke else Severity.MEDIUM,
            title=f"{function['name']} 原本正常結束,現在不行了" if broke else f"{function['name']} 的行為和基準不同",
            message=f"用同樣的模擬資料呼叫 {function['signature']},{len(cases)} 組資料的結果和基準不同。{detail}。",
            risk="這個函式對同樣的輸入給出不一樣的結果。如果不是故意改的,就是這次的修改改壞了它,"
                 "而這一類錯誤(條件寫反、少算一筆、回傳值反了)規則式的檢查看不出來。",
            suggestion="確認這個改變是不是故意的。不是的話,檢查這個函式和它呼叫的函式最近的修改;"
                       "是故意的話,把這個問題標記為接受風險,下次檢測會把現在的行為當成新的基準。",
            file_path=function["path"], line_start=function["line"], line_end=function["endLine"],
            # the digest ties this finding to this particular change: accepting it must not accept a later, different one
            symbol=symbol, snippet=f"{function['signature']} [behaviour {_digest([(c, b['h'], n['h']) for c, b, n in cases])}]")
        if finding.fingerprint in accepted:
            for case_id, _base, now in cases:
                baseline[f"{symbol}|{case_id}"] = now            # 使用者確認這是故意的:換基準
            continue
        state["changed"] += 1
        findings.append(finding)
    return findings
