"""第 32 代(開源前的準備):英文 README 的截圖看得到的翻譯缺口補上。"""
from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_HAN = re.compile(r"[一-鿿]")


def _json(name: str) -> dict:
    return json.loads((ROOT / "ui" / "i18n" / name).read_text(encoding="utf-8"))


def test_demo_project_titles_come_out_in_english():
    from codereview.desktop.sentences import finding_title

    for title in ("AWS 存取金鑰", "外部輸入未經處理就組進 SQL", "check_output 沒有設逾時", "開檔沒有指定編碼",
                  "資料表 audit_log 沒有主鍵", "商業邏輯層的檔案匯入了介面層的檔案", "專案沒有持續整合(CI)的設定", "專案裡找不到測試程式"):
        english = finding_title(title, "en")
        assert not _HAN.search(english), (title, english)
    assert finding_title("資料表 audit_log 沒有主鍵", "en") == "Table audit_log has no primary key"
    assert finding_title("資料層的檔案匯入了介面層的檔案", "en") == "A file in the data layer imports a file in the UI layer"


def test_trust_basis_sentences_have_english_and_match_the_code():
    from codereview.desktop.notices_en import BASIS
    from codereview.desktop.sentences import basis_text

    source = (ROOT / "src/codereview/trust/tiers.py").read_text(encoding="utf-8")
    flat = re.sub(r'"\s*\n\s*(?:f)?"', "", source)                     # 接起分成兩行的字串
    flat = re.sub(r"\{[^{}]*\}", "{}", flat)                           # f 字串裡的值換成 {}
    for template, english in BASIS.items():
        assert template in flat, template
        assert not _HAN.search(english) and english.count("{") == template.count("{}"), template
    assert basis_text("有 2 個互相獨立的來源指到同一處:taint、bandit。", "en") == \
        "2 independent sources point to the same place: taint, bandit."
    assert basis_text("這個結果還沒有被確認。", "zh_TW") == "這個結果還沒有被確認。"
    assert basis_text("沒有這種句子", "en") == "沒有這種句子"                # 比對不到就原句,不會變空白


def test_selected_finding_basis_follows_the_language(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store

    backend = Backend(Store(f"sqlite:///{(tmp_path / 't.db').as_posix()}"), settings=Settings(tmp_path / "settings.json"))
    backend.setLanguage("en")
    backend._selected = {"title": "AWS 存取金鑰", "tierBasis": ["已經有人標記過這個問題。"], "message": "", "risk": "", "suggestion": ""}
    view = backend._selected_view()
    assert view["title"] == "AWS access key" and view["tierBasis"] == ["Someone has already marked this issue."]


def test_flow_map_and_change_notes_are_translated_in_every_language():
    from codereview.desktop.backend import CHANGE_NOTES
    from codereview.desktop.flowmap import COLUMN_TITLES, EDGE_KINDS

    for code in ("en", "ja", "ko", "es", "fr", "de", "pt_BR"):
        backend = _json(f"backend_{code}.json")
        for text in [*COLUMN_TITLES.values(), *EDGE_KINDS.values(), *CHANGE_NOTES.values()]:
            assert backend.get(text), (code, text)
        ui = _json(f"{code}.json")
        for text in ("、", "深", "淺", "%1 個欄位"):
            assert ui.get(text), (code, text)
    assert _json("en.json")["、"] == ", "
    qml = (ROOT / "ui/CodeReviewContent/FlowMap.qml").read_text(encoding="utf-8")
    assert "Constants.tx(modelData.title)" in qml and "elide: Text.ElideRight" in qml


def test_lists_in_the_ui_use_the_language_separator():
    """清單用 Constants.listSep 分隔:英文是逗號,不會出現中文的頓號。"""
    offenders = [p.name for p in (ROOT / "ui/CodeReviewContent").glob("*.qml") if '.join("、")' in p.read_text(encoding="utf-8")]
    assert offenders == []
    assert 'qsTr("、")' in (ROOT / "ui/CodeReview/Constants.qml").read_text(encoding="utf-8")


def test_common_ai_services_are_ready_to_use(tmp_path, monkeypatch):
    """常見的服務一打開就列好:網址與模型都填好,只要貼金鑰;偵測到環境變數就直接可以用。"""
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    from codereview.ai.catalog import POPULAR, PRESETS
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store

    assert POPULAR == ("openai", "gemini", "deepseek")
    by_id = {p["id"]: p for p in PRESETS}
    for pid in POPULAR:
        assert by_id[pid]["base_url"].startswith("https://") and by_id[pid]["model"] and by_id[pid]["env"]
    assert by_id["openai"]["model"] == "gpt-5"
    monkeypatch.setenv("DEEPSEEK_API_KEY", "x" * 20)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    backend = Backend(Store(f"sqlite:///{(tmp_path / 't.db').as_posix()}"), settings=Settings(tmp_path / "settings.json"))
    rows = {p["id"]: p for p in backend._ai_providers()}
    assert rows["deepseek"]["fromEnv"] and rows["deepseek"]["keyReady"] and rows["deepseek"]["popular"]
    assert not rows["openai"]["fromEnv"] and rows["openai"]["popular"] and not rows["mistral"]["popular"]
    qml = (ROOT / "ui/CodeReviewContent/SettingsPage.qml").read_text(encoding="utf-8")
    for card in ('"value": "openai"', '"value": "gemini"', '"value": "deepseek"', 'qsTr("更多 AI 服務")'):
        assert card in qml


def test_requirements_install_qt_quick_3d_and_setup_checks_it():
    """只裝 PySide6-Essentials 時沒有 Qt Quick 3D,介面整個載入失敗:requirements 要有 Addons,安裝腳本要驗證,啟動時說清楚。"""
    import warnings

    pins = (ROOT / "requirements.txt").read_text(encoding="ascii")
    for name in ("pyside6==", "pyside6-addons==", "pyside6-essentials==", "shiboken6=="):
        assert name in pins, name
    versions = {line.split("==")[1] for line in pins.splitlines() if line.startswith(("pyside6", "shiboken6"))}
    assert len(versions) == 1                                   # 四個套件同一個版本
    assert "import PySide6.QtQuick3D" in (ROOT / "scripts" / "setup.ps1").read_text(encoding="ascii")
    from codereview.desktop import app

    assert app.qt_quick_3d_available() and "requirements.txt" in app.MISSING_3D and "PySide6-Addons" in app.MISSING_3D
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        compile((ROOT / "main.py").read_text(encoding="utf-8"), "main.py", "exec")   # 說明裡的反斜線不能有 SyntaxWarning
