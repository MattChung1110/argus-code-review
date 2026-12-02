"""在專案的暫存副本裡執行一次測試。真正的專案資料夾只會被讀取(複製),不會被執行或修改。"""
from __future__ import annotations

import json
import secrets
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HARNESS = Path(__file__).with_name("harness.py")
RESULT_MARK = "@@TRIAL_RESULT@@"
TIMEOUT_SECONDS = 10
MAX_FILE_BYTES = 5 * 1024 * 1024
SANDBOX_PREFIX = "codereview_trial_"
_SKIP = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__", ".mypy_cache",
         ".pytest_cache", ".ruff_cache", ".idea", ".vscode", "dist", "build", ".tox"}


def _link_inside(link: Path, root: Path) -> bool:
    """符號連結解析之後在專案裡面,而且不是指到自己所在的資料夾或它的上層(那會一直遞迴複製)。"""
    target = link.resolve()
    return target.is_relative_to(root) and not link.parent.resolve().is_relative_to(target)


def prepare_sandbox(root: Path | str) -> Path:
    """把專案複製到暫存資料夾(略過版本控制、套件、快取與太大的檔案)。回傳副本的位置。"""
    root = Path(root).resolve()
    base = Path(tempfile.mkdtemp(prefix=SANDBOX_PREFIX))
    target = base / (root.name or "project")       # 「.」解析之後才有名稱;磁碟根目錄沒有名稱,給一個固定的

    def ignore(folder: str, names: list[str]) -> list[str]:
        skipped = {n for n in names if n in _SKIP}
        for name in names:
            path = Path(folder) / name
            try:
                # 符號連結指到專案外面(家目錄、/)或專案自己的上層(link -> .,會無限遞迴):不複製
                if path.is_symlink() and not _link_inside(path, root):
                    skipped.add(name)
                elif name not in skipped and path.is_file() and path.stat().st_size > MAX_FILE_BYTES:
                    skipped.add(name)
            except OSError:
                skipped.add(name)
        return list(skipped)

    try:
        shutil.copytree(root, target, ignore=ignore, symlinks=False, ignore_dangling_symlinks=True)
    except BaseException:
        shutil.rmtree(base, ignore_errors=True)       # 複製到一半失敗:呼叫端拿不到路徑,這裡自己清掉(只清這次建立的)
        raise
    return target


def remove_sandbox(sandbox: Path | str | None) -> None:
    """刪掉 prepare_sandbox 建立的那一層資料夾。不是它建立的(名稱對不上)就不動。"""
    if not sandbox:
        return
    base = Path(sandbox).parent
    if base.name.startswith(SANDBOX_PREFIX):
        shutil.rmtree(base, ignore_errors=True)


def run_case(sandbox: Path | str, module: str, function: str, spec: dict,
             timeout: float = TIMEOUT_SECONDS) -> dict:
    """用 spec 的模擬資料呼叫 module.function。回傳 harness 的結果(見 harness.py);逾時回傳 status=timeout。"""
    sandbox = Path(sandbox)
    nonce = secrets.token_hex(16)                   # 只放在設定檔裡;harness 讀完就刪,被測的程式拿不到
    payload = {**spec, "module": module, "function": function, "nonce": nonce}
    handle, spec_path = tempfile.mkstemp(suffix=".json", prefix="trial_", dir=sandbox.parent)
    with os.fdopen(handle, "w", encoding="utf-8") as out:
        json.dump(payload, out, ensure_ascii=False)
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP", "WINDIR", "HOME",
                                                                 "USERPROFILE", "LANG", "COMSPEC")
           or k.upper().startswith("COVERAGE_")}      # 只有在量測試覆蓋率時才有:讓試跑的行程也算進覆蓋率(第 7 代)
    env["PYTHONIOENCODING"] = "utf-8"
    # 暫存檔寫在副本旁邊的專用資料夾,跑完跟著副本一起刪掉
    scratch = sandbox.parent / "tmp"
    scratch.mkdir(exist_ok=True)
    env["TEMP"] = env["TMP"] = env["TMPDIR"] = env["CODEREVIEW_TRIAL_TMP"] = str(scratch)
    # 圖形介面一律不顯示在螢幕上(Qt、pygame、matplotlib)
    env.update(QT_QPA_PLATFORM="offscreen", SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", MPLBACKEND="Agg")
    try:
        done = subprocess.run([sys.executable, "-I", "-X", "utf8", "-B", str(HARNESS), spec_path],  # noqa: S603
                              cwd=sandbox, capture_output=True, timeout=timeout, env=env, check=False)
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "returned": "", "exception": None, "ops": [], "asked": [], "stdout": "",
                "seconds": float(timeout)}
    finally:
        Path(spec_path).unlink(missing_ok=True)
    text = done.stdout.decode("utf-8", errors="replace")
    mark = f"{RESULT_MARK}{nonce}@@"
    for line in reversed(text.splitlines()):
        if line.startswith(mark):
            # 被測的函式和模擬環境共用同一個輸出,它可以自己印出開頭一樣的一行。不是完整的結果就不採用,繼續往前找
            try:
                parsed = json.loads(line[len(mark):])
            except ValueError:
                continue
            if isinstance(parsed, dict) and "status" in parsed and "ops" in parsed:
                return parsed
    error = done.stderr.decode("utf-8", errors="replace")[-1500:]
    # 行程沒有回報結果就結束:多半是原生程式庫(圖形介面、驅動程式)讓整個行程當掉
    return {"status": "crash", "returned": "", "ops": [], "asked": [], "stdout": text[-1500:], "seconds": 0.0,
            "exception": {"type": "行程當掉", "message": f"結束代碼 {done.returncode}", "line": 0, "trace": error}}
