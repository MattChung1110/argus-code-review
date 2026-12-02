"""依專案的資料表結構,準備一個暫時的測試資料庫的內容。

檢測時已經從 .sql 檔與 ORM 模型推出專案有哪些資料表與欄位。這裡替每張表產生三筆有意義的資料:
兩筆正常的、一筆邊界的(金額 0、狀態是停用、文字是空的)。測試時模擬環境會用它建一個只存在記憶體裡的
SQLite,函式的查詢是真的執行在這些資料上,所以「查詢條件寫錯」「欄位不存在」「金額算錯」測得出來。
每次執行都重建,不會連到專案真正的資料庫。
"""
from __future__ import annotations

import re

ROWS = 3
_NAMES = ["王小明", "陳美華", "停用的帳號"]
_STATUS = ["active", "pending", "deleted"]
_AMOUNTS = [100, 250, 0]


def _value(table: str, column: dict, row: int):
    name, kind = column["name"].lower(), (column.get("type") or "").lower()
    number = row + 1
    if column.get("pk") and not re.search(r"char|text|str|uuid", kind):
        return number
    if column.get("fk") or name.endswith("_id"):
        return [1, 2, 1][row]                       # 第三筆指回第一筆:同一個使用者有兩筆訂單
    if re.search(r"bool", kind) or re.match(r"(is|has|can)_", name) or name in ("active", "enabled", "deleted"):
        # 前面是 un 的是相反的意思(is_unlocked、undeleted):不算負面
        # 由左往右找、不重疊:is_unblocked 先對到 blocked(前面是 un),不會再往後對到 locked
        negative = any(not name[:m.start()].endswith("un") for m in
                       re.finditer(r"deleted|disabled|banned|archived|blocked|locked|hidden|removed|suspended", name))
        return [0, 0, 1][row] if negative else [1, 1, 0][row]
    # 短的字(fee、rate、num、age、count…)要是名稱裡完整的一段:message、language 裡的 age,
    # country、account 裡的 count,phone_number 裡的 num,generated_at 裡的 rate 都不算
    words = set(name.split("_"))
    if re.search(r"price|amount|total|cost|balance|discount|percent", name) or words & {"fee", "fees", "rate"}:
        return _AMOUNTS[row]
    if re.search(r"qty|quantity|stock", name) or words & {"count", "num", "number", "age", "size", "level", "score"} - \
            ({"num", "number"} if words & {"phone", "mobile", "tel"} else set()):
        return [2, 10, 0][row]
    if re.search(r"int|numeric|decimal|real|float|double", kind) and not re.search(r"date|time", name):
        return [1, 2, 0][row]
    return _text_value(table, column, name, row)


def _text_value(table: str, column: dict, name: str, row: int):
    """文字欄位的模擬資料:看欄位名稱猜它是什麼(信箱、密碼、狀態、日期、電話、名稱…)。"""
    number = row + 1
    if "email" in name or "mail" in name:
        return f"user{number}@example.com"
    if re.search(r"password|passwd|hash|token|secret|key", name):
        return f"simulated-{number}"
    if re.search(r"status|state", name):
        return _STATUS[row]
    if re.search(r"type|kind|role|category", name):
        return ["standard", "premium", "standard"][row]
    if re.search(r"created|updated|deleted|_at$|date|time", name):
        return f"2026-01-1{number} 09:30:00"
    if "phone" in name or "mobile" in name:
        return f"091234567{number}"
    if "url" in name or "link" in name:
        return f"https://example.com/{number}"
    if "code" in name or "sku" in name:
        return f"A00{number}"
    if re.search(r"name|title|user|customer|owner|author", name):
        return _NAMES[row] if re.search(r"user|customer|owner|author|^name$", name) else f"{table} {number}"
    if re.search(r"message|comment|note|description|content|text|body", name):
        return ["一般的內容", "另一筆內容", ""][row]
    return f"{column['name']} {number}"


def _sql_type(kind: str) -> str:
    return kind if re.fullmatch(r"[A-Za-z][A-Za-z0-9_ ]*(\(\s*\d+(\s*,\s*\d+)?\s*\))?", kind or "") else "TEXT"


def build(schema: dict, limit: int = 40) -> dict:
    """schema:檢測結果裡的 {tables:[{name, columns:[{name, type, pk, fk}]}]}。

    回傳 {tables:[{name, columns:[{name, type}], rows:[[...]]}]};沒有資料表時 tables 是空的。
    """
    tables = []
    for table in schema.get("tables", [])[:limit]:
        columns = [c for c in table.get("columns", []) if re.fullmatch(r"\w+", c["name"])]
        if not columns or not re.fullmatch(r"\w+", table["name"]):
            continue
        tables.append({
            "name": table["name"],
            "columns": [{"name": c["name"], "type": _sql_type(c.get("type", ""))} for c in columns],
            "rows": [[_value(table["name"], c, row) for c in columns] for row in range(ROWS)],
        })
    return {"tables": tables}


def describe(database: dict) -> list[dict]:
    """給畫面顯示用:每張表的欄位與每一筆資料(文字)。"""
    return [{"name": t["name"], "columns": "、".join(c["name"] for c in t["columns"]),
             "rows": [",".join("(空的)" if v == "" else str(v) for v in row) for row in t["rows"]]}
            for t in database.get("tables", [])]
