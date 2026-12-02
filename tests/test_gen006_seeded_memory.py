"""第 6 代第 8 輪:補測試(植入測試的摘要與存檔、Windows 的記憶體上限工作物件)。"""
from __future__ import annotations

import subprocess
import sys

import pytest

RESULT = {
    "root": "", "mode": "quick", "seed": 3, "scoreBefore": 80, "scoreAfter": 70, "newFindings": 4,
    "total": {"planted": 4, "caught": 2, "weak": 1, "missed": 1, "rate": 0.5, "interval": "15%–85%"},
    "kinds": [{"label": "SQL 拼接", "planted": 4, "caught": 2, "weak": 1, "missed": 1, "interval": "15%–85%"}],
    "seeds": [{"outcomeLabel": "抓到", "path": "app.py", "line": 3, "label": "SQL 拼接", "by": ["SQL001", "AI"], "why": ""},
              {"outcomeLabel": "沒抓到", "path": "b.py", "line": 9, "label": "SQL 拼接", "by": [], "why": "附近沒有規則"}],
    "notes": ["說明一", "說明二"],
}


def test_seeded_summary_text_lists_every_seed():
    from codereview.trust import seeded

    text = seeded.summary_text(RESULT)
    assert "快速檢測,亂數種子 3" in text and "植入 4 個,抓到 2 個,有反應 1 個,沒抓到 1 個" in text
    assert "抓到的比例 50%" in text and "植入前 80,植入後 70" in text
    assert "[抓到] app.py:3 SQL 拼接(SQL001、AI)" in text and "[沒抓到] b.py:9 SQL 拼接 — 附近沒有規則" in text
    assert text.rstrip().endswith("說明二")
    empty = {**RESULT, "mode": "deep", "total": {**RESULT["total"], "planted": 0}, "kinds": [], "seeds": []}
    assert "deep檢測" in seeded.summary_text(empty) and "抓到的比例" not in seeded.summary_text(empty)


def test_seeded_save_and_load_round_trip(tmp_path):
    from codereview.trust import seeded

    root = tmp_path / "proj"
    root.mkdir()
    assert seeded.load(root) == {}
    path = seeded.save({**RESULT, "root": str(root)})
    assert path == seeded.result_path(root) and seeded.load(root)["newFindings"] == 4
    path.write_text("{壞掉", encoding="utf-8")
    assert seeded.load(root) == {}
    assert seeded.result_path(root) != seeded.result_path(tmp_path)


def test_seeded_append_snippet_inside_a_class(tmp_path):
    from codereview.trust import seeded

    path = tmp_path / "A.java"
    texts = {path: "class A {\n  int x;\n}\n"}
    seed = seeded._append_snippet(texts, tmp_path, path, "SQL", "  void f() {}\n", where="class")
    assert seed is not None and texts[path].endswith("  void f() {}\n}\n")
    texts = {path: "no braces here"}
    assert seeded._append_snippet(texts, tmp_path, path, "SQL", "x", where="class") is None


from codereview import memory as _memory  # noqa: E402 - 在測試的 fixture 換掉之前記下原本的

REAL_STATUS = _memory.status

CHILD = """
import sys
from codereview import memory
print(memory.limit_process_tree(8 * memory.GB), memory.end_children_with_me(), memory.limit_process_tree(0))
"""


@pytest.mark.skipif(sys.platform != "win32", reason="工作物件只有 Windows 有")
def test_memory_job_objects_in_a_separate_process():
    """工作物件一旦加入就拿不掉:在另一個行程裡試,不把測試行程關進去。"""
    out = subprocess.run([sys.executable, "-c", CHILD], capture_output=True, text=True, timeout=60, check=False)
    assert out.returncode == 0, out.stderr
    assert out.stdout.split() == ["True", "True", "False"]


def test_memory_without_psutil(monkeypatch):
    import builtins

    from codereview import memory

    real = builtins.__import__

    def no_psutil(name, *args, **kwargs):
        if name == "psutil":
            raise ImportError(name)
        return real(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", no_psutil)
    assert memory._psutil() is None
    monkeypatch.setattr(memory, "status", REAL_STATUS)
    assert memory.status() == {"total": 0, "available": 0, "used": 0, "reserve": 0}
    assert memory.safe_workers(4, memory.GB) == 4 and "查不到" in memory.describe()
