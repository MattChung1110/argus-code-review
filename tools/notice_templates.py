"""後端給畫面的通知(畫面下方的提示):從 backend.py 收集每一句的樣板。

f 字串裡的 {…} 換成 {},條件式(A if 條件 else B)兩邊各算一句。tools/i18n.py --check 與測試用它確認
每一句都有英文(src/codereview/desktop/notices_en.py;放在程式裡才會一起打包)。
"""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "src" / "codereview" / "desktop" / "backend.py"


def _templates(node: ast.AST) -> list[str]:
    """一個運算式可能組出的樣板(可能有好幾種:條件式、字串相加)。不是字串的部分當成 {}。"""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr):
        text = ""
        for part in node.values:
            text += part.value if isinstance(part, ast.Constant) else "{}"
        return [text]
    if isinstance(node, ast.IfExp):
        return _templates(node.body) + _templates(node.orelse)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return [a + b for a in _templates(node.left) for b in _templates(node.right)]
    if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Dict):      # {"a": "句子", "b": "句子"}[鍵]
        return [t for value in node.value.values for t in _templates(value)]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _HELPERS:
        return _HELPERS[node.func.attr]
    return ["{}"]


_HELPERS: dict[str, list[str]] = {}          # 回傳通知句子的小函式(例如 _knowledge_save_failed):名稱 → 樣板
_TEXT_ARG = {"_say": 0, "_maintain": 0, "_maintained": 2}       # 這些函式的第幾個參數是要給使用者看的句子


def collect(path: Path = BACKEND) -> list[str]:
    """backend.py 裡每一個通知的樣板(_say(…) 與 self._notice = …),去掉重複、照出現的順序。"""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    _HELPERS.clear()                                    # 每次都從這個檔案重新收集,不留上一次別的檔案的樣板
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name.endswith("_failed"):
            returns = [r.value for r in ast.walk(node) if isinstance(r, ast.Return) and r.value is not None]
            _HELPERS[node.name] = [t for r in returns for t in _templates(r)]
    found: list[str] = []
    # ast.walk 是廣度優先:照行號排好,才是「照出現的順序」
    for node in sorted(ast.walk(tree), key=lambda n: (getattr(n, "lineno", 0), getattr(n, "col_offset", 0))):
        value = None
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in _TEXT_ARG
                and len(node.args) > _TEXT_ARG[node.func.attr]):
            value = node.args[_TEXT_ARG[node.func.attr]]
        elif isinstance(node, ast.Assign) and any(isinstance(t, ast.Attribute) and t.attr == "_notice" for t in node.targets):
            value = node.value
        if value is None:
            continue
        for text in _templates(value):
            if text.strip("{} ") and text not in found:
                found.append(text)
    return found


if __name__ == "__main__":
    for line in collect():
        print(line)



def source_templates(root: Path = ROOT / "src" / "codereview") -> set[str]:
    """程式裡所有字串與 f 字串的樣板(f 字串的值寫成 {})。給 titles_en.py 的測試核對:英文表裡的每一個原句,
    都必須真的出現在程式裡(一個字都不能差,否則比對不到)。"""
    found: set[str] = set()
    for path in sorted(root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str)):
                found.update(_templates(node))
    return found
