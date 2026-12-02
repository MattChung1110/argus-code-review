"""第 39 輪:檢測本身拆出第一批段落;拆開後的每一段都不能長回超過 20。"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_scan_helpers_stay_small_and_main_flow_keeps_shrinking():
    pytest.importorskip("radon")
    done = subprocess.run([sys.executable, "-m", "radon", "cc", "-j", str(ROOT / "src" / "codereview" / "scan.py")],
                          capture_output=True, text=True, encoding="utf-8", check=True)
    sizes = {item["name"]: item["complexity"] for items in json.loads(done.stdout).values() for item in items
             if isinstance(item, dict)}
    for name in ("_discover_and_parse", "_parse_all", "_architecture", "_apply_scope"):
        assert sizes[name] <= 20, name
    assert sizes["_run_scan"] <= 20                        # 471 → 417 → 341 → 314 → 275 → 259 → 212 → 193 → 185 → 146 → 112 → 77 → 64 → 45 → 18(第 38 到 52 輪);和其他函式一樣不能超過 20;每拆一段就往下調


def test_reporter_sends_progress_details():
    from codereview.scan import _Reporter

    events = []
    tools = {"ruff": "ran", "bandit": "failed", "semgrep": "missing"}
    report = _Reporter(events.append, tools)
    report.item("解析 a.py", 1, 2, "a.py")
    report.conclude("完成")
    for name, count in (("ruff", 3), ("bandit", 0), ("semgrep", 0)):
        report.tool_note(name, count)
    assert [e["type"] for e in events] == ["item", "result", "note", "note", "note"]
    assert events[2]["level"] == "found" and events[3]["level"] == "warn"
    _Reporter(None, tools).note("沒有人接也不會出錯")


def test_diff_tool_is_kept_in_the_repo():
    tool = (ROOT / "scripts" / "evolve" / "tools" / "diff_scan.py").read_text(encoding="utf-8")
    assert "ARGUS_OLD_SCAN" in tool and 'if __name__ == "__main__":' in tool
