"""Argus 的安裝程式(Argus-<版本>-Setup.exe 的內容):把同一包裡的可攜版 zip 解開,執行裡面的 install.ps1。

install.ps1 把程式放到 %LOCALAPPDATA%\\Programs\\Argus,建立開始功能表與桌面捷徑,不需要系統管理員權限。
packaging/build.py 用 PyInstaller 把這個檔案和 zip 包成一個 exe(單一檔案)。
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

TITLE = "Argus Setup"


def _bundle() -> Path:
    """PyInstaller 單一檔案模式解開的位置;直接用 python 跑時是這個檔案的資料夾。"""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


def _ask(text: str) -> bool:
    import tkinter
    from tkinter import messagebox

    root = tkinter.Tk()
    root.withdraw()
    try:
        return messagebox.askokcancel(TITLE, text)
    finally:
        root.destroy()


def _tell(text: str, error: bool = False) -> None:
    import tkinter
    from tkinter import messagebox

    root = tkinter.Tk()
    root.withdraw()
    try:
        (messagebox.showerror if error else messagebox.showinfo)(TITLE, text)
    finally:
        root.destroy()


def install(archive: Path, quiet: bool = False) -> int:
    target = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "Programs" / "Argus"
    if not quiet and not _ask(f"Install Argus to\n{target}\n\nand add Start menu and desktop shortcuts?\n"
                              "No administrator rights are needed.\n\n"
                              f"Argus 會安裝到上面的資料夾,並建立開始功能表與桌面捷徑。"):
        return 1
    with tempfile.TemporaryDirectory(prefix="argus-setup-") as folder:
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.infolist():
                path = (Path(folder) / member.filename).resolve()
                if path.is_relative_to(Path(folder).resolve()):      # 壓縮檔裡不應該有 ../,有也不寫到外面
                    zipped.extract(member, folder)
        script = Path(folder) / "Argus" / "install.ps1"
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
        if os.environ.get("ARGUS_SETUP_DESKTOP"):            # 測試用:桌面捷徑放到指定的資料夾,不動真的桌面
            command += ["-Desktop", os.environ["ARGUS_SETUP_DESKTOP"]]
        done = subprocess.run(command,
                              capture_output=True, text=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if done.returncode != 0:
        message = (done.stdout + done.stderr).strip()[-800:]
        if not quiet:
            _tell("Installation failed. If Argus is running, close it and try again.\n安裝失敗:Argus 開著的話請先關掉再試。\n\n"
                  + message, error=True)
        return done.returncode or 1
    if not quiet:
        _tell("Argus is installed. Open it from the Start menu or the desktop.\n已安裝完成,從開始功能表或桌面打開 Argus。")
        subprocess.Popen([str(target / "Argus.exe")], cwd=str(target))
    return 0


def main() -> int:
    archives = sorted(_bundle().glob("Argus-*-portable.zip"))
    if not archives:
        _tell("This installer is incomplete (the program archive is missing).", error=True)
        return 2
    return install(archives[-1], quiet="--quiet" in sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
