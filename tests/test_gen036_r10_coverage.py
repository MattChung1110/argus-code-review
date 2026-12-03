"""第 36 代 R10-1:這一代新加的程式裡還沒有測試走過的路。

- 打包版冒煙測試的修改循環(R9-1):每一步失敗時寫進報告、不丟例外,而且說得出是哪一步、哪一種語言。
- 後端固定字的翻譯(R5-1):繁中原樣、简体整句轉換、其他語言查 backend_<代碼>.json,沒有的用英文。
- 介面語言跟著電腦:Windows 的顯示語言(zh-Hant-TW、zh-Hans-CN、en-US)對到哪一種。
- 简体中文介面的優先事項、架構型態、問答、匯入回報的判定(R2、R4、R6)。
- 讀不到的 .ts 檔不當成翻譯檔(R8-1)。
"""
from __future__ import annotations

from pathlib import Path

import pytest

from codereview import discovery
from codereview.desktop import i18n, sentences, smoke

needs_opencc = pytest.mark.skipif(sentences._simplified() is None, reason="沒有 OpenCC:简体中文顯示繁體原句")


# ---------------------------------------------------------------- 冒煙測試的修改循環:失敗時的說明
@pytest.fixture
def opened(tmp_path, store):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "demo"
    smoke._write_sample(project)
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    return backend, tmp_path / "exports"


def test_unfilled_report_empty_html_and_failed_csv_are_each_reported(opened, monkeypatch):
    backend, out = opened
    monkeypatch.setattr(smoke, "fill_report", lambda template, lang: template)      # 代理什麼都沒填
    monkeypatch.setattr(backend, "write_html_report", lambda *args: "")
    monkeypatch.setattr(backend, "write_csv", lambda target: False)
    checks, notes = smoke.fix_loop_checks(backend, out)
    assert checks == {"fixPackExport": True, "reportImport": False, "htmlReport": False, "csvExport": False}
    assert "reportImport: en claims ['open', 'open'], verdicts ['skip', 'skip']" in notes      # 說得出是哪一種語言、讀到什麼
    assert "htmlReport: en report is empty or incomplete" in notes
    assert backend._settings.values.get("language", "auto") == "auto"           # 失敗也換回原本的語言


def test_too_few_tasks_to_export_is_reported(opened, monkeypatch):
    backend, out = opened
    monkeypatch.setattr(backend, "_first_batch", lambda rows: (rows[:1], []))
    checks, notes = smoke.fix_loop_checks(backend, out)
    assert checks["fixPackExport"] is False and checks["reportImport"] is False   # 沒有修改包就不能匯入
    assert "fixPackExport: only 1 task(s) to export" in notes


def test_a_wrong_worksheet_is_reported(opened, monkeypatch):
    backend, out = opened

    def wrong(target, rows):
        Path(target).write_text("# something else\n", encoding="utf-8")
        return str(Path(target).with_name("missing-template.md"))

    monkeypatch.setattr(backend, "write_fix_plan", wrong)
    checks, notes = smoke.fix_loop_checks(backend, out)
    assert checks["fixPackExport"] is False
    assert "fixPackExport: zh_TW worksheet or template is wrong" in notes


# ---------------------------------------------------------------- 後端固定字的翻譯
def test_backend_text_keeps_traditional_chinese_and_empty_text():
    assert i18n.backend_text("修改包", "zh_TW") == "修改包"
    assert i18n.backend_text("", "en") == ""


@needs_opencc
def test_backend_text_converts_the_whole_sentence_to_simplified():
    assert i18n.backend_text("檔案對話框的標題", "zh_CN") == "文件对话框的标题"        # 詞組也換(檔案 → 文件)


def test_backend_text_falls_back_to_english_then_to_the_original(monkeypatch):
    monkeypatch.setitem(i18n._TABLES, "fr", {})
    monkeypatch.setitem(i18n._TABLES, "en", {"修改包": "Fix plan"})
    assert i18n.backend_text("修改包", "fr") == "Fix plan"                      # 法文沒有:用英文
    assert i18n.backend_text("沒有人翻過的字", "fr") == "沒有人翻過的字"          # 都沒有:原句
    assert i18n.english_label("修改包") == "Fix plan"


def test_a_missing_backend_table_is_empty_not_an_error(monkeypatch):
    monkeypatch.delitem(i18n._TABLES, "xx", raising=False)
    assert i18n._backend_table("xx") == {}
    assert i18n._TABLES.pop("xx") == {}                                          # 記住了:不會每次都去讀檔


# ---------------------------------------------------------------- 介面語言跟著電腦
class _Locale:
    def __init__(self, languages, name="fr_FR", fail=False):
        self.languages, self.locale_name, self.fail = languages, name, fail

    def uiLanguages(self):
        if self.fail:
            raise RuntimeError("no locale")
        return self.languages

    def name(self):
        return self.locale_name


@pytest.mark.parametrize("languages, expected", [
    (["zh-Hant-TW", "en-US"], "zh_TW"), (["zh-Hans-CN"], "zh_CN"), (["en-US"], "en_US"), (["de"], "de"),
])
def test_system_locale_reads_the_windows_display_language(monkeypatch, languages, expected):
    monkeypatch.setattr(i18n.QLocale, "system", staticmethod(lambda: _Locale(languages)))
    assert i18n._system_locale() == expected


def test_system_locale_without_ui_languages_or_on_error(monkeypatch):
    monkeypatch.setattr(i18n.QLocale, "system", staticmethod(lambda: _Locale([], name="ja_JP")))
    assert i18n._system_locale() == "ja_JP"
    monkeypatch.setattr(i18n.QLocale, "system", staticmethod(lambda: _Locale([], fail=True)))
    assert i18n._system_locale() == ""
    monkeypatch.delenv("CODEREVIEW_LANG", raising=False)
    assert i18n.detect() == "en"                                                 # 抓不到就用英文


# ---------------------------------------------------------------- 简体中文介面
@needs_opencc
def test_simplified_chinese_sentences_are_converted_whole():
    assert sentences.priority_line("app/a.py:12:沒有驗證(高)", "zh_CN") == "app/a.py:12:没有验证(高)"
    assert sentences.units_text("依據檔案的資料夾", "zh_CN") == "依据文件的文件夹"
    assert sentences.ask_text("這個專案最危險的地方", "zh_CN") == "这个项目最危险的地方"
    assert sentences.table_text("無法判定", "zh_CN", "FIXREPORT", "FIXREPORT_PARTS") == "无法判定"


@needs_opencc
def test_simplified_fix_report_converts_outcome_and_labels():
    report = {"items": [{"title": "", "note": "", "ai": "", "claimedLabel": "已修正", "adviceLabel": None,
                         "outcome": "已確認修好"}], "stuck": []}
    item = sentences.fix_report(report, "zh_CN")["items"][0]
    assert item["outcome"] == "已确认修好" and item["claimedLabel"] == "已修正" and item["adviceLabel"] is None


def test_fix_report_without_content_is_returned_as_is():
    assert sentences.fix_report({}, "en") == {}


def test_priority_line_in_an_unknown_shape_uses_the_paragraph_table():
    assert sentences.priority_line("沒有冒號也沒有括號的一句話", "en") == "沒有冒號也沒有括號的一句話"


# ---------------------------------------------------------------- .ts 檔
def test_an_unreadable_ts_file_is_not_a_translation(tmp_path):
    assert discovery.is_qt_translation(tmp_path / "missing.ts") is False
    assert discovery.source_language(tmp_path / "missing.ts") == "typescript"   # 讀不到時照副檔名


# ---------------------------------------------------------------- 英文修改包裡的前幾輪紀錄
def test_english_history_keeps_what_the_agent_and_the_user_wrote():
    from codereview.reports import fixloop

    rows = [{"role": "agent", "kind": "false_positive", "round": 1, "text": "只在測試裡用", "data": {"cause": "c"}},
            {"role": "followup", "round": 2, "text": "請再看一次"},
            {"role": "rescan", "round": 2, "text": "重新檢測後問題消失,已解決。"}]
    lines = fixloop.history_markdown(rows, lang="en")
    assert lines[0].startswith("### Earlier rounds")
    assert '- Round 1 Agent answer: conclusion "False positive"; root cause: c; reason: 只在測試裡用' in lines
    assert "- Round 2 Follow-up instruction: 請再看一次" in lines                  # 使用者寫的照原文
    assert any(line.startswith("- Round 2 Rescan: ") for line in lines)


# ---------------------------------------------------------------- 檢測前的檢查:記憶體與排除的資料夾
def _launch_rows(monkeypatch, status, excludes):
    from types import SimpleNamespace

    from codereview import memory
    from codereview.desktop.backend import Backend

    monkeypatch.setattr(memory, "status", status)
    fake = SimpleNamespace(_ai_launch_row=lambda: {"level": "ok", "text": "AI"}, _mode_plans=lambda: {},
                           _excludes=lambda: excludes)
    return [row["text"] for row in Backend._launch_check_rows(fake, "quick")]


def test_launch_checks_list_the_excluded_folders(monkeypatch):
    texts = _launch_rows(monkeypatch, lambda: {"available": 1024 ** 3}, ["a", "b", "c", "d", "e"])
    assert "可用記憶體只剩 1.0 GB:大型專案可能會比較慢,會自動減少同時處理的數量。" in texts
    assert "排除的資料夾 5 個:a、b、c、d…" in texts


def test_launch_checks_skip_memory_when_it_cannot_be_read(monkeypatch):
    def broken():
        raise OSError("no access")

    texts = _launch_rows(monkeypatch, broken, [])
    assert not any("記憶體" in text or "排除的資料夾" in text for text in texts)
    assert texts[:2] == ["這個方式不用 AI,沒有費用。", "這個方式需要的檢查工具都裝好了。"]
