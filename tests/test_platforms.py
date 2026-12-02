"""Windows 以外的平台(macOS、Linux)與 ARM:字型、圖示、資料夾、金鑰、打包的檔名與 CI 設定。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "packaging"))


def test_platform_tags_name_the_system_and_the_architecture():
    import build

    assert build.platform_tag("win32", "AMD64") == "windows-x64"
    assert build.platform_tag("win32", "ARM64") == "windows-arm64"
    assert build.platform_tag("linux", "x86_64") == "linux-x64"
    assert build.platform_tag("linux", "aarch64") == "linux-arm64"
    assert build.platform_tag("darwin", "arm64") == "macos-arm64"
    assert build.platform_tag("darwin", "x86_64") == "macos-x64"
    for machine in ("i686", "x86", "armv7l"):                    # Qt 6 沒有 32 位元版
        with pytest.raises(SystemExit):
            build.arch_name(machine)


def test_every_icon_has_a_phosphor_glyph_for_other_systems():
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    mapping = (ROOT / "ui" / "CodeReview" / "IconMap.js").read_text(encoding="utf-8")
    mapped = {chr(int(code, 16)) for code in re.findall(r'^\s*"\\u([0-9A-F]{4})":', mapping, re.M)}
    glyphs = {}
    for name, value in re.findall(r'readonly property string (ico\w+): "([^"]*)"', constants):
        glyphs[name] = value.encode("latin-1", "backslashreplace").decode("unicode_escape") if "\\u" in value else value
    assert len(glyphs) > 80
    missing = [name for name, glyph in glyphs.items() if glyph not in mapped]
    assert not missing, missing
    assert (ROOT / "ui" / "CodeReview" / "fonts" / "Phosphor.ttf").stat().st_size > 100_000
    assert "Phosphor" in (ROOT / "THIRD_PARTY_NOTICES.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def qt_app():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


def test_icon_font_loads_and_maps_on_other_systems(qt_app):
    from PySide6.QtGui import QFontDatabase

    font_id = QFontDatabase.addApplicationFont(str(ROOT / "ui" / "CodeReview" / "fonts" / "Phosphor.ttf"))
    assert font_id >= 0 and QFontDatabase.applicationFontFamilies(font_id) == ["Phosphor"]


def test_fonts_have_a_name_for_every_system():
    from codereview.desktop import fonts

    assert fonts.family("text", "win32") == "Microsoft JhengHei UI"
    assert fonts.family("text", "darwin") == "PingFang TC"
    assert fonts.family("code", "linux") == "DejaVu Sans Mono"
    constants = (ROOT / "ui" / "CodeReview" / "Constants.qml").read_text(encoding="utf-8")
    assert '"PingFang TC"' in constants and '"Noto Sans CJK TC"' in constants and "Qt.platform.os" in constants


def test_data_folder_follows_each_system(monkeypatch, tmp_path):
    from codereview.storage import db

    monkeypatch.delenv("CODEREVIEW_HOME", raising=False)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(db.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(db.sys, "platform", "darwin")
    assert db.data_dir() == tmp_path / "Library" / "Application Support" / "CodeReviewApp"
    monkeypatch.setattr(db.sys, "platform", "linux")
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    assert db.data_dir() == tmp_path / ".local" / "share" / "CodeReviewApp"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert db.data_dir() == tmp_path / "xdg" / "CodeReviewApp"
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    assert db.data_dir() == tmp_path / "local" / "CodeReviewApp"


class _FakeKeyring:
    def __init__(self):
        self.saved = {}

    def set(self, action, provider, key=""):
        if action == "save":
            self.saved[provider] = key
            return None
        if action == "load":
            return self.saved.get(provider, "")
        self.saved.pop(provider, None)
        return None


def test_other_systems_keep_the_key_in_the_system_keyring(monkeypatch, tmp_path):
    from codereview.ai import keystore

    ring = _FakeKeyring()
    monkeypatch.setattr(keystore.os, "name", "posix")
    monkeypatch.setattr(keystore, "_keyring_call", ring.set)
    monkeypatch.setattr(keystore, "_path", lambda provider="claude": tmp_path / f"{provider}.bin")
    monkeypatch.setattr(keystore, "_EXISTS_CACHE", {})
    secret = "sk-test-" + "x" * 30
    keystore.save(f"  {secret} ", "openai")
    assert ring.saved == {"openai": secret}
    assert secret.encode() not in (tmp_path / "openai.bin").read_bytes()      # 檔案只是記號
    assert keystore.load("openai") == secret and keystore.exists("openai")
    keystore.clear("openai")
    assert ring.saved == {} and not (tmp_path / "openai.bin").exists() and keystore.load("openai") == ""


def test_without_a_keyring_saving_says_to_use_an_environment_variable(monkeypatch, tmp_path):
    from codereview.ai import keystore

    def unavailable(action, provider, key=""):
        raise keystore.KeyStoreUnavailable("沒有鑰匙圈;請改用環境變數")

    monkeypatch.setattr(keystore.os, "name", "posix")
    monkeypatch.setattr(keystore, "_keyring_call", unavailable)
    monkeypatch.setattr(keystore, "_path", lambda provider="claude": tmp_path / "k.bin")
    with pytest.raises(keystore.KeyStoreUnavailable, match="環境變數"):
        keystore.save("sk-test-" + "y" * 30)
    assert not (tmp_path / "k.bin").exists()                               # 沒存成功就不留記號


def test_smoke_runs_visibly_where_offscreen_cannot_draw_3d(monkeypatch):
    import smoke

    monkeypatch.delenv("QT_QPA_PLATFORM", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    assert smoke.smoke_env(platform_name="win32")["QT_QPA_PLATFORM"] == "offscreen"
    assert "QT_QPA_PLATFORM" not in smoke.smoke_env(platform_name="darwin")
    assert smoke.smoke_env("opengl", platform_name="darwin")["QSG_RHI_BACKEND"] == "opengl"
    monkeypatch.setenv("DISPLAY", ":99")
    assert "QT_QPA_PLATFORM" not in smoke.smoke_env(platform_name="linux")       # 有螢幕(或 xvfb):用它畫 3D
    monkeypatch.delenv("DISPLAY")
    assert smoke.smoke_env(platform_name="linux")["QT_QPA_PLATFORM"] == "offscreen"


def test_setup_and_install_scripts_exist_for_macos_and_linux():
    setup = (ROOT / "scripts" / "setup.sh").read_text(encoding="utf-8")
    assert "-m venv .venv" in setup and "requirements-dev.txt" in setup and "--no-deps -e ." in setup
    for name in ("install.sh", "uninstall.sh", "README-Linux.txt", "ci-deps.sh"):
        assert (ROOT / "packaging" / "linux" / name).is_file(), name
    assert "Open Anyway" in (ROOT / "packaging" / "macos" / "README-macOS.txt").read_text(encoding="utf-8")
    for script in (ROOT / "scripts" / "setup.sh", ROOT / "packaging" / "linux" / "install.sh"):
        assert b"\r\n" not in script.read_bytes(), script                 # sh 讀不了 CRLF


def test_release_builds_every_platform_and_skips_arm_while_private():
    import yaml

    flow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8"))
    plan = flow["jobs"]["plan"]["steps"][0]["run"]
    for tag, runner in (("windows-x64", "windows-latest"), ("windows-arm64", "windows-11-arm"), ("linux-x64", "ubuntu-22.04"),
                        ("linux-arm64", "ubuntu-24.04-arm"), ("macos-arm64", "macos-15"), ("macos-x64", "macos-15-intel")):
        assert f'"tag": "{tag}", "os": "{runner}"' in plan, tag
    assert plan.count('"public_only": True') == 2
    uploads = str(flow["jobs"]["build"]["steps"])
    for kind in ("Setup.exe", "portable.zip", ".AppImage", ".tar.gz", ".deb", ".dmg"):
        assert kind in uploads, kind
    ci = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
    assert {"test", "test-linux", "package", "package-linux"} <= set(ci["jobs"])
    mac = yaml.safe_load((ROOT / ".github" / "workflows" / "macos.yml").read_text(encoding="utf-8"))
    triggers = mac[True] if True in mac else mac["on"]
    assert "pull_request" not in triggers and set(triggers["push"]["branches"]) == {"ci/macos"}   # 10 倍計費:不自動跑
