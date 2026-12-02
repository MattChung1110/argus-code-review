"""第 57 輪(BL-22):AI 寫的問題、主管摘要與問答,直接用介面的語言寫(不用事後翻譯自由文字)。
繁體中文時提示和原本一模一樣:快取與比對的基準不受影響。全部用假的 AI,不連網、不花錢。"""
from __future__ import annotations

from codereview.ai.providers import FakeProvider


def _review(language: str, cache=None):
    from codereview.ai.reviewer import AIReviewer

    seen = []

    def handler(user: str) -> dict:
        return {"findings": []}

    provider = FakeProvider(handler)
    original = provider.complete_json

    def spy(system, user, schema):
        seen.append(system)
        return original(system, user, schema)

    provider.complete_json = spy
    AIReviewer(provider, cache=cache, language=language).review_file("a.py", "x = 1\n", [])
    return seen


def test_traditional_chinese_prompt_is_unchanged():
    from codereview.ai.reviewer import SYSTEM_PROMPT, system_prompt

    assert system_prompt() == system_prompt("zh_TW")
    assert system_prompt("zh_TW").startswith(SYSTEM_PROMPT)
    assert "title、message、risk、suggestion 請用繁體中文。" in _review("zh_TW")[0]


def test_review_writes_in_the_interface_language():
    english = _review("en")[0]
    assert "請用英文(English)" in english and "請用繁體中文。" not in english.split("若沒有問題")[0]
    assert "請用简体中文" in _review("zh_CN")[0]
    assert "請用繁體中文" in _review("fr")[0]                        # 不認得的語言:照原本


def test_cached_answers_are_not_reused_across_languages():
    class Cache(dict):
        def set(self, key, value):
            self[key] = value

    cache = Cache()
    assert len(_review("zh_TW", cache)) == 1 and len(_review("zh_TW", cache)) == 0      # 同語言第二次走快取
    assert len(_review("en", cache)) == 1                                              # 換語言要重問
    assert len(cache) == 2


def test_summary_and_questions_follow_the_language():
    from codereview.ai import extras

    systems = []

    def handler(user: str) -> dict:
        return {"summary": "s", "priorities": [], "diff_note": "", "answer": "a", "references": []}

    provider = FakeProvider(handler)
    original = provider.complete_json
    provider.complete_json = lambda system, user, schema: systems.append(system) or original(system, user, schema)
    facts = {"project": "p", "health": 80.0, "counts": {}, "gate": {"label": "通過"}}
    extras.executive_summary(provider, facts)
    extras.executive_summary(provider, facts, "en")
    extras.answer_question(provider, "哪裡最危險?", "資料", "en")
    extras.answer_question(provider, "哪裡最危險?", "資料", "zh_CN")
    extras.answer_question(provider, "哪裡最危險?", "資料")
    assert systems[0] == extras.SUMMARY_SYSTEM and "用英文(English)寫" in systems[1]
    assert "用英文(English)、" in systems[2] and "用简体中文、" in systems[3] and systems[4] == extras.QA_SYSTEM


def test_scan_option_reaches_the_reviewer(tmp_path, store):
    from codereview.scan import ScanOptions, run_scan

    (tmp_path / "a.py").write_text("def f(x):\n    return x\n", encoding="utf-8")
    systems = []
    provider = FakeProvider(lambda user: {"findings": []})
    original = provider.complete_json
    provider.complete_json = lambda system, user, schema: systems.append(system) or original(system, user, schema)
    run_scan(tmp_path, store, "standard", provider=provider, options=ScanOptions(behaviour=False, ai_language="en"))
    assert systems and any("請用英文(English)" in s for s in systems)
