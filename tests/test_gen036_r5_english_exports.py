"""第 36 代 R5-1:英文介面匯出、存下來的東西都是英文。

1. HTML 報告:樣本專案 demo_shop 的英文報告裡,除了允許的例外,沒有中日韓文字。
   允許的例外(都是使用者的東西,翻譯就不是原文了):
   - <pre> 與 <code> 裡逐字引用的程式碼片段;
   - 從專案來的名稱:專案資料夾的路徑、檔案路徑(測試先把它們拿掉);
   - AI 寫的文字(檢測當時的語言,不翻譯;測試不連 AI,所以不會出現)。
2. 預設的匯出檔名:English 用英文,繁體中文照舊。
3. 檔案對話框的標題跟著介面語言(ui/i18n/backend_<代碼>.json)。
4. 「花了多久」跟著介面語言。
"""
from __future__ import annotations

import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from factories import FIXTURES

ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(r"[　-〿぀-ヿ㐀-䶿一-鿿가-힯＀-￯]")


def _leftovers(html: str, project_texts: list[str]) -> list[str]:
    """英文報告裡還有中日韓文字的行(拿掉允許的例外之後)。"""
    html = re.sub(r"<pre\b.*?</pre>|<code\b.*?</code>", "", html, flags=re.S)
    for text in sorted(project_texts, key=len, reverse=True):
        if text:
            html = html.replace(text, "")
    return [line.strip()[:160] for line in html.splitlines() if CJK.search(line)]


@pytest.fixture
def demo_scan(store, tmp_path):
    from codereview.scan import ScanOptions, run_scan

    project = tmp_path / "demo_shop"
    shutil.copytree(FIXTURES / "demo_shop", project)
    scan_id = run_scan(project, store, "standard", options=ScanOptions(behaviour=False, run_tests=False)).scan_id
    return project, scan_id


def test_english_report_of_the_sample_project_has_no_chinese(store, demo_scan):
    from codereview.reports.html import build_report_context, render_report

    project, scan_id = demo_scan
    english = render_report(build_report_context(store, scan_id, "en"), language="en")
    paths = [str(project), project.as_posix(), *(f["path"] for f in store.files_of(scan_id))]
    assert not _leftovers(english, paths)
    # 原本還是中文的幾種句子
    assert "Line 5 contains AWS access key (the value is masked)." in english
    assert "Route parameter name reaches open() on line 23" in english
    # 第 38 代 R4-1:api.py 同一行 Bandit 與資料流的兩個重複合成一個,9 個變 7 個
    assert "lines, 7 finding(s), imported by 1 file(s)" in english
    assert "(whole project)" in english and "Module architecture diagram" in english
    assert "weighted findings ÷ thousands of lines" in english and "built-in" in english
    # 繁體中文的報告不受影響
    chinese = render_report(build_report_context(store, scan_id))
    assert "第 5 行出現AWS 存取金鑰(內容已遮罩)。" in chinese and "個問題,1 個檔案匯入它" in chinese
    assert "(整個專案)" in chinese and 'aria-label="模組架構圖"' in chinese


def test_report_trust_section_sentences_in_english():
    from codereview.reports.html import _trust_english

    trust = {"score": {"formula": "中文"}, "egress": {"destination": "Anthropic 的雲端服務(程式碼會離開這台電腦)",
                                                       "masked": {"secret": 2, "email": 1}},
             "units": {"styleLabel": "單體:一個可以部署的單位",
                       "limits": ["透過訊息佇列傳遞的資料不會出現在資料流分析裡:發送端與接收端被當成沒有關係。",
                                  "循環依賴的檢查只看得到程式之間的匯入,看不到服務之間互相呼叫形成的循環。"]},
             "provenance_diff": ["上次有執行 bandit,這次沒有。", "排除的資料夾和上次不同。", "檢查規則有增減。"]}
    out = _trust_english(trust)
    text = json.dumps(out, ensure_ascii=False)
    assert not CJK.search(text), text
    assert out["masked"] == "passwords and keys 2, email addresses 1"
    assert out["provenance_diff"] == ["bandit ran last time but not this time. Excluded folders changed since last time. "
                                      "Checks were added or removed."]


def test_report_templates_really_exist_in_the_code(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    import notice_templates

    from codereview.desktop.report_en import REPORT, REPORT_PARTS

    source = notice_templates.source_templates()
    assert not [t for t in REPORT if t not in source]
    for template, english in {**REPORT, **REPORT_PARTS}.items():
        assert {int(i) for i in re.findall(r"\{(\d)\}", english)} == set(range(template.count("{}"))), template
        assert not CJK.search(english), template


def test_svg_words_follow_the_language():
    from codereview.reports.exports import graph_svg, neuro_svg

    assert neuro_svg({"nodes": []}, "en") == "<p>No files to draw.</p>"
    assert neuro_svg({"nodes": []}) == "<p>沒有可以畫的檔案。</p>"
    assert graph_svg({"nodes": []}, "en") == "<p>No modules to draw.</p>"


# ---------------------------------------------------------------- 檔名與對話框標題
@pytest.fixture
def opened(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication, QFileDialog

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    (project / "app.py").write_text("def f(a):\n    return eval(a)\n", encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    asked: list[tuple[str, str]] = []
    # 對話框不真的打開:記下標題與預設檔名,當成使用者按了取消
    monkeypatch.setattr(QFileDialog, "getSaveFileName", staticmethod(lambda _p, title, default, *_a: (asked.append((title, default)), ("", ""))[1]))
    monkeypatch.setattr(QFileDialog, "getOpenFileName", staticmethod(lambda _p, title, folder, *a: (asked.append((title, a[0] if a else "")), ("", ""))[1]))
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", staticmethod(lambda _p, title, *_a: (asked.append((title, "")), "")[1]))
    return backend, asked


EXPORTS = ("exportCsv", "exportXlsx", "exportPdf", "exportJson", "exportDiagnostics", "backupData", "exportAudit",
           "exportControlTable", "restoreData", "importFixReport", "importSarif", "browseFolder", "addProject",
           "exportTrials")


def _ask_all(backend, asked) -> list[tuple[str, str]]:
    asked.clear()
    for name in EXPORTS:
        getattr(backend, name)()
    backend.exportLoopReport("progress")
    return list(asked)


def test_dialog_titles_and_file_names_follow_the_language(opened):
    backend, asked = opened
    backend.setLanguage("en")
    english = _ask_all(backend, asked)
    assert len(english) == len(EXPORTS) + 1
    leftovers = [(title, Path(name).name) for title, name in english if CJK.search(title) or CJK.search(Path(name).name)]
    assert not leftovers, leftovers
    names = [Path(name).name for _title, name in english]
    titles = [title for title, _name in english]
    scan = backend.scanId
    assert "proj_scan_%d.csv" % scan in names
    assert any(re.fullmatch(rf"proj_scan_{scan}_.+\.xlsx", n) for n in names)
    assert any(re.fullmatch(r"Argus_diagnostics_\d{8}_\d{6}\.zip", n) for n in names)
    assert any(re.fullmatch(r"Argus_backup_\d{8}_\d{6}\.zip", n) for n in names)
    assert any(n.startswith("Argus_audit_log_") for n in names)
    assert any(n.startswith("proj_Fix_progress_summary_") for n in names)
    assert "Export findings" in titles and "Import an AI agent's fix report" in titles
    assert "Export Fix progress summary" in titles
    assert "Markdown (*.md);;All files (*)" in names

    backend.setLanguage("zh_TW")
    chinese = _ask_all(backend, asked)
    names = [Path(name).name for _title, name in chinese]
    titles = [title for title, _name in chinese]
    assert "proj_檢測_%d.csv" % scan in names and any(n.startswith("Argus_診斷包_") for n in names)
    assert any(n.startswith("Argus_備份_") for n in names) and any(n.startswith(f"proj_檢測第{scan}次_") for n in names)
    assert "匯出問題清單" in titles and "匯入 AI 代理的修改回報" in titles and "匯出修改進度總表" in titles


def test_dialog_titles_use_the_compiled_translation(opened):
    """真正的介面:翻譯檔(.qm)裡的 Backend 情境就有這些標題,日文介面看到日文。"""
    from codereview.desktop.i18n import Translations

    backend, asked = opened
    backend._i18n = Translations(ROOT / "ui")
    backend.setLanguage("ja")
    try:
        assert backend._dialog("匯出問題清單") == "問題一覧をエクスポート"
        assert backend._dialog("匯出延伸修改包(第 {} 輪,{} 個問題)", 2, 5) == "追加の修正パックをエクスポート(第 2 ラウンド、5 件)"
    finally:
        backend.setLanguage("zh_TW")


def test_every_dialog_title_has_a_translation():
    from codereview.desktop.backend import FILE_DIALOG_LABELS

    for code in ("en", "ja", "ko", "es", "fr", "de", "pt_BR"):
        table = json.loads((ROOT / "ui" / "i18n" / f"backend_{code}.json").read_text(encoding="utf-8"))
        missing = [t for t in FILE_DIALOG_LABELS if t not in table]
        assert not missing, (code, missing)
        assert all(table[t].count("{}") == t.count("{}") for t in FILE_DIALOG_LABELS), code
    # 程式裡每一個檔案對話框的標題都要列在 FILE_DIALOG_LABELS(用 self._dialog 包起來)
    source = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    raw = re.findall(r'QFileDialog\.get\w+\(None, "', source) + re.findall(r'_ask_target\(f?"', source)
    assert len(raw) == len(re.findall(r'_ask_target\("', source)), "對話框的標題要用 self._dialog(…) 翻譯"
    for title in re.findall(r'_ask_target\("([^"]+)"', source):
        assert title in FILE_DIALOG_LABELS, title


# ---------------------------------------------------------------- 花了多久
def test_duration_text_per_language():
    from codereview.storage.db import duration_text

    assert duration_text(8) == "8 秒" and duration_text(185) == "3 分 05 秒" and duration_text(4320) == "1 小時 12 分"
    assert duration_text(8, "en") == "8 sec" and duration_text(185, "en") == "3 min 05 sec"
    assert duration_text(4320, "en") == "1 hr 12 min" and duration_text(4320, "zh_CN") == "1 小时 12 分"


def test_history_and_last_duration_follow_the_language(opened):
    backend, _asked = opened
    backend.setLanguage("en")
    assert backend.property("lastDuration").endswith("sec")
    rows = backend.property("history")
    assert rows and all(not CJK.search(row["duration"]) for row in rows)
    runs = [r for r in backend._store.scans_of(backend._project_path)]
    assert runs
    backend.setLanguage("zh_TW")
    assert backend.property("lastDuration").endswith("秒")
    assert all(row["duration"].endswith(("秒", "分")) for row in backend.property("history"))


def test_tools_collect_the_dialog_labels(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))
    sys.modules.pop("backend_labels", None)
    import backend_labels

    collected = backend_labels.collect()
    assert "匯出問題清單" in collected and "匯入 AI 代理的修改回報" in collected
