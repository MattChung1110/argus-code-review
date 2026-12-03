"""第 36 代 R3-1:功能地圖不自己跳出信任詢問;沒有可用的 AI 時檢測台先選快速,開始前的提醒完整顯示並有英文。"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FEATURE_QML = ROOT / "ui" / "CodeReviewContent" / "FeaturePage.qml"
LAUNCH_QML = ROOT / "ui" / "CodeReviewContent" / "LaunchPage.qml"
MOCK = ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml"


@pytest.fixture
def backend(store, sample_project):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    b = Backend(store)
    b.openProject(str(sample_project))
    return b


# ---- A. 功能地圖 ----
@pytest.mark.real_trust
def test_visiting_feature_map_asks_nothing_button_asks_leaving_clears(backend):
    assert backend.projectTrusted is False
    backend.setPage("features")
    assert backend.trustRequest == {}                       # 只是打開這一頁:不問
    backend.startLiveUi("")                                 # 按了「執行這個專案的介面」
    assert backend.trustRequest["kind"] == "ui" and backend.trustRequest["page"] == "features"
    backend.setPage("overview")                             # 離開:詢問收起來,對話框不會留在別頁
    assert backend.trustRequest == {} and getattr(backend, "_trust_retry", None) is None
    assert backend.projectTrusted is False                  # 收起來不等於信任
    assert "沒有執行" not in backend._notice                # 也不是拒絕(不跳拒絕的通知)


@pytest.mark.real_trust
def test_trust_request_survives_staying_on_the_same_page(backend):
    page = backend._page
    backend.startScan("dynamic")
    assert backend.trustRequest["kind"] == "scan"
    backend.setPage(page)                                   # 同一頁重新選一次:不收
    assert backend.trustRequest["kind"] == "scan"


def test_feature_page_only_autostarts_for_trusted_projects_and_has_run_button():
    qml = FEATURE_QML.read_text(encoding="utf-8")
    ensure = re.search(r"function ensureLive\(\) \{(.*?)\n    \}", qml, re.S).group(1)
    assert "Backend.projectTrusted" in ensure
    assert 'qsTr("執行這個專案的介面")' in qml
    button = qml[qml.index('qsTr("執行這個專案的介面")') - 400:qml.index('qsTr("執行這個專案的介面")') + 120]
    assert "glyph:" in button and "page.startLive(page.liveStart)" in button


# ---- B. 檢測台 ----
def test_default_mode_is_quick_without_usable_ai(backend, monkeypatch):
    from codereview.desktop import backend as module

    backend.setProjectDefaultMode("standard")
    backend._settings.values["provider"] = "none"
    assert backend.aiUsable is False and backend.launchMode == "quick"
    backend._settings.values.update(provider="claude", ai_policy="")
    monkeypatch.setattr(module, "claude_credentials_found", lambda: False)
    assert backend.aiUsable is False and backend.launchMode == "quick"
    monkeypatch.setattr(module, "claude_credentials_found", lambda: True)
    assert backend.aiUsable is True and backend.launchMode == "standard"     # 記住的預設


def test_non_ai_default_and_explicit_choice_are_kept(backend, monkeypatch):
    backend._settings.values["provider"] = "none"
    backend.setProjectDefaultMode("dynamic")
    assert backend.launchMode == "dynamic"                  # 預設本來就不用 AI:照用
    backend.setProjectDefaultMode("deep")
    assert backend.launchMode == "quick"
    backend.chooseLaunchMode("full")                        # 使用者自己點了要 AI 的方式:照他的
    assert backend.launchMode == "full"
    backend.setPage("overview")
    assert backend.launchMode == "full"                     # 換頁回來也不會被換掉
    backend.chooseLaunchMode("bogus")
    assert backend.launchMode == "full"


def test_launch_page_uses_backend_mode_and_wraps_warnings():
    qml = LAUNCH_QML.read_text(encoding="utf-8")
    assert "Backend.launchMode" in qml and "Backend.chooseLaunchMode(modelData.key)" in qml
    assert not re.search(r"(^|\s|page\.)mode = ", qml, re.M)          # 方式只由後端決定,畫面不自己改
    warn = qml[qml.index("model: checkBox.warns.slice(0, 2)"):]
    warn = warn[:warn.index("text: modelData.text")]
    assert "wrapMode: Text.WordWrap" in warn and "maximumLineCount: 3" in warn
    mock = MOCK.read_text(encoding="utf-8")
    assert "property bool aiUsable" in mock and "launchMode" in mock and "function chooseLaunchMode" in mock


def test_launch_warnings_have_english(backend, monkeypatch):
    from codereview.desktop import backend as module

    backend._settings.values["language"] = "en"
    monkeypatch.setattr(type(backend), "_lang", lambda self: "en")
    backend._settings.values.update(provider="claude", ai_policy="")
    monkeypatch.setattr(module, "claude_credentials_found", lambda: False)
    monkeypatch.setattr(type(backend), "_mode_plans",
                        lambda self: {"standard": {"notrun": 1, "missing": [{"name": "semgrep"}]}})
    rows = backend.launchChecks("standard")
    texts = [r["text"] for r in rows]
    assert texts[0] == "The Claude key is not set, so the AI parts cannot run. Paste a key in Settings → AI review."
    assert texts[1].startswith("1 check will not run this time") and "semgrep" in texts[1]
    for text in texts:
        assert not re.search(r"[一-鿿]", text), text
    backend._settings.values["provider"] = "none"
    assert backend.launchChecks("deep")[0]["text"].startswith("No AI is set up")
    assert backend.launchChecks("quick")[0]["text"] == "This mode does not use AI, so there is no cost."


def test_every_launch_sentence_has_a_template():
    from codereview.desktop import sentences

    samples = ["這個方式不用 AI,沒有費用。", "這個方式需要的檢查工具都裝好了。", "可用記憶體 7.5 GB。",
               "可用記憶體只剩 1.0 GB:大型專案可能會比較慢,會自動減少同時處理的數量。",
               "排除的資料夾 2 個:tests、build", "會在專案的複本上執行函式(行為基準);原本的專案不會被修改。",
               "沒有設定 AI:這個方式裡 AI 的部分會跳過。可以到「設定 → AI 審查」設定。",
               "還沒有設定 OpenAI 的金鑰:請到「設定 → AI 審查」貼上金鑰並按「儲存金鑰」。",
               "AI:Ollama(qwen)", "AI:Claude"]
    for text in samples:
        out = sentences.to_english(text, "SCAN")
        assert out != text and not re.search(r"[一-鿿]", out), (text, out)
    assert sentences.to_english("AI:Ollama(qwen)", "SCAN") == "AI: Ollama (qwen)"
