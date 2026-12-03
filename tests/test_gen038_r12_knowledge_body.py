"""第 38 代 R1-2:知識庫每一筆的內文(找什麼、怎麼判斷、什麼情況不要報…)有英文。

1. 每一筆內建的項目,每個含中文的內文欄位都有英文,而且英文是照現在的中文翻的(指紋對得上);
   中文改了、英文沒跟著改,這裡會列出要更新的項目。
2. 英文介面的知識庫整頁沒有中文、日文的字(使用者自己新增的方法除外,那是使用者寫的資料)。
3. 規則代號、CWE、知識庫代號、函式名稱(xxx())、有底線的名稱、反引號裡的程式在英文裡都還在。
4. 繁體中文原樣;简体中文整筆轉換;其他介面語言(日文…)用英文。
5. 中文改過、英文還沒更新時,畫面照中文顯示那個欄位(不會顯示過時的英文)。
"""
from __future__ import annotations

import re

import pytest

from codereview import knowledge
from codereview.checks.catalog import CATALOG
from codereview.desktop.knowledge_body_en import BODY, FIELDS, body_english, source_hash

CJK = re.compile(r"[぀-ヿ㐀-鿿]")
# 英文裡一定要原樣出現的:規則代號(B113、CWE-639、KB-AI-107、LGC007…)、函式呼叫、有底線的名稱、反引號裡的程式
KEEP = re.compile(r"[A-Z][A-Z0-9]*-?\d+[A-Z0-9-]*|[A-Za-z_][\w.]*\(\)|[A-Za-z]\w*_\w+|`[^`]+`")


@pytest.fixture()
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture()
def clean_user_file():
    path = knowledge.user_path()
    path.unlink(missing_ok=True)
    yield path
    path.unlink(missing_ok=True)


def _entries() -> list[dict]:
    """畫面拿到的那一份(檢測方式的名稱和 Backend 給的一樣)。"""
    from codereview.desktop.backend import MODE_LABELS

    return knowledge.entries(CATALOG, None, {k: v + "檢測" for k, v in MODE_LABELS.items()})


def test_every_body_field_has_current_english():
    stale, missing = [], []
    for entry in _entries():
        table = BODY.get(entry["id"], {})
        for field in FIELDS:
            text = entry.get(field) or ""
            if not CJK.search(text):
                continue
            if field not in table:
                missing.append(f"{entry['id']}.{field}")
            elif table[field][0] != source_hash(text):
                stale.append(f"{entry['id']}.{field}(中文改過,英文要跟著改,指紋改成 {source_hash(text)})")
    assert not missing, f"沒有英文:{missing}"
    assert not stale, f"英文過時:{stale}"
    ids = {e["id"] for e in _entries()}
    assert not set(BODY) - ids, f"知識庫已經沒有的項目:{sorted(set(BODY) - ids)}"
    assert len(BODY) == len(ids) and sum(len(v) for v in BODY.values()) >= 950


def test_english_keeps_rule_ids_names_and_code():
    lost = []
    for entry in _entries():
        english = body_english(entry)
        for field in FIELDS:
            for token in set(KEEP.findall(entry.get(field) or "")):
                if token not in english[field]:
                    lost.append(f"{entry['id']}.{field}: {token}")
            # 清單與程式碼的行數一樣(結構沒變)
            if entry.get(field):
                assert english[field].count("\n") == entry[field].count("\n"), (entry["id"], field)
    assert not lost, lost


def test_english_view_has_no_cjk_except_user_entries(qt_app, store, tmp_path, clean_user_file):
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    assert backend.addKnowledgeMethod("刪除前沒有確認擁有者", "刪除或修改資料時只用編號,沒有確認是誰的。",
                                      "DELETE 或 UPDATE 的條件只有 id,沒有擁有者的條件。", "管理員的功能") == ""
    chinese = backend.property("knowledgeBase")["entries"]
    backend.setLanguage("en")
    entries = backend.property("knowledgeBase")["entries"]
    left = []
    for entry in entries:
        if entry["editable"]:
            assert entry["what"] == "刪除或修改資料時只用編號,沒有確認是誰的。"          # 使用者寫的照原文
            continue
        for key, value in entry.items():
            values = value if isinstance(value, list) else [value]
            left += [f"{entry['id']}.{key}" for v in values if isinstance(v, str) and CJK.search(v)]
    assert not left, left
    syntax = next(e for e in entries if e["id"] == "KB-R-syntax")
    assert syntax["what"] == "Syntax problems that make the file fail to parse or run."
    assert "Rule IDs: E9, PARSE001. Runs in every scan mode." in syntax["how"]
    method = next(e for e in entries if e["id"] == "KB-AI-106")
    assert method["severityLabel"] == "Medium" and method["proposedBy"] == "Input validation expert"
    backend.setLanguage("ja")                                                       # 其他介面語言用英文
    assert next(e for e in backend.property("knowledgeBase")["entries"] if e["id"] == "KB-R-syntax")["what"] == syntax["what"]
    backend.setLanguage("zh_TW")
    assert backend.property("knowledgeBase")["entries"] == chinese                  # 繁體中文原樣


def test_traditional_unchanged_and_simplified_converted():
    from codereview.desktop.sentences import _simplified, knowledge_entry

    entry = next(e for e in _entries() if e["id"] == "KB-AI-101")
    assert knowledge_entry(entry, "zh_TW") == entry
    simplified = knowledge_entry(entry, "zh_CN")
    if _simplified() is None:                                                        # 沒有 OpenCC:照繁體
        assert simplified == entry
        return
    assert simplified["id"] == "KB-AI-101" and simplified["rules"] == entry["rules"]
    assert "确认" in simplified["what"] and "確認" not in simplified["what"]
    assert simplified["proposedBy"] == "并行专家"


def test_changed_chinese_falls_back_to_chinese_for_that_field():
    entry = next(e for e in _entries() if e["id"] == "KB-R-sqli")
    changed = {**entry, "what": entry["what"] + "(改過)"}
    english = body_english(changed)
    assert english["what"] == changed["what"]                                       # 過時的英文不顯示
    assert english["how"] == BODY["KB-R-sqli"]["how"][1]                            # 其他欄位照常
    assert body_english({"id": "KB-USER-001", "what": "自己寫的"})["what"] == "自己寫的"
