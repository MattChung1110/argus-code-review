r"""打包 Argus:先編譯介面翻譯,跑 PyInstaller,用打包好的程式跑一次冒煙測試,通過了才產生要發布的檔案。

用法(在專案根目錄,用裝好 requirements-dev.txt 的 python,例如 scripts/setup.ps1 或 scripts/setup.sh 建立的 .venv):
  python packaging/build.py
在哪個系統、哪種處理器上跑,就打包那個平台(PyInstaller 不能跨平台打包)。檔名都帶平台與架構,例如:
  Windows:Argus-<版本>-windows-x64-Setup.exe(安裝程式)、Argus-<版本>-windows-x64-portable.zip(免安裝)
  Linux:  Argus-<版本>-linux-x64.AppImage、Argus-<版本>-linux-x64.tar.gz、Argus-<版本>-linux-x64.deb
  macOS:  Argus-<版本>-macos-arm64.dmg(裡面是 Argus.app)
x64 換成 arm64 就是 ARM 版。資料夾版在 dist/build<版次>/。
AppImage 需要 appimagetool(環境變數 APPIMAGETOOL 指到它;沒有就略過 AppImage),.deb 需要 dpkg-deb。
"""
from __future__ import annotations

import json
import os

import re
import shutil
import subprocess
import sys
import tarfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
ICON_PNG = ROOT / "ui" / "CodeReviewContent" / "images" / "app_icon.png"
ICON_ICO = ROOT / "ui" / "CodeReviewContent" / "images" / "app_icon.ico"
# Linux 上 Qt 需要的系統函式庫(Ubuntu/Debian 的套件名稱):.deb 的依賴、說明文件都用這份
LINUX_LIBS = ["libegl1", "libgl1", "libxkbcommon0", "libxkbcommon-x11-0", "libxcb-cursor0", "libxcb-icccm4",
              "libxcb-keysyms1", "libxcb-shape0", "libxcb-xinerama0", "libfontconfig1", "libdbus-1-3"]


def version_info() -> tuple[str, int]:
    from codereview import __version__, release_notes

    return __version__, int(release_notes.CURRENT["build"])


from codereview.platform_info import arch_name, platform_tag, system_name  # noqa: E402,F401 - 和檢查新版本共用規則


def write_version_file(version: str, build: int) -> None:
    # 1.2.0rc1、2.0b1 這類 PEP 440 版本:每一段只取開頭的數字(取不到當 0),也不超過 Windows 版本欄位的上限
    nums = [min(int(m.group()), 65535) if (m := re.match(r"\d+", p)) else 0 for p in version.split(".")[:3]]
    parts = nums + [0] * (3 - len(nums)) + [build]
    text = f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={tuple(parts)}, prodvers={tuple(parts)}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040404B0', [
      StringStruct('CompanyName', 'Argus'),
      StringStruct('FileDescription', 'Argus 程式碼檢測'),
      StringStruct('FileVersion', '{version}.{build}'),
      StringStruct('InternalName', 'Argus'),
      StringStruct('OriginalFilename', 'Argus.exe'),
      StringStruct('ProductName', 'Argus'),
      StringStruct('ProductVersion', '{version} build {build}')])]),
    VarFileInfo([VarStruct('Translation', [0x0404, 1200])])
  ]
)
"""
    (ROOT / "packaging" / "version_info.txt").write_text(text, encoding="utf-8")


def strip_local_paths(folder: Path) -> None:
    """打包好的資料夾裡不能有打包這台電腦的路徑:pip 以可編輯方式安裝 Argus 時,套件資訊的 direct_url.json
    記著原始碼資料夾的位置,刪掉它(執行用不到)。再掃一次文字檔,還看得到這台電腦的路徑就停下來。"""
    for leftover in folder.rglob("direct_url.json"):
        leftover.unlink()
    private = {str(ROOT).lower(), str(ROOT.as_posix()).lower(), str(Path.home()).lower(), Path.home().as_posix().lower()}
    private = {p for p in private if len(p) > 3}                 # 根目錄(例如 / )不算
    found = []
    for path in folder.rglob("*"):
        if path.is_file() and not path.is_symlink() and path.suffix.lower() in (
                ".json", ".txt", ".md", ".toml", ".cfg", ".ini", ".qml", ".py", ".js"):
            text = path.read_bytes()[:2_000_000].decode("utf-8", "ignore").lower()
            if any(p in text for p in private):
                found.append(str(path.relative_to(folder)))
    if found:
        raise SystemExit("打包好的檔案裡看得到這台電腦的路徑,不產生安裝檔:" + "、".join(found[:10]))


def executable(out: Path) -> Path:
    """PyInstaller 產出的主程式。"""
    if sys.platform == "win32":
        return out / "Argus" / "Argus.exe"
    if sys.platform == "darwin":
        return out / "Argus.app" / "Contents" / "MacOS" / "Argus"
    return out / "Argus" / "Argus"


def run_smoke(program: Path) -> bool:
    """用打包好的程式跑冒煙測試。macOS 的 CI 主機可能沒有 Metal:失敗時改用 OpenGL 再試一次,並說明用了哪一個。"""
    sys.path.insert(0, str(ROOT / "packaging"))
    import smoke

    attempts = [None] + (["opengl"] if sys.platform == "darwin" else [])
    for backend in attempts:
        report = smoke.smoke(program, rhi_backend=backend)
        if report.get("ok") and report["exitCode"] == 0:
            print(f"冒煙測試通過({report.get('seconds')} 秒,{report.get('findings')} 個問題,{len(report.get('pages', []))} 頁"
                  + (f",繪圖:{backend}" if backend else "") + ")")
            return True
        print("冒煙測試失敗" + (f"(繪圖:{backend})" if backend else "") + ":",
              json.dumps(report, ensure_ascii=False)[:3000])
    return False


def main() -> int:
    version, build = version_info()
    tag = platform_tag()
    print(f"Argus {version} 版次 {build},平台 {tag}")
    subprocess.run([sys.executable, str(ROOT / "tools" / "i18n.py")], check=True)
    if sys.platform == "win32":
        write_version_file(version, build)
    from codereview.desktop import system_map

    system_map.snapshot()                                   # 發布版沒有原始碼:先存好設定頁的架構圖(不含檔名)
    out = ROOT / "dist" / f"build{build}"                  # 每個版次一個資料夾:舊版的 Argus.exe 開著也不影響打包
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--distpath", str(out),
                    "--workpath", str(ROOT / "build" / f"build{build}"), str(ROOT / "packaging" / "argus.spec")],
                   cwd=ROOT, check=True)
    folder = out / ("Argus.app" if sys.platform == "darwin" else "Argus")
    strip_local_paths(folder)
    if not run_smoke(executable(out)):                     # 能檢測、介面能開,才發布
        print("冒煙測試沒有通過,不產生要發布的檔案。")
        return 1
    size = sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())
    print(f"資料夾 {size / 1e6:.0f} MB")
    if sys.platform == "win32":
        made = package_windows(folder, version, build, tag)
    elif sys.platform == "darwin":
        made = [package_dmg(folder, version, tag)]
    else:
        made = package_linux(folder, version, tag)
    for path in made:
        print(f"產出 {path.name}:{path.stat().st_size / 1e6:.0f} MB")
    return 0


# ---------------------------------------------------------------- Windows
def package_windows(folder: Path, version: str, build: int, tag: str) -> list[Path]:
    shutil.copy(ROOT / "packaging" / "install.ps1", folder / "install.ps1")
    shutil.copy(ROOT / "packaging" / "uninstall.ps1", folder / "uninstall.ps1")
    shutil.copy(ROOT / "packaging" / "README-安裝.txt", folder / "README-安裝.txt")
    target = ROOT / "dist" / f"Argus-{version}-{tag}-portable.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in folder.rglob("*"):
            if path.is_file():
                z.write(path, Path("Argus") / path.relative_to(folder))
    return [target, build_setup(target, version, build, tag)]


def build_setup(archive: Path, version: str, build: int, tag: str | None = None) -> Path:
    """安裝程式:一個 exe,裡面是可攜版 zip 與 packaging/installer.py(解開、執行 install.ps1、建立捷徑)。"""
    name = f"Argus-{version}-{tag or platform_tag()}-Setup"
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
                    "--name", name, "--icon", str(ICON_ICO),
                    "--add-data", f"{archive}{os.pathsep}.", "--version-file", str(ROOT / "packaging" / "version_info.txt"),
                    "--distpath", str(ROOT / "dist"), "--workpath", str(ROOT / "build" / "setup"),
                    "--specpath", str(ROOT / "build" / "setup"), str(ROOT / "packaging" / "installer.py")],
                   cwd=ROOT, check=True)
    return ROOT / "dist" / f"{name}.exe"


# ---------------------------------------------------------------- Linux
DESKTOP_ENTRY = """[Desktop Entry]
Type=Application
Name=Argus
GenericName=Code review
Comment=Local code review with 3D architecture views
Exec={exec} %F
Icon=argus
Terminal=false
Categories=Development;
StartupWMClass=Argus
"""


def package_linux(folder: Path, version: str, tag: str) -> list[Path]:
    for name in ("install.sh", "uninstall.sh", "README-Linux.txt"):
        shutil.copy(ROOT / "packaging" / "linux" / name, folder / name)
    (folder / "install.sh").chmod(0o755)
    (folder / "uninstall.sh").chmod(0o755)
    shutil.copy(ICON_PNG, folder / "argus.png")
    made = [package_tar(folder, version, tag)]
    deb = package_deb(folder, version, tag)
    if deb:
        made.append(deb)
    appimage = package_appimage(folder, version, tag)
    if appimage:
        made.append(appimage)
    return made


def package_tar(folder: Path, version: str, tag: str) -> Path:
    target = ROOT / "dist" / f"Argus-{version}-{tag}.tar.gz"
    with tarfile.open(target, "w:gz", compresslevel=6) as tar:
        tar.add(folder, arcname="Argus")
    return target


def package_deb(folder: Path, version: str, tag: str) -> Path | None:
    """裝到 /opt/argus,指令 argus,應用程式選單有 Argus。需要 dpkg-deb(Ubuntu、Debian 內建)。"""
    if not shutil.which("dpkg-deb"):
        print("沒有 dpkg-deb,略過 .deb")
        return None
    root = ROOT / "build" / "deb"
    shutil.rmtree(root, ignore_errors=True)
    shutil.copytree(folder, root / "opt" / "argus", symlinks=True)
    for extra in ("install.sh", "uninstall.sh"):                    # .deb 用套件管理員裝與移除
        (root / "opt" / "argus" / extra).unlink(missing_ok=True)
    (root / "usr" / "bin").mkdir(parents=True)
    (root / "usr" / "bin" / "argus").symlink_to("/opt/argus/Argus")
    apps = root / "usr" / "share" / "applications"
    apps.mkdir(parents=True)
    (apps / "argus.desktop").write_text(DESKTOP_ENTRY.format(exec="/opt/argus/Argus"), encoding="utf-8")
    icons = root / "usr" / "share" / "icons" / "hicolor" / "256x256" / "apps"
    icons.mkdir(parents=True)
    shutil.copy(ICON_PNG, icons / "argus.png")
    size_kb = sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink()) // 1024
    (root / "DEBIAN").mkdir()
    deb_version = re.sub(r"[^0-9A-Za-z.+~]", "~", version)
    (root / "DEBIAN" / "control").write_text(
        f"Package: argus-code-review\nVersion: {deb_version}\nSection: devel\nPriority: optional\n"
        f"Architecture: {'amd64' if tag.endswith('x64') else 'arm64'}\nInstalled-Size: {size_kb}\n"
        f"Depends: {', '.join(LINUX_LIBS)}\n"
        "Maintainer: Argus <mattchung1110@gmail.com>\nHomepage: https://github.com/MattChung1110/argus-code-review\n"
        "Description: Local code review with 3D architecture views\n"
        " Argus scans a project on your own computer and shows its structure, data flow and risks.\n",
        encoding="utf-8")
    target = ROOT / "dist" / f"Argus-{version}-{tag}.deb"
    subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "--build", str(root), str(target)], check=True)
    return target


def package_appimage(folder: Path, version: str, tag: str) -> Path | None:
    """一個檔案的 Linux 程式:chmod +x 之後直接執行。需要 appimagetool(環境變數 APPIMAGETOOL)。"""
    tool = os.environ.get("APPIMAGETOOL") or shutil.which("appimagetool")
    if not tool:
        print("沒有 appimagetool(設定環境變數 APPIMAGETOOL),略過 AppImage")
        return None
    appdir = ROOT / "build" / "Argus.AppDir"
    shutil.rmtree(appdir, ignore_errors=True)
    shutil.copytree(folder, appdir / "usr" / "lib" / "argus", symlinks=True)
    for extra in ("install.sh", "uninstall.sh"):
        (appdir / "usr" / "lib" / "argus" / extra).unlink(missing_ok=True)
    (appdir / "AppRun").write_text('#!/bin/sh\nHERE="$(dirname "$(readlink -f "$0")")"\n'
                                   'exec "$HERE/usr/lib/argus/Argus" "$@"\n', encoding="utf-8")
    (appdir / "AppRun").chmod(0o755)
    (appdir / "argus.desktop").write_text(DESKTOP_ENTRY.format(exec="Argus"), encoding="utf-8")
    shutil.copy(ICON_PNG, appdir / "argus.png")
    target = ROOT / "dist" / f"Argus-{version}-{tag}.AppImage"
    env = dict(os.environ, ARCH="x86_64" if tag.endswith("x64") else "aarch64", APPIMAGE_EXTRACT_AND_RUN="1")
    subprocess.run([tool, "--no-appstream", str(appdir), str(target)], env=env, check=True)
    target.chmod(0o755)
    return target


# ---------------------------------------------------------------- macOS
def package_dmg(app: Path, version: str, tag: str) -> Path:
    """Argus.app 放進磁碟映像檔,旁邊有「應用程式」資料夾的捷徑,拖過去就裝好了。"""
    stage = ROOT / "build" / "dmg"
    shutil.rmtree(stage, ignore_errors=True)
    stage.mkdir(parents=True)
    subprocess.run(["ditto", str(app), str(stage / "Argus.app")], check=True)   # 保留簽章與延伸屬性
    (stage / "Applications").symlink_to("/Applications")
    shutil.copy(ROOT / "packaging" / "macos" / "README-macOS.txt", stage / "README-macOS.txt")
    target = ROOT / "dist" / f"Argus-{version}-{tag}.dmg"
    target.unlink(missing_ok=True)
    command = ["hdiutil", "create", "-volname", "Argus", "-srcfolder", str(stage), "-ov", "-format", "UDZO", str(target)]
    # GitHub 的 macOS 主機偶爾回「Resource busy」(系統還在掃描剛產生的檔案):等一下再試,最多 5 次
    for attempt in range(5):
        if subprocess.run(command, check=False).returncode == 0:
            return target
        time.sleep(10 * (attempt + 1))
    subprocess.run(command, check=True)
    return target


if __name__ == "__main__":
    raise SystemExit(main())
