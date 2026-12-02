"""壓力測試:資料量變大時,函式會不會變得很慢、逾時或當掉。

起因:Argus 自己開啟一個 5,945 個檔案的專案時,畫面卡死。每一段程式在小專案都很快,資料一多才出事;
這種問題規則式的檢查看不出來,要真的用大量資料執行才知道。

做法(和行為基準一樣在專案的副本上、隔離的環境裡執行):
1. 找出參數裡有清單或文字的 Python 函式(資料量會跟著這些參數變大)。
2. 用「一般資料」那一組模擬資料當底,把清單複製成 SIZES 筆、文字拉長,依序用三種大小呼叫。
3. 看時間怎麼長:資料多 4 倍,時間多 4 倍左右是正常的(線性);多 16 倍左右代表大約是平方成長
   (例如兩層迴圈、在迴圈裡用 in 查清單),資料再多就會卡住。
4. 判斷「變慢得很快」前再量一次,兩次都這樣才報,避免電腦剛好忙造成誤報。

報的問題:
  STR001 資料量變大時,執行時間大約平方成長(或更快)
  STR002 小量資料正常,大量資料時逾時
  STR003 小量資料正常,大量資料時記憶體不足、遞迴太深或當掉

結果只在函式所在的檔案改過時才重測;沒改的檔案沿用上一次的結論,所以不會因為沒重跑就變成「已修好」。
"""
from __future__ import annotations

import hashlib
import json
import re
import time
from pathlib import Path

from codereview.models import Finding, Severity

SIZES = (500, 2000, 8000)          # 每一種大小相差 4 倍
TIME_BUDGET = 90.0                 # 一次檢測最多花多少秒做壓力測試;超過的函式留到下一次
MAX_FUNCTIONS = 40                 # 一次檢測最多測幾個函式
CASE_TIMEOUT = 8.0                 # 最大的那一組最多等幾秒
GROWTH_LIMIT = 9.0                 # 資料多 4 倍,時間多超過 9 倍:比線性(4 倍)快很多,接近平方(16 倍)
MIN_SECONDS = 0.1                  # 最大的那一組至少要多花這麼多秒才算數(太快的差異是量測的雜訊)
CRASH_TYPES = ("MemoryError", "RecursionError", "行程當掉")
QUICK_ENOUGH = 2.0                 # 判斷「大量資料時逾時」:較少的那一組要在這麼多秒內跑完,不然本來就慢,不是資料量造成的
# 文字參數只放大「內容」類的(文字、資料、查詢、程式碼…);路徑、網址、回呼、模式這類拉長沒有意義
_TEXT_NAME = re.compile(r"text|content|data|body|query|message|msg|line|source_code|code|html|xml|json|csv|string|^s$|"
                        r"input|payload|sql|template|pattern|word|sentence|doc|markdown|raw|blob", re.I)
_NOT_SIZE = re.compile(r"path|file|dir|folder|url|uri|link|host|(^|_)(src|dst|dest|target|output|ext|suffix|encoding|mode)(_|$)", re.I)


def _text_param(name: str) -> bool:
    return bool(_TEXT_NAME.search(name)) and not _NOT_SIZE.search(name)


def _grow(value, size: int, name: str = ""):
    """把一個模擬值放大到 size:清單複製到 size 筆(有 id 的換成不同的 id),文字拉長到 size 個字。"""
    if isinstance(value, list):
        if not value:
            return value
        out = []
        for index in range(size):
            item = value[index % len(value)]
            if isinstance(item, dict) and "id" in item:
                item = {**item, "id": index + 1}
            elif isinstance(item, (int, float)) and not isinstance(item, bool):
                item = index
            out.append(item)
        return out
    if isinstance(value, str) and not value.startswith("@") and value and _text_param(name):
        return (value * (size // len(value) + 1))[:size]
    return value


def scalable(args: dict) -> list[str]:
    """哪些參數會跟著資料量變大(清單,或不是特殊記號的文字)。"""
    return [name for name, value in args.items()
            if isinstance(value, list) and value
            or isinstance(value, str) and value and not value.startswith("@") and _text_param(name)]


def grown_spec(base: dict, size: int) -> dict:
    args = {name: _grow(value, size, name) for name, value in base.get("args", {}).items()}
    return {**base, "args": args}


def _has_loop(source: str, function: dict) -> bool:
    body = "\n".join(source.splitlines()[function["line"] - 1:function["endLine"]])
    return any(word in body for word in ("for ", "while ", " in ", "sorted(", ".count(", ".index("))


def _file_hash(root: Path, path: str) -> str:
    try:
        return hashlib.sha1((root / path).read_bytes(), usedforsecurity=False).hexdigest()[:16]
    except OSError:
        return ""


def judge(times: list[dict]) -> dict | None:
    """三種大小的結果 → 有問題的話回傳 {rule, ...},沒有就是 None。

    times:[{size, status, seconds, error}],依大小排好。
    """
    if len(times) < 2:
        return None
    small = times[0]
    if small["status"] not in ("pass", "error"):
        return None                                        # 小量資料就跑不起來:不是壓力的問題(行為基準會管)
    for index, run in enumerate(times[1:], 1):
        before = times[index - 1]
        if run["status"] == "timeout" and before["status"] in ("pass", "error") and before["seconds"] <= QUICK_ENOUGH:
            return {"rule": "STR002", "size": run["size"], "before": before}
        if run["status"] in ("error", "crash") and run.get("error") in CRASH_TYPES \
                and before.get("error") not in CRASH_TYPES:
            return {"rule": "STR003", "size": run["size"], "before": before, "error": run.get("error")}
    if all(t["status"] in ("pass", "error") for t in times) and len(times) == 3:
        first, middle, last = (t["seconds"] for t in times)
        step1, step2 = middle - first, last - middle
        if last - first >= MIN_SECONDS and step1 > 0.01 and step2 / step1 >= GROWTH_LIMIT:
            return {"rule": "STR001", "growth": round(step2 / step1, 1), "seconds": [first, middle, last]}
    return None


def _finding(function: dict, verdict: dict, times: list[dict]) -> Finding:
    sizes = "、".join(f"{t['size']:,} 筆 {t['seconds']:.2f} 秒" if t["status"] in ("pass", "error")
                     else f"{t['size']:,} 筆{'逾時' if t['status'] == 'timeout' else '失敗'}" for t in times)
    if verdict["rule"] == "STR001":
        title = f"{function['name']} 資料量變大時變慢得很快"
        message = (f"用一般資料放大成不同的大小呼叫 {function['signature']}:{sizes}。資料多 4 倍,時間多了約 "
                   f"{verdict['growth']} 倍(線性的話是 4 倍左右),大約是平方成長或更快。")
        severity = Severity.MEDIUM
    elif verdict["rule"] == "STR002":
        title = f"{function['name']} 大量資料時逾時"
        message = (f"用一般資料放大成不同的大小呼叫 {function['signature']}:{sizes}。"
                   f"{verdict['size']:,} 筆時超過 {CASE_TIMEOUT:g} 秒沒有結束,較少的資料正常。")
        severity = Severity.HIGH
    else:
        title = f"{function['name']} 大量資料時當掉"
        message = (f"用一般資料放大成不同的大小呼叫 {function['signature']}:{sizes}。"
                   f"{verdict['size']:,} 筆時發生 {verdict.get('error')},較少的資料正常。")
        severity = Severity.HIGH
    return Finding(
        rule_id=verdict["rule"], source="stress", category="performance", severity=severity, title=title,
        message=message,
        risk="小量資料時看不出來,資料一多(檔案、使用者、訂單變多)就會讓程式卡住、畫面沒有回應,甚至整個當掉。"
             "常見的原因是兩層迴圈、在迴圈裡用 in 查清單或字串、在迴圈裡重複複製整份資料、一次把全部資料送給畫面。",
        suggestion="找出這個函式裡跟資料量有關的迴圈:用 set 或 dict 取代在清單裡查找;不要在迴圈裡重複建立或複製整份資料;"
                   "資料多的時候分批、分頁或只處理需要的部分;要畫在畫面上的資料要設上限。",
        file_path=function["path"], line_start=function["line"], line_end=function["endLine"],
        symbol=function["symbol"], snippet=f"{function['signature']} [stress {verdict['rule']}]")


def _read_once(root: Path, path: str) -> tuple[str, str]:
    """讀一次檔案,回傳 (雜湊, 內容);讀不到時兩個都是空字串(呼叫端看雜湊是空的就保留上一次的結論)。"""
    try:
        data = (root / path).read_bytes()
    except OSError:
        return "", ""
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")   # 和 read_text 一樣統一換行
    return hashlib.sha1(data, usedforsecurity=False).hexdigest()[:16], text


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _normal_input(function: dict, source: str, generate_cases) -> dict | None:
    """這個函式的一般輸入(可以放大的資料);不需要壓力測試(沒有可以放大的參數或沒有迴圈)時是 None。"""
    cases = [c for c in generate_cases(function, None, []) if c["id"] == "normal"]
    base = json.loads(cases[0]["input"]) if cases else {}
    if not cases or not scalable(base.get("args", {})) or not _has_loop(source, function):
        return None
    return base


def _plan(root: Path, functions: list[dict], results: dict, rerun_paths: set[str] | None, only: set[str] | None,
          generate_cases) -> tuple[list[tuple[dict, dict]], dict[str, str]]:
    """這次要測哪些函式:(函式, 一般輸入)。檔案沒改的沿用上一次的結論;不需要測的把舊結論拿掉。回傳 (要測的, 檔案雜湊)。"""
    hashes: dict[str, str] = {}
    sources: dict[str, str] = {}
    todo = []
    for function in functions:
        path = function["path"]
        if path not in hashes:
            hashes[path], sources[path] = _read_once(root, path)    # 同一次讀到的內容:雜湊與原始碼一致
        if only is not None and path not in only:
            continue
        known = results.get(function["symbol"])
        if known and known.get("h") == hashes[path] and (rerun_paths is None or path not in rerun_paths):
            continue                                       # 檔案沒改:沿用上一次的結論
        if not hashes[path]:
            continue                                   # 檔案暫時讀不到(被鎖住):保留上一次的結論,不能當成已經修好
        base = _normal_input(function, sources[path], generate_cases)
        if base is None:
            results.pop(function["symbol"], None)      # 改過之後不再需要測:上一次的結論不適用了
            continue
        todo.append((function, base))
    return todo, hashes


def _out_of_budget(state: dict, limit: int, started: float, budget: float, low_memory) -> bool:
    """這次不再測新的函式:已經測夠多、時間用完,或記憶體低於保留值(留到下一次)。"""
    return state["tested"] >= limit or time.monotonic() - started > budget or bool(low_memory and low_memory())


def _confirmed(sandbox, function: dict, base: dict, run_case) -> tuple[list, dict | None]:
    """量一次;有問題的話再量一次,兩次都是同一種問題才報(避免電腦剛好忙、或函式本來就時快時慢造成誤報)。"""
    times = _measure(sandbox, function, base, run_case)
    verdict = judge(times)
    if verdict:
        again = judge(_measure(sandbox, function, base, run_case))
        verdict = verdict if again and again["rule"] == verdict["rule"] else None
    return times, verdict


def check(root: Path | str, files: list[dict], previous: dict | None, rerun_paths: set[str] | None,
          budget: float = TIME_BUDGET, limit: int = MAX_FUNCTIONS, low_memory=None,
          only: set[str] | None = None) -> tuple[list[Finding], dict]:
    """做壓力測試。回傳 (問題, 狀態);狀態存進這次檢測,下一次當成 previous 傳進來。

    rerun_paths:這些檔案裡的函式要重新測(None 表示第一次,全部都可以測)。沒有重測的函式沿用上一次的結論。
    low_memory:回傳 True 時不再開新的子行程(記憶體低於保留值),留到下一次。
    only:只測這些檔案裡的函式(按模組檢測);其他檔案的結論原樣保留。
    """
    from codereview.trial.cases import discover_functions, generate_cases
    from codereview.trial.runner import prepare_sandbox, remove_sandbox, run_case

    root = Path(root)
    previous = previous or {}
    results: dict[str, dict] = dict(previous.get("results", {}))
    functions = discover_functions(root, files, everything=True)
    by_symbol = {f["symbol"]: f for f in functions}
    todo, hashes = _plan(root, functions, results, rerun_paths, only, generate_cases)
    # 改過的檔案優先,再來是比較長的函式
    todo.sort(key=lambda job: (rerun_paths is not None and job[0]["path"] not in rerun_paths,
                               -(job[0]["endLine"] - job[0]["line"]), job[0]["symbol"]))
    for symbol in [s for s in results if s not in by_symbol]:
        results.pop(symbol, None)                          # 函式已經不在了

    state = {"results": results, "candidates": len(todo), "tested": 0, "pending": 0, "flagged": 0, "seconds": 0.0}
    started = time.monotonic()
    if todo:
        sandbox = prepare_sandbox(root)
        try:
            for function, base in todo:
                if _out_of_budget(state, limit, started, budget, low_memory):
                    state["pending"] += 1
                    continue
                times, verdict = _confirmed(sandbox, function, base, run_case)
                results[function["symbol"]] = {"h": hashes[function["path"]], "times": times,
                                               "verdict": verdict}
                state["tested"] += 1
        finally:
            remove_sandbox(sandbox)
    findings = [_finding(by_symbol[symbol], result["verdict"], result["times"])
                for symbol, result in results.items() if symbol in by_symbol and result.get("verdict")]
    state["flagged"] = len(findings)
    state["seconds"] = round(time.monotonic() - started, 1)
    return findings, state


def _measure(sandbox: Path, function: dict, base: dict, run_case) -> list[dict]:
    times = []
    for size in SIZES:
        spec = grown_spec(base, size)
        if function.get("root"):
            spec["paths"] = [function["root"]]
        result = run_case(sandbox, function["module"], function["name"], spec, timeout=CASE_TIMEOUT)
        error = (result.get("exception") or {}).get("type", "")
        times.append({"size": size, "status": result.get("status", ""), "seconds": float(result.get("seconds") or 0.0),
                      "error": error})
        if result.get("status") not in ("pass", "error"):
            break                                          # 已經逾時或當掉:更大的不用試
    return times
