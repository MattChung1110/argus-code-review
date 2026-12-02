"""公開前檢查(第 1 輪)找到的問題:修好之後不要再出現。"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_scan_page_texts_have_english():
    from codereview.desktop import sentences

    assert sentences.to_english("執行 密碼外洩掃描,檢查:寫死的密碼與金鑰", "SCAN") == \
        "Running Secret scanning: hard-coded passwords and keys"
    assert sentences.to_english("還有 37 個嚴重問題沒解決,評級最高 D", "SCAN").startswith("37 critical issue(s) still open")
    assert sentences.to_english("全專案", "SCAN") == "Whole project"
    assert sentences.to_english("上一次用的是別的檢測方式,AI 要全部重新審查", "SCAN").startswith("The last scan used another mode")


def test_every_rule_tool_and_purpose_has_english():
    from codereview import scan
    from codereview.desktop.notices_en import PARTS

    source = (ROOT / "src" / "codereview" / "scan.py").read_text(encoding="utf-8")
    purposes = re.search(r"purposes = \{(.*?)\}\n", source, re.S).group(1)
    for text in re.findall(r'"[\w-]+": "([^"]+)"', purposes):
        assert text in PARTS, text
    for label in scan.TOOL_LABELS.values():
        assert label in PARTS or re.fullmatch(r"[A-Za-z0-9 ./()-]+", label), label


def test_backend_shows_scan_texts_in_the_interface_language(monkeypatch):
    from codereview.desktop.backend import Backend

    class Fake:
        _lang = staticmethod(lambda: "en")
        _in_language = staticmethod(lambda text: text)
        _ui_text = Backend._ui_text
        _ui_fields = Backend._ui_fields

    fake = Fake()
    stages = fake._ui_fields([{"name": "x", "detail": "執行 Ruff,檢查:常見錯誤與陷阱", "result": ""}], ("name", "detail", "result"))
    assert stages[0]["detail"] == "Running Ruff: common mistakes and pitfalls"
    zh = Fake()
    zh._lang = lambda: "zh_TW"
    assert zh._ui_text("全專案") == "全專案"


def test_public_docs_have_no_internal_development_notes():
    for name in ("docs/使用說明.md", "DESIGN.md", "docs/references/code-review-practices.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert not re.search(r"第 ?\d+(?:[–-]\d+)? ?代", text), name
        assert "使用者 2026" not in text and "進化" not in text, name
    for name in ("README.md", "CONTRIBUTING.md", "SECURITY.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "for Windows." not in text and "Windows only" not in text, name
    assert "example.com/your-org" not in (ROOT / "docs" / "ci" / "github-actions.yml").read_text(encoding="utf-8")


def test_changelog_has_the_first_public_release_and_no_duplicates():
    from codereview import __version__

    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    section = text.split(f"## [{__version__}]", 1)[1].split("\n## [", 1)[0]
    assert "First public release" in section and "macOS and Linux" in section
    assert text.count("- First version:") == 1


def test_notices_list_what_the_packages_bundle():
    notices = (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")
    for name in ("Python runtime", "PyInstaller bootloader", "Phosphor Icons", "keyring"):
        assert name in notices, name
    pins = dict(line.split(";")[0].strip().split("==") for line in (ROOT / "requirements.txt").read_text(encoding="ascii").splitlines()
                if "==" in line)
    rows = {line.split("|")[1].strip().lower().replace("_", "-"): line.split("|")[2].strip()
            for line in notices.splitlines() if line.startswith("| ") and not line.startswith("| Component")}
    wrong = {name: (version, rows.get(name)) for name, version in pins.items() if name in rows and rows[name] != version}
    assert not wrong, wrong                                     # 清單上的版本就是裝的版本
