"""第 38 代 R8-1:歷史頁比較兩次檢測的數字,和總覽、歷史清單的那一列一致;同一個問題不會同時是「新出現」與「修好」。

實測(一個真實專案的第 1 版到第 2 版):歷史頁的比較寫「新出現 229、修好 166」,那一列與總覽寫 225、162;
local_db.py:555 的 SEC001 同時列在新出現與修好。原因:
1. 比較只看指紋。指紋含程式片段,那一行改了一點(加了註解、改了值)指紋就不同;檢測時會再認一次
   「是不是同一個問題換了寫法」(findings.diff._same_issue),比較沒有,於是同一個問題算成一新一修好。
2. 比較的「修好」是自己重算的,不是檢測時存的(檢測時還會沿用「沒有被重新回報、但程式沒改」的問題)。
3. 比較與那一列都沒有排除已標記的;那一列也沒有排除僅供參考的推測(總覽兩種都排除)。
"""
from __future__ import annotations

import time
from datetime import datetime, timezone

from codereview.ai.providers import Usage
from codereview.models import Finding, Severity, SourceFile
from codereview.scan_compare import compare

V1 = ("import subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n\n\n"
      "def unsafe(data):\n    return eval(data)\n\n\n"
      "def connect():\n    db_password = \"hunter2-local-value\"\n    return db_password\n")
# 第 2 版:最上面多了幾行(每個問題的行號都往下移)、eval 修掉了、密碼那一行多了一個註解(指紋變了)、多了 os.system
V2 = ("\"\"\"第 2 版。\"\"\"\nimport os\nimport subprocess\n\n\ndef run(cmd):\n    return subprocess.call(cmd, shell=True)\n\n\n"
      "def unsafe(data):\n    return int(data)\n\n\n"
      "def connect():\n    db_password = \"hunter2-local-value\"  # dev\n    return db_password\n\n\n"
      "def go(cmd):\n    os.system(cmd)\n")


def _backend(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    return Backend(store, settings=Settings(tmp_path / "settings.json"))


def _wait_comparison(backend) -> dict:
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + 20
    while backend.property("scanComparison").get("loading") and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    return backend.property("scanComparison")


def _two_scans(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    options = ScanOptions(behaviour=False, run_tests=False)
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text(V1, encoding="utf-8")
    run_scan(project, store, "quick", options=options)
    (project / "app.py").write_text(V2, encoding="utf-8")
    run_scan(project, store, "quick", options=options)
    return project


def _agree(backend) -> dict:
    """總覽、歷史清單最新那一列、歷史頁比較最新兩次:新出現與修好的數字一樣。回傳比較的結果。"""
    history = backend.property("history")
    older, newer = history[-2]["id"], history[-1]["id"]
    backend.compareScans(older, newer)
    result = _wait_comparison(backend)
    changes, diff = backend.property("changes"), backend.property("diffSummary")
    assert result["newCount"] == changes["newCount"] == diff["new"] + diff["reappeared"] == history[-1]["newCount"]
    assert result["fixedCount"] == diff["fixed"] == history[-1]["fixedCount"]
    assert result["bothCount"] == diff["persisting"]
    return result


def test_real_scans_agree_and_an_edited_line_is_still_open_not_new_and_fixed(store, tmp_path):
    project = _two_scans(store, tmp_path)
    backend = _backend(store, tmp_path)
    backend.openProject(str(project))
    rows = {d["rule_id"]: d for d in backend._rows}
    secret = rows["SEC001"]
    assert secret["status"] == "persisting"                     # 檢測時:同一個問題換了寫法,還沒處理
    first = store.findings_of(backend.property("history")[0]["id"])
    assert secret["fingerprint"] not in {d["fingerprint"] for d in first}   # 指紋確實變了(這就是實測的情況)
    result = _agree(backend)
    new_rules = {r["ruleId"] for r in result["new"]}
    fixed_rules = {r["ruleId"] for r in result["fixed"]}
    assert "SEC001" not in new_rules and "SEC001" not in fixed_rules
    assert not new_rules & fixed_rules and result["newCount"] >= 1 and result["fixedCount"] >= 1


def test_marked_and_for_reference_findings_are_left_out_everywhere(store, tmp_path):
    project = _two_scans(store, tmp_path)
    backend = _backend(store, tmp_path)
    backend.openProject(str(project))
    before = _agree(backend)
    fresh = [d for d in backend._rows if d["status"] in ("new", "reappeared")]
    assert fresh
    backend.markFinding(fresh[0]["fingerprint"], "accepted_risk", "內部工具,只在本機跑")
    after = _agree(backend)                                     # 標記之後三個地方一起少一個
    assert after["newCount"] == before["newCount"] - 1


def _finding(rule: str, snippet: str, line: int, verified: bool = True, mark: str = "", source: str = "ruff",
             title: str = "") -> Finding:
    return Finding(rule_id=rule, source=source, category="security", severity=Severity.HIGH, title=title or "t " + rule,
                   message="m", file_path="a.py", line_start=line, line_end=line, snippet=snippet, symbol="f", verified=verified, mark=mark)


def _save(store, root, findings, diff=None):
    return store.save_scan(
        root, mode="quick", files=[SourceFile("a.py", "python", "x" * 64, 10)], findings=findings, health=90.0,
        readonly_changed=[], usage=Usage(0, 0, 0.0), graph={"nodes": [], "edges": []},
        diff_summary=diff.summary() if diff else None, fixed=diff.fixed if diff else [],
        started_at=datetime.now(timezone.utc))


def test_guess_appearing_and_disappearing_moved_line_and_marked_finding_agree(store, tmp_path):
    from codereview.findings.diff import compare as diff_compare

    root = tmp_path / "proj"
    root.mkdir()
    v1 = [_finding("S1", "password = 'abc'", 3),                     # 第 2 版行號移動、片段改了一點
          _finding("S2", "os.system(cmd)", 8),                       # 第 2 版修好
          _finding("AI1", "eval(x)", 12, verified=False, source="ai", title="用 eval 執行輸入"),   # 僅供參考的推測,第 2 版不見了
          _finding("S3", "pickle.loads(b)", 20)]                     # 第 2 版標記為接受風險
    _save(store, root, v1)
    v2 = [_finding("S1", "password  = 'abc'  # dev", 9),
          _finding("S3", "pickle.loads(b)", 26, mark="accepted_risk"),
          _finding("AI2", "exec(y)", 30, verified=False, source="ai", title="例外被吞掉"),   # 新的僅供參考推測
          _finding("S4", "yaml.load(s)", 40)]                        # 真正新出現的
    diff = diff_compare(v2, store.findings_of(store.latest_scan_id(root)), set())
    assert sorted(f.rule_id for f in diff.persisting) == ["S1", "S3"]
    newer = _save(store, root, v2, diff)
    store.set_mark(root, v2[1].fingerprint, "accepted_risk", "已知")
    backend = _backend(store, tmp_path)
    backend.openProject(str(root))
    result = _agree(backend)
    assert (result["newCount"], result["bothCount"]) == (1, 1)          # 只有 S4;S1 還沒處理,S3 已標記
    assert [r["ruleId"] for r in result["new"]] == ["S4"]
    assert "S1" not in {r["ruleId"] for r in result["fixed"]}
    assert {r["ruleId"] for r in result["fixed"]} == {"S2", "AI1"}       # 相鄰的兩次:就是檢測時存下的「修好」
    # 不相鄰(或沒有存下比較結果)時重新比對,用同一套認法:新出現、兩次都在一樣
    again = compare(store.findings_of(backend.property("history")[0]["id"]), store.current_findings(newer))
    assert (again["newCount"], again["bothCount"]) == (result["newCount"], result["bothCount"])
    assert {r["ruleId"] for r in again["fixed"]} == {"S2"}                # 僅供參考的推測不見了不算修好


def test_any_two_scans_use_the_same_matching():
    def row(rule, snippet, line, **extra):
        f = _finding(rule, snippet, line)
        return {**f.to_dict(), **extra}

    older = [row("S1", "password = 'abc'", 3), row("S2", "os.system(cmd)", 8)]
    newer = [row("S1", "password = 'abc'  # dev", 30), row("S2", "subprocess.call(cmd, shell=True)", 8)]
    result = compare(older, newer)
    # S1 換了一點寫法、移了行:還沒處理;S2 整行換掉了:修好一個、新出現一個(不過度合併)
    assert (result["newCount"], result["fixedCount"], result["bothCount"]) == (1, 1, 1)
    assert [r["ruleId"] for r in result["new"]] == ["S2"] and [r["ruleId"] for r in result["fixed"]] == ["S2"]
    # 一次檢測裡指紋相同的兩個(同一個函式裡同樣的一行):和上一次指紋一樣的兩個都算兩次都在(和檢測時一樣)
    twice = compare(older, [row("S1", "password = 'abc'", 30), row("S1", "password = 'abc'", 31)])
    assert (twice["newCount"], twice["bothCount"]) == (0, 2)
    # 換了寫法的只認一個:另一個是新出現的(不會把兩個不同的問題都併到上一次的一個)
    moved = compare(older, [row("S1", "password = 'abc'  # dev", 30), row("S1", "password = 'abc'  # dev", 31)])
    assert (moved["newCount"], moved["bothCount"]) == (1, 1)
