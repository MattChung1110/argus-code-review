"""R6-1(第 38 代):HTML 報告、CSV、修改包在背景匯出;大的 HTML 報告變輕;命令列 JSON、SARIF、終端輸出跟著 --lang。

- 按下匯出之後畫面的執行緒馬上回來(格式化變慢也一樣),右下角的進度卡顯示工作;寫出來的檔案和當場做完的一樣
  (修改包只差批次編號與時間)。同時只做一個。
- 問題很多的 HTML 報告:同一個規則的風險與建議寫一次、同一個檔案裡一樣的片段只放一次、很長的片段只列開頭;
  問題少的報告一個字都不變。
- `codereview scan --lang en`:JSON、SARIF 給人看的文字與終端輸出是英文(鍵、規則代號、路徑、程式碼不變);
  繁體中文(預設)不變。
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import re
import time
from pathlib import Path

import pytest

CJK = re.compile(r"[　-〿㐀-䶿一-鿿＀-￯]")
SLOW = 0.6                       # 模擬很慢的格式化(大專案要好幾秒)
FAST = 0.2                       # 按鈕的處理最多可以花多久


def _wait(backend, until, timeout=60):
    from PySide6.QtCore import QCoreApplication

    deadline = time.monotonic() + timeout
    while not until() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.01)
    assert until()


def _project(store, root: Path, count=12):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    if not root.exists():
        root.mkdir()
        for i in range(count):
            (root / f"m{i}.py").write_text(f"import subprocess\n\n\ndef f{i}(x):\n    subprocess.call(x, shell=True)\n"
                                           f"    return eval(x)\n", encoding="utf-8")
    run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store)
    backend.openProject(str(root))
    return backend


@pytest.fixture
def opened(store, tmp_path):
    return _project(store, tmp_path / "proj"), tmp_path


def _slow(monkeypatch, owner, name):
    original = getattr(owner, name)

    def slowed(*args, **kwargs):
        time.sleep(SLOW)
        return original(*args, **kwargs)

    monkeypatch.setattr(owner, name, slowed)


def _timed(call):
    started = time.perf_counter()
    value = call()
    return value, time.perf_counter() - started


# ---------------------------------------------------------------- HTML 報告
def test_open_report_returns_at_once_and_writes_the_same_report(opened, monkeypatch):
    from codereview.desktop import backend as module

    backend, _tmp = opened
    expected = Path(backend.write_html_report()).read_text(encoding="utf-8")        # 當場做完的(之前的做法)
    Path(backend.write_html_report()).unlink()
    urls = []
    monkeypatch.setattr(module.QDesktopServices, "openUrl", lambda url: urls.append(url.toLocalFile()))
    _slow(monkeypatch, module, "render_report")
    path, elapsed = _timed(backend.openReport)
    assert elapsed < FAST, f"畫面的執行緒等了 {elapsed:.2f} 秒"
    assert path.endswith(".html") and not Path(path).exists() and not urls             # 還在背景寫
    assert backend.job["label"].startswith("匯出 HTML")
    _wait(backend, lambda: not backend.job)
    assert Path(path).read_text(encoding="utf-8") == expected
    assert [Path(u) for u in urls] == [Path(path)] and "報告已存到" in backend._notice
    assert backend._store.audit_rows(limit=5)[0]["action"] == "export"


def test_second_export_while_one_is_running_is_refused(opened, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from codereview.desktop import backend as module

    backend, tmp = opened
    monkeypatch.setattr(module.QDesktopServices, "openUrl", lambda url: None)
    _slow(monkeypatch, module, "render_report")
    assert backend.openReport()
    worker = backend._job_worker
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp / "list.csv"), "")))
    backend.exportCsv()                                     # 還在寫報告:不會開第二個
    assert backend._job_worker is worker and "還在進行" in backend._notice
    assert backend.openReport() == "" and not backend.start_all_batches(str(tmp))
    _wait(backend, lambda: not backend.job)
    assert not (tmp / "list.csv").exists()


# ---------------------------------------------------------------- CSV
def test_csv_slot_returns_at_once_and_writes_the_same_file(opened, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from codereview.desktop import insights

    backend, tmp = opened
    assert backend.write_csv(str(tmp / "sync.csv"))
    _slow(monkeypatch, insights, "findings_csv")
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp / "bg.csv"), "")))
    _value, elapsed = _timed(backend.exportCsv)
    assert elapsed < FAST, f"畫面的執行緒等了 {elapsed:.2f} 秒"
    assert backend.job["label"].startswith("匯出 CSV") and not (tmp / "bg.csv").exists()
    _wait(backend, lambda: not backend.job)
    assert (tmp / "bg.csv").read_bytes() == (tmp / "sync.csv").read_bytes()
    rows = list(csv.reader(io.StringIO((tmp / "bg.csv").read_text(encoding="utf-8-sig"))))
    assert len(rows) == len(backend._rows) + 1 and f"已匯出 {len(backend._rows)} 筆" in backend._notice


def test_csv_job_reports_a_write_error(opened):
    backend, tmp = opened
    assert backend.start_csv(str(tmp / "missing-folder" / "x.csv"))
    _wait(backend, lambda: not backend.job)
    assert "失敗" in backend._notice
    assert not backend.start_csv(str(Path(backend._project_path) / "inside.csv"))     # 不能寫進被檢測的專案
    assert "不能存在被檢測的專案資料夾裡" in backend._notice


def test_job_labels_follow_the_interface_language(opened, monkeypatch):
    from codereview.desktop import insights

    backend, tmp = opened
    monkeypatch.setattr(backend, "_lang", lambda: "en")
    _slow(monkeypatch, insights, "findings_csv")
    assert backend.start_csv(str(tmp / "x.csv"))
    assert backend.job["label"] == f"Exporting CSV ({len(backend._rows)} rows)"
    _wait(backend, lambda: not backend.job)


# ---------------------------------------------------------------- 修改包
def _normalized(text: str) -> str:
    for stamp, suffix in set(re.findall(r"ARGUS-R\d+-(\d{12})-([0-9a-f]+)", text)):
        text = text.replace(suffix, "<ID>").replace(stamp, "<STAMP>")
    return re.sub(r"\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2}(\.\d+)?)?", "<TIME>", text)


def _files(folder: Path) -> dict[str, str]:
    return {p.name: _normalized(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.md"))}


def _loop_view(backend) -> tuple:
    states = backend._loop.get("states", {})
    return (backend.loopRound, dict(backend.loopCounts),
            sorted((fp, s.get("waiting", ""), s.get("attempts", 0)) for fp, s in states.items()),
            [(b["round"], b["tasks"]) for b in backend._store.fix_batches(backend._project_path)])


def test_fix_pack_slot_returns_at_once_and_matches_the_synchronous_export(store, tmp_path, monkeypatch):
    from codereview.desktop.backend import Backend
    from codereview.reports import fixreport
    from codereview.storage.db import Store

    root = tmp_path / "proj"
    sync = _project(Store(f"sqlite:///{(tmp_path / 'sync.db').as_posix()}"), root)
    (tmp_path / "a").mkdir()
    sync.write_fix_plan(str(tmp_path / "a" / "plan.md"), sync._first_batch(sync._exportable(sync._plan_rows()))[0])
    backend = _project(store, root)
    (tmp_path / "b").mkdir()
    monkeypatch.setattr(Backend, "_ask_target", lambda self, *a, **k: str(tmp_path / "b" / "plan.md"))
    _slow(monkeypatch, fixreport, "worksheet")
    _value, elapsed = _timed(backend.exportFixPlan)
    assert elapsed < FAST, f"畫面的執行緒等了 {elapsed:.2f} 秒"
    assert backend.job["label"] == "匯出修改包" and not (tmp_path / "b" / "plan.md").exists()
    _wait(backend, lambda: not backend.job)
    assert _files(tmp_path / "b") == _files(tmp_path / "a") and len(_files(tmp_path / "a")) == 2
    assert _loop_view(backend) == _loop_view(sync)                  # 修改流程的狀態、派工紀錄也一樣
    assert "已匯出修改工作單與回報範本:plan.md、plan_回報範本.md" in backend._notice
    assert backend._last_batch == store.fix_batches(backend._project_path)[-1]["batch"]


def test_all_batches_slot_returns_at_once_and_matches_the_synchronous_export(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    from codereview.reports import fixreport
    from codereview.storage.db import Store

    root = tmp_path / "proj"
    sync = _project(Store(f"sqlite:///{(tmp_path / 'sync.db').as_posix()}"), root)
    sync.setBatchLimit(5)
    (tmp_path / "a").mkdir()
    written = sync.export_all_batches(str(tmp_path / "a"))
    assert len(written) >= 3
    backend = _project(store, root)
    backend.setBatchLimit(5)
    (tmp_path / "b").mkdir()
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda *a, **k: str(tmp_path / "b")))
    _slow(monkeypatch, fixreport, "worksheet")
    _value, elapsed = _timed(backend.exportAllBatches)
    assert elapsed < FAST, f"畫面的執行緒等了 {elapsed:.2f} 秒"
    assert backend.job["label"].startswith("匯出全部的修改包") and not list((tmp_path / "b").glob("*.md"))
    _wait(backend, lambda: not backend.job)
    assert _files(tmp_path / "b") == _files(tmp_path / "a")
    assert _loop_view(backend) == _loop_view(sync)
    assert backend._notice == sync._notice.replace(str(tmp_path / "a"), str(tmp_path / "b"))


def test_all_batches_in_the_background_stop_at_a_write_error(opened, monkeypatch):
    backend, tmp = opened
    backend.setBatchLimit(5)
    calls = []
    original = backend._write_plan_files

    def fail_third(target, prepared):
        calls.append(target)
        if len(calls) == 3:
            raise PermissionError("locked")
        original(target, prepared)

    monkeypatch.setattr(backend, "_write_plan_files", fail_third)
    assert backend.start_all_batches(str(tmp))
    _wait(backend, lambda: not backend.job)
    assert "存不了第 3 批(PermissionError)" in backend._notice and "前面 2 批已經存好" in backend._notice
    assert len(backend._store.fix_batches(backend._project_path)) == 2           # 失敗的那一批沒有記錄
    assert sum(1 for s in backend._loop["states"].values() if s.get("attempts") or s.get("waiting") == "等代理回報") >= 2


def test_nothing_to_export_and_too_many_batches_are_explained_after_the_job(opened):
    backend, tmp = opened
    backend.setBatchLimit(1)
    backend.MAX_BATCH_FILES = 2
    assert backend.start_all_batches(str(tmp))
    _wait(backend, lambda: not backend.job)
    assert "一次寫太多檔案了" in backend._notice and not backend._store.fix_batches(backend._project_path)


def test_a_mark_during_the_export_is_kept(opened, monkeypatch):
    """匯出的期間標記了一個問題:背景算好的清單已經過時,改成當場重算,標記不會被蓋掉。"""
    from codereview.desktop.backend import Backend
    from codereview.reports import fixreport

    backend, tmp = opened
    monkeypatch.setattr(Backend, "_ask_target", lambda self, *a, **k: str(tmp / "plan.md"))
    _slow(monkeypatch, fixreport, "worksheet")
    backend.exportFixPlan()
    fingerprint = backend._rows[-1]["fingerprint"]
    backend.markFinding(fingerprint, "false_positive", "測試:匯出的期間標記")
    _wait(backend, lambda: not backend.job)
    assert next(d for d in backend._rows if d["fingerprint"] == fingerprint)["mark"] == "false_positive"
    assert backend._loop["states"][fingerprint].get("waiting") != "等代理回報"
    assert (tmp / "plan.md").is_file() and backend._store.fix_batches(backend._project_path)


def test_ready_loop_is_used_only_when_nothing_changed(opened):
    backend, _tmp = opened
    revs = backend._loop_revs()
    ready = backend._loop_after(revs)
    before = backend._loop_rev
    backend._refresh_loop(ready)
    assert backend._loop_rev == before + 1 and backend._cache["loopThreads"][1] is ready["threads"]
    backend._refresh_loop(ready)                         # 版本已經變了:不用舊的結果,當場重算
    assert backend._cache["loopThreads"][1] is not ready["threads"]


# ---------------------------------------------------------------- 大的 HTML 報告變輕
def _big_findings(count: int) -> list[dict]:
    long_body = "\n".join(f"    value_{i} = compute('{i}') & mask  # <step {i}>" for i in range(80))
    rows = []
    for i in range(count):
        rows.append({"fingerprint": f"fp{i}", "rule_id": "CPLX002" if i % 2 else "B602", "severity": "medium",
                     "file_path": f"pkg/m{i % 3}.py", "line_start": i + 1, "title": f"title {i}",
                     "message": f"message {i}", "risk": f"risk of {'CPLX002' if i % 2 else 'B602'}",
                     "suggestion": "split it", "cwe": "", "snippet": long_body if i % 2 else "subprocess.call(x, shell=True)",
                     "verified": True, "mark": ""})
    return rows


def test_lighten_keeps_every_finding_and_points_to_the_full_snippet():
    from codereview.reports import html

    rows = _big_findings(9)
    light = html.lighten(rows)
    assert [f["fingerprint"] for f in light] == [f["fingerprint"] for f in rows]
    assert [(f["title"], f["message"]) for f in light] == [(f["title"], f["message"]) for f in rows]
    first_long = light[1]
    assert first_long["snippet_cut"] == 80 and first_long["snippet"].count("\n") == html.SNIPPET_LINES - 1
    assert rows[1]["snippet"].startswith(first_long["snippet"])
    assert light[7]["snippet_same"] == "pkg/m1.py:2" and not light[7]["snippet"]      # 同一個檔案、同一段:只放第一次
    assert light[4].get("snippet_same") is None or light[4]["snippet_same"] != "pkg/m1.py:2"
    assert all(f["shared"] for f in light)                                           # 同一個規則的說明都一樣
    assert {n["rule_id"] for n in html.rule_notes(light)} == {"B602", "CPLX002"}
    wide = html.lighten([{**rows[0], "snippet": "x" * 5000}])[0]
    assert len(wide["snippet"]) == html.LINE_CHARS + 1 and wide["snippet_cut"] == 1


def test_a_rule_with_different_texts_keeps_them_on_each_finding():
    from codereview.reports import html

    rows = _big_findings(4)
    rows[2] = {**rows[2], "risk": "a different risk"}
    light = html.lighten(rows)
    assert light[0]["shared"] and not light[2].get("shared")


@pytest.mark.parametrize("language", ["zh_TW", "en", "zh_CN"])
def test_big_report_is_lighter_and_small_report_is_unchanged(store, tmp_path, monkeypatch, language):
    from codereview.reports import html
    from codereview.scan import ScanOptions, run_scan

    root = tmp_path / "proj"
    root.mkdir()
    body = "\n".join(f"    if x == {i}:\n        return '{i}'  # \"<{i}>\"" for i in range(60))
    for i in range(6):
        (root / f"m{i}.py").write_text(f"import subprocess\n\n\ndef f{i}(x):\n    subprocess.call(x, shell=True)\n{body}\n"
                                       "    return eval(x)\n", encoding="utf-8")
    scan_id = run_scan(root, store, "quick", options=ScanOptions(behaviour=False, run_tests=False)).scan_id
    small = html.render_report(html.build_report_context(store, scan_id, language), language=language)
    for marker in ("snippet_same", "規則說明", "Rule notes", "片段很長", "Long snippet", "报告做得比较轻", "報告做得比較輕"):
        assert marker not in small
    monkeypatch.setattr(html, "LIGHT_AT", 3)
    context = html.build_report_context(store, scan_id, language)
    assert context["light"] and context["rule_notes"]
    big = html.render_report(context, language=language)
    assert len(big.encode()) < len(small.encode())
    findings = store.findings_of(scan_id)
    assert big.count("<details><summary>") == small.count("<details><summary>") == len(findings)
    for f in findings:                                       # 每個問題的位置都還在
        assert f"{f['file_path']}:{f['line_start']}<br>" in big
    assert ("Rule notes" if language == "en" else "規則說明" if language == "zh_TW" else "规则说明") in big
    assert ("Long snippet" if language == "en" else "片段很長" if language == "zh_TW" else "片段很长") in big
    assert big.count("&#39;") < small.count("&#39;")                                    # 片段裡的引號不再跳脫
    assert "&lt;5&gt;" in big and "<5>" not in big                                       # < > 仍然跳脫


def test_light_snippets_cannot_break_out_of_pre():
    from codereview.reports import html

    text = html._pre_text("</pre><script>alert(1)</script> & 'quote' \"double\"")
    assert "<script>" not in text and "&lt;/pre&gt;" in text and "&amp;" in text and "'quote'" in text


# ---------------------------------------------------------------- 命令列 --lang
USER_DATA = {"snippet", "file_path", "root_path", "symbol", "uri", "fingerprint", "path", "location"}


def _cjk_outside_user_data(value, key="") -> list[str]:
    if key in USER_DATA:
        return []
    if isinstance(value, dict):
        return [hit for k, v in value.items() for hit in _cjk_outside_user_data(v, k)]
    if isinstance(value, list):
        return [hit for v in value for hit in _cjk_outside_user_data(v, key)]
    return [f"{key}: {value}"] if isinstance(value, str) and CJK.search(value) else []


def _cli(project: Path, out: Path, db: Path, *extra) -> tuple[int, str]:
    from codereview import cli

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = cli.main(["scan", str(project), "--mode", "quick", "--db", str(db), "--json", str(out / "r.json"),
                         "--sarif", str(out / "r.sarif"), *extra])
    return code, buffer.getvalue()


@pytest.fixture
def cli_project(sample_project, tmp_path, monkeypatch):
    monkeypatch.setenv("CODEREVIEW_HOME", str(tmp_path / "home"))
    return sample_project


def test_cli_english_json_sarif_and_console_have_no_chinese(cli_project, tmp_path):
    out = tmp_path / "en"
    code, console = _cli(cli_project, out, tmp_path / "db.sqlite", "--lang", "en")
    assert code == 0
    lines = [line for line in console.splitlines() if not line.startswith("Report: ")]
    assert not [line for line in lines if CJK.search(line)], console
    for phrase in ("[running] Discovering files", "Health score: ", "Findings: ", "Quality gate: ",
                   "Source left unchanged: Yes"):
        assert phrase in console
    data = json.loads((out / "r.json").read_text(encoding="utf-8"))
    assert not _cjk_outside_user_data(data), _cjk_outside_user_data(data)[:5]
    assert data["gate"]["result"] in ("pass", "warn", "fail") and data["findings"][0]["rule_id"]
    sarif = json.loads((out / "r.sarif").read_text(encoding="utf-8"))
    assert not _cjk_outside_user_data(sarif), _cjk_outside_user_data(sarif)[:5]

    # 改一個檔案再檢測一次:和上一次比的「已修好」也是英文
    (cli_project / "app" / "service.py").write_text("def ok():\n    return 1\n", encoding="utf-8")
    code, console = _cli(cli_project, out, tmp_path / "db.sqlite", "--lang", "en", "--changed")
    data = json.loads((out / "r.json").read_text(encoding="utf-8"))
    assert data["diff"]["fixed"] and not _cjk_outside_user_data(data)
    assert "Compared with the previous scan: " in console and "[scope] Checking only the changes: " in console
    assert not [line for line in console.splitlines() if CJK.search(line) and not line.startswith("Report: ")]


def test_cli_sarif_in_english_is_still_valid_and_keeps_rule_ids(cli_project, tmp_path):
    from codereview.reports import exports
    from codereview.storage.db import Store

    _cli(cli_project, tmp_path / "zh", tmp_path / "db.sqlite")
    store = Store(f"sqlite:///{(tmp_path / 'db.sqlite').as_posix()}")
    scan_id = store.latest_scan_id(cli_project.resolve())
    chinese, english = exports.scan_sarif(store, scan_id), exports.scan_sarif(store, scan_id, "en")
    for doc in (chinese, english):
        run = doc["runs"][0]
        assert doc["version"] == "2.1.0" and doc["$schema"].endswith("sarif-2.1.0.json")
        assert run["tool"]["driver"]["name"] == "CodeReviewApp"
        assert {r["ruleId"] for r in run["results"]} == {rule["id"] for rule in run["tool"]["driver"]["rules"]}
        for result in run["results"]:
            assert result["message"]["text"] and result["level"] in ("error", "warning", "note")
            assert result["locations"][0]["physicalLocation"]["region"]["startLine"] >= 1
        for rule in run["tool"]["driver"]["rules"]:
            assert rule["shortDescription"]["text"] and rule["fullDescription"]["text"]
    strip = lambda doc: [(r["ruleId"], r["level"], r["partialFingerprints"], r["locations"]) for r in doc["runs"][0]["results"]]
    assert strip(chinese) == strip(english)
    assert [r["id"] for r in chinese["runs"][0]["tool"]["driver"]["rules"]] == \
        [r["id"] for r in english["runs"][0]["tool"]["driver"]["rules"]]


def test_cli_traditional_chinese_output_is_unchanged(cli_project, tmp_path):
    from codereview.reports import exports
    from codereview.storage.db import Store

    code, console = _cli(cli_project, tmp_path / "zh", tmp_path / "db.sqlite")
    assert code == 0
    for phrase in ("[進行中] 探索檔案", "健康分數:", "問題數:", "品質門檻:", "原始碼未被修改:是", "報告:"):
        assert phrase in console
    store = Store(f"sqlite:///{(tmp_path / 'db.sqlite').as_posix()}")
    scan_id = store.latest_scan_id(cli_project.resolve())
    written = json.loads((tmp_path / "zh" / "r.json").read_text(encoding="utf-8"))
    assert exports.scan_json(store, scan_id) == exports.scan_json(store, scan_id, "zh_TW")
    assert written["findings"] == json.loads(json.dumps(exports.scan_json(store, scan_id)["findings"], ensure_ascii=False))
    assert any(CJK.search(f["title"]) for f in written["findings"])          # 繁體中文的標題照舊
    assert exports.scan_sarif(store, scan_id) == exports.scan_sarif(store, scan_id, "zh_TW")


def test_cli_text_lines_and_stages():
    from codereview import cli_text

    assert cli_text.line("zh_TW", "問題數:{}", 3) == "問題數:3"
    assert cli_text.line("en", "問題數:{}", 3) == "Findings: 3"
    assert cli_text.line("en", "[基準] 記下 {} 個還沒處理的問題:{}", 1, "b.json") == "[baseline] Recorded 1 open finding: b.json"
    assert cli_text.stage("en", "AI 審查 2/5:app/中文.py") == "AI review 2/5: app/中文.py"       # 路徑照原樣
    assert cli_text.stage("en", "儲存結果") == "Saving results" and cli_text.stage("zh_TW", "儲存結果") == "儲存結果"
    assert cli_text.message("en", "看不懂要比較的分支名稱:-x") == "Cannot read the branch name to compare: -x"
    assert cli_text.message("en", "別的說明") == "別的說明"                                  # 比對不到照原文
    assert cli_text.line("en", "沒有翻譯的句型 {}", 1) == "沒有翻譯的句型 1"
