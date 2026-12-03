"""第 36 代 R9-1:多語言樣式規則、設定與部署檔、資料流等內建規則的標題、說明、風險、建議都有英文。

1. 多語言範例專案(tests/fixtures/polyglot)快速檢測後的英文 HTML 報告,除了允許的例外(和
   test_gen036_r5_english_exports.py 一樣:<pre>/<code> 裡的程式碼片段、專案路徑與檔案路徑)以外沒有中日韓文字。
2. 規則檔(patterns.py、config_checks.py、infra_checks.py、dataflow/taint_lite.py)裡每一句給人看的中文
   (不算說明文件字串與 f 字串的片段)都翻得出英文,以後加規則忘了補英文會在這裡被抓到。
"""
from __future__ import annotations

import ast
import re
import shutil
import sys
from pathlib import Path

import pytest
from factories import FIXTURES
from test_gen036_r5_english_exports import CJK, _leftovers

ROOT = Path(__file__).resolve().parents[1]
RULE_FILES = ("analyzers/patterns.py", "analyzers/config_checks.py", "analyzers/infra_checks.py",
              "dataflow/taint_lite.py")
# 還沒有英文的規則文字(加進來要附 TODO 與原因);目前全部都有英文
NOT_YET: set[str] = set()


@pytest.fixture
def polyglot_scan(store, tmp_path, monkeypatch):
    from codereview.scan import ScanOptions, run_scan

    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    project = tmp_path / "polyglot"
    shutil.copytree(FIXTURES / "polyglot", project)
    result = run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    return project, result


def test_english_report_of_the_polyglot_project_has_no_chinese(store, polyglot_scan):
    from codereview.reports.html import build_report_context, render_report

    project, result = polyglot_scan
    english = render_report(build_report_context(store, result.scan_id, "en"), language="en")
    paths = [str(project), project.as_posix(), *(f["path"] for f in store.files_of(result.scan_id))]
    leftovers = [line for line in _leftovers(english, paths) if not any(text in line for text in NOT_YET)]
    assert not leftovers, leftovers[:20]
    # 幾種規則確實換成英文(檢測到的規則多,這裡挑設定檔、樣式比對、資料流各幾條)
    for text in ("Container runs in privileged mode", "Line 4: container runs in privileged mode.",
                 "matches the “SQL built by string concatenation” pattern",
                 "A user can rewrite the query and read, change or delete data (SQL injection).",
                 "Merge conflict markers left in the file", "This file has 1 setting(s) that look like a password"):
        assert text in english, text
    # 繁體中文的報告照舊
    chinese = render_report(build_report_context(store, result.scan_id))
    assert "容器以特權模式執行" in chinese and "用字串組合 SQL" in chinese


def _rule_texts(relative: str) -> list[str]:
    """一個規則檔裡給人看的中文樣板:字串與 f 字串(值寫成 {}),不算說明文件字串與 f 字串裡面的片段。"""
    sys.path.insert(0, str(ROOT / "tools"))
    import notice_templates

    tree = ast.parse((ROOT / "src" / "codereview" / relative).read_text(encoding="utf-8"))
    skip: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                skip.add(id(first.value))
        if isinstance(node, ast.JoinedStr):
            skip.update(id(part) for part in ast.walk(node) if part is not node)
    texts = []
    for node in ast.walk(tree):
        if id(node) in skip:
            continue
        if isinstance(node, ast.JoinedStr) or (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            texts += [t for t in notice_templates._templates(node) if CJK.search(t)]
    return texts


@pytest.mark.parametrize("relative", RULE_FILES)
def test_every_rule_text_has_english(relative):
    from codereview.desktop.sentences import _part, finding_text, finding_title

    texts = _rule_texts(relative)
    assert len(texts) > 10, relative
    missing = []
    for text in texts:
        sample = text.replace("{}", "7")
        english = [finding_title(sample, "en"), finding_text(sample, "en"), _part(sample, "TITLE_PARTS") or sample]
        if all(CJK.search(e) for e in english) and text not in NOT_YET:   # 說明裡組出來的值(資料流的來源)查 TITLE_PARTS
            missing.append(text)
    assert not missing, missing


def test_titles_in_line_messages_read_naturally():
    """「第 N 行:標題」的說明:標題在句中變成小寫開頭,專有名詞開頭的標題改寫過,不會變成 nginx、azure。"""
    from codereview.desktop.sentences import finding_text

    assert finding_text("第 3 行:Nginx 會列出資料夾裡的檔案。", "en") == "Line 3: directory listing is on in Nginx."
    assert finding_text("第 9 行:Azure 的資源開放公開存取。", "en") == "Line 9: public access enabled on an Azure resource."
    assert finding_text("第 2 行:API 金鑰放在網址的查詢參數裡。", "en") == "Line 2: API key sent in the URL query string."
    assert not re.search(r"\b(?:nginx|azure|apache|bicep)\b", " ".join(
        finding_text(f"第 1 行:{title}。", "en") for title in ("Nginx 允許舊的 TLS 版本", "Bicep 允許舊的 TLS 版本",
                                                              "Apache 讓整個磁碟都可以被存取")))
