"""兩個回答「還有哪裡可能藏著問題」的量測。

measure():行為比對實際執行到多少函式。沒有被執行到的函式,邏輯錯了也不會被行為比對發現,只剩規則和 AI 看過。
risk():把每個檔案「容易藏問題」的理由加起來,排出最該由人再看一次的檔案。這不是找到問題,是指出檢測最弱的地方。
"""
from __future__ import annotations

NEVER_LIMIT = 200
NEVER_PER_FILE = 12
RISK_LIMIT = 12


def is_test(path: str) -> bool:
    path = path.replace("\\", "/")
    name = path.rsplit("/", 1)[-1]
    if name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py":
        return True
    # 其他語言的慣例:Go 的 _test.go、JS/TS 的 .test. 與 .spec.、Java 與 C# 的 FooTest、FooTests
    if name.endswith("_test.go") or ".test." in name or ".spec." in name \
            or name.rsplit(".", 1)[0].endswith(("Test", "Tests")) and name.endswith((".java", ".cs", ".kt")):
        return True
    return any(folder in f"/{path}" for folder in ("/tests/", "/test/", "/__tests__/"))


def is_test_code(path: str) -> bool:
    """測試或測試用的樣本(fixtures):建議先處理的順序裡,同樣嚴重時排在正式程式後面。"""
    return is_test(path) or any(folder in "/" + path.replace("\\", "/") for folder in ("/fixtures/", "/fixture/"))


def measure(symbols: dict[str, list[list]], covered: dict[str, list[int]] | None, ran: bool,
            python_paths: set[str]) -> dict:
    """symbols:{檔案: [[名稱, 種類, 開始行, 結束行]]};covered:{檔案: 被執行到的行號}。

    函式「有被執行」的定義:它的內容(def 那一行之後)至少有一行被執行到。def 那一行在匯入時就會執行,不算。
    """
    result = {"measured": bool(ran), "functions": 0, "ran": 0, "never": [], "neverTotal": 0, "byFile": {}}
    if not ran:
        return result
    covered = covered or {}
    never: list[dict] = []
    for path in sorted(python_paths):
        if is_test(path):                    # 測試函式是由測試工具執行的,行為比對不會去跑它們;不算進來
            continue
        seen = set(covered.get(path, ()))
        total = done = 0
        for name, kind, start, end in symbols.get(path, []):
            if kind not in ("function", "method") or end <= start:
                continue
            total += 1
            if any(start < line <= end for line in seen):
                done += 1
            else:
                never.append({"path": path, "name": name, "line": start, "size": end - start})
        if total:
            result["byFile"][path] = {"functions": total, "ran": done}
            result["functions"] += total
            result["ran"] += done
    never.sort(key=lambda row: (-row["size"], row["path"], row["line"]))
    result["neverTotal"] = len(never)
    result["never"] = never[:NEVER_LIMIT]
    by_file: dict[str, list[str]] = {}
    for row in never:                                   # 已經由大到小排好
        names = by_file.setdefault(row["path"], [])
        if len(names) < NEVER_PER_FILE:
            names.append(row["name"])
    result["neverByFile"] = by_file
    return result


def never_in(reach: dict, path: str, limit: int = NEVER_PER_FILE) -> list[str]:
    """這個檔案裡沒有被執行到的函式(大的在前)。"""
    if "neverByFile" in reach:
        return list(reach["neverByFile"].get(path, []))[:limit]
    return [row["name"] for row in reach.get("never", []) if row["path"] == path][:limit]      # 舊的紀錄沒有分檔案的清單


def risk(files: list[dict], reach: dict) -> list[dict]:
    """files:[{path, python, loc, complexity, dependents, changed, weighted, findings}]。

    分數是幾個理由相加(滿分 100),每個理由都寫出來,讓人知道為什麼這個檔案排在前面。
    """
    if not files:
        return []
    top_complexity = max(f["complexity"] for f in files) or 1
    top_weighted = max(f["weighted"] for f in files) or 1
    rows = []
    for f in files:
        if is_test(f["path"]):
            continue
        score, reasons = 0.0, []
        if f["complexity"] >= 5:
            score += 25 * f["complexity"] / top_complexity
            reasons.append(f"分支多(複雜度 {f['complexity']:g})")
        if f["dependents"] >= 2:
            score += 20 * min(f["dependents"] / 8, 1)
            reasons.append(f"{f['dependents']} 個檔案依賴它")
        if f["changed"]:
            score += 20
            reasons.append("這次改過")
        if f["python"]:
            per_file = reach.get("byFile", {}).get(f["path"])
            if not reach.get("measured"):
                score += 10
                reasons.append("沒有實際執行過(這次的檢測方式不含實測)")
            elif per_file and per_file["ran"] < per_file["functions"]:
                missing = per_file["functions"] - per_file["ran"]
                score += 20 * missing / per_file["functions"]
                reasons.append(f"{per_file['functions']} 個函式裡有 {missing} 個沒有被執行到")
        elif f["loc"] >= 30:
            score += 10
            reasons.append("不是 Python,只有規則看過,沒有實測")
        if f["weighted"] > 0:
            score += 15 * min(f["weighted"] / top_weighted, 1)
            reasons.append(f"已經有 {f['findings']} 個問題")
        if score >= 20 and len(reasons) >= 2:
            rows.append({"path": f["path"], "score": round(score), "reasons": reasons, "reasonText": ";".join(reasons)})
    rows.sort(key=lambda row: (-row["score"], row["path"]))
    return rows[:RISK_LIMIT]
