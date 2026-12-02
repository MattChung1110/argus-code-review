"""沒有用專案自己的安全函式(第 2 代,規則 GUARD001)。

做法來自 Anthropic claude-code-security-review 的審查步驟(MIT 授權;用自己的話重新實作):
先找出這個專案已經在用的檢查與清理寫法,再找「新的程式沒有照著做」的地方。

Argus 的版本只看 Python:
1. 找出專案自己定義、名稱看起來是在把關的函式(sanitize、escape、clean、safe、valid、quote、secure、normalize、
   allow、whitelist…),而且在專案裡至少兩個地方被用來先處理值、再交給同一類危險操作
   (SQL、系統指令、檔案路徑、轉址、網址連線、樣板…;和資料流追蹤用同一份清單)。
2. 資料流追蹤已經找到「外部輸入沒處理就到那一類危險操作」的地方,如果專案對那一類有自己的把關函式,
   另外提出一個問題:這裡沒有用專案自己的函式,並指出它定義在哪裡、已經在幾個地方用過。
3. 反過來,資料流追蹤不認得專案自己的把關函式:值其實已經先經過它才到危險操作的那幾個地方,
   資料流追蹤的問題改列為「僅供參考」並寫明經過了哪個函式(不刪掉,讓人看得到)。

只提示「專案自己的寫法」,不重複說明危險的原因(那是資料流追蹤那一個問題的事)。
"""
from __future__ import annotations

import ast
import re
from collections import defaultdict
from dataclasses import dataclass, field

from codereview.dataflow.taint import SINK_ALIASES, SINKS
from codereview.models import Finding, Severity

GUARD_NAME = re.compile(r"(sanitiz|escape|clean|safe|valid|quote|secure|normaliz|allow|whitelist|check_path|bleach)",
                        re.IGNORECASE)
# 名稱裡有 safe、escape、valid,意思卻相反的:unsafe_load、insecure_fetch、unescape、invalidate_cache 不是把關
# 要在字的開頭(名稱開頭、底線後面,或駝峰的大寫):run_safe、join_secure 是正常的把關名稱,不能被當成 un_safe、in_secure
NOT_GUARD = re.compile(r"(?:^|_)(?i:un_?safe|in_?secure|un_?escape|un_?quote|un_?sanitiz|invalidat)"
                       r"|(?<=[a-z0-9])(?:Un_?[Ss]afe|In_?[Ss]ecure|Un_?[Ee]scape|Un_?[Qq]uote|Un_?[Ss]anitiz|Invalidat)")
MIN_USES = 2


def guard_name(name: str) -> bool:
    """函式名稱看起來是專案自己的把關函式(sanitize、escape…),而且不是意思相反的 unsafe_*、unescape 這類。"""
    return bool(GUARD_NAME.search(name)) and not NOT_GUARD.search(name)
KIND_TEXT = {"TAINT-SQL": "SQL 查詢", "TAINT-CMD": "系統指令", "TAINT-EVAL": "執行程式碼", "TAINT-PATH": "檔案路徑",
             "TAINT-DESER": "反序列化", "TAINT-XSS": "HTML 樣板", "TAINT-SSRF": "對外連線", "TAINT-REDIRECT": "轉址"}


@dataclass
class GuardUse:
    name: str
    defined_at: str = ""
    uses: dict = field(default_factory=lambda: defaultdict(int))     # 危險操作的規則 → 用過幾次
    sites: set = field(default_factory=set)                            # 用過的地方:(檔案, 行, 規則)


def _last(node: ast.AST) -> str:
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Name):
        return node.id
    return ""


def _sink_rule(call: ast.Call) -> str:
    name = _last(call.func)
    kind = SINK_ALIASES.get(name, name)
    return SINKS[kind][0] if kind in SINKS else ""


def _called_name(node: ast.AST) -> str:
    return _last(node.func) if isinstance(node, ast.Call) else ""


def _is_test_file(path: str) -> bool:
    """測試檔:放在 tests 資料夾,或檔名是 test_*.py、*_test.py、conftest.py。"""
    parts = path.replace("\\", "/").lower().split("/")
    name = parts[-1]
    return any(p in ("test", "tests") for p in parts[:-1]) or name.startswith("test_") or name.endswith("_test.py") \
        or name == "conftest.py"


def defined_guards(trees: dict[str, ast.AST]) -> dict[str, str]:
    """專案自己定義、名稱像是把關的函式:{名稱: 「檔案:行」}。"""
    found: dict[str, str] = {}
    for path, tree in trees.items():
        if _is_test_file(path):
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and guard_name(node.name) \
                    and not node.name.startswith("test"):
                found.setdefault(node.name, f"{path}:{node.lineno}")
    return found


def _own_nodes(fn: ast.AST):
    """函式自己的節點:不走進裡面定義的函式、lambda 與類別(它們自己會被當成一個函式看,不能算兩次)。"""
    pending = list(ast.iter_child_nodes(fn))
    while pending:
        node = pending.pop()
        yield node
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)):
            pending += ast.iter_child_nodes(node)


def _guarded_values(fn: ast.AST, guards: set[str]) -> dict[str, list[tuple[int, str]]]:
    """函式裡每個變數每一次被指派:{變數: [(行號, 把關函式;不是從把關函式拿到的就是空字串)]},照行號排好。
    要知道危險操作之前「最後一次」指派是不是把關過的值:x = sanitize(a) 之後又 x = request.args["q"] 就不算。"""
    out: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for node in _own_nodes(fn):
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign, ast.NamedExpr)) and node.value is not None:
            called = _called_name(node.value)
            guard = called if called in guards and not isinstance(node, ast.AugAssign) else ""
            for target in node.targets if isinstance(node, ast.Assign) else [node.target]:
                if isinstance(target, ast.Name):
                    out[target.id].append((node.lineno, guard))
                else:                                        # a, b = sanitize(x), raw:拆解時分不出哪個有把關
                    for name in _target_names(target):
                        out[name].append((node.lineno, ""))
        elif isinstance(node, (ast.For, ast.AsyncFor)):     # for x in request.args:改寫了 x,不再是把關過的值
            for name in _target_names(node.target):
                out[name].append((node.lineno, ""))
        elif isinstance(node, (ast.With, ast.AsyncWith)):
            for item in node.items:
                for name in _target_names(item.optional_vars) if item.optional_vars is not None else []:
                    out[name].append((node.lineno, ""))
    for assignments in out.values():
        assignments.sort()
    return out


def _target_names(target: ast.AST) -> list[str]:
    """指派目標裡的變數名稱(x、a, b、[a, *rest])。"""
    return [n.id for n in ast.walk(target) if isinstance(n, ast.Name)]


def _guard_before(assigned: dict[str, list[tuple[int, str]]], name: str, line: int) -> str:
    """第 line 行用到變數 name 時,它最後一次被指派是不是從把關函式拿到的;是就回傳那個函式。"""
    earlier = [guard for at, guard in assigned.get(name, []) if at < line]
    return earlier[-1] if earlier else ""


def _arg_guard(arg: ast.AST, names: set[str], assigned: dict, line: int) -> str:
    if _called_name(arg) in names:
        return _called_name(arg)
    return _guard_before(assigned, arg.id, line) if isinstance(arg, ast.Name) else ""


def guard_usage(trees: dict[str, ast.AST], guards: dict[str, str]) -> dict[str, GuardUse]:
    """每個把關函式在專案裡被用在哪一類危險操作之前、用了幾次(直接包在參數裡,或先存成變數再傳)。"""
    usage = {name: GuardUse(name, where) for name, where in guards.items()}
    names = set(guards)
    for path, tree in trees.items():
        if _is_test_file(path):                      # 和 defined_guards 一樣:測試裡的用法不算「專案慣用的寫法」
            continue
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            assigned = _guarded_values(fn, names)
            for node in _own_nodes(fn):
                if not isinstance(node, ast.Call) or not (rule := _sink_rule(node)):
                    continue
                args = [*node.args, *(k.value for k in node.keywords)]
                found = [(arg, _arg_guard(arg, names, assigned, node.lineno)) for arg in args]
                # 同一個呼叫裡還有沒把關的外部輸入(變數、request.args["q"]、f 字串、運算式…):這一行的資料流問題
                # 不能算已經把關;只有固定的常數不用把關
                if any(not guard and not isinstance(arg, ast.Constant) for arg, guard in found):
                    continue
                for _arg, guard in found:
                    if guard:
                        usage[guard].uses[rule] += 1
                        usage[guard].sites.add((path, node.lineno, rule))
    return usage


def analyze(sources: dict[str, str], taint_findings: list[Finding]) -> list[Finding]:
    """sources:{路徑: 內容}(只放 Python);taint_findings:資料流追蹤找到的問題。回傳 GUARD001 問題;
    已經經過專案把關函式的資料流問題,在這裡改列為僅供參考(直接改 taint_findings 裡的那幾個)。"""
    trees: dict[str, ast.AST] = {}
    for path, text in sources.items():
        try:
            trees[path] = ast.parse(text)
        except (SyntaxError, ValueError):
            continue
    guards = defined_guards(trees)
    if not guards:
        return []
    usage = guard_usage(trees, guards)
    by_rule: dict[str, list[GuardUse]] = defaultdict(list)
    for use in usage.values():
        for rule, count in use.uses.items():
            if count >= MIN_USES:
                by_rule[rule].append(use)
    guarded_at = {(path, line, rule): use.name for use in usage.values() for path, line, rule in use.sites}
    findings = []
    for taint in taint_findings:
        through = guarded_at.get((taint.file_path, taint.line_start, taint.rule_id))
        if through:
            taint.verified = False
            taint.message += (f"\n值先經過專案自己的 {through}() 才交給這個操作;資料流追蹤不認得這個函式,"
                              "先列為僅供參考。確認 {through}() 真的有把關即可。").replace("{through}", through)
            continue
        helpers = sorted(by_rule.get(taint.rule_id, []), key=lambda u: -u.uses[taint.rule_id])
        if not helpers:
            continue
        best = helpers[0]
        what = KIND_TEXT.get(taint.rule_id, "危險操作")
        findings.append(Finding(
            rule_id="GUARD001", source="logic", category="security", severity=Severity.MEDIUM,
            title=f"沒有用專案自己的 {best.name}()",
            message=(f"專案裡的 {best.name}()(定義在 {best.defined_at})已經在 {best.uses[taint.rule_id]} 個地方"
                     f"先處理過值,再交給{what};這裡卻直接把外部輸入交給{what}。"),
            risk="和專案其他地方的做法不一致,通常是忘了;同一類操作在別處有把關,這裡就是缺口。",
            suggestion=f"照專案其他地方的寫法,先用 {best.name}() 處理再使用;確定不需要的話,在這裡寫明原因。",
            file_path=taint.file_path, line_start=taint.line_start, line_end=taint.line_end, snippet=taint.snippet,
            symbol=taint.symbol, cwe=taint.cwe, confidence=0.85))
    return findings
