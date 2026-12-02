"""補上程式碼片段與所屬符號,並依指紋去除重複問題。"""
from __future__ import annotations

from codereview.models import Finding
from codereview.parsing.python_parser import ParsedFile, symbol_at


def enrich(findings: list[Finding], sources: dict[str, str],
           parsed_by_path: dict[str, ParsedFile]) -> list[Finding]:
    for f in findings:
        lines = sources.get(f.file_path, "").splitlines()
        if not f.snippet and lines:
            start = min(max(1, f.line_start), len(lines))
            end = min(len(lines), max(f.line_end, start))
            f.snippet = "\n".join(lines[start - 1:end])
        if not f.symbol and f.file_path in parsed_by_path:
            f.symbol = symbol_at(parsed_by_path[f.file_path], f.line_start)
    return findings


def dedupe(findings: list[Finding]) -> list[Finding]:
    unique: dict[str, Finding] = {}
    for f in findings:
        unique.setdefault(f.fingerprint, f)
    return list(unique.values())
