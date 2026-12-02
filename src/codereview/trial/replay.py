"""把測試頁的結果存成 pytest 測試檔,以及那些測試執行時用的函式。

存下來的測試分兩種:
  一般資料、邊界資料 → 鎖住目前的行為:同樣的輸入,之後要得到同樣的結果、做同樣的資料庫查詢。
                        改程式(或請 AI 改)之後重跑,不一樣就會失敗,知道有沒有改壞別的地方。
  問題資料           → 斷言「注入的字串不能進到危險操作」。問題還在時這個測試會失敗,修好之後才會通過。

測試一樣在專案的暫存副本與模擬環境裡執行(見 runner.py、harness.py),不會動到專案與外部系統。
"""
from __future__ import annotations

import json
import pprint
import re
from pathlib import Path

from codereview.trial import cases, runner

UNSTABLE = re.compile(r" object at 0x|0x[0-9a-fA-F]{6,}|\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}:\d{2}\.\d+")


def run(project: Path | str, module: str, function: str, spec: dict, database: dict | None = None,
        timeout: float = runner.TIMEOUT_SECONDS) -> dict:
    """在專案的暫存副本裡,用 spec 的資料呼叫 module.function,回傳結果。測試檔會呼叫這個函式。"""
    sandbox = runner.prepare_sandbox(project)
    try:
        return runner.run_case(sandbox, module, function, {**spec, **({"db": database} if database else {})}, timeout)
    finally:
        runner.remove_sandbox(sandbox)


def dangerous(result: dict, expect: list[str]) -> list[dict]:
    """問題資料的字串原封不動進到了哪些危險操作(空的代表沒有重現)。"""
    verdict = cases.judge({"kind": "attack", "expect": expect}, result)
    if verdict["verdict"] != "reproduced":
        return []
    return [result["ops"][i] if i >= 0 else {"kind": "return", "text": result.get("returned", "")}
            for i in verdict["flagged"]]


def recorded(result: dict, kinds: tuple[str, ...] = ("sql", "command")) -> list[str]:
    """函式做了哪些資料庫查詢與系統指令(依順序)。"""
    return [_step(op) for op in result.get("ops", []) if op["kind"] in kinds]


def _step(op: dict) -> str:
    """一個操作在測試裡的寫法:只留 SQL 或指令本身,不含參數。產生測試與執行時比對都用這一個,兩邊才對得起來。"""
    return f"{op['kind']}: {op['text'].split('   參數:')[0]}"


def _one_line(text) -> str:
    """放進 # 註解的文字:換行換成空白。不然換行之後的內容會變成可以執行的程式。"""
    return " ".join(str(text).split())


def _name(text: str) -> str:
    return re.sub(r"\W+", "_", text).strip("_").lower()


def _literal(value) -> str:
    return pprint.pformat(value, width=100, sort_dicts=False)


def _docstring(text) -> str:
    """放進三引號說明文字的內容:反斜線與引號跳脫、換行換成空白,不會提早結束字串。"""
    return _one_line(text).replace("\\", "\\\\").replace('"', '\\"')


def build_test_file(project: Path | str, project_name: str, rows: list[dict], database: dict | None = None) -> str:
    """rows:測試頁的資料(每個函式與它已經執行過的每組模擬資料)。回傳 pytest 測試檔的內容。"""
    out = [
        f'"""{_docstring(project_name)} 的抽查測試。由程式碼檢測工具的「測試」頁產生。',
        "",
        "一般資料與邊界資料的測試鎖住產生當時的行為;改程式之後重跑,結果不一樣就會失敗。",
        "名稱是 ..._is_not_reproducible 的測試針對檢測出的問題:問題還在時會失敗,修好之後才會通過。",
        "",
        "執行:pytest 這個檔案。需要安裝程式碼檢測工具(codereview)。測試在專案的暫存副本與模擬環境裡執行,",
        "不會動到專案、真正的資料庫與外部系統。專案搬到別的位置時,設定環境變數 CODEREVIEW_PROJECT。",
        '"""',
        "import os",
        "",
        "from codereview.trial import replay",
        "",
        f"PROJECT = os.environ.get(\"CODEREVIEW_PROJECT\", {str(Path(project))!r})",
        "",
        "# 測試資料庫:依專案的資料表結構建立,每個測試都重建一次",
        "DATABASE = " + (_literal(database) if database and database.get("tables") else "None"),
        "",
    ]
    count = 0
    used: set[str] = set()                   # 已經用過的測試名稱:重複時加流水號,不能讓後面的 def 蓋掉前面的
    for row in rows:
        for case in row["cases"]:
            if case["state"] != "done" or case["verdict"] in ("bad_input", "load_error", "timeout", ""):
                continue
            spec = json.loads(case["input"])
            if row.get("root"):
                spec["paths"] = [row["root"]]
            call = (f"    result = replay.run(PROJECT, {row['module']!r}, {row['name']!r},\n"
                    f"                        {_literal(spec)},\n                        DATABASE)")
            # 函式名稱也要整理成合法的識別字(Class.method 的 . 會讓整個測試檔無法載入)
            base = stem = f"test_{_name(row['module'])}_{_name(row['name'])}_{_name(case['id'])}"
            number = 2
            while base in used:
                base, number = f"{stem}_{number}", number + 1
            used.add(base)
            out += ["", f"# {_one_line(row['path'])}:{row['line']}  {_one_line(row['signature'])}  {_one_line(case['label'])}"]
            if case["kind"] == "attack":
                out += [f"def {base}_is_not_reproducible():",
                        f"    {str(case['why'])!r}", call,
                        f"    hits = replay.dangerous(result, {case['expect']!r})",
                        "    assert hits == [], \"注入的字串進到了危險操作:\" + \"; \".join(hit[\"text\"] for hit in hits)"]
            else:
                error = case["error"].split(":", 1)[0] if case["verdict"] in ("error", "blocked") else ""
                out += [f"def {base}():", call]
                if error:
                    out += ["    # 產生當時這組資料會丟出例外。如果這是不該發生的錯誤,修好之後請更新這個測試。",
                            "    assert result[\"status\"] == \"error\"",
                            f"    assert result[\"exception\"][\"type\"] == {error!r}"]
                else:
                    out += ["    assert result[\"status\"] == \"pass\", result[\"exception\"]"]
                    if case["returned"] and not UNSTABLE.search(case["returned"]) and "…(共" not in case["returned"]:
                        out.append(f"    assert result[\"returned\"] == {case['returned']!r}")
                    steps = [_step(op) for op in case["ops"] if op["kind"] in ("sql", "command")]
                    if steps and not case.get("opsHidden"):
                        out.append(f"    assert replay.recorded(result) == {_literal(steps)}")
            count += 1
    if count == 0:
        return ""
    return "\n".join(out) + "\n"


__all__ = ["run", "dangerous", "recorded", "build_test_file"]
