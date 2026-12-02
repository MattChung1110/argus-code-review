"""資料量變大才會出事的寫法(規則式,不執行程式)。

起因:Argus 自己開一個 5,945 個檔案的專案時卡死,原因有三種,小專案時都看不出來:
1. 迴圈裡對每一個項目都把另一份很大的清單掃一遍(5,000 個函式 × 33,000 個問題);
2. 畫面用 Repeater 一次把沒有上限的資料全部建立出來;
3. Canvas 和整張可以捲動的內容一樣大(28,000 像素高,一張圖上百 MB)。

壓力測試(trust/stress.py)要真的執行函式才量得到,而且畫面的程式(QML)它執行不了;這裡用看寫法的方式補上。
看寫法只能「推測」會慢,所以問題都標成需要人確認。

Python:
  SCL001 迴圈裡在清單裡查找(in、index、count、remove):每一圈都把清單掃一遍,資料量平方成長
  SCL002 迴圈裡呼叫一個會把整份資料掃一遍的函式,而且每一圈傳進去的都是同一份資料
  SCL003 迴圈裡用 x = x + [...] 接清單:每一圈都複製整份清單
QML:
  SCL010 Repeater 的資料直接來自後端、沒有設上限:資料多時一次建立成千上萬個項目,畫面停住
  SCL011 Canvas 和整張可以捲動的內容一樣大:內容很大時,一張圖就吃掉大量記憶體、畫很久
"""
from __future__ import annotations

import ast
import re

from codereview.models import Finding, Severity

LOOPS = (ast.For, ast.AsyncFor, ast.While, ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)
LIST_FACTORIES = ("list", "sorted")
# 名稱看起來是「會跟著專案或使用者變多」的資料;排除名單、設定這類固定的小清單不報
_BIG_NAME = re.compile(r"(^|_)(rows?|findings|issues|items|records|files|data|entries|results|nodes|edges|functions|"
                       r"symbols|lines|history|events|logs|users|orders|products|documents|messages|(?!allow)all\w*)$", re.I)   # allowed_hosts 不算


def _finding(rule: str, severity: Severity, title: str, message: str, suggestion: str, path: str, line: int,
             end: int, snippet: str, symbol: str = "") -> Finding:
    return Finding(rule_id=rule, source="scale", category="performance", severity=severity, title=title,
                   message=message + "(依寫法推測,請確認這份資料實際上會不會很大。)",
                   risk="資料少的時候看不出來;資料一多(檔案、使用者、訂單變多),時間或記憶體會比資料量長得快很多,"
                        "程式卡住、畫面沒有回應,甚至被系統關掉。",
                   suggestion=suggestion, file_path=path, line_start=line, line_end=end, snippet=snippet[:200],
                   symbol=symbol)


# ---------------------------------------------------------------- Python
def _own_nodes(function: ast.AST):
    """函式自己的節點,不走進裡面定義的函式、lambda 與類別。"""
    pending = list(ast.iter_child_nodes(function))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            pending += ast.iter_child_nodes(node)


def _list_names(function: ast.AST) -> set[str]:
    """函式裡被指派成清單的變數(清單、list()、sorted()、清單推導式)。之後被改成別的型別的不算。"""
    lists, others = set(), set()
    for node in _own_nodes(function):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            if value is None:
                continue
            is_list = isinstance(value, (ast.List, ast.ListComp)) or (
                isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id in LIST_FACTORIES)
            for target in targets:
                if isinstance(target, ast.Name):
                    (lists if is_list else others).add(target.id)
        elif isinstance(node, ast.arg) and node.annotation is not None:
            text = ast.unparse(node.annotation)
            if re.match(r"(list|List|Sequence)\b", text):
                lists.add(node.arg)
    return lists - others


def _inside_loop(parents: dict, node: ast.AST, stop: ast.AST) -> ast.AST | None:
    """node 是不是每一圈都會執行。for 的 iter、推導式第一個 for 的 iter 只在開始時算一次,不算在迴圈裡。"""
    child, current = node, parents.get(node)
    while current is not None and current is not stop:
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            return None                                 # 迴圈裡定義的函式或 lambda:要等被呼叫才執行,不是每一圈都跑
        if isinstance(current, LOOPS) and not _runs_once(current, child):
            return current
        if isinstance(current, ast.comprehension) and current.iter is child:
            loop = parents.get(current)
            if loop is not None and getattr(loop, "generators", [None])[0] is current:
                child, current = loop, parents.get(loop)     # 第一個 for 的 iter:跳過這個推導式
                continue
        child, current = current, parents.get(current)
    return None


def _runs_once(loop: ast.AST, child: ast.AST) -> bool:
    if isinstance(loop, (ast.For, ast.AsyncFor)):
        return child is loop.iter
    return False


def _loop_targets(loop: ast.AST) -> set[str]:
    names = set()
    targets = [loop.target] if isinstance(loop, (ast.For, ast.AsyncFor)) else \
        [g.target for g in getattr(loop, "generators", [])]
    for target in targets:
        names |= {n.id for n in ast.walk(target) if isinstance(n, ast.Name)}
    return names


def _big_loop(loop: ast.AST, function: ast.AST) -> bool:
    """這個迴圈走的資料會不會很大:走的是函式的參數(由呼叫的人決定多大),或名稱像是會變多的資料。
    走固定的小清單(常數、幾個設定)的不算,避免把「去掉重複」這類小地方都報出來。"""
    params = {a.arg for a in function.args.posonlyargs + function.args.args + function.args.kwonlyargs}
    iters = [loop.iter] if isinstance(loop, (ast.For, ast.AsyncFor)) else [g.iter for g in getattr(loop, "generators", [])]
    for it in iters:
        base = it.func.value if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) else it
        if isinstance(base, ast.Call) and isinstance(base.func, ast.Name) and base.func.id in ("enumerate", "sorted", "reversed") \
                and base.args:
            base = base.args[0]
        name = base.id if isinstance(base, ast.Name) else base.attr if isinstance(base, ast.Attribute) else ""
        if name in params or _BIG_NAME.search(name.lstrip("_")):
            return True
    return False


def _scans_parameter(function: ast.FunctionDef | ast.AsyncFunctionDef) -> set[int]:
    """這個函式會把哪幾個參數整個掃一遍(for x in 參數、推導式走過參數)。回傳參數的位置。"""
    params = [a.arg for a in function.args.posonlyargs + function.args.args]
    scanned = set()
    for node in ast.walk(function):
        iters = [node.iter] if isinstance(node, (ast.For, ast.AsyncFor)) else \
            [g.iter for g in getattr(node, "generators", [])] if isinstance(node, LOOPS) else []
        for it in iters:
            if isinstance(it, ast.Name) and it.id in params:
                scanned.add(params.index(it.id))
    return scanned


def python_findings(path: str, text: str, module: str) -> list[Finding]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    parents = {child: parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    scanners = {node.name: _scans_parameter(node) for node in tree.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    scanners = {name: positions for name, positions in scanners.items() if positions}
    findings: list[Finding] = []
    seen: set[tuple[str, int]] = set()

    def add(finding: Finding) -> None:
        key = (finding.rule_id, finding.line_start)
        if key not in seen:
            seen.add(key)
            findings.append(finding)

    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for function in functions:
        where = _Where(path, lines, parents, function, f"{module}.{function.name}")
        lists = _list_names(function)
        for node in _own_nodes(function):              # 巢狀函式自己會被當成一個函式檢查(symbol 才對)
            for found in (_lookup_in_loop(where, node, lists), _rescan_in_loop(where, node, scanners),
                          _concat_in_loop(where, node)):
                if found is not None:
                    add(found)
    return findings


class _Where:
    """正在檢查的函式與它所在的檔案。"""

    def __init__(self, path: str, lines: list[str], parents: dict, function: ast.AST, symbol: str):
        self.path, self.lines, self.parents, self.function, self.symbol = path, lines, parents, function, symbol

    def loop_of(self, node: ast.AST):
        return _inside_loop(self.parents, node, self.function)

    def finding(self, rule: str, severity: Severity, title: str, message: str, suggestion: str, line: int) -> Finding:
        snippet = self.lines[line - 1].strip() if line <= len(self.lines) else ""
        return _finding(rule, severity, title, message, suggestion, self.path, line, line, snippet, self.symbol)


def _searched_list(node: ast.AST, lists: set[str]) -> str | None:
    """x in 清單 / 清單.index() / .count() / .remove() 查的是哪一份清單。"""
    if isinstance(node, ast.Compare) and any(isinstance(op, (ast.In, ast.NotIn)) for op in node.ops):
        right = node.comparators[[isinstance(op, (ast.In, ast.NotIn)) for op in node.ops].index(True)]
        return right.id if isinstance(right, ast.Name) and right.id in lists else None
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and node.func.attr in ("index", "count", "remove") and isinstance(node.func.value, ast.Name) \
            and node.func.value.id in lists:
        return node.func.value.id
    return None


def _lookup_in_loop(where: _Where, node: ast.AST, lists: set[str]) -> Finding | None:
    """SCL001:迴圈裡 x in 清單 / 清單.index() / .count() / .remove()。"""
    target = _searched_list(node, lists)
    if not target:
        return None
    loop = where.loop_of(node)
    if loop is None or target in _loop_targets(loop) or not _big_loop(loop, where.function):
        return None
    name = where.function.name
    return where.finding("SCL001", Severity.LOW, f"迴圈裡在清單 {target} 裡查找",
                         f"{name} 在迴圈裡用 in、index、count 或 remove 查清單 {target}:每一圈都把整份清單掃一遍,"
                         "清單和迴圈都變大時,時間大約是平方成長。",
                         f"查找之前把 {target} 轉成 set(只要查有沒有)或 dict(要查位置或對應的值),或在迴圈外先建好索引。",
                         node.lineno)


def _rescan_in_loop(where: _Where, node: ast.AST, scanners: dict[str, set[int]]) -> Finding | None:
    """SCL002:迴圈裡呼叫會掃過整份資料的函式,每一圈傳同一份資料。"""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in scanners):
        return None
    loop = where.loop_of(node)
    if loop is None:
        return None
    looped = _loop_targets(loop)
    for position in scanners[node.func.id]:
        arg = node.args[position] if position < len(node.args) else None
        if arg is None or not isinstance(arg, (ast.Name, ast.Attribute)):
            continue
        used = {n.id for n in ast.walk(arg) if isinstance(n, ast.Name)}
        name = arg.id if isinstance(arg, ast.Name) else arg.attr
        if used & looped or not _BIG_NAME.search(name.lstrip("_")):
            continue
        callee, data = node.func.id, ast.unparse(arg)
        return where.finding("SCL002", Severity.MEDIUM, f"迴圈裡每一圈都呼叫 {callee} 掃一遍 {data}",
                             f"{where.function.name} 在迴圈裡呼叫 {callee}({data} …),而 {callee} 會把這個參數整個走過一遍。"
                             "迴圈有 N 圈、資料有 M 筆時要做 N × M 次:例如 5,000 個函式 × 33,000 個問題,畫面就會停將近一分鐘。",
                             f"在迴圈外先把 {data} 依查找的鍵分組(例如 dict 依檔案分好),迴圈裡只查需要的那一組。",
                             node.lineno)
    return None


def _concat_in_loop(where: _Where, node: ast.AST) -> Finding | None:
    """SCL003:迴圈裡 x = x + [...]。"""
    if not (isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.BinOp) and isinstance(node.value.op, ast.Add)
            and isinstance(node.value.left, ast.Name) and node.value.left.id == node.targets[0].id
            and isinstance(node.value.right, (ast.List, ast.ListComp))):
        return None
    if where.loop_of(node) is None:
        return None
    name = node.targets[0].id
    return where.finding("SCL003", Severity.LOW, f"迴圈裡用 {name} = {name} + [...] 接清單",
                         f"{where.function.name} 每一圈都建立一份新的清單、把舊的整份複製過去,資料一多時間就平方成長。",
                         "改用 append() 或 extend(),在原本的清單後面加。", node.lineno)


# ---------------------------------------------------------------- QML
_BLOCK = re.compile(r"^(\s*)(Repeater3D|Repeater|Canvas|Flickable|ListView|GridView|TableView)\s*\{")


def _blocks(lines: list[str]):
    """QML 的元件區塊:(種類, 開始行, 結束行, 縮排, 外層的種類)。用大括號配對,不是完整的 QML 解析器。"""
    stack: list[tuple[str, int, int]] = []           # (種類, 開始行, 開始時的大括號深度)
    depth = 0
    out = []
    for number, line in enumerate(lines, 1):
        code = line.split("//", 1)[0]
        match = _BLOCK.match(code)
        if match:
            stack.append((match.group(2), number, depth))
        depth += code.count("{") - code.count("}")
        while stack and depth <= stack[-1][2]:
            kind, start, _ = stack.pop()
            out.append((kind, start, number, [k for k, _s, _d in stack]))
    return out


def _in_flickable_content(outer: list[str]) -> bool:
    """Canvas 是 Flickable 的內容(會跟著整張可以捲動的內容一樣大)。ListView、GridView、TableView 裡面的是一列一列的
    delegate(或 header),parent 是單一列;Component、Repeater 裡的也是單一項目:都不算。"""
    if "Flickable" not in outer:
        return False
    inner = outer[len(outer) - 1 - outer[::-1].index("Flickable") + 1:]
    return not any(k in ("ListView", "GridView", "TableView", "Component", "Repeater") for k in inner)


def qml_findings(path: str, text: str) -> list[Finding]:
    lines = text.splitlines()
    findings: list[Finding] = []
    for kind, start, end, outer in _blocks(lines):
        body = lines[start - 1:end]
        if kind in ("Repeater", "Repeater3D"):
            for offset, line in enumerate(body[1:6], 1):       # model 通常寫在最前面幾行
                match = re.match(r"\s*model:\s*(.+)$", line.split("//", 1)[0])
                if not match:
                    continue
                model = match.group(1).strip()
                limited = re.search(r"\.slice\(|Math\.min\(|\b(limit|max|top|first|count)\w*\b|\[\s*[{\"']|^\d+$|\.length\s*$", model,
                                    re.I)
                # 只報名稱看起來會跟著專案變多的資料(問題、檔案、節點…);設定、說明這類固定的小清單不報
                last = (re.findall(r"\.(\w+)", model.split("?")[-1]) or [""])[-1]
                if re.search(r"\b[A-Z]\w*\.\w+", model) and not limited and _BIG_NAME.search(last):
                    number = start + offset
                    findings.append(_finding(
                        "SCL010", Severity.LOW, f"{kind} 一次建立 {model} 的全部項目",
                        f"{kind} 的資料直接來自 {model},沒有設上限。Repeater 不像 ListView 只建立看得到的項目,"
                        "資料有幾千筆時會一次建立幾千個項目,這段時間畫面完全停住。",
                        "看得到才建立:改用 ListView/GridView(只建立畫面上看得到的);或在後端與 .slice() 設上限;"
                        "或分批建立(每一格畫面建立幾十個),建立期間顯示載入的轉圈。",
                        path, number, number, lines[number - 1].strip()))
                break
        elif kind == "Canvas" and _in_flickable_content(outer):
            head = "\n".join(body[:12])
            whole = re.search(r"anchors\.fill:\s*parent|width:\s*\w+\.(contentWidth|width)\b|height:\s*\w+\.(contentHeight|height)\b", head)
            windowed = re.search(r"contentX|contentY|canvasWindow|tileSize", head)
            if whole and not windowed:
                findings.append(_finding(
                    "SCL011", Severity.MEDIUM, "Canvas 和整張可以捲動的內容一樣大",
                    "這個 Canvas 放在可以捲動的區域裡,大小跟著整張內容。內容很大時(例如幾百個項目排成幾萬像素高),"
                    "Canvas 要配置一張同樣大的圖,吃掉上百 MB 記憶體、每次重畫都要好幾秒。",
                    "只畫看得到的範圍:Canvas 的位置與大小跟著 contentX、contentY 與可視範圍,畫之前用 translate 移到對應的位置,"
                    "捲動或縮放時再重畫。",
                    path, start, end, lines[start - 1].strip()))
    return findings
