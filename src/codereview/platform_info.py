"""這台電腦是哪一種:系統(windows、macos、linux)與處理器架構(x64、arm64)。

發布的檔名帶著它(例如 Argus-0.2.1-windows-x64-Setup.exe),打包(packaging/build.py)與檢查新版本
(desktop/maintenance.py 挑要下載的檔案)用同一個規則。
"""
from __future__ import annotations

import platform
import sys

# 每個平台建議下載的檔案(檔名結尾);第一個找得到的就是
PREFERRED_DOWNLOADS = {
    "windows": ("-Setup.exe", "-portable.zip"),
    "macos": (".dmg",),
    "linux": (".AppImage", ".deb", ".tar.gz"),
}


def system_name(platform_name: str | None = None) -> str:
    name = platform_name or sys.platform
    return "windows" if name == "win32" else "macos" if name == "darwin" else "linux"


def arch_name(machine: str | None = None, strict: bool = True) -> str | None:
    """x64 或 arm64。32 位元(Qt 6 沒有 32 位元版)與認不得的:strict 時丟 SystemExit,否則回傳 None。"""
    m = (machine or platform.machine()).lower()
    if m in ("amd64", "x86_64", "x64"):
        return "x64"
    if m in ("arm64", "aarch64", "armv8l"):
        return "arm64"
    if strict:
        raise SystemExit(f"不支援的處理器架構:{machine or platform.machine()}(Argus 只支援 64 位元的 x64 與 ARM64)")
    return None


def platform_tag(platform_name: str | None = None, machine: str | None = None, strict: bool = True) -> str | None:
    """發布檔名裡的平台與架構,例如 windows-x64、linux-arm64、macos-arm64。"""
    arch = arch_name(machine, strict)
    return f"{system_name(platform_name)}-{arch}" if arch else None


def pick_download(asset_names: list[str], tag: str | None) -> str | None:
    """發布的檔案裡,這台電腦該下載哪一個(檔名);沒有對應的回傳 None。"""
    if not tag:
        return None
    system = tag.split("-", 1)[0]
    for ending in PREFERRED_DOWNLOADS.get(system, ()):
        for name in asset_names:
            if f"-{tag}" in name and name.endswith(ending):
                return name
    return None
