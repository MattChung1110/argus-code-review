"""R2-2(第 36 代):匯入修改回報的對話框、信任詢問、AI 測試連線在英文介面用英文。

- 每一個 verify()、parse_report()、decode_report()、review_claims() 與 Backend.load_fix_report() 給畫面的句子樣板
  (從程式收集,做法同 tools/notice_templates.py)都要有英文(fixreport_en.py)。
- 用樣本專案 demo_shop 走一遍:匯出修改包、寫一份回報(一個不實的已修正、一個沒寫理由的誤報、一個未處理)、
  匯入,英文介面的對話框裡不能有中文;存起來的仍是中文原句。
"""
from __future__ import annotations

import ast
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HAN = re.compile(r"[一-鿿]")
# 這些函式裡要給使用者看的句子:回傳值、append(...)、"note"/"ai" 欄位、lead/note 變數、aiSummary=
FIXREPORT_FUNCS = {"_item_problem", "parse_report", "version_note", "_report_meta", "evidence_gaps", "_verify_fixed",
                   "_verify_mark", "_verify", "review_claims", "decode_report"}
BACKEND_FUNCS = {"load_fix_report", "_match_batch_commits", "_on_claims_reviewed"}
SHOWN_KEYS = {"note", "ai"}


def _templates(node: ast.AST) -> list[str]:
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import notice_templates
    finally:
        sys.path.remove(str(ROOT / "tools"))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Dict):
        return [t for value in node.func.value.values for t in _templates(value)]           # {...}.get(鍵, "")
    if isinstance(node, (ast.Tuple, ast.List)):
        return [t for elt in node.elts for t in _templates(elt)]
    if isinstance(node, ast.IfExp):
        return _templates(node.body) + _templates(node.orelse)
    return notice_templates._templates(node)


def _shown(node: ast.AST) -> list[ast.AST]:
    """一個節點裡會給使用者看的字串運算式。"""
    if isinstance(node, ast.Return) and node.value is not None:
        return [node.value]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "append" and node.args:
        return [node.args[0]]
    if isinstance(node, ast.Dict):
        return [v for k, v in zip(node.keys, node.values)
                if isinstance(k, ast.Constant) and (k.value in SHOWN_KEYS or k.value == "problems")]
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id in ("lead", "note"):
                return [node.value]
            if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value in SHOWN_KEYS:
                return [node.value]
    if isinstance(node, ast.keyword) and node.arg == "aiSummary":
        return [node.value]
    return []


def collect(path: Path, names: set[str]) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: list[str] = []
    for func in ast.walk(tree):
        if not isinstance(func, ast.FunctionDef) or func.name not in names:
            continue
        for node in ast.walk(func):
            for value in _shown(node):
                for text in _templates(value):
                    if HAN.search(text) and text not in found:
                        found.append(text)
    return found


def test_every_fix_report_sentence_has_english():
    from codereview.desktop.fixreport_en import FIXREPORT, FIXREPORT_PARTS

    templates = collect(ROOT / "src/codereview/reports/fixreport.py", FIXREPORT_FUNCS)
    templates += collect(ROOT / "src/codereview/desktop/backend.py", BACKEND_FUNCS)
    assert len(templates) >= 40
    missing = [t for t in templates if t not in FIXREPORT and t not in FIXREPORT_PARTS]
    assert not missing, f"fixreport_en.py 少了這些句子的英文:{missing}"


def test_every_trust_reason_and_ai_test_message_has_english():
    from codereview.desktop.backend import Backend
    from codereview.desktop.fixreport_en import DIALOG

    assert set(Backend.TRUST_REASONS.values()) <= set(DIALOG)
    messages = collect(ROOT / "src/codereview/desktop/maintenance.py", {"test_ai", "test_other"})
    missing = [t for t in messages if t not in DIALOG]
    assert not missing, missing


def test_english_tables_keep_values_and_have_no_chinese():
    from codereview.desktop import fixreport_en

    for name in ("FIXREPORT", "FIXREPORT_PARTS", "DIALOG", "DIALOG_PARTS"):
        for template, english in getattr(fixreport_en, name).items():
            assert {int(i) for i in re.findall(r"\{(\d)\}", english)} == set(range(template.count("{}"))), template
            assert not HAN.search(english), template
    assert not any(HAN.search(v) for v in fixreport_en.LABELS.values() if v) and not any(HAN.search(w) for w in fixreport_en.OUTCOME)


def test_composed_notes_translate_with_their_parts():
    from codereview.desktop.sentences import table_text

    def en(text):
        return table_text(text, "en", "FIXREPORT", "FIXREPORT_PARTS")

    assert en("被標記的那一行已經改了。但證據不足:沒有寫根本原因、沒有測試結果。先重新檢測;問題還在的話,下一輪請代理補上。") == (
        "The flagged line has changed. But evidence is missing: the root cause, test results. "
        "Scan again first; if the issue is still there, ask the agent to add it next round.")
    assert en("但證據不足:沒有測試結果。先重新檢測;問題還在的話,下一輪請代理補上。").startswith("Evidence is missing: test results.")
    assert en("回報說是誤報,但理由太短或沒寫(至少 10 個字),不採用。").startswith("Reported as a false positive, but")
    assert en("shop/api.py 沒有改,但代理改了 a.py、b.py。證據齊全(根本原因、怎麼改、修改的檔案、測試)。重新檢測後問題消失才算修好。") \
        .startswith("shop/api.py is unchanged, but the agent changed a.py, b.py. The evidence is complete")
    assert table_text("現在是離線模式,不連 Anthropic。", "en", "DIALOG", "DIALOG_PARTS") == "Offline mode is on, so Anthropic is not contacted."
    assert table_text("代理沒有處理這個問題,退回下一輪。", "zh_TW", "FIXREPORT", "FIXREPORT_PARTS") == "代理沒有處理這個問題,退回下一輪。"


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def _shown_text(report: dict) -> list[str]:
    """對話框上會出現的後端文字(代理自己寫的理由、怎麼改是資料,不算)。"""
    # 引號裡的是檔名(修改包的檔名由匯出決定,不是這裡要翻的句子)
    out = [re.sub(r"“[^”]*”", "", p) for p in report.get("problems", [])] + [report.get("aiSummary", "")]
    for item in report.get("items", []):
        out += [item.get(k, "") for k in ("title", "note", "claimedLabel", "adviceLabel", "ai")]
        out.append(re.sub(r"(Changed |How: |Reason: |Tests: ).*?(?=; |$)", "", item.get("outcome", "")))
    return out


def test_sample_flow_import_dialog_is_english(qt_app, store, tmp_path):
    from test_desktop import _scan

    from codereview import sample
    from codereview.desktop.backend import Backend
    from codereview.reports import fixreport

    project = sample.install(tmp_path / "samples")
    backend = Backend(store)
    _scan(backend, project)
    plan = tmp_path / "out" / "plan.md"
    plan.parent.mkdir()
    template = Path(backend.write_fix_plan(str(plan))).read_text(encoding="utf-8")
    items = fixreport.parse_report(template)["items"]
    assert len(items) >= 3
    first, second, third = (item["fingerprint"] for item in items[:3])
    filled = (template
              .replace(f"- 指紋:{first}\n- 結論:未處理",                  # 說已修正,其實檔案沒改
                       f"- 指紋:{first}\n- 結論:已修正\n- 怎麼改:改用參數化查詢\n- 修改的檔案:shop/api.py", 1)
              .replace(f"- 指紋:{second}\n- 結論:未處理", f"- 指紋:{second}\n- 結論:誤報", 1))   # 誤報,沒寫理由
    wrong_name = tmp_path / "out" / "my_report.md"                       # 檔名不對、沒有填開工確認
    wrong_name.write_text(filled, encoding="utf-8")

    report = backend.load_fix_report(str(wrong_name))
    results = {r["fingerprint"]: r for r in report["items"]}
    assert results[first]["verdict"] == "rejected" and results[second]["verdict"] == "rejected"
    assert results[third]["verdict"] == "skip" and results[third]["claimedLabel"] == "未處理"
    assert any("檔名不是" in p for p in report["problems"]) and any("開工確認" in p for p in report["problems"])

    backend.setLanguage("en")
    try:
        shown = backend.property("importReport")
        leftover = [t for t in _shown_text(shown) if HAN.search(t or "")]
        assert not leftover, leftover
        english = {r["fingerprint"]: r for r in shown["items"]}
        assert english[third]["claimedLabel"] == "Not handled"
        assert english[third]["note"] == "The agent did not handle this issue; sent back to the next round."
        assert english[first]["note"].startswith("Reported as fixed, but shop/api.py")
        assert english[first]["outcome"].startswith("Changed shop/api.py; How: ")
        assert any(p.startswith("The file name is not") for p in shown["problems"])
        # 存起來的、套用與稽核用的仍是中文原句
        stored = {r["fingerprint"]: r for r in backend._import_report["items"]}
        assert stored[first]["note"].startswith("回報說已修正") and stored[third]["claimedLabel"] == "未處理"
    finally:
        backend.setLanguage("zh_TW")
    assert backend.property("importReport")["problems"] == backend._import_report["problems"]


def test_import_dialog_offers_ai_check_only_with_a_key(qt_app, store, tmp_path, monkeypatch):
    from codereview.desktop import backend as backend_module
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    monkeypatch.setattr(backend_module, "claude_credentials_found", lambda: False)
    settings = Settings(tmp_path / "settings.json")
    settings.update(provider="claude")
    report = tmp_path / "r.md"
    report.write_text("## T001\n- 指紋:ffff\n- 結論:未處理\n", encoding="utf-8")
    backend = Backend(store, settings=settings)
    assert backend.load_fix_report(str(report))["aiReady"] is False            # 沒有金鑰:按鈕與說明都不出現
    monkeypatch.setattr(backend_module, "claude_credentials_found", lambda: True)
    assert backend.load_fix_report(str(report))["aiReady"] is True


def test_trust_reason_and_ai_test_follow_the_language(qt_app, store, tmp_path):
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend._project_path = str(tmp_path)
    backend._trust_request = {"kind": "ui", "reason": Backend.TRUST_REASONS["ui"], "project": "x"}
    backend._ai_test = {"ok": False, "text": "現在是離線模式,不連 OpenRouter。", "state": "done"}
    backend.setLanguage("en")
    try:
        assert backend.property("trustRequest")["reason"].startswith("The feature map loads the project's own QML")
        assert backend.property("aiTest")["text"] == "Offline mode is on, so OpenRouter is not contacted."
    finally:
        backend.setLanguage("zh_TW")
    assert backend.property("trustRequest")["reason"] == Backend.TRUST_REASONS["ui"]
