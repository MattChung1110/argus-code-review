"""第 36 代 R7-1:走查剩下的問題。

1. 檢測台(英文):選項不會被擠到分隔線下面看不到;「還沒檢測過」不說三次;右上角的建議與下方的範圍說明翻成英文。
2. 修改紀錄:代理的結論(已修正、未處理…)在英文介面用英文;Backend 翻譯檔每種語言都有這兩個標籤。
3. AI 複核代理的回答:說明用介面語言寫(只檢查送出去的提示,不真的呼叫 AI)。
4. 第一次檢測的建議問題不問「這一版新出現的 N 個問題」。
5. 資料流 2D:測試檔排在正式程式後面、可以不畫;欄位折行放進可用的寬度。
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from types import SimpleNamespace

from codereview import ask_suggest
from codereview.ai.providers import FakeProvider
from codereview.desktop import flowmap, sentences
from codereview.reports import fixreport

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
I18N = ROOT / "ui" / "i18n"


# ---------------------------------------------------------------- 1. 檢測台
def _block(text: str, marker: str) -> str:
    """從 marker 那一行開始、到同一層的右大括號為止(簡單的括號配對)。"""
    start = text.index(marker)
    start = text.rindex("{", 0, start)
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise AssertionError(marker)


def test_launch_options_sit_outside_the_scroll_area_and_above_the_checks():
    qml = (UI / "LaunchPage.qml").read_text(encoding="utf-8")
    scroll = _block(qml, "id: railScroll")
    assert "id: optionBox" not in scroll                     # 不在捲動區裡,不會被擠到分隔線下面
    options = _block(qml, "id: optionBox")
    assert "anchors.bottom: checkBox.top" in options and "width: optionBox.width" in options
    assert "page.scope.available === true" in options        # 沒檢測過時沒有意義,整塊收起來
    assert "skipBox.visible" not in options.split("SharpCheck")[0]     # 父項不能看子項的 visible(會一直收著)
    assert "anchors.bottom: optionBox.visible ? optionBox.top : checkBox.top" in scroll


def test_not_scanned_yet_is_said_once_with_a_different_centre_line():
    qml = (UI / "LaunchPage.qml").read_text(encoding="utf-8")
    assert "還沒有檢測過:先做一次全專案檢查" not in qml
    summary = _block(qml, 'objectName: "launchScopeSummary"')
    assert "visible: page.scope.available === true" in summary
    english = json.loads((I18N / "en.json").read_text(encoding="utf-8"))
    assert english["檔案與模組的關係圖,第一次檢測整個專案之後才畫得出來。"].startswith("The map of files and modules")


def test_launch_advice_and_scope_sentences_have_english():
    for text in ("還沒有檢測過:第一次請檢查整個專案,之後才能只檢查異動或指定範圍。", "這次檢測整個專案。",
                 "這個專案還沒有檢測過。先做一次全專案檢測,建立所有模組的關聯之後,就可以按模組檢測。",
                 "只改了 3 個檔案(約 12%),建議只檢查異動,其他沿用上一次的結果,最快。",
                 "和上一次檢測比:改過 2 個、新增 1 個、刪除 0 個,這次檢查 3 個檔案(全專案 40 個),其他沿用上一次的結果。",
                 "這個分支相對 main(分岔點 abc123)改了 4 個程式檔,含還沒提交的修改;只檢查這些(全專案 40 個),其他沿用上一次的結果。"):
        out = sentences.to_english(text, "SCAN")
        assert out != text and not re.search(r"[一-鿿]", out), out
    assert sentences.to_english("只改了 3 個檔案(約 12%),建議只檢查異動,其他沿用上一次的結果,最快。", "SCAN").startswith(
        "Only 3 file(s) changed (about 12%)")
    branch = sentences.to_english("這個分支相對 main(分岔點 abc123)改了 4 個程式檔,含還沒提交的修改;只檢查這些(全專案 40 個),"
                                  "其他沿用上一次的結果。", "SCAN")
    assert branch.startswith("This branch changed 4 code file(s) against main (fork point abc123)")


def test_backend_translates_the_advice_and_scope_view():
    backend_py = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    assert 's._ui_fields(s._launch_advice(), ("text",))' in backend_py
    assert '"reason": self._ui_text(overview["reason"])' in backend_py


# ---------------------------------------------------------------- 2. 修改紀錄
def test_every_backend_translation_has_the_agent_result_labels():
    for path in sorted(I18N.glob("backend_*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data.get("已修正") and data.get("未處理"), path.name
        assert not re.search(r"[一-鿿]", data["已修正"] + data["未處理"]) or path.name == "backend_ja.json"


def _thread(language: str) -> list[dict]:
    from codereview.desktop.backend import Backend

    thread = [{"role": "task", "kind": "", "round": 1, "text": "", "data": {"batch": "ARGUS-R1", "task": "T001"}},
              {"role": "agent", "kind": "fixed", "round": 1, "text": "改用參數化查詢",
               "data": {"claimedLabel": "已修正", "cause": "字串組合", "tests": "pytest 通過"}},
              {"role": "agent", "kind": "open", "round": 2, "text": "", "data": {"claimedLabel": "未處理"}},
              {"role": "rescan", "kind": "gone", "round": 2, "text": "重新檢測後問題消失,已解決。", "data": {}}]
    fake = SimpleNamespace(_project_path="x", _loop_threads=lambda: {"fp": thread}, _lang=lambda: language,
                           _in_language=lambda text: sentences.translate(text, language))
    return Backend._thread_view(fake, "fp")


def test_fix_history_uses_english_labels_in_the_english_interface():
    rows = _thread("en")
    agent = [r["text"] for r in rows if r["role"] == "agent"]
    assert agent[0].startswith("Conclusion: Fixed") and "Root cause: 字串組合" in agent[0] and "Reason: 改用參數化查詢" in agent[0]
    assert agent[1] == "Conclusion: Not handled"
    assert rows[0]["text"] == "Round 1 assigned, batch ARGUS-R1, task T001"
    assert not any("已修正" in r["text"] or "未處理" in r["text"] for r in rows)


def test_fix_history_stays_chinese_in_the_chinese_interface():
    rows = _thread("zh_TW")
    agent = [r["text"] for r in rows if r["role"] == "agent"]
    assert agent[0].startswith("結論「已修正」") and "根本原因:字串組合" in agent[0]
    assert agent[1] == "結論「未處理」"
    assert rows[-1]["text"] == "重新檢測後問題消失,已解決。"


# ---------------------------------------------------------------- 3. AI 複核用介面語言
def test_review_prompt_asks_for_the_interface_language():
    assert "explanation 用繁體中文" in fixreport.review_system("zh_TW")
    english = fixreport.review_system("en")
    assert "explanation 用英文(English)" in english and "用繁體中文" not in english
    assert "简体中文" in fixreport.review_system("zh_CN") and "日本語" in fixreport.review_system("ja")
    assert "English" in fixreport.review_system("xx")                     # 認不得的語言用英文
    assert "{language}" not in english


def test_review_claims_sends_the_language_to_the_ai(tmp_path):
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "db.py").write_text("x = 1\n", encoding="utf-8")
    finding = {"fingerprint": "f1", "file_path": "app/db.py", "line_start": 1, "title": "SQL", "rule_id": "R1",
               "severity": "high", "message": "", "snippet": "x = 1"}
    results = [{"task": "T001", "fingerprint": "f1", "claimedLabel": "誤報", "reason": "第 1 行已經轉成整數",
                "verdict": "confirmed", "action": "mark_false_positive", "note": "", "ai": ""}]
    systems = []

    class Capture(FakeProvider):
        def complete_json(self, system, user, schema):
            systems.append(system)
            return super().complete_json(system, user, schema)

    fixreport.review_claims(Capture(lambda user: {"agree": True, "explanation": "ok"}), results, [finding], tmp_path, lang="en")
    assert systems and "英文(English)" in systems[0]
    systems.clear()
    fixreport.review_claims(Capture(lambda user: {"agree": True, "explanation": "ok"}), results, [finding], tmp_path)
    assert "用繁體中文" in systems[0]                                     # 沒指定時照舊


def test_backend_passes_the_interface_language_to_the_review_worker():
    backend_py = (ROOT / "src" / "codereview" / "desktop" / "backend.py").read_text(encoding="utf-8")
    assert "lang=self.lang" in backend_py and "self._provider_factory,\n                                   self._ui_lang())" in backend_py


# ---------------------------------------------------------------- 4. 第一次檢測不問新問題
def _rows():
    return [{"rule_id": "R1", "file_path": "app/a.py", "severity": "medium", "status": "new", "verified": True, "mark": "",
             "title": "標題", "fingerprint": str(i)} for i in range(4)]


def test_first_scan_does_not_ask_about_new_issues():
    first = " ".join(s["question"] for s in ask_suggest.suggest(_rows(), {}, has_previous=False))
    assert "新出現" not in first
    later = " ".join(s["question"] for s in ask_suggest.suggest(_rows(), {}, has_previous=True))
    assert "這一版新出現的 4 個問題" in later
    assert "新出現" in " ".join(s["question"] for s in ask_suggest.suggest(_rows(), {}))     # 預設照舊


def test_backend_tells_the_suggestions_whether_there_was_an_earlier_scan():
    from codereview.desktop.backend import Backend

    def fake(previous):
        return SimpleNamespace(_scan={"id": 2, "extra": {}}, _mark_rev=0, _rows=_rows(), _lang=lambda: "zh_TW",
                               _previous=lambda: previous, _memo=lambda name, key, compute: compute())

    first = " ".join(s["question"] for s in Backend._ask_suggestions(fake(None)))
    assert "新出現" not in first
    later = " ".join(s["question"] for s in Backend._ask_suggestions(fake({"id": 1, "score": 50})))
    assert "新出現" in later


# ---------------------------------------------------------------- 5. 資料流 2D
def _flow(path: str, tainted: bool = False, n: int = 1) -> list[dict]:
    return [{"symbol": f"{path}.f{i}", "path": path, "line": i + 1, "tainted": tainted,
             "inputs": [{"kind": "http", "tainted": tainted}], "outputs": [{"kind": "log", "tainted": tainted}],
             "tablesRead": [], "tablesWritten": []} for i in range(n)]


def test_production_files_come_before_tests():
    flows = (_flow("tests/test_big.py", n=9) + _flow("src/app/api.py", n=2) + _flow("pkg/foo_test.py", n=5)
             + _flow("tests/fixtures/x.py", n=4) + _flow("src/app/db.py"))
    graph = flowmap.build(flows, {"tables": []}, [])
    modules = [n for n in graph["nodes"] if n["kind"] == "module"]
    labels = [n["label"] for n in modules]
    assert labels[:2] == ["api.py", "db.py"]                               # 正式程式在前,測試檔再多也排在後面
    assert all(n["test"] for n in modules[2:]) and not any(n["test"] for n in modules[:2])
    assert graph["testModules"] == 3 and graph["testsHidden"] is False


def test_tests_can_be_left_out_of_the_map():
    flows = _flow("tests/test_big.py", n=9) + _flow("src/app/api.py", n=2)
    graph = flowmap.build(flows, {"tables": []}, [], hide_tests=True)
    assert [n["label"] for n in graph["nodes"] if n["kind"] == "module"] == ["api.py"]
    assert graph["testModules"] == 1 and graph["testsHidden"] is True
    assert all(e["from"] != "m:tests/test_big.py" and e["to"] != "m:tests/test_big.py" for e in graph["edges"])


def test_when_too_many_files_tests_go_first_but_unvalidated_ones_stay(monkeypatch):
    monkeypatch.setattr(flowmap, "MAX_MODULES", 3)
    flows = (_flow("src/a.py", n=3) + _flow("src/b.py", n=3) + _flow("tests/test_risky.py", tainted=True)
             + _flow("tests/test_many.py", n=9))
    labels = [n["label"] for n in flowmap.build(flows, {"tables": []}, [])["nodes"] if n["kind"] == "module"]
    assert labels == ["a.py", "b.py", "test_risky.py"]                     # 有證據的不篩;一般的測試檔先省略


def test_flow_map_wraps_long_columns_to_fit_the_width():
    qml = (UI / "FlowMap.qml").read_text(encoding="utf-8")
    assert "function layoutFor(rows)" in qml and "onHeightChanged: fit()" in qml
    assert "Math.floor(node.row / Math.max(cap, 1))" in qml                # 一欄放不下的折成並排的小欄
    assert "(tallest - count) * rowH / 2" not in qml                       # 不再整欄置中在很下面
    assert "contentWidth: Math.max(width, map.sheetW * map.zoom)" in qml   # 最小縮放還放不下:左右捲動
    page = (UI / "DataflowPage.qml").read_text(encoding="utf-8")
    assert "Backend.setFlowHideTests(checked)" in page and "testModules" in page
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function setFlowHideTests(hide)" in mock and "property bool flowHideTests" in mock
