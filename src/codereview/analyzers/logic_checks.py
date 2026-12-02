"""幾種看語法結構就能確定「這樣寫會出錯」的邏輯問題(Python)。

這些不是資安問題,也不是風格問題:是程式照著寫的去跑就會錯。只收「看得出來一定有問題」或「很可能有問題」的寫法,
不做需要猜測意圖的判斷。

  LGC001  range(len(x) + 1) 再拿來當 x 的索引:最後一圈會超出範圍。
  LGC002  同一個變數的兩個條件互相矛盾(n > 10 and n < 5):永遠不成立。
  LGC003  除以 len(x),而這個函式裡沒有任何地方檢查 x 是不是空的:空的時候會除以零。
  LGC004  邊走訪一個清單邊增刪它:會漏掉元素,或丟出例外。
  LGC005  用 == 比較帶小數的計算結果:浮點數有誤差,相等幾乎不會成立。
  LGC006  呼叫 async 函式卻沒有 await:拿到的不是結果,是一個還沒執行的工作。
  LGC007  用 time.time() 相減來量經過的時間:系統時間被調整(校時、手動改)時會算出負的或很大的值。
"""
from __future__ import annotations

import ast

from codereview.models import Finding, Severity


def _finding(rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str, path: str,
             node: ast.AST, lines: list[str], symbol: str) -> Finding:
    end = getattr(node, "end_lineno", node.lineno) or node.lineno
    return Finding(rule_id=rule, source="logic", category="bug", severity=severity, title=title, message=message,
                   risk=risk, suggestion=suggestion, file_path=path, line_start=node.lineno, line_end=end,
                   symbol=symbol, snippet="\n".join(lines[node.lineno - 1:end])[:400])


def _number(node: ast.AST):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant) \
            and isinstance(node.operand.value, (int, float)):
        return -node.operand.value
    return None


def _bound(compare: ast.Compare):
    """把「名稱 比較 數字」整理成 (名稱, 下限, 上限, 含不含等號)。認不出來回傳 None。"""
    if len(compare.ops) != 1:
        return None
    left, op, right = compare.left, compare.ops[0], compare.comparators[0]
    name, value, flipped = None, None, False
    if isinstance(left, ast.Name) and _number(right) is not None:
        name, value = left.id, _number(right)
    elif isinstance(right, ast.Name) and _number(left) is not None:
        name, value, flipped = right.id, _number(left), True
    if name is None:
        return None
    kind = type(op)
    if flipped:
        kind = {ast.Lt: ast.Gt, ast.Gt: ast.Lt, ast.LtE: ast.GtE, ast.GtE: ast.LtE}.get(kind, kind)
    if kind in (ast.Gt, ast.GtE):
        return name, (value, kind is ast.GtE), None
    if kind in (ast.Lt, ast.LtE):
        return name, None, (value, kind is ast.LtE)
    return None


def own_nodes(fn: ast.AST):  # 和 deep_checks.own_nodes 相同;兩個檔案互不匯入
    """fn 自己的節點:不走進裡面巢狀的 def(那些會各自被檢查一次,走進去就重複回報了)。

    lambda 要走進去:它沒有自己的一輪,不走進去的話裡面的問題就沒有人檢查。
    """
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        node = stack.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            stack.extend(ast.iter_child_nodes(node))


def _is_wall_clock(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and not node.args and isinstance(node.func, ast.Attribute) \
        and node.func.attr == "time" and isinstance(node.func.value, ast.Name) and node.func.value.id == "time"


def clock_findings(path: str, tree: ast.AST, lines: list[str], module: str) -> list[Finding]:
    """LGC007:同一個函式裡,time.time() 存起來,之後再拿 time.time() 減它。"""
    findings: list[Finding] = []
    if "time.time" not in "\n".join(lines):
        return findings                    # 第 31 代:沒有用到 time 的檔案(大多數)不必把每個函式走兩次
    functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for fn in functions:
        started = {target.id for node in own_nodes(fn) if isinstance(node, ast.Assign) and _is_wall_clock(node.value)
                   for target in node.targets if isinstance(target, ast.Name)}
        for node in own_nodes(fn):
            if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Sub)):
                continue
            clocks = [side for side in (node.left, node.right)
                      if _is_wall_clock(side) or (isinstance(side, ast.Name) and side.id in started)]
            if len(clocks) == 2:
                findings.append(_finding(
                    "LGC007", Severity.LOW, "用牆上的時鐘量經過的時間",
                    "這裡用兩次 time.time() 的差當成經過的時間。time.time() 是系統時間,會被校時或手動調整。",
                    "系統時間往回調時會算出負的時間,往前調時會算出很大的值:逾時判斷、重試的間隔、效能數字都會錯。",
                    "量時間長度改用 time.monotonic() 或 time.perf_counter()。", path, node, lines, f"{module}.{fn.name}"))
    return findings


class _File:
    """檢查一個檔案時共用的東西:位置資訊、找到的問題、每個節點的上一層。"""

    def __init__(self, path: str, lines: list[str], module: str, tree: ast.AST):
        self.path, self.lines, self.module, self.tree = path, lines, module, tree
        self.findings: list[Finding] = []
        self.parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent

    def enclosing(self, node: ast.AST):
        """node 所在的函式;不在任何函式裡回傳 None。"""
        while node in self.parents:
            node = self.parents[node]
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                return node
        return None

    def where(self, node: ast.AST) -> str:
        fn = self.enclosing(node)
        return f"{self.module}.{fn.name}" if fn is not None else self.module

    def report(self, rule: str, severity: Severity, title: str, message: str, risk: str, suggestion: str,
               node: ast.AST, symbol: str) -> None:
        self.findings.append(_finding(rule, severity, title, message, risk, suggestion, self.path, node, self.lines, symbol))


_LIST_CHANGES = ("remove", "pop", "append", "insert", "clear", "extend")


def _changes_list(statement: ast.stmt, name: str) -> bool:
    """這一行是不是在增刪名稱為 name 的清單:name.remove(...) 這類呼叫,或 del name[...]。"""
    if isinstance(statement, ast.Expr) and isinstance(statement.value, ast.Call):
        func = statement.value.func
        return isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == name \
            and func.attr in _LIST_CHANGES
    return isinstance(statement, ast.Delete) and any(
        isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name) and target.value.id == name
        for target in statement.targets)


def _blocks_run_while_looping(loop: ast.AST):
    """迴圈還在走訪的時候會執行到的每一段敘述。

    迴圈自己的 else 不算:它在走完之後才執行。迴圈裡定義的函式與 lambda 也不算:它們之後才被呼叫。
    迴圈裡的 if、while、try 的 else 仍然算。回傳 (這段敘述, 是不是在另一層迴圈裡):
    另一層迴圈裡的 break 只結束那一層,外面這個迴圈還在走訪。
    """
    pending = [(loop, False)]
    while pending:
        holder, nested = pending.pop(0)
        inner_loop = holder is not loop and isinstance(holder, (ast.For, ast.AsyncFor, ast.While))
        for field_name in ("body", "orelse", "finalbody"):          # try 的 finally 每一圈也會執行
            block = getattr(holder, field_name, None)
            if isinstance(block, list) and not (holder is loop and field_name == "orelse"):
                # 內層迴圈自己的 body 裡的 break 只結束內層;它的 else 在內層走完後才執行,照外面的算
                yield block, nested or (inner_loop and field_name == "body")
        after = set(map(id, loop.orelse)) if holder is loop else set()
        in_body = set(map(id, holder.body)) if inner_loop else set()
        pending += [(child, nested or id(child) in in_body) for child in ast.iter_child_nodes(holder) if id(child) not in after
                    and not isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef))]


def _changed_while_iterating(scan: _File, node: ast.AST) -> None:
    """LGC004:迴圈正在走訪一個清單,迴圈裡又增刪了它(增刪之後馬上 break 或 return 的不算)。"""
    if not (isinstance(node, (ast.For, ast.AsyncFor)) and isinstance(node.iter, ast.Name)):
        return
    name = node.iter.id
    for block, nested in _blocks_run_while_looping(node):
        stops = (ast.Return,) if nested else (ast.Break, ast.Return)   # 內層的 break 停不了外層的走訪
        for position, statement in enumerate(block):
            following = block[position + 1] if position + 1 < len(block) else None
            if _changes_list(statement, name) and not isinstance(following, stops):
                scan.report(
                    "LGC004", Severity.HIGH, f"邊走訪 {name} 邊修改它",
                    f"迴圈正在走訪 {name},第 {statement.lineno} 行又增刪了它的元素。",
                    "刪除時後面的元素會往前補,下一個元素被跳過;新增時迴圈可能跑不完。",
                    f"走訪複本(for item in list({name}):),或改成建立新的清單。", statement, scan.where(statement))


def _has_float(node: ast.AST) -> bool:
    return isinstance(node, ast.BinOp) and any(isinstance(sub, ast.Constant) and isinstance(sub.value, float)
                                               for sub in ast.walk(node))


def _float_equality(scan: _File, node: ast.AST) -> None:
    """LGC005:用 == 或 != 比較帶小數的計算結果。"""
    if not (isinstance(node, ast.Compare) and len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq))):
        return
    if _has_float(node.left) or _has_float(node.comparators[0]):
        scan.report(
            "LGC005", Severity.MEDIUM, "用 == 比較帶小數的計算結果",
            "浮點數的計算有誤差(0.1 + 0.2 不等於 0.3),兩邊看起來一樣的數,比起來可能不相等。",
            "金額、比例這類判斷會時對時錯。", "金額改用 Decimal 或整數(分);其他情況用 math.isclose()。",
            node, scan.where(node))


_USED_AS_VALUE = (ast.Expr, ast.BinOp, ast.Compare, ast.BoolOp, ast.Subscript, ast.UnaryOp, ast.Attribute)
_HANDED_ON = (ast.Await, ast.Call, ast.Return, ast.List, ast.Tuple, ast.Starred, ast.keyword, ast.Yield)
_COMPUTED_WITH = (ast.BinOp, ast.Compare, ast.Subscript, ast.AugAssign, ast.Attribute)


def _called_name(node: ast.Call) -> str:
    """呼叫的是 名稱() 或 self.名稱() 時回傳那個名稱,其他寫法回傳空字串。"""
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) and func.value.id == "self":
        return func.attr
    return ""


def _result_misused(scan: _File, node: ast.Call) -> bool:
    """沒有 await 的呼叫結果是不是被當成值來用(而不是交給別人去 await)。"""
    parent = scan.parents.get(node)
    bad = isinstance(parent, _USED_AS_VALUE) or (isinstance(parent, (ast.If, ast.While)) and parent.test is node)
    if isinstance(parent, ast.Assign) and len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name):
        variable, fn = parent.targets[0].id, scan.enclosing(node)
        uses = [n for n in ast.walk(fn if fn is not None else scan.tree)
                if isinstance(n, ast.Name) and n.id == variable and isinstance(n.ctx, ast.Load)]
        handed_on = any(isinstance(scan.parents.get(u), _HANDED_ON) for u in uses)
        computed = any(isinstance(scan.parents.get(u), _COMPUTED_WITH) for u in uses)
        bad = computed and not handed_on
    return bad


def _missing_await(scan: _File, node: ast.AST, asyncs: set[str]) -> None:
    """LGC006:呼叫 async 函式卻沒有 await,又把結果當成值來用。"""
    if not (isinstance(node, ast.Call) and asyncs):
        return
    called = _called_name(node)
    if called in asyncs and _result_misused(scan, node):
        scan.report(
            "LGC006", Severity.HIGH, f"呼叫 async 函式 {called}() 沒有 await",
            f"{called} 是 async 函式,沒有 await 的話拿到的是一個還沒執行的工作,不是它的結果。",
            "後面拿這個值去計算或判斷會出錯,函式裡的動作也不會執行。", f"改成 await {called}(...)。",
            node, scan.where(node))


def _checked_names(fn: ast.AST) -> set[str]:
    """這個函式裡有檢查過的名稱:出現在 if、while、assert 的條件裡,或包在會接住除以零的 try 裡。"""
    guarded: set[str] = set()
    for node in own_nodes(fn):
        test = getattr(node, "test", None) if isinstance(node, (ast.If, ast.While, ast.IfExp, ast.Assert)) else None
        for part in ast.walk(test) if test is not None else ():
            if isinstance(part, ast.Name):
                guarded.add(part.id)
        if isinstance(node, ast.Try):
            for handler in node.handlers:
                caught = ast.unparse(handler.type) if handler.type is not None else "ZeroDivisionError"
                if "ZeroDivision" in caught or "Arithmetic" in caught or caught in ("Exception", "BaseException"):
                    guarded.update(n.id for n in ast.walk(node) if isinstance(n, ast.Name))
    return guarded


def _len_of_name(node: ast.AST) -> str:
    """node 是 len(名稱) 時回傳那個名稱,不是就回傳空字串。"""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "len" and node.args \
            and isinstance(node.args[0], ast.Name):
        return node.args[0].id
    return ""


def _index_past_the_end(scan: _File, node: ast.AST, symbol: str) -> None:
    """LGC001:for i in range(len(x) + 1) 而且迴圈裡用了 x[i]。"""
    if not (isinstance(node, ast.For) and isinstance(node.target, ast.Name) and isinstance(node.iter, ast.Call)
            and isinstance(node.iter.func, ast.Name) and node.iter.func.id == "range" and node.iter.args):
        return
    stop = node.iter.args[-1] if len(node.iter.args) <= 2 else node.iter.args[1]
    if not (isinstance(stop, ast.BinOp) and isinstance(stop.op, ast.Add) and _number(stop.right) is not None
            and _number(stop.right) >= 1 and _len_of_name(stop.left)):
        return
    sequence, index = _len_of_name(stop.left), node.target.id
    used = any(isinstance(n, ast.Subscript) and isinstance(n.value, ast.Name) and n.value.id == sequence
               and isinstance(n.slice, ast.Name) and n.slice.id == index for n in ast.walk(node))
    if used:
        scan.report(
            "LGC001", Severity.HIGH, f"索引會超出範圍:range(len({sequence}) + {_number(stop.right)})",
            f"迴圈的 {index} 會跑到 len({sequence}),而 {sequence}[{index}] 最大只能到 len({sequence}) - 1。",
            "最後一圈會丟出 IndexError,整個函式失敗。", f"改成 range(len({sequence})),或直接 for item in {sequence}。",
            node, symbol)


def _tightest_bounds(values: list[ast.expr]) -> tuple[dict[str, tuple], dict[str, tuple]]:
    """and 串起來的幾個條件裡,每個名稱最嚴格的下限與上限:({名稱: (值, 含不含等號)}, 同樣格式的上限)。"""
    lower: dict[str, tuple] = {}
    upper: dict[str, tuple] = {}
    for value in values:
        bound = _bound(value) if isinstance(value, ast.Compare) else None
        if not bound:
            continue
        name, low, high = bound
        if low and (name not in lower or low[0] > lower[name][0]):
            lower[name] = low
        if high and (name not in upper or high[0] < upper[name][0]):
            upper[name] = high
    return lower, upper


def _contradiction(scan: _File, node: ast.AST, symbol: str) -> None:
    """LGC002:同一個名稱的下限比上限還大(n > 10 and n < 5)。"""
    if not (isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And)):
        return
    lower, upper = _tightest_bounds(node.values)
    for name in set(lower) & set(upper):
        (low, low_equal), (high, high_equal) = lower[name], upper[name]
        if low > high or (low == high and not (low_equal and high_equal)):
            scan.report(
                "LGC002", Severity.HIGH, f"條件永遠不成立:{name} 不可能同時滿足這兩個條件",
                f"{name} 要大於{'等於' if low_equal else ''} {low:g},又要小於{'等於' if high_equal else ''} {high:g},沒有這樣的數。",
                "這個條件底下的程式永遠不會執行;通常是 and 與 or 寫反了,或兩個數字放錯邊。",
                "確認原本想表達的範圍;要表達「在範圍外」應該用 or。", node, symbol)


def _unchecked_division(scan: _File, node: ast.AST, symbol: str, guarded: set[str]) -> None:
    """LGC003:除以 len(名稱),而這個函式裡沒有檢查過那個名稱。"""
    if not (isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Div, ast.FloorDiv, ast.Mod))):
        return
    name = _len_of_name(node.right)
    if name and name not in guarded:
        scan.report(
            "LGC003", Severity.MEDIUM, f"除以 len({name}) 之前沒有檢查 {name} 是不是空的",
            f"{name} 是空的時候,len({name}) 是 0,這一行會丟出 ZeroDivisionError。這個函式裡沒有任何條件檢查過 {name}。",
            "呼叫的人只要傳進空的資料,函式就會失敗。", f"先判斷 if not {name}: 再決定要回傳什麼。",
            node, symbol)


def _check_function(scan: _File, fn: ast.AST, symbol: str) -> None:
    """一個函式自己的節點(不含裡面巢狀的函式):LGC001、LGC002、LGC003。"""
    end = getattr(fn, "end_lineno", fn.lineno) or fn.lineno
    # 第 31 代:「檢查過的名稱」只給「除以 len()」用;函式裡沒有 len( 就不用算(大專案每個函式都多走一次)
    guarded = _checked_names(fn) if "len(" in "\n".join(scan.lines[fn.lineno - 1:end]) else set()
    for node in own_nodes(fn):
        _index_past_the_end(scan, node, symbol)
        _contradiction(scan, node, symbol)
        _unchecked_division(scan, node, symbol, guarded)


def _each_function(scan: _File, node: ast.AST, symbol: str) -> None:
    """由外到內走過每個函式,符號名稱跟著類別與外層函式一層一層接下去。
    用自己的堆疊,不用 Python 的遞迴:產生出來的程式常有上千項的 a + b + c,遞迴會超過上限。"""
    pending = [(child, symbol) for child in reversed(list(ast.iter_child_nodes(node)))]
    while pending:
        child, owner = pending.pop()
        inner = owner
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inner = f"{owner}.{child.name}"
            _check_function(scan, child, inner)
        elif isinstance(child, ast.ClassDef):
            inner = f"{owner}.{child.name}"
        pending += [(grand, inner) for grand in reversed(list(ast.iter_child_nodes(child)))]


def logic_findings(path: str, text: str, module: str) -> list[Finding]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return []
    lines = text.splitlines()
    scan = _File(path, lines, module, tree)
    # 只有 async 版本、沒有同名一般函式的名稱:呼叫它們一定要 await
    defined = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]   # 第 31 代:走一次就好
    asyncs = {n.name for n in defined if isinstance(n, ast.AsyncFunctionDef)} \
        - {n.name for n in defined if isinstance(n, ast.FunctionDef)}
    for node in ast.walk(tree):                    # 整個檔案的每個節點:LGC004、LGC005、LGC006
        _changed_while_iterating(scan, node)
        _float_equality(scan, node)
        _missing_await(scan, node, asyncs)
    _each_function(scan, tree, module)
    return scan.findings + clock_findings(path, tree, lines, module)
