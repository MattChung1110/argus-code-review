"""Argus 自己的程式架構(設定 → 系統架構):讀 Argus 自己的原始碼,每個程式檔是一個節點,匯入是線。
依匯入關係分層(和檢測台的分層圖同一種排法),顏色是它屬於哪一個部分(介面後端、檢測流程、規則、資料流…)。
節點的說明是那個檔案開頭的說明文字的第一句,所以這張圖永遠和目前的程式一致,不用手動維護。

發布的版本不附原始碼,所以圖上不顯示檔案名稱與路徑:節點叫「部分名稱 + 編號」,說明裡的檔名也會拿掉。
打包時沒有 .py 原始檔可以讀,改讀打包前產生的 system_map.json(snapshot() 寫出,同樣沒有檔名)。"""
from __future__ import annotations

import ast
import json
import math
import re
from pathlib import Path

from codereview import modules

PACKAGE = Path(__file__).resolve().parents[1]

# 每個部分:顏色與名稱(圖例照這個順序)
GROUPS = [
    ("desktop", "#4FD8EB", "桌面介面的後端"),
    ("core", "#FFD23F", "檢測流程與共用"),
    ("analyzers", "#FF8A4C", "規則與外部工具"),
    ("dataflow", "#FF4FB6", "資料流"),
    ("dbschema", "#C79BFF", "資料庫結構"),
    ("ai", "#7CF29A", "AI"),
    ("trial", "#62C8FF", "實際執行(測試頁)"),
    ("trust", "#2EE59D", "可信度與基準"),
    ("findings", "#B67CFF", "比較、分數、門檻"),
    ("reports", "#A3AEBD", "報表與修改流程"),
    ("storage", "#8B95A7", "資料庫"),
    ("other", "#6E7580", "其他"),
]
_GROUP_KEYS = {key for key, _color, _text in GROUPS}
SNAPSHOT = Path(__file__).with_name("system_map.json")
# 說明文字裡看起來像檔名、路徑或模組名稱的字(backend.py、src/codereview/x、codereview.desktop.app)
_FILEISH = re.compile(r"[\w./\\-]*\w\.(?:py|qml|json|md)\b|\b(?:src|codereview)[./\\][\w./\\]+")


def _group(rel: str) -> str:
    parts = rel.split("/")
    if len(parts) == 1:
        return "core"
    head = parts[0]
    if head in ("checks", "knowledge", "graph", "parsing"):
        return "core"
    return head if head in _GROUP_KEYS else "other"


def _summary(tree: ast.Module) -> str:
    doc = ast.get_docstring(tree) or ""
    first = doc.strip().split("\n", 1)[0]
    # 先拿掉檔名再截斷:檔名剛好跨在截斷的位置時,半截的檔名比對不到,會留在說明裡
    text = re.sub(r"\s{2,}", " ", _FILEISH.sub("", first.split("。", 1)[0])).replace("()", "")
    return (text[:90] + ("。" if "。" in first else "")).strip(" ,、:")


def _source_files(package: Path) -> dict[str, Path]:
    """程式的每個 .py(相對路徑 → 路徑);快取資料夾與空的套件檔(只會讓圖多一堆沒有意義的點)不算。"""
    files: dict[str, Path] = {}
    for path in sorted(package.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        if path.name == "__init__.py" and len(path.read_text(encoding="utf-8", errors="replace").splitlines()) < 3:
            continue
        files[path.relative_to(package).as_posix()] = path
    return files


def _imported(tree: ast.AST, by_module: dict[str, str], rel: str) -> set[str]:
    """這個檔案匯入了程式裡的哪些檔案(相對路徑);匯入外部套件的不算。"""
    found: set[str] = set()
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
        found.update(t for t in (by_module.get(name) for name in names) if t and t != rel)
    return found


def _counts(order: list[str], layer: dict[str, int], imports: dict[str, set[str]]) -> tuple[dict[int, int], dict[str, int]]:
    """每一層有幾個檔案;每個檔案被幾個檔案匯入。"""
    per_layer: dict[int, int] = {}
    for rel in order:
        per_layer[layer[rel]] = per_layer.get(layer[rel], 0) + 1
    users: dict[str, int] = {}
    for targets in imports.values():
        for target in targets:
            users[target] = users.get(target, 0) + 1
    return per_layer, users


def _tip(title: str, summary: str, uses: int, used_by: int) -> str:
    """滑鼠指著一個程式單元時的說明:名稱、它在做什麼、用到幾個、被幾個用到。"""
    return title + ("\n" + summary if summary else "") + f"\n用到 {uses} 個、被 {used_by} 個程式單元用到"


def build(package: Path = PACKAGE) -> dict:
    """回傳 {nodes, edges([i, j]:i 匯入 j), layers, groups, total}。沒有原始碼(打包後)就讀快照。"""
    if not any(package.rglob("*.py")):
        try:
            return json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"nodes": [], "edges": [], "layers": 0, "total": 0, "groups": []}
    files = _source_files(package)
    by_module = {"codereview." + rel[:-3].replace("/", ".").removesuffix(".__init__"): rel for rel in files}
    imports: dict[str, set[str]] = {}
    summaries: dict[str, str] = {}
    for rel, path in files.items():
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue
        summaries[rel] = _summary(tree)
        imports[rel] = _imported(tree, by_module, rel)
    layer, row = modules.layered(sorted(files), imports, group=_group)
    order = sorted(files, key=lambda r: (layer[r], row[r]))
    index = {rel: i for i, rel in enumerate(order)}
    layers = (max(layer.values()) + 1) if layer else 0
    per_layer, users = _counts(order, layer, imports)
    tallest = max(per_layer.values(), default=1)
    golden = math.pi * (3 - math.sqrt(5))
    colors = {key: color for key, color, _text in GROUPS}
    names = {key: text for key, _color, text in GROUPS}
    numbers: dict[str, int] = {}
    nodes = []
    for i, rel in enumerate(order):
        group = _group(rel)
        numbers[group] = numbers.get(group, 0) + 1
        title = f"{names[group]} {numbers[group]}"            # 不顯示檔名:部分名稱 + 編號
        count = per_layer[layer[rel]]
        r = 1.3 * math.sqrt(count) / math.sqrt(tallest) * math.sqrt((row[rel] + 0.5) / count)
        angle = row[rel] * golden
        tip = _tip(title, summaries.get(rel, ""), len(imports.get(rel, ())), users.get(rel, 0))
        nodes.append({"path": f"n{i}", "key": f"n{i}", "name": title, "display": title, "group": group, "state": group,
                      "color": colors[group], "layer": layer[rel], "row": row[rel], "tip": tip,
                      "px": layer[rel] / (layers - 1) * 2 - 1 if layers > 1 else 0.0,
                      "py": r * math.cos(angle), "pz": r * math.sin(angle), "label": users.get(rel, 0) >= 8})
    edges = [[index[a], index[b]] for a in order for b in sorted(imports.get(a, ())) if b in index]
    groups = [{"key": key, "color": color, "text": text, "count": sum(1 for n in nodes if n["group"] == key)}
              for key, color, text in GROUPS]
    return {"nodes": nodes, "edges": edges, "layers": layers, "total": len(nodes),
            "groups": [g for g in groups if g["count"]]}


def snapshot(target: Path = SNAPSHOT) -> Path:
    """打包前呼叫:把現在的架構圖(已經沒有檔名)存起來,讓沒有原始碼的發布版也畫得出來。"""
    target.write_text(json.dumps(build(), ensure_ascii=False), encoding="utf-8")
    return target
