"""第 55 輪(BL-22):後端組出來的句子(畫面下方的通知、維護的結果)跟著介面語言:
简体中文整句轉換,English 照 notices_en.py 的樣板;每一句通知都要有英文。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_notice_has_english_with_the_same_values(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "tools"))       # 測試結束自動還原
    import notice_templates

    from codereview.desktop.notices_en import EN, PARTS

    templates = notice_templates.collect()
    assert len(templates) >= 90
    missing = [t for t in templates if t not in EN]
    assert not missing, f"notices_en.py 少了這些通知的英文:{missing}"
    stale = [t for t in EN if t not in templates]
    assert not stale, f"notices_en.py 有已經不用的句子:{stale}"
    for table in (EN, PARTS):
        for template, english in table.items():
            wanted = set(range(template.count("{}")))
            assert {int(i) for i in re.findall(r"\{(\d)\}", english)} == wanted, template
            assert not re.search(r"[\u4e00-\u9fff]", english), template          # 英文裡不能留中文


def test_translate_picks_the_most_specific_template_and_fills_values():
    from codereview.desktop.sentences import translate

    assert translate("匯出失敗:disk full", "en") == "Export failed: disk full"
    assert translate("匯出 Excel(1,200 筆)失敗:boom", "en") == "Exporting Excel (1,200 rows) failed: boom"
    assert translate("已匯出 12 筆到 C:/out.csv", "en") == "Exported 12 row(s) to C:/out.csv"
    assert translate("植入 5 個 bug:抓到 4 個,沒抓到 1 個。", "en") == "Planted 5 bug(s): 4 caught, 1 missed."


def test_other_languages_and_unknown_sentences():
    from codereview.desktop.sentences import translate

    assert translate("已刪除。", "zh_TW") == "已刪除。"
    assert translate("已刪除。", "zh_CN") == "已删除。"
    assert translate("沒有這個樣板的一句話。", "en") == "沒有這個樣板的一句話。"       # 比對不到:原句,不會變空白
    assert translate("", "en") == "" and translate("已刪除。", "fr") == "已刪除。"


def test_backend_notice_follows_the_interface_language(store, tmp_path):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend._say("已取消檢測,沒有儲存這次的結果。")
    assert backend.property("notice") == "已取消檢測,沒有儲存這次的結果。"
    backend.setLanguage("en")
    assert backend.property("notice") == "Scan cancelled. Its results were not saved."
    backend.setLanguage("zh_CN")
    assert backend.property("notice") == "已取消检测,没有保存这次的结果。"
    backend._maintain("已備份到 C:/b.zip。AI 金鑰沒有放進備份,換電腦時要重新貼一次。")
    backend.setLanguage("en")
    assert backend.property("maintenanceText").startswith("Backed up to C:/b.zip.")
    backend.setLanguage("zh_TW")
    assert backend.property("notice").startswith("已備份到")
