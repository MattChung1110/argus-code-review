"""走訪專案資料夾。只讀取檔案,絕不寫入。"""
from __future__ import annotations

import hashlib
import os
import stat
from pathlib import Path

from codereview.models import SourceFile

IGNORED_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", ".venv", "venv", "env", "node_modules",
    ".idea", ".vscode", "dist", "build", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox",
    "vendor", "target", "obj", ".gradle", ".next", ".nuxt", "coverage", ".terraform",
    "htmlcov", "_build", ".svelte-kit", ".output",      # 第 18 代:覆蓋率報告、文件與前端框架產生的 HTML
    "site-packages", "dist-packages",                   # 第 29 代:安裝好的 Python 套件(真實專案裡一個資料夾就有上萬個問題)
}
INSTALLED_REASON = "安裝好的第三方套件(虛擬環境、site-packages、pip install --target 的資料夾),不是專案自己的程式"


def installed_packages(dirnames: list[str], filenames: list[str]) -> bool:
    """這個資料夾是安裝好的套件:虛擬環境(有 pyvenv.cfg),或 pip install --target 的目的地(有 *.dist-info)。
    *.egg-info 不算:pip install -e . 會在專案自己的資料夾裡產生它。"""
    return "pyvenv.cfg" in filenames or any(d.endswith(".dist-info") for d in dirnames)
LANGUAGES = {
    ".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
    ".ts": "typescript", ".tsx": "typescript", ".sql": "sql", ".java": "java", ".cs": "csharp", ".go": "go",
    ".c": "c", ".h": "c", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".hpp": "cpp", ".hh": "cpp",
    ".php": "php", ".rb": "ruby", ".tf": "terraform", ".yml": "yaml", ".yaml": "yaml",
    ".sh": "shell", ".bash": "shell", ".zsh": "shell", ".ps1": "powershell", ".psm1": "powershell",   # 第 18 代
    ".vue": "vue", ".svelte": "svelte", ".html": "html", ".htm": "html", ".jinja": "html", ".jinja2": "html",
    ".j2": "html", ".eex": "html", ".heex": "html", ".leex": "html", ".erb": "html",               # 第 18 代:畫面樣板(analyzers/template_checks.py)
    ".dart": "dart",   # 第 21 代
    ".ex": "elixir", ".exs": "elixir",
    ".groovy": "groovy", ".gradle": "groovy", ".gvy": "groovy",
    ".pl": "perl", ".pm": "perl", ".t": "perl",
    ".lua": "lua",
    ".bicep": "bicep",           # 第 27 代:Azure Bicep(analyzers/infra_checks.py)
    ".ipynb": "notebook",        # 第 18 代:Jupyter notebook 的程式格(analyzers/notebook_checks.py)
    ".kt": "kotlin", ".kts": "kotlin", ".swift": "swift", ".rs": "rust", ".scala": "scala",   # 第 18 代
    ".qml": "qml",               # Qt Quick 的畫面:只做「資料一多就會卡住」的檢查(analyzers/scale_checks.py)
}
# 會寫程式邏輯的語言(會畫進架構圖、送 AI 審查、套用危險寫法規則)
CODE_LANGUAGES = ("python", "javascript", "typescript", "java", "csharp", "go", "c", "cpp", "php", "ruby", "kotlin", "swift", "rust", "scala", "dart", "lua", "perl", "groovy", "elixir")
MAX_FILE_BYTES = 2_000_000
NOTEBOOK_MAX_BYTES = 20_000_000   # notebook 常常夾著輸出的圖片,比一般程式檔大很多
MINIFIED_LINE_LENGTH = 300


# 用檔名(不是副檔名)認的檔案:(語言, 檔名完全相同, 開頭是, 結尾是)
_BY_NAME = (
    ("dockerfile", ("dockerfile",), ("dockerfile.",), (".dockerfile",)),
    ("groovy", ("jenkinsfile",), ("jenkinsfile.",), (".jenkinsfile",)),                 # 第 21 代
    ("manifest", ("androidmanifest.xml",), (), ()),                                     # 第 20 代:手機 App 的設定
    ("plist", ("info.plist",), (), ()),
    ("apache", (".htaccess", "httpd.conf", "apache2.conf"), (), ()),                   # 第 22 代
    ("nginx", ("nginx.conf",), (), (".nginx",)),
    ("properties", (), (), (".properties",)),                                           # Java / Spring 的設定
    ("yaml", ("openapi.json", "swagger.json"), (), (".openapi.json", ".swagger.json")),  # 第 28 代:JSON 的 API 規格
)
# .conf 要看它在哪個資料夾:apache/ 底下的是 Apache,nginx/、sites-available/、conf.d/ 底下的是 Nginx
_CONF_FOLDERS = (("apache", ("/apache",)), ("nginx", ("/nginx/", "/sites-available/", "/sites-enabled/", "/conf.d/")))


def _named_language(name: str, path: Path) -> str | None:
    for language, exact, prefixes, suffixes in _BY_NAME:
        if name in exact or (prefixes and name.startswith(prefixes)) or (suffixes and name.endswith(suffixes)):
            return language
    if name.endswith(".conf"):
        where = f"/{path.as_posix().lower()}"
        return next((language for language, folders in _CONF_FOLDERS if any(f in where for f in folders)), None)
    if name.endswith(".template") and "cloudformation" in name:
        return "yaml"
    return None


def language_of(path: Path) -> str | None:
    name = path.name.lower()
    named = _named_language(name, path)
    if named:
        return named
    if name == ".env" or (name.startswith(".env.") and not name.endswith((".example", ".sample", ".template", ".dist"))):
        return "env"
    return LANGUAGES.get(path.suffix.lower())


# 第 18 代:沒有副檔名、第一行用 #! 指定直譯器的腳本(bin/deploy、scripts/backup 這類)
SHEBANGS = {"python": "python", "python3": "python", "python2": "python", "node": "javascript", "deno": "typescript",
            "bun": "javascript", "sh": "shell", "bash": "shell", "zsh": "shell", "dash": "shell", "ksh": "shell",
            "pwsh": "powershell", "ruby": "ruby", "php": "php"}


def shebang_language(path: Path) -> str | None:
    """沒有副檔名的檔案:第一行是 #!/usr/bin/env python3、#!/bin/bash 這類時,依直譯器判斷語言。
    只讀前 200 個位元組;符號連結與特殊檔案不讀。"""
    try:
        if path.is_symlink() or not path.is_file():
            return None
        with open(path, "rb") as handle:
            head = handle.read(200)
    except OSError:
        return None
    if not head.startswith(b"#!"):
        return None
    words = head[2:].split(b"\n", 1)[0].decode("utf-8", "replace").split()
    if not words:
        return None
    program = words[0].rsplit("/", 1)[-1]
    if program == "env":
        rest = [w for w in words[1:] if not w.startswith("-")]
        program = rest[0] if rest else ""
    return SHEBANGS.get(program) or SHEBANGS.get(program.rstrip("0123456789."))     # python3.12 → python


def _looks_generated(name: str, text: str) -> bool:
    """壓縮或工具產生的檔案:檔名是 .min.js,或平均每行超過 300 個字元。"""
    if name.endswith((".min.js", ".min.css", ".bundle.js")):
        return True
    lines = text.count("\n") + 1
    return len(text) > 3000 and len(text) / lines > MINIFIED_LINE_LENGTH


BACKUP_DIRS = {"backup", "backups", ".backup", ".backups", "_backup", "_backups", ".ui_backups", "ui_backups",
               ".history", ".bak", "bak", "old_versions", ".snapshots"}


def is_backup_dir(name: str) -> bool:
    """看起來是備份或舊版本的資料夾:同樣的程式複製好幾份,檢測只會重複報同樣的問題、吃很多記憶體。"""
    lower = name.lower()
    return lower in BACKUP_DIRS or lower.endswith(("_backup", "_backups", ".bak", "_bak", "_old")) \
        or lower.startswith(("backup_", "backup-"))


# 第 18 代:Argus 不檢查、但看起來是程式的副檔名。檢測台的「各語言檢查得到什麼」列出來,範圍外的說清楚
UNSUPPORTED_CODE = {".r": "R", ".jl": "Julia",
                    ".erl": "Erlang", ".hs": "Haskell", ".clj": "Clojure",
                    ".vb": "Visual Basic", ".fs": "F#", ".zig": "Zig",
                    ".nim": "Nim", ".sol": "Solidity", ".m": "Objective-C / MATLAB", ".mm": "Objective-C++",
                    ".cob": "COBOL", ".cbl": "COBOL", ".f90": "Fortran", ".pas": "Pascal", ".tcl": "Tcl",
                    ".bat": "Windows 批次檔", ".cmd": "Windows 批次檔", ".vbs": "VBScript", ".asm": "組合語言",
                    ".abap": "ABAP", ".sas": "SAS", ".ml": "OCaml", ".elm": "Elm", ".cr": "Crystal"}


def discover_report(root: Path | str, excludes: tuple[str, ...] = (),
                    unsupported: dict[str, int] | None = None) -> tuple[list[SourceFile], list[dict]]:
    """走訪專案。回傳 (要檢測的檔案, 被略過的檔案與原因)。

    excludes:專案設定裡額外排除的資料夾。可以是名稱(tests)或相對路徑(src/generated)。
    unsupported:有給的話,順便數 Argus 不檢查的程式檔({語言名稱: 檔案數},見 UNSUPPORTED_CODE)。
    """
    root = Path(root).resolve()
    skip_names = {e.strip("/\\") for e in excludes if e and "/" not in e.strip("/\\").replace("\\", "/")}
    skip_paths = {e.strip("/\\").replace("\\", "/") for e in excludes if e} - skip_names
    found: list[SourceFile] = []
    skipped: list[dict] = []
    for dirpath, dirnames, filenames in os.walk(root):
        here = Path(dirpath).relative_to(root).as_posix()
        if _prune(here, dirnames, filenames, skipped, skip_names, skip_paths):
            continue
        for name in sorted(filenames):
            path = Path(dirpath) / name
            language = language_of(path) or (shebang_language(path) if "." not in name else None)
            if language is None:
                kind = UNSUPPORTED_CODE.get(path.suffix.lower()) if unsupported is not None else None
                if kind:
                    unsupported[kind] = unsupported.get(kind, 0) + 1
                continue
            source, reason = _read_source(path, path.relative_to(root).as_posix(), language)
            if source is not None:
                found.append(source)
            else:
                skipped.append({"path": path.relative_to(root).as_posix(), "reason": reason})
    return found, skipped


def _prune(here: str, dirnames: list[str], filenames: list[str], skipped: list[dict], skip_names: set[str],
           skip_paths: set[str]) -> bool:
    """決定要走進哪些子資料夾(就地改 dirnames);整個資料夾都不檢測時回傳 True。"""
    if here != "." and installed_packages(dirnames, filenames):
        skipped.append({"path": here, "reason": INSTALLED_REASON})
        dirnames[:] = []
        return True
    for d in dirnames:
        if d not in IGNORED_DIRS and is_backup_dir(d):
            skipped.append({"path": d if here == "." else f"{here}/{d}",
                            "reason": "備份或舊版本的資料夾(同樣的程式的複本),預設不檢測"})
    dirnames[:] = sorted(d for d in dirnames if _walk_into(d, here, skip_names, skip_paths))
    return False


def _walk_into(d: str, here: str, skip_names: set[str], skip_paths: set[str]) -> bool:
    """要不要走進這個資料夾:套件、版本控制、快取、備份,以及專案設定排除的,都不走。"""
    return (d not in IGNORED_DIRS and not d.endswith(".egg-info") and d not in skip_names
            and (d if here == "." else f"{here}/{d}") not in skip_paths and not is_backup_dir(d))


def _read_source(path: Path, relative_path: str, language: str) -> tuple[SourceFile | None, str]:
    """讀一個程式檔。不讀的回傳 (None, 原因):符號連結或特殊檔案、讀不到、太大、壓縮或工具產生的。"""
    try:
        # 符號連結可能指到專案外面(例如別人的金鑰);具名管道與裝置檔讀了會卡住。這兩種都不讀
        if path.is_symlink() or not path.is_file():
            return None, "符號連結或不是一般的檔案"
        size = path.stat().st_size
        limit = NOTEBOOK_MAX_BYTES if language == "notebook" else MAX_FILE_BYTES
        if size > limit:
            return None, f"超過 {limit // 1_000_000} MB({size / 1_000_000:.1f} MB)"
        data = path.read_bytes()
    except OSError as exc:                      # 斷掉的連結、沒有權限、剛好被刪掉:跳過這個檔案,不中斷整次檢測
        return None, f"無法讀取:{type(exc).__name__}"
    text = data.decode("utf-8", errors="replace")
    if language in ("javascript", "typescript", "html") and _looks_generated(path.name.lower(), text):
        return None, "看起來是壓縮或工具產生的檔案"
    return SourceFile(path=relative_path, language=language, sha256=hashlib.sha256(data).hexdigest(),
                      loc=sum(1 for line in text.splitlines() if line.strip())), ""


OUTSIDE_LIMIT = 4000


def outside_scope(root: Path | str, excludes: tuple[str, ...], skipped: list[dict]) -> dict[str, str]:
    """沒有被檢測、但屬於專案的程式檔:專案設定排除的資料夾裡的檔案,以及因為太大或是產生的檔案而略過的。

    回傳 {路徑: 內容雜湊}。下次檢測拿來比:這些檔案如果改了,工具看不到裡面,但至少要說「有檔案改過而沒有檢測」。
    套件、版本控制、快取這些資料夾(IGNORED_DIRS)不算。
    """
    root = Path(root).resolve()
    names = {e.strip("/\\") for e in excludes if e and "/" not in e.strip("/\\").replace("\\", "/")}
    paths = {e.strip("/\\").replace("\\", "/") for e in excludes if e} - names
    result: dict[str, str] = {}
    for item in skipped:
        result[item["path"]] = _digest(root / item["path"])
    if names or paths:
        for dirpath, dirnames, filenames in os.walk(root):
            here = Path(dirpath).relative_to(root).as_posix()
            dirnames[:] = sorted(d for d in dirnames if d not in IGNORED_DIRS and not d.endswith(".egg-info"))
            if not _excluded_here(here, names, paths):
                continue
            for name in sorted(filenames):
                path = Path(dirpath) / name
                if language_of(path) is None or len(result) >= OUTSIDE_LIMIT:
                    continue
                result[path.relative_to(root).as_posix()] = _digest(path)
    return result


def _excluded_here(here: str, names: set[str], paths: set[str]) -> bool:
    """這個資料夾(相對路徑)在不在排除的範圍:路徑上有排除的名稱,或就在排除的路徑底下。"""
    parts = [] if here == "." else here.split("/")
    return any(part in names for part in parts) or any(here == p or here.startswith(p + "/") for p in paths)


def _digest(path: Path) -> str:
    sha = hashlib.sha256()
    try:
        # 只讀一般的檔案。符號連結可能指到專案外面,具名管道與裝置檔讀了會卡住:
        # 檢測時刻意不碰的東西,這裡也不能碰(lstat 不會跟著連結走)
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return ""
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(1 << 20), b""):
                sha.update(block)
    except OSError:
        return ""
    return sha.hexdigest()


def discover(root: Path | str, excludes: tuple[str, ...] = ()) -> list[SourceFile]:
    return discover_report(root, excludes)[0]


def read_text(root: Path | str, relative_path: str) -> str:
    return (Path(root) / relative_path).read_bytes().decode("utf-8", errors="replace")
