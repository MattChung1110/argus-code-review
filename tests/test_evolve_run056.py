"""第 56 輪(BL-22 後半的第一步):檢測發現的標題跟著介面語言。先做最常出現的規則;AI 寫的標題照原文。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_every_title_template_really_exists_in_the_code():
    """英文表的鍵要和程式裡產生標題的樣板一字不差,否則永遠比對不到。"""
    sys.path.insert(0, str(ROOT / "tools"))
    import notice_templates

    from codereview.desktop.titles_en import TITLE_PARTS, TITLES

    source = notice_templates.source_templates()
    missing = [t for t in TITLES if t not in source]
    assert not missing, f"titles_en.py 的這些標題在程式裡找不到(字不一樣?):{missing}"
    for template, english in {**TITLES, **TITLE_PARTS}.items():
        assert {int(i) for i in re.findall(r"\{(\d)\}", english)} == set(range(template.count("{}"))), template
        assert not re.search(r"[一-鿿]", english), template


def test_titles_from_real_rules_come_out_in_english(tmp_path, store):
    """真的檢測一個專案:規則產生的標題,表裡有的都要翻得出來(英文裡沒有中文)。"""
    from codereview.desktop.sentences import finding_title
    from codereview.desktop.titles_en import TITLES
    from codereview.scan import ScanOptions, run_scan

    body = "def f(a, b, c, d, e, f2, g, h):\n" + "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25)) + "    return 0\n"
    (tmp_path / "app.py").write_text(body + "\n\ndef test_nothing():\n    x = 1\n", encoding="utf-8")
    result = run_scan(tmp_path, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    patterns = [re.compile("(.+?)".join(re.escape(p) for p in t.split("{}"))) for t in TITLES]
    known = [f.title for f in result.findings if any(p.fullmatch(f.title) for p in patterns)]
    assert len(known) >= 3, [f.title for f in result.findings]
    for title in known:
        english = finding_title(title, "en")
        assert english != title and not re.search(r"[一-鿿]", english), (title, english)


def test_finding_title_examples_and_fallbacks():
    from codereview.desktop.sentences import finding_title

    assert finding_title("函式 pick 複雜度過高(21)", "en") == "Function pick is too complex (21)"
    assert finding_title("沒有任何地方用到的函式:icon_pos", "en") == "Unused function: icon_pos"
    assert finding_title("外鍵 orders.user_id 沒有索引", "en") == "Foreign key orders.user_id has no index"
    assert finding_title("以物件真偽值判斷 vault 是否存在", "en") == "以物件真偽值判斷 vault 是否存在"     # AI 寫的:原文
    assert finding_title("函式 pick 複雜度過高(21)", "zh_CN") == "函数 pick 复杂度过高(21)"
    assert finding_title("函式 pick 複雜度過高(21)", "zh_TW") == "函式 pick 複雜度過高(21)"


def test_findings_list_and_detail_follow_the_language(store, tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.findings_model import ROLES
    from codereview.desktop.settings import Settings
    from codereview.scan import ScanOptions, run_scan

    QApplication.instance() or QApplication([])
    project = tmp_path / "proj"
    project.mkdir()
    body = "def f(a, b, c, d, e, f2, g, h):\n" + "".join(f"    if a == {i}:\n        return {i}\n" for i in range(25)) + "    return 0\n"
    (project / "a.py").write_text(body, encoding="utf-8")
    run_scan(project, store, "quick", options=ScanOptions(behaviour=False, run_tests=False))
    backend = Backend(store, settings=Settings(tmp_path / "settings.json"))
    backend.openProject(str(project))
    model = backend._findings
    role = Qt.UserRole + 1 + ROLES.index("title")
    rows = [model.index(i) for i in range(model.rowCount())]
    titles = [model.data(i, role) for i in rows]
    position = next(i for i, t in enumerate(titles) if t.startswith("函式 f 複雜度過高"))
    changed = []
    model.dataChanged.connect(lambda *a: changed.append(a))
    backend.setLanguage("en")
    assert changed and model.data(rows[position], role).startswith("Function f is too complex (")
    backend.selectFinding(position)
    assert backend.property("selected")["title"].startswith("Function f is too complex (")
    backend.setLanguage("zh_TW")
    assert backend.property("selected")["title"].startswith("函式 f 複雜度過高")
