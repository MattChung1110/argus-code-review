"""Jupyter notebook(.ipynb)的程式格(第 18 代第 3 輪)。

資料分析與機器學習的專案,很多程式只寫在 notebook 裡;原本整個檔案只被當成文字找金鑰。
這裡把程式格接成一段 Python(魔法指令 %、! 開頭的行換成空行),用語法樹找幾種危險的寫法:

  NB001  eval、exec 執行字串
  NB002  pickle、joblib、torch.load 讀進來的資料(來源不明的模型檔可以執行程式)
  NB003  os.system、subprocess 的 shell=True
  NB004  requests 關掉憑證驗證(verify=False)
  NB005  yaml.load 沒有指定安全的 Loader

報出來的行號是 notebook 檔案(JSON)裡那一行的行號,訊息寫明是第幾格第幾行。
"""
from __future__ import annotations

import ast
import json
import re

from codereview.ai.redact import mask_secrets
from codereview.models import Finding, Severity

RULES = {
    "NB001": ("notebook 裡用 eval 或 exec 執行字串", Severity.HIGH, "CWE-95",
              "字串的內容如果來自檔案、網路或使用者,等於讓別人在你的電腦上執行任意程式。",
              "需要解析資料時用 json、ast.literal_eval;不要把資料當成程式執行。"),
    "NB002": ("notebook 讀進可能不安全的序列化檔案", Severity.MEDIUM, "CWE-502",
              "pickle、joblib 與 torch.load(沒有 weights_only=True)讀檔時會執行檔案裡的程式;下載來的模型或資料檔可以藏惡意程式。",
              "只讀自己產生、來源可信的檔案;模型改用 safetensors,或 torch.load(..., weights_only=True)。"),
    "NB003": ("notebook 透過 shell 執行指令", Severity.MEDIUM, "CWE-78",
              "指令經過 shell,裡面的變數如果有空白或特殊字元,就會變成另一個指令。",
              "subprocess.run 傳參數陣列、不要 shell=True;不要用 os.system。"),
    "NB004": ("notebook 關掉憑證驗證", Severity.HIGH, "CWE-295",
              "verify=False 時連線可以被中間人攔截,下載的資料或送出的金鑰都可能被看到或換掉。",
              "保留預設的憑證驗證;公司內部的憑證請加進信任清單(REQUESTS_CA_BUNDLE)。"),
    "NB005": ("notebook 用 yaml.load 讀檔沒有指定安全的 Loader", Severity.MEDIUM, "CWE-502",
              "預設或 FullLoader、UnsafeLoader 可以依檔案內容建立任意物件。",
              "改用 yaml.safe_load,或 yaml.load(f, Loader=yaml.SafeLoader)。"),
}
_HELP = re.compile(r"\??[A-Za-z_][\w.]*\?{1,2}")
_UNSAFE_LOADS = {("pickle", "load"), ("pickle", "loads"), ("joblib", "load"), ("dill", "load"), ("dill", "loads"),
                 ("cloudpickle", "load"), ("pandas", "read_pickle"), ("pd", "read_pickle")}


def code_cells(text: str) -> tuple[str, list[tuple[int, int, int]]]:
    """把程式格接成一段 Python。回傳 (程式, 每一行的 (第幾格, 格子裡第幾行, notebook 檔案的行號))。
    魔法指令(%、%%、!)與 IPython 的 ? 說明換成空行,語法樹才解析得了。讀不懂的 notebook 回傳空的。"""
    try:
        data = json.loads(text)
    except ValueError:
        return "", []
    cells = data.get("cells") if isinstance(data, dict) else None
    if not isinstance(cells, list):
        return "", []
    raw_lines = text.splitlines()
    lines, where, cursor, number = [], [], 0, 0
    for cell in cells:
        if not isinstance(cell, dict) or cell.get("cell_type") != "code":
            continue
        number += 1
        source = cell.get("source", "")
        rows = "".join(source).splitlines() if isinstance(source, list) else str(source).splitlines()
        for index, row in enumerate(rows, 1):
            cursor = _json_line(raw_lines, row, cursor)
            stripped = row.lstrip()
            # IPython 的說明只有「名稱?」「名稱??」整行;多行字串裡以 ? 結尾的句子不能被換掉(會把字串弄壞)
            magic = stripped.startswith(("%", "!")) or bool(_HELP.fullmatch(stripped))
            lines.append("" if magic else row)
            where.append((number, index, cursor + 1))
        lines.append("")                       # 格子之間空一行:上一格沒寫完的語法不會接到下一格
        where.append((number, len(rows) + 1, cursor + 1))
    return "\n".join(lines), where


def _json_line(raw_lines: list[str], row: str, start: int) -> int:
    """程式格的這一行在 notebook 檔案(JSON)的第幾行(從 0 算);找不到就留在原本的位置。"""
    needle = json.dumps(row.rstrip("\n"), ensure_ascii=False)[1:-1][:80]
    if not needle.strip():
        return start
    for offset in range(start, min(len(raw_lines), start + 400)):
        if needle in raw_lines[offset]:
            return offset
    return start


def _dotted(node: ast.AST) -> tuple[str, str]:
    """pickle.load → ("pickle", "load");eval → ("", "eval")。"""
    if isinstance(node, ast.Attribute):
        base = node.value
        owner = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
        return owner, node.attr
    if isinstance(node, ast.Name):
        return "", node.id
    return "", ""


def _keyword(call: ast.Call, name: str):
    return next((k.value for k in call.keywords if k.arg == name), None)


def _is_const(node, value) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def _rule_of(call: ast.Call) -> str:
    owner, name = _dotted(call.func)
    if not owner and name in ("eval", "exec") and call.args and not isinstance(call.args[0], ast.Constant):
        return "NB001"
    if (owner, name) in _UNSAFE_LOADS:
        return "NB002"
    if owner == "torch" and name == "load" and not _is_const(_keyword(call, "weights_only"), True):
        return "NB002"
    if (owner, name) == ("os", "system") or owner == "subprocess" and _is_const(_keyword(call, "shell"), True):
        return "NB003"
    if owner in ("requests", "session", "s", "httpx") and _is_const(_keyword(call, "verify"), False):
        return "NB004"
    if (owner, name) == ("yaml", "load"):
        loader = _keyword(call, "Loader") or (call.args[1] if len(call.args) > 1 else None)
        safe = loader is not None and _dotted(loader)[1] in ("SafeLoader", "CSafeLoader", "BaseLoader")
        return "" if safe else "NB005"
    return ""


def findings(path: str, text: str) -> list[Finding]:
    code, where = code_cells(text)
    if not code.strip():
        return []
    try:
        tree = ast.parse(code)
    except SyntaxError:
        return _by_cell(path, code, where)
    return _from_tree(path, tree, code.splitlines(), where)


def _by_cell(path: str, code: str, where: list) -> list[Finding]:
    """整段解析不了(某一格有語法錯誤):一格一格解析,其他格照樣檢查。"""
    lines, out = code.splitlines(), []
    start = 0
    for end in [i for i, line in enumerate(lines) if line == "" and (i + 1 == len(lines) or where[i][0] != where[i + 1][0])] + [len(lines)]:
        chunk = "\n".join(lines[start:end])
        try:
            tree = ast.parse(chunk)
        except SyntaxError:
            start = end + 1
            continue
        for node in ast.walk(tree):
            if hasattr(node, "lineno"):
                node.lineno += start                                   # 換回整段的行號
        out += _from_tree(path, tree, lines, where)
        start = end + 1
    return out


def _from_tree(path: str, tree: ast.AST, lines: list[str], where: list) -> list[Finding]:
    out, seen = [], set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        rule = _rule_of(node)
        if not rule or (rule, node.lineno) in seen or node.lineno > len(where):
            continue
        seen.add((rule, node.lineno))
        cell, row, json_line = where[node.lineno - 1]
        title, severity, cwe, risk, suggestion = RULES[rule]
        out.append(Finding(rule_id=rule, source="notebook", category="security", severity=severity, title=title,
                           message=f"第 {cell} 個程式格的第 {row} 行。", risk=risk, suggestion=suggestion, cwe=cwe,
                           file_path=path, line_start=json_line, line_end=json_line,
                           snippet=mask_secrets(lines[node.lineno - 1].strip()[:300])))
    return out
