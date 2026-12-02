"""知識庫:檢測方法的清單、寫進 AI 提示的那一段、自己新增與納入。"""
from __future__ import annotations

import json

import pytest
from PySide6.QtWidgets import QApplication

from codereview import knowledge
from codereview.ai import reviewer
from codereview.ai.reviewer import CATEGORIES
from codereview.checks.catalog import CATALOG
from codereview.desktop.backend import Backend


@pytest.fixture(scope="module")
def qt_app():
    return QApplication.instance() or QApplication([])


@pytest.fixture()
def clean_user_file():
    path = knowledge.user_path()
    path.unlink(missing_ok=True)
    yield path
    path.unlink(missing_ok=True)


def test_builtin_file_is_complete_and_consistent():
    data = knowledge.builtin()
    methods = data["methods"]
    ids = [m["id"] for m in data["principles"] + data["categories"] + methods]
    assert len(ids) == len(set(ids)) and len(methods) >= 15
    for method in methods:
        for key in ("title", "what", "how", "skip", "bad", "good", "review", "proposed_by", "cwe"):
            assert method.get(key), (method["id"], key)
        assert method["category"] in CATEGORIES and method["severity"] in knowledge.SEVERITY_NAMES
        assert method["status"] == "adopted"
    assert {c["key"] for c in data["categories"]} == set(CATEGORIES)          # 八種類別都有說明
    assert len(data["rejected"]) >= 10 and all(r.get("why") and r.get("round") in (1, 2, 3, 4, 5) for r in data["rejected"])


def test_entries_cover_every_catalog_check_and_every_ai_method(clean_user_file):
    items = knowledge.entries(CATALOG, clean_user_file)
    stats = knowledge.summary(items)
    assert stats["rules"] == len(CATALOG) and stats["ai"] == len(knowledge.builtin()["methods"])
    assert stats["aiRules"] == 15 and stats["candidates"] == 0
    assert len({e["id"] for e in items}) == len(items)
    rule = next(e for e in items if e["id"] == "KB-R-undefined")
    assert "F821" in rule["rules"] and "ruff" in rule["how"]


def test_adopted_methods_are_part_of_the_ai_prompt_and_its_version(clean_user_file):
    section = knowledge.prompt_section(clean_user_file)
    assert "[KB-AI-107]" in section and "不要報" in section and "知識庫 代號" in section
    assert reviewer.SYSTEM_PROMPT in reviewer.system_prompt() and "[KB-AI-101]" in reviewer.system_prompt()
    before = reviewer.prompt_version()
    entry = knowledge.new_user_method([], {"title": "刪除前沒有確認擁有者", "what": "刪除資料時只用編號。", "how": "DELETE 的條件只有 id。"})
    assert entry["id"] == "KB-USER-001" and entry["status"] == "candidate"
    knowledge.save_user_methods(clean_user_file, [entry])
    assert reviewer.prompt_version() == before and "KB-USER-001" not in reviewer.system_prompt()      # 候選的不會用在檢測
    knowledge.save_user_methods(clean_user_file, [{**entry, "status": "adopted"}])
    assert reviewer.prompt_version() != before and "[KB-USER-001]" in reviewer.system_prompt()        # 納入之後才用,版本跟著變


def test_backend_lists_adds_and_adopts_methods(qt_app, store, clean_user_file):
    backend = Backend(store)
    backend.showKnowledge()
    assert backend.page == "knowledge" and backend.knowledgeBase["summary"]["rules"] == len(CATALOG)
    assert backend.addKnowledgeMethod("太短", "x", "y", "") != ""                                    # 寫得太少不收
    assert backend.addKnowledgeMethod("刪除前沒有確認擁有者", "刪除或修改資料時只用編號,沒有確認是誰的。",
                                      "DELETE 或 UPDATE 的條件只有 id,沒有擁有者的條件。", "管理員的功能") == ""
    mine = [e for e in backend.knowledgeBase["entries"] if e["editable"]]
    assert len(mine) == 1 and mine[0]["status"] == "candidate" and backend.knowledgeBase["summary"]["candidates"] == 1
    backend.setKnowledgeStatus(mine[0]["id"], "adopted")
    assert json.loads(clean_user_file.read_text(encoding="utf-8"))["methods"][0]["status"] == "adopted"
    assert backend.knowledgeBase["summary"]["ai"] == len(knowledge.builtin()["methods"]) + 1
    backend.setKnowledgeStatus("KB-AI-101", "disabled")                                              # 內建的不能改
    assert next(e for e in backend.knowledgeBase["entries"] if e["id"] == "KB-AI-101")["status"] == "adopted"
    backend.setKnowledgeStatus(mine[0]["id"], "delete")
    assert not [e for e in backend.knowledgeBase["entries"] if e["editable"]]


def test_every_rule_check_says_how_it_finds_problems(clean_user_file):
    from codereview.knowledge import rules_data

    assert set(rules_data.CHECKS) == {check.id for check in CATALOG}                  # 新增檢查項目時要補說明
    assert {check.tool for check in CATALOG} <= set(rules_data.ENGINES)
    assert all(len(value) == 4 and value[0] for value in rules_data.CHECKS.values())
    items = {e["id"]: e for e in knowledge.entries(CATALOG, clean_user_file)}
    for check in CATALOG:
        entry = items[f"KB-R-{check.id}"]
        assert "做法:" in entry["how"] and len(entry["how"]) > 60, check.id          # 不能只有工具名稱與規則代號
        assert "做不到的事" in entry["skip"], check.id
    taint = items["KB-R-taint-sql"]
    assert "execute()" in taint["how"] and "request.args" in taint["how"] and "?" in taint["good"] and "%" in taint["bad"]
    with_example = sum(1 for check in CATALOG if items[f"KB-R-{check.id}"]["bad"])
    assert with_example >= 75                                                        # 大部分都附一個有問題的寫法


def test_knowledge_examples_do_not_trip_the_secret_scanner():
    from pathlib import Path

    from codereview.analyzers.secrets import secret_findings
    from codereview.knowledge import rules_data

    assert secret_findings("rules_data.py", Path(rules_data.__file__).read_text(encoding="utf-8")) == []
