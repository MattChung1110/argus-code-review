"""自我檢查:每次檢測開始前,先確認檢查引擎真的在運作。

最危險的失敗方式是「工具壞了,看起來像問題變少了」。所以每次檢測都拿幾段內建的樣本跑一次:
已知有問題的樣本必須被抓到,已知安全的樣本不能被報。有任何一項不符,這次檢測的結果會被標示為不可靠,
品質門檻不會顯示「通過」。

這只能發現「某個檢查引擎整個失效」。某一條規則悄悄變弱要靠準確度題庫(benchmark.py)。
"""
from __future__ import annotations

AWS_KEY = "AKIA" + "ABCDEFGHIJKLMNOP"      # 拆開寫,這個檔案自己被檢測時才不會被當成外洩的金鑰

# (名稱, 檔名, 語言, 內容, 檢查引擎, 必須出現的規則前綴;空的表示不能有任何結果)
SAMPLES = [
    ("資料流:外部輸入組進 SQL", "probe_sql.py", "python",
     "from flask import request\n\ndef handler(conn):\n    name = request.args.get('name')\n"
     "    conn.execute(\"SELECT * FROM users WHERE name = '%s'\" % name)\n", "taint", ("TAINT-SQL",)),
    ("資料流:參數化查詢不能報", "probe_safe.py", "python",
     "from flask import request\n\ndef handler(conn):\n    name = request.args.get('name')\n"
     "    conn.execute('SELECT * FROM users WHERE name = ?', (name,))\n", "taint", ()),
    ("金鑰外洩:寫在檔案裡的金鑰", "probe_key.py", "python", f"AWS_ACCESS_KEY_ID = '{AWS_KEY}'\n", "secrets", ("SEC",)),  # argus: ignore[SEC001] 自我檢查故意放的假金鑰
    ("金鑰外洩:從環境變數讀取不能報", "probe_env.py", "python",
     "import os\nAWS_ACCESS_KEY_ID = os.environ['AWS_ACCESS_KEY_ID']\n", "secrets", ()),
    ("寫法規則:PHP 的 eval", "probe_eval.php", "php", "<?php\neval($_GET['code']);\n", "patterns", ("PX-EVAL",)),
    ("JavaScript 規則:eval", "probe_eval.js", "javascript", "function run(input) {\n  return eval(input);\n}\n",
     "javascript", ("JS001",)),
    ("設定檔:容器用 root 執行", "Dockerfile", "dockerfile", "FROM python:3.12\nUSER root\nCMD [\"python\", \"app.py\"]\n",
     "config", ("CFG-DOCKER",)),
]


def _run(engine: str, path: str, language: str, text: str) -> list[str]:
    """用指定的檢查引擎檢查一段文字,回傳規則代號。"""
    if engine == "taint":
        from codereview.dataflow import taint
        return [f.rule_id for f in taint.analyze_python(path, text, path.rsplit(".", 1)[0])[1]]
    if engine == "secrets":
        from codereview.analyzers.secrets import secret_findings
        return [f.rule_id for f in secret_findings(path, text)]
    if engine == "patterns":
        from codereview.analyzers.patterns import pattern_findings
        return [f.rule_id for f in pattern_findings(path, text, language)]
    if engine == "javascript":                       # 和寫法規則是兩個分析器,要分開驗:一個壞了不能被另一個蓋過去
        from codereview.analyzers.extra_checks import javascript_findings
        return [f.rule_id for f in javascript_findings(path, text)]
    if engine == "config":
        from codereview.analyzers.config_checks import config_findings, kind_of
        return [f.rule_id for f in config_findings(path, text, kind_of(path, language, text))]
    raise ValueError(engine)


def run(broken: set[str] | None = None) -> dict:
    """執行全部樣本。回傳 {"ok": 是否全部符合, "passed", "total", "items": [{name, engine, ok, detail}]}。

    broken:測試用,假裝這些檢查引擎壞了(回傳空的結果)。
    """
    items = []
    for name, path, language, text, engine, expected in SAMPLES:
        try:
            rules = [] if broken and engine in broken else _run(engine, path, language, text)
            error = ""
        except Exception as exc:  # noqa: BLE001 - 檢查引擎丟例外本身就是自我檢查要抓的事
            rules, error = [], f"{type(exc).__name__}: {exc}"
        if expected:
            ok = any(rule.startswith(expected) for rule in rules)
            detail = "抓到了" if ok else (f"檢查引擎出錯:{error}" if error else "應該抓到卻沒有抓到")
        else:
            ok = not rules and not error
            detail = "沒有誤報" if ok else (f"檢查引擎出錯:{error}" if error else f"不該報卻報了:{'、'.join(rules)}")
        items.append({"name": name, "engine": engine, "ok": ok, "detail": detail})
    passed = sum(1 for item in items if item["ok"])
    return {"ok": passed == len(items), "passed": passed, "total": len(items), "items": items}
