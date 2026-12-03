# PyInstaller 規格檔:打包成資料夾版(onedir);macOS 另外包成 Argus.app。
# 用法(在專案根目錄):python packaging/build.py
# 產出:Windows dist/.../Argus/Argus.exe、Linux dist/.../Argus/Argus、macOS dist/.../Argus.app;
# packaging/build.py 再把它包成各平台要發布的檔案。
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).parent
UI = ROOT / "ui"


def ui_files():
    """介面檔:不含 Design Studio 用的假後端(mock)與翻譯的原始檔(.ts、<代碼>.json)。
    backend_<代碼>.json 要帶上:程式執行時會讀(英文的固定標籤與匯出的英文檔名、翻譯檔沒有的後端字;
    第 38 代 R9-1 的冒煙測試發現打包版少了它)。"""
    out = []
    for path in UI.rglob("*"):
        if not path.is_file() or "mock" in path.parts or "__pycache__" in path.parts:
            continue
        if path.parent.name == "i18n" and (path.suffix == ".ts" or
                                           (path.suffix == ".json" and not path.name.startswith("backend_"))):
            continue
        if path.suffix in (".qmlproject", ".pyc"):
            continue
        out.append((str(path), str(Path("ui") / path.parent.relative_to(UI))))
    return out


def find_ruff():
    from ruff.__main__ import find_ruff_bin

    return find_ruff_bin()


def conda_dlls():
    """Anaconda 的 Python 把 libffi、sqlite 這些 DLL 放在 Library/bin,PyInstaller 不一定找得到(_ctypes 會載入失敗)。"""
    if sys.platform != "win32":
        return []
    folder = Path(sys.base_prefix) / "Library" / "bin"
    names = ["ffi-8.dll", "ffi-7.dll", "ffi.dll", "sqlite3.dll", "liblzma.dll", "libbz2.dll", "libexpat.dll", "zlib.dll"]
    return [(str(folder / n), ".") for n in names if (folder / n).is_file()]


datas = ui_files()
datas += [(str(ROOT / "src/codereview/knowledge/methods.json"), "codereview/knowledge")]
datas += [(str(ROOT / "src/codereview/desktop/system_map.json"), "codereview/desktop")]
datas += [(str(ROOT / "src/codereview/reports/templates"), "codereview/reports/templates")]
datas += [(str(ROOT / "src/codereview/sample/demo_shop.zip"), "codereview/sample")]          # 教學用的樣本專案
# 實測執行專案的函式時,用 Argus.exe 當 python 執行這個腳本(trial/runner.py 的 HARNESS):要是磁碟上真的檔案,
# 只在程式庫壓縮檔(PYZ)裡的話每一組資料都會「行程當掉」(第 38 代 R9-1 的冒煙測試發現)
datas += [(str(ROOT / "src/codereview/trial/harness.py"), "codereview/trial")]
datas += [(str(ROOT / "docs/legal"), "docs/legal"), (str(ROOT / "docs/使用說明.md"), "docs"), (str(ROOT / "LICENSE"), ".")]
datas += collect_data_files("opencc")
datas += collect_data_files("bandit")
datas += collect_data_files("radon")
for name in ("codereview", "bandit", "stevedore", "radon", "anthropic", "PySide6", "sqlalchemy", "networkx", "jinja2",
             "openpyxl", "psutil", "markupsafe"):
    datas += copy_metadata(name)          # 第三方授權清單與 bandit 的外掛(entry points)都靠套件資訊

hiddenimports = collect_submodules("codereview") + collect_submodules("bandit") + collect_submodules("radon")
hiddenimports += ["ruff", "ruff.__main__", "opencc", "PySide6.QtQuick3D", "PySide6.QtQuickControls2", "PySide6.QtSvg"]
hiddenimports += collect_submodules("sqlalchemy.dialects.sqlite")
hiddenimports += ["networkx"]          # 程式裡改成用到才匯入(codereview.lazy),PyInstaller 看不到,要明列
if sys.platform != "win32":            # macOS、Linux 的金鑰存在系統鑰匙圈:keyring 用 entry points 找後端
    hiddenimports += collect_submodules("keyring")
    datas += copy_metadata("keyring")
    if sys.platform != "darwin":       # Linux:Secret Service(GNOME Keyring、KWallet)
        hiddenimports += collect_submodules("secretstorage") + collect_submodules("jeepney")
WINDOWS, MACOS = sys.platform == "win32", sys.platform == "darwin"

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT / "src")],
    binaries=[(find_ruff(), ".")] + conda_dlls(),
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["tkinter", "matplotlib", "IPython", "jupyter", "notebook", "torch", "tensorflow", "pandas", "scipy",
              "PyQt5", "PyQt6", "pytest", "mypy", "langchain", "langgraph"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="Argus",
    icon=str(UI / "CodeReviewContent/images" / ("app_icon.ico" if WINDOWS else "app_icon.png")),
    console=False,
    disable_windowed_traceback=True,      # 被當成 python 呼叫(檢測工具)時出錯不能跳對話框卡住
    version=str(ROOT / "packaging/version_info.txt") if WINDOWS else None,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Argus")
if MACOS:
    sys.path.insert(0, str(ROOT / "src"))
    from codereview import __version__

    app = BUNDLE(
        coll,
        name="Argus.app",
        icon=str(UI / "CodeReviewContent/images/app_icon.png"),     # 有 Pillow 時 PyInstaller 會轉成 .icns
        bundle_identifier="io.github.mattchung1110.argus",
        version=__version__,
        info_plist={
            "CFBundleName": "Argus",
            "CFBundleDisplayName": "Argus",
            "CFBundleShortVersionString": __version__,
            "NSHighResolutionCapable": True,
            "LSMinimumSystemVersion": "12.0",
            "NSRequiresAquaSystemAppearance": False,
        },
    )
