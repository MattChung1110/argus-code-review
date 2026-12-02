"""第 29 輪:資安人工檢查表引用的檔案與測試都要真的存在(程式改名時表才不會過期)。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REVIEW = ROOT / "docs" / "evolution" / "security-review-029.md"


def test_every_file_in_the_security_review_exists():
    text = REVIEW.read_text(encoding="utf-8")
    src = ROOT / "src" / "codereview"
    for name in sorted(set(re.findall(r"`([\w/]+\.py)", text))):
        candidates = [src / name, ROOT / name, src / "ai" / name, src / "analyzers" / name]
        assert any(p.is_file() for p in candidates), name


def test_every_test_named_in_the_review_exists():
    text = REVIEW.read_text(encoding="utf-8")
    tests = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "tests").glob("test_*.py"))
    for name in set(re.findall(r"`(test_\w+)`", text)):
        assert f"def {name}(" in tests, name


def test_every_review_item_has_evidence():
    rows = [line for line in REVIEW.read_text(encoding="utf-8").splitlines() if re.match(r"\| [PI]\d+ \|", line)]
    assert len(rows) == 16
    for row in rows:
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert len(cells) == 4 and cells[3], row
