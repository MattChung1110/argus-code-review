"""多國語言、自動抓電腦的語言、作者與意見回饋、更多 AI 供應者(含自訂)、教學頁。"""
from __future__ import annotations

import json
import re
import urllib.parse
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "ui" / "CodeReviewContent"
EXTRA = ("ja", "ko", "es", "fr", "de", "pt_BR")


# ---------- 語言 ----------
@pytest.mark.parametrize("name,expected", [
    ("zh_TW", "zh_TW"), ("zh-Hant-TW", "zh_TW"), ("zh_HK", "zh_TW"), ("zh_CN", "zh_CN"), ("zh_SG", "zh_CN"),
    ("ja_JP", "ja"), ("ko-KR", "ko"), ("es_MX", "es"), ("fr_CA", "fr"), ("de_AT", "de"), ("pt_PT", "pt_BR"),
    ("en_GB", "en"), ("it_IT", "en"), ("ru_RU", "en"), ("", "en"),
])
def test_detect_maps_the_computer_language(monkeypatch, name, expected):
    from codereview.desktop import i18n

    monkeypatch.delenv("CODEREVIEW_LANG", raising=False)
    assert i18n.detect(name) == expected


def test_auto_setting_and_content_language(monkeypatch):
    from codereview.desktop import i18n

    monkeypatch.setenv("CODEREVIEW_LANG", "ja")
    assert i18n.resolve("auto") == "ja" and i18n.resolve("de") == "de" and i18n.resolve("nonsense") == "ja"
    assert [i18n.content_language(c) for c in ("zh_TW", "zh_CN", "en", "ja", "pt_BR")] == ["zh_TW", "zh_CN", "en", "en", "en"]


def test_default_language_setting_is_auto():
    from codereview.desktop.settings import DEFAULTS

    assert DEFAULTS["language"] == "auto"


def test_every_language_file_covers_every_interface_string():
    english = json.loads((ROOT / "ui/i18n/en.json").read_text(encoding="utf-8"))
    backend_en = json.loads((ROOT / "ui/i18n/backend_en.json").read_text(encoding="utf-8"))
    placeholder = re.compile(r"%\d")
    for code in EXTRA:
        own = json.loads((ROOT / f"ui/i18n/{code}.json").read_text(encoding="utf-8"))
        assert set(own) == set(english), code
        for key, value in own.items():
            # 單數與複數(qsTr 的 %n)寫成清單,每個形式都要有原文的佔位符;日文、韓文只有一種形式,寫字串
            wanted = sorted(placeholder.findall(key))
            forms = value if isinstance(value, list) else [value]
            assert all(form.strip() and sorted(placeholder.findall(form)) == wanted for form in forms), (code, key)
        backend = json.loads((ROOT / f"ui/i18n/backend_{code}.json").read_text(encoding="utf-8"))
        assert set(backend) == set(backend_en), code
        assert (ROOT / f"ui/i18n/argus_{code}.qm").is_file(), code


def test_translator_loads_each_language_and_falls_back_to_english(tmp_path, monkeypatch):
    from PySide6.QtCore import QCoreApplication
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.i18n import Translations

    QApplication.instance() or QApplication([])
    monkeypatch.delenv("CODEREVIEW_LANG", raising=False)
    translations = Translations(ROOT / "ui")
    for code in EXTRA:
        assert translations.apply(code) is True and translations.code == code
        assert QCoreApplication.translate("Sidebar", "教學") not in ("", "教學"), code
    (tmp_path / "i18n").mkdir()
    (tmp_path / "i18n" / "argus_en.qm").write_bytes((ROOT / "ui/i18n/argus_en.qm").read_bytes())
    missing = Translations(tmp_path)
    assert missing.apply("ko") is False and missing.code == "en"            # 沒有韓文的檔:退回英文,不是中文
    translations.apply("zh_TW")


def test_backend_uses_the_ui_language_but_english_content(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.setLanguage("fr")
    assert backend.property("language") == "fr" and backend._lang() == "en" and backend.property("languageSetting") == "fr"
    monkeypatch.setenv("CODEREVIEW_LANG", "ko")
    backend.setLanguage("auto")
    assert backend.property("languageSetting") == "auto" and backend.property("language") == "ko"
    backend.setLanguage("klingon")
    assert backend.property("languageSetting") == "auto"
    backend.setLanguage("zh_TW")


# ---------- 作者與意見回饋 ----------
def test_feedback_mail_has_version_but_no_code():
    from codereview import FEEDBACK_EMAIL, __author__
    from codereview.desktop import feedback

    url = feedback.mailto("ja")
    assert url.startswith("mailto:mattchung1110@gmail.com?") and FEEDBACK_EMAIL == "mattchung1110@gmail.com"
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(url).query)
    assert "feedback" in query["subject"][0] and "Language: ja" in query["body"][0]
    assert __author__ == "Chung Chi Cheng" and "mattchung1110@gmail.com" in feedback.clipboard_text("en")
    page = (UI / "SettingsPage.qml").read_text(encoding="utf-8")
    assert 'objectName: "sendFeedback"' in page and 'objectName: "authorLine"' in page
    assert "Chung Chi Cheng" in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_copy_feedback_puts_the_template_on_the_clipboard(store):
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.copyFeedbackInfo()
    assert QGuiApplication.clipboard().text().startswith("To: mattchung1110@gmail.com")


# ---------- AI 供應者 ----------
def test_catalog_has_the_common_services_and_custom_ones():
    from codereview.ai import catalog

    ids = {p["id"] for p in catalog.PRESETS}
    assert {"openai", "gemini", "azure", "mistral", "deepseek", "groq", "xai", "openrouter", "together", "qwen",
            "moonshot", "zhipu", "lmstudio"} <= ids
    custom = json.dumps([{"id": "custom:corp", "name": "Corp", "base_url": "https://llm.corp/v1", "model": "m1"},
                         {"id": "bad", "name": "x", "base_url": "y"}, "junk"])
    merged = catalog.all_providers(custom, json.dumps({"openai": {"model": "gpt-x", "base_url": ""}}))
    by_id = {p["id"]: p for p in merged}
    assert by_id["custom:corp"]["custom"] and "bad" not in by_id and by_id["openai"]["model"] == "gpt-x"
    assert by_id["lmstudio"]["local"] and not by_id["openai"]["local"]
    assert catalog.new_custom_id("Corp", [by_id["custom:corp"]]) == "custom:corp-2"
    assert catalog.custom_list("not json") == [] and catalog.overrides("[]") == {}


def test_openai_compatible_request_and_parse(monkeypatch):
    from codereview.ai import providers

    seen = {}

    class _Response:
        def __init__(self, body):
            self.body = body

        def read(self):
            return self.body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_open(request, timeout):
        seen["url"], seen["headers"], seen["body"] = request.full_url, dict(request.header_items()), json.loads(request.data)
        return _Response(json.dumps({"choices": [{"message": {"content": "```json\n{\"ok\": true}\n```"}, "finish_reason": "stop"}],
                                     "usage": {"prompt_tokens": 12, "completion_tokens": 3}}).encode())

    monkeypatch.setattr(providers, "open_http", fake_open)
    provider = providers.OpenAICompatibleProvider("openai", "https://api.openai.com/v1/", "gpt-4.1", "sk-test")
    data, usage = provider.complete_json("system", "user", {"type": "object"})
    assert data == {"ok": True} and usage.input_tokens == 12 and usage.cost_usd == 0.0
    assert seen["url"] == "https://api.openai.com/v1/chat/completions" and seen["headers"]["Authorization"] == "Bearer sk-test"
    assert seen["body"]["response_format"] == {"type": "json_object"} and "JSON schema" in seen["body"]["messages"][0]["content"]
    azure = providers.OpenAICompatibleProvider("azure", "https://r.openai.azure.com", "dep1", "k", kind="azure")
    azure.complete_json("s", "u", {})
    assert seen["url"].startswith("https://r.openai.azure.com/openai/deployments/dep1/chat/completions?api-version=")
    assert seen["headers"]["Api-key"] == "k" and "model" not in seen["body"]


def test_openai_compatible_incomplete_answers(monkeypatch):
    from codereview.ai import providers

    class _R:
        def __init__(self, payload):
            self.payload = payload

        def read(self):
            return json.dumps(self.payload).encode()

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    provider = providers.OpenAICompatibleProvider("x", "http://127.0.0.1:1234/v1", "m")
    for payload in ({"choices": [{"message": {"content": "{\"a\": 1"}, "finish_reason": "length"}]},
                    {"choices": [{"message": {"content": ""}, "finish_reason": "stop"}]},
                    {"choices": [{"message": {"content": "not json"}, "finish_reason": "stop"}]}):
        monkeypatch.setattr(providers, "open_http", lambda request, timeout, p=payload: _R(p))
        with pytest.raises(providers.AIIncomplete):
            provider.complete_json("s", "u", {})


def test_settings_build_other_providers_and_respect_local_only(tmp_path, monkeypatch):
    from codereview.ai import keystore
    from codereview.ai.providers import OllamaProvider, OpenAICompatibleProvider
    from codereview.desktop.settings import PolicyBlocked, Settings, provider_key_found

    monkeypatch.setattr(keystore, "load", lambda provider="claude": "stored-" + provider)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    settings = Settings(tmp_path / "s.json")
    settings.update(provider="groq")
    built = settings.make_provider()
    assert isinstance(built, OpenAICompatibleProvider) and built.api_key == "stored-groq" and built.base_url.endswith("/openai/v1")
    monkeypatch.setenv("GROQ_API_KEY", "gsk_env")
    assert settings.make_provider().api_key == "gsk_env"
    settings.update(ai_policy="local")
    assert isinstance(settings.make_provider(), OllamaProvider)    # 只准本機:雲端的 Groq 不建立,改用本機的 Ollama
    settings.update(ollama_host="http://10.0.0.5:11434")
    with pytest.raises(PolicyBlocked):
        settings.make_provider()
    settings.update(provider="lmstudio")
    assert settings.make_provider().base_url.startswith("http://127.0.0.1")
    assert provider_key_found(settings.provider_info("lmstudio")) is True


def test_backend_custom_provider_lifecycle(store, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.ai import keystore
    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    saved = {}
    monkeypatch.setattr(keystore, "save", lambda key, provider="claude": saved.__setitem__(provider, key))
    monkeypatch.setattr(keystore, "clear", lambda provider="claude": saved.pop(provider, None))
    monkeypatch.setattr(keystore, "exists", lambda provider="claude": provider in saved)
    backend = Backend(store)
    assert backend.addCustomProvider("Corp LLM", "ftp://bad", "m") is False
    assert backend.addCustomProvider("Corp LLM", "https://llm.corp/v1", "corp-70b") is True
    ids = [p["id"] for p in backend.property("aiProviders")]
    assert "custom:corp-llm" in ids and "openai" in ids
    backend.saveProviderConfig("custom:corp-llm", "https://llm2.corp/v1", "corp-8b")
    assert backend._settings.values["provider"] == "custom:corp-llm"
    info = next(p for p in backend.property("aiProviders") if p["id"] == "custom:corp-llm")
    assert info["baseUrl"] == "https://llm2.corp/v1" and info["model"] == "corp-8b" and info["keyReady"] is False
    assert "還沒有設定 Corp LLM 的金鑰" in backend._ai_not_ready()
    assert backend.saveProviderKey("custom:corp-llm", "short") is False
    assert backend.saveProviderKey("custom:corp-llm", "corp-key-123456") is True and saved["custom:corp-llm"]
    assert backend.saveProviderKey("openai", "not-an-openai-key") is False            # 金鑰開頭不對:提醒貼錯
    assert backend._ai_not_ready() == ""
    rows = backend.launchChecks("standard")
    assert rows[0]["level"] == "ok" and "Corp LLM" in rows[0]["text"]
    backend.removeCustomProvider("custom:corp-llm")
    assert backend._settings.values["provider"] == "claude" and "custom:corp-llm" not in saved


def test_keystore_one_file_per_provider(tmp_path, monkeypatch):
    from codereview.ai import keystore

    monkeypatch.setattr("codereview.storage.db.data_dir", lambda: tmp_path)
    assert keystore._path().name == "claude_key.bin" and keystore._path("openai").name == "key_openai.bin"
    assert keystore._path("custom:corp/llm").name == "key_custom_corp_llm.bin"


def test_where_code_goes_for_other_providers():
    from codereview.ai.providers import OpenAICompatibleProvider
    from codereview.scan import _destination, _leaves_machine

    local = OpenAICompatibleProvider("lmstudio", "http://127.0.0.1:1234/v1", "m")
    cloud = OpenAICompatibleProvider("openai", "https://api.openai.com/v1", "m")
    assert not _leaves_machine(local) and _leaves_machine(cloud)
    assert "不會離開" in _destination(local) and "會離開" in _destination(cloud)


# ---------- 教學頁 ----------
def test_tutorial_page_is_registered_everywhere():
    from codereview.desktop.backend import PAGES

    assert "tutorial" in PAGES
    page = (UI / "TutorialPage.qml").read_text(encoding="utf-8")
    assert page.count('"title": qsTr(') == 26 and "Backend.setPage(page.current.page)" in page
    assert "Backend.reduceMotion" in page and "Timer" in page
    assert 'Backend.page === "tutorial" ? "tutorial"' in (UI / "Screen01.ui.qml").read_text(encoding="utf-8")
    assert "Backend.showTutorial()" in (UI / "Sidebar.qml").read_text(encoding="utf-8")
    assert "function showTutorial" in (ROOT / "ui/mock/CodeReviewBackend/Backend.qml").read_text(encoding="utf-8")


def test_show_tutorial_switches_page(store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend

    QApplication.instance() or QApplication([])
    backend = Backend(store)
    backend.showTutorial()
    assert backend.property("page") == "tutorial"


# ---------- 授權 ----------
def test_mit_license_everywhere():
    from codereview import legal

    license_file = (ROOT / "LICENSE").read_text(encoding="utf-8")
    assert license_file.startswith("MIT License") and "Copyright (c) 2026 CHUNG CHI CHENG" in license_file
    assert 'license = "MIT"' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")              # SPDX 寫法(setuptools 77 起)
    assert "MIT 授權" in (ROOT / "README.zh-TW.md").read_text(encoding="utf-8")
    assert "MIT. See [LICENSE](LICENSE)" in (ROOT / "README.md").read_text(encoding="utf-8")
    assert legal.texts("en")["license"].startswith("MIT License") and "MIT" in legal.texts("zh_TW")["license"]
    assert "保留一切權利" not in legal.LICENSE_TEXT and "All rights reserved" not in legal.LICENSE_TEXT_EN
    assert "MIT License" in (ROOT / "docs/legal/LICENSE.en.md").read_text(encoding="utf-8")
    assert '(str(ROOT / "LICENSE"), ".")' in (ROOT / "packaging/argus.spec").read_text(encoding="utf-8")


def test_feedback_on_github_prefills_only_version_and_environment():
    from codereview import PROJECT_URL
    from codereview.desktop import feedback

    url = feedback.issue_url("en")
    assert url.startswith(f"{PROJECT_URL}/issues/new?template=bug_report.yml&version=") and "windows=" in url
    query = urllib.parse.unquote(url.split("?", 1)[1])                    # 預先填的內容(網址本身是儲存庫的位置)
    here = Path(__file__).resolve().parents[1]
    assert here.name not in query and Path.home().name not in query and "Users" not in query   # 不帶路徑、專案名稱或程式碼
    assert feedback.discussion_url("idea").endswith("/discussions/new?category=ideas")
    assert feedback.discussion_url("question").endswith("/discussions/new?category=q-a")
    page = (UI / "SettingsPage.qml").read_text(encoding="utf-8")
    for kind in ('openFeedback("bug")', 'openFeedback("idea")', 'openFeedback("question")', "Backend.sendFeedback()"):
        assert kind in page
    assert "function openFeedback" in (ROOT / "ui/mock/CodeReviewBackend/Backend.qml").read_text(encoding="utf-8")
    import yaml

    form = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/bug_report.yml").read_text(encoding="utf-8"))
    ids = {field.get("id") for field in form["body"]}
    assert {"version", "windows"} <= ids                                    # 網址預先帶入的兩個欄位要存在
    config = yaml.safe_load((ROOT / ".github/ISSUE_TEMPLATE/config.yml").read_text(encoding="utf-8"))
    assert config["blank_issues_enabled"] is False and len(config["contact_links"]) == 3
