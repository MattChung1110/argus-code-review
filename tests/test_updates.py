"""版本號只有一個來源;檢查新版本讀 GitHub Releases,挑這台電腦用的檔案,有新版時提示一次,可以略過或關掉。"""
from __future__ import annotations

import io
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_version_has_one_source_and_the_release_checks_the_tag():
    import tomllib

    import yaml

    from codereview import __version__, release_notes

    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert "version" not in project["project"] and project["project"]["dynamic"] == ["version"]
    assert project["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "codereview.__version__"}
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)                     # 語意化版本
    assert release_notes.CURRENT["version"] == __version__
    assert f"## [{__version__}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    assert (ROOT / "docs" / "releases" / f"v{__version__}.md").is_file()
    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    steps = "\n".join(step.get("run", "") for step in flow["jobs"]["build"]["steps"])
    assert "__version__" in steps and "does not match" in steps
    releasing = (ROOT / "docs" / "RELEASING.md").read_text(encoding="utf-8")
    for needle in ("__version__", "CHANGELOG", "git tag -a", "draft", "Watch → Custom → Releases"):
        assert needle in releasing, needle


def test_versions_compare_by_number():
    from codereview.desktop.maintenance import version_key

    assert version_key("0.2.10") > version_key("0.2.9") > version_key("v0.2.0")
    assert version_key("1.0.0") > version_key("0.99.99") and version_key("") == ()


def test_each_computer_gets_its_own_download():
    from codereview.platform_info import pick_download, platform_tag

    names = ["Argus-0.3.0-windows-x64-Setup.exe", "Argus-0.3.0-windows-x64-portable.zip", "Argus-0.3.0-windows-arm64-Setup.exe",
             "Argus-0.3.0-linux-x64.tar.gz", "Argus-0.3.0-linux-x64.AppImage", "Argus-0.3.0-linux-arm64.deb",
             "Argus-0.3.0-macos-arm64.dmg", "Argus-0.3.0-macos-x64.dmg"]
    assert pick_download(names, "windows-x64") == "Argus-0.3.0-windows-x64-Setup.exe"
    assert pick_download(names, "windows-arm64") == "Argus-0.3.0-windows-arm64-Setup.exe"
    assert pick_download(names, "linux-x64") == "Argus-0.3.0-linux-x64.AppImage"
    assert pick_download(names, "linux-arm64") == "Argus-0.3.0-linux-arm64.deb"
    assert pick_download(names, "macos-arm64") == "Argus-0.3.0-macos-arm64.dmg"
    assert pick_download(names, None) is None and platform_tag("linux", "i686", strict=False) is None


class _Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _github(monkeypatch, payload, seen=None):
    from codereview.ai import providers

    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)

    def fake_open(request, timeout=8.0):
        if seen is not None:
            seen.append(request)
        return _Response(json.dumps(payload).encode("utf-8"))

    monkeypatch.setattr(providers, "open_http", fake_open)


RELEASE = {"tag_name": "v0.3.0", "draft": False, "prerelease": False, "body": "What's new",
           "html_url": "https://github.com/MattChung1110/argus-code-review/releases/tag/v0.3.0",
           "assets": [{"name": "Argus-0.3.0-macos-arm64.dmg", "browser_download_url": "https://github.com/dl/mac.dmg"},
                      {"name": "Argus-0.3.0-windows-x64-Setup.exe", "browser_download_url": "https://github.com/dl/setup.exe"}]}


def test_update_check_reads_the_latest_github_release_and_sends_nothing(monkeypatch):
    from codereview.desktop import maintenance

    seen = []
    _github(monkeypatch, RELEASE, seen)
    monkeypatch.setattr("codereview.platform_info.platform_tag", lambda *a, **k: "macos-arm64")
    result = maintenance.check_update("", 20, current_version="0.2.0")
    assert result["state"] == "newer" and result["version"] == "0.3.0"
    assert result["url"] == "https://github.com/dl/mac.dmg" and result["file"] == "Argus-0.3.0-macos-arm64.dmg"
    request = seen[0]
    assert request.full_url == "https://api.github.com/repos/MattChung1110/argus-code-review/releases/latest"
    assert request.data is None and request.get_method() == "GET"                 # 只讀,不送任何資料
    assert set(k.lower() for k in request.headers) <= {"accept", "user-agent"}
    assert maintenance.check_update("", 20, current_version="0.3.0")["state"] == "latest"
    _github(monkeypatch, {**RELEASE, "prerelease": True})
    assert maintenance.check_update("", 20, current_version="0.2.0")["state"] == "latest"   # 預覽版不提示


def test_update_check_fails_quietly_offline():
    from codereview.desktop import maintenance

    assert maintenance.check_update("", 20)["state"] == "error"                 # 測試是離線模式


@pytest.fixture
def backend(store, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings

    QApplication.instance() or QApplication([])
    return Backend(store, settings=Settings(tmp_path / "settings.json"))


def test_auto_check_runs_once_a_day_and_respects_the_switches(backend, monkeypatch):
    started = []
    monkeypatch.delenv("CODEREVIEW_OFFLINE", raising=False)

    class Worker:
        def __init__(self, *args):
            started.append(args)
            self.done = self.finished = type("S", (), {"connect": lambda *a: None})()

        def start(self):
            pass

        def deleteLater(self):
            pass

    monkeypatch.setattr("codereview.desktop.backend.CallWorker", Worker)
    now = datetime(2026, 12, 2, 12, tzinfo=timezone.utc)
    assert backend.autoCheckUpdate(now) is True and len(started) == 1
    backend._update_auto_worker = None
    assert backend.autoCheckUpdate(now + timedelta(hours=3)) is False             # 一天最多一次
    assert backend.autoCheckUpdate(now + timedelta(hours=25)) is True
    backend._update_auto_worker = None
    backend.setUpdateAuto(False)
    assert backend.updateAuto is False and backend.autoCheckUpdate(now + timedelta(days=3)) is False
    backend.setUpdateAuto(True)
    monkeypatch.setenv("CODEREVIEW_OFFLINE", "1")
    assert backend.autoCheckUpdate(now + timedelta(days=4)) is False              # 離線模式不查


def test_new_version_is_offered_once_and_can_be_skipped(backend, monkeypatch):
    opened = []
    monkeypatch.setattr("codereview.desktop.backend.QDesktopServices.openUrl", lambda url: opened.append(url.toString()))
    offer = {"state": "newer", "version": "0.3.0", "url": "https://github.com/dl/mac.dmg", "page": "https://github.com/x"}
    backend._on_update_auto("update-auto", "", offer)
    assert backend.updateOffer["version"] == "0.3.0"
    backend.openUpdate()
    assert opened == ["https://github.com/dl/mac.dmg"] and backend.updateOffer == {}
    backend._on_update_auto("update-auto", "", offer)
    backend.skipUpdate()
    assert backend.updateSkipped == "0.3.0" and backend.updateOffer == {}
    backend._on_update_auto("update-auto", "", offer)
    assert backend.updateOffer == {}                                                # 略過的版本不再提示
    backend._on_update_auto("update-auto", "", {**offer, "version": "0.3.1"})
    assert backend.updateOffer["version"] == "0.3.1"
    backend.dismissUpdate()
    assert backend.updateOffer == {}
    backend._on_update_auto("update-auto", "", {"state": "error", "text": "x"})
    assert backend.updateOffer == {}                                                # 查不到不吭聲


def test_only_https_links_are_opened(backend, monkeypatch):
    opened = []
    monkeypatch.setattr("codereview.desktop.backend.QDesktopServices.openUrl", lambda url: opened.append(url))
    backend._update_offer = {"state": "newer", "version": "9", "url": "file:///C:/evil.exe"}
    backend.openUpdate()
    assert opened == []


def test_interface_and_privacy_text_mention_the_update_check():
    banner = (ROOT / "ui" / "CodeReviewContent" / "UpdateBanner.qml").read_text(encoding="utf-8")
    for call in ("Backend.openUpdate()", "Backend.skipUpdate()", "Backend.dismissUpdate()"):
        assert call in banner
    assert "UpdateBanner {}" in (ROOT / "ui" / "CodeReviewContent" / "Screen01.ui.qml").read_text(encoding="utf-8")
    settings = (ROOT / "ui" / "CodeReviewContent" / "SettingsPage.qml").read_text(encoding="utf-8")
    assert "Backend.setUpdateAuto(checked)" in settings and 'Backend.checkUpdate("")' in settings
    mock = (ROOT / "ui" / "mock" / "CodeReviewBackend" / "Backend.qml").read_text(encoding="utf-8")
    assert "function openUpdate" in mock and "property var updateOffer" in mock
    for name in ("PRIVACY.md", "PRIVACY.en.md"):
        assert "api.github.com" in (ROOT / "docs" / "legal" / name).read_text(encoding="utf-8")
    for name in ("README.md", "README.zh-TW.md"):
        assert "Watch → Custom → Releases" in (ROOT / name).read_text(encoding="utf-8")
    english = json.loads((ROOT / "ui" / "i18n" / "en.json").read_text(encoding="utf-8"))
    assert english["立即檢查更新"] == "Check for updates now"


def test_download_tables_link_every_file_of_this_version(monkeypatch):
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location("download_table", ROOT / "tools" / "download_table.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    monkeypatch.setattr(sys, "argv", ["download_table.py", "--check"])
    assert tool.main() == 0                                             # README 與發行說明的表格是這個版本的
    from codereview import __version__

    names = tool.file_names()
    assert len(names) == 12 and all(__version__ in n for n in names)          # 6 個平台,Windows 2 個、Linux 3 個、Mac 1 個
    for path in ("README.md", "README.zh-TW.md", f"docs/releases/v{__version__}.md"):
        text = (ROOT / path).read_text(encoding="utf-8")
        for name in names:
            assert f"](https://github.com/MattChung1110/argus-code-review/releases/download/v{__version__}/{name})" in text, (path, name)
    notes = (ROOT / "docs" / "releases" / f"v{__version__}.md").read_text(encoding="utf-8")
    assert notes.index("<!-- downloads:start -->") < notes.index("Argus is a read-only")       # 下載在最上面
    assert "…-windows" not in notes and "Linux: (" not in notes
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert readme.index("img.shields.io/github/v/release") < readme.index("## What it does")   # 主視覺下面就是下載按鈕
