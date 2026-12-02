"""Radon 循環複雜度:> 15 為低風險提醒,> 20 為中風險。

提醒的門檻原本是 10。Argus 檢測自己時,530 個問題裡有 75 個是複雜度 11 到 15 的函式;
這個範圍的函式多半只是一串平鋪的判斷,逐一拆開的風險比留著高,列出來只會蓋過真正的問題。
所以提醒從 15 以上才開始(NIST 235 也把 15 當成可以接受的上限)。會影響分數的中風險門檻(20)沒有動。
"""
from __future__ import annotations

from radon.complexity import cc_visit
from radon.visitors import Class

from codereview.models import Finding, Severity


LOW_LIMIT = 15      # 超過這個數字才提醒(低)
HIGH_LIMIT = 20     # 超過這個數字算中風險,並且計入架構折扣


def complexity_findings(path: str, text: str) -> list[Finding]:
    try:
        blocks = cc_visit(text)
    except SyntaxError:
        return []
    functions = []
    for block in blocks:
        functions.extend(block.methods if isinstance(block, Class) else [block])
    findings, seen = [], set()
    for fn in functions:
        if (fn.lineno, fn.name) in seen or fn.complexity <= LOW_LIMIT:
            continue
        seen.add((fn.lineno, fn.name))
        high = fn.complexity > HIGH_LIMIT
        findings.append(Finding(
            rule_id="CPLX002" if high else "CPLX001", source="radon", category="maintainability",
            severity=Severity.MEDIUM if high else Severity.LOW,
            title=f"函式 {fn.name} 複雜度過高({fn.complexity})",
            message=f"{fn.name} 的循環複雜度為 {fn.complexity}。",
            risk="分支過多的函式很難完整測試,修改時容易漏掉某個情況而產生 BUG。",
            suggestion="把不同情況拆成小函式,或用對照表取代一長串 if/elif。",
            file_path=path, line_start=fn.lineno, line_end=fn.endline,
        ))
    return findings


def max_complexity(text: str) -> int:
    """檔案裡最複雜的函式的循環複雜度;無法解析時回傳 0。"""
    try:
        blocks = cc_visit(text)
    except SyntaxError:
        return 0
    values = []
    for block in blocks:
        values.extend(m.complexity for m in block.methods) if isinstance(block, Class) else values.append(block.complexity)
    return max(values, default=0)
