"""第 43 輪:資料流追蹤、資料庫結構、數字組 SQL 的誤報排除,從檢測本身拆出來。"""
from __future__ import annotations

from codereview.models import Finding, Severity


class _File:
    def __init__(self, path: str):
        self.path, self.language = path, "python"


def _finding(rule: str, line: int) -> Finding:
    return Finding(rule_id=rule, source="bandit", category="security", severity=Severity.MEDIUM, title="t", message="m",
                   file_path="a.py", line_start=line, line_end=line)


def test_numeric_sql_reports_are_dropped_in_place():
    from codereview.scan import _drop_numeric_sql, _Reporter

    text = "def f(cur):\n    n = 5\n    cur.execute('select %d' % n)\n    cur.execute('select %s' % name)\n"
    findings = [_finding("B608", 3), _finding("B608", 4), _finding("B101", 3)]
    same = findings
    events = []
    _drop_numeric_sql(findings, [_File("a.py")], {"a.py": text}, _Reporter(events.append, {}))
    assert same is findings and [(f.rule_id, f.line_start) for f in findings] == [("B608", 4), ("B101", 3)]
    assert "1 個 SQL 注入的回報被排除" in events[-1]["text"]


def test_database_pass_reads_models_and_usages():
    from codereview.scan import _database_pass

    class Parsed:
        module = "models"

    text = ("from sqlalchemy import Column, Integer, String\nfrom sqlalchemy.orm import declarative_base\n"
            "Base = declarative_base()\n\nclass User(Base):\n    __tablename__ = 'users'\n"
            "    id = Column(Integer, primary_key=True)\n    name = Column(String)\n")
    tables, usages, findings = _database_pass(lambda check, path, default, run, *a: run(*a), [_File("models.py")],
                                              {"models.py": text}, {"models.py": Parsed()})
    assert [t.name for t in tables] == ["users"]
