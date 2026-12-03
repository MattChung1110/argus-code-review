"""執行外部工具。工具不存在或逾時回傳 None,不讓整個檢測失敗。"""
from __future__ import annotations

import functools

import os
import subprocess
from pathlib import Path
from typing import Callable

Runner = Callable[[list[str], Path], "str | None"]


def own_group() -> dict:
    """給 Popen 的參數:工具自成一個行程群組,停掉時才能連它開出來的子孫行程一起結束。"""
    if os.name == "nt":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
    return {"start_new_session": True}


def stop_tree(proc: subprocess.Popen, wait: float = 5.0) -> tuple:
    """結束工具和它的子孫行程(要用 own_group() 啟動),收尾最多等 wait 秒,回傳剩下的 (stdout, stderr)。

    只 kill 最外層時,子孫行程還握著輸出管線,communicate() 會一直等到它們自己結束。
    等不到的就把管線關掉,回傳 (None, None)。"""
    if proc.poll() is None:
        if os.name == "nt":
            taskkill = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "taskkill.exe"
            try:
                subprocess.run([str(taskkill), "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=wait,
                               check=False)
            except (OSError, subprocess.TimeoutExpired):    # 停不掉整棵樹時,至少停掉最外層(下面的 kill)
                pass
        else:
            import signal

            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:                     # 已經結束了
                pass
        proc.kill()
    try:
        return proc.communicate(timeout=wait)
    except subprocess.TimeoutExpired:
        for pipe in (proc.stdout, proc.stderr):
            if pipe is not None:
                pipe.close()
        return None, None


def run_tool(cmd: list[str], cwd: Path, timeout: int = 300) -> str | None:
    """執行一個外部的檢查工具,回傳它的輸出;找不到工具或超過時間回傳 None。結束代碼由各工具自己判讀。

    每四分之一秒看一次有沒有人要求取消檢測:有的話把工具停掉,丟出 ScanCancelled。
    不然一個要跑好幾分鐘的工具(semgrep、mypy)會讓「取消」等到它跑完才有反應。
    """
    import time

    from codereview import cancel

    try:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                                encoding="utf-8", errors="replace", **own_group())
    except (FileNotFoundError, OSError):
        return None
    deadline = time.monotonic() + timeout
    try:
        while True:
            try:
                output, _errors = proc.communicate(timeout=0.25)
                return output
            except subprocess.TimeoutExpired:
                stop = cancel.requested()
                if stop or time.monotonic() > deadline:
                    stop_tree(proc)
                    if stop:
                        raise cancel.ScanCancelled from None
                    return None
    finally:
        # 工具在自己的行程群組裡,不會跟著主程式收到 Ctrl+C:任何例外(KeyboardInterrupt…)離開時都要把它停掉
        if proc.poll() is None:
            stop_tree(proc)


def module_stamp(cmd: list[str], program: str) -> str:
    """用「python -m 工具」執行時,工具的版本。放進快取的鍵:升級工具之後不能再沿用舊版的結果。

    直譯器的修改時間不會因為 pip 升級套件而變,所以要另外看套件的版本。只查得到這個程式自己的 Python 裡的套件;
    用別的 Python 執行的查不到,回傳空字串。
    """
    import importlib.metadata
    import sys

    if "-m" not in cmd[1:-1] or Path(program).resolve() != Path(sys.executable).resolve():
        return ""
    module = cmd[cmd.index("-m") + 1].split(".")[0]
    for name in (module, module.replace("_", "-")):
        try:
            return f"|{module}=={importlib.metadata.version(name)}"
        except importlib.metadata.PackageNotFoundError:
            continue
    return ""


NETWORK_TOOLS = ("pip_audit", "npm", "osv-scanner", "semgrep")      # 結果會隨線上的漏洞資料庫或規則變,不沿用


def tree_state(root: Path, excludes: tuple[str, ...] = ()) -> str:
    """專案資料夾裡每個檔案的路徑、大小、修改時間合起來的指紋。任何檔案變了,指紋就不同。
    第 38 代:和檢測走同一套範圍(discovery.Scope,含專案設定排除的資料夾):.claude/worktrees 這類複本
    在檢測時改了,不會讓工具的輸出白白重跑。"""
    import hashlib
    import os

    from codereview.discovery import Scope

    digest = hashlib.sha1(usedforsecurity=False)      # 只是指紋,不是安全用途
    for folder, _here, names, _state in Scope(excludes).walk(root):
        for name in sorted(names):
            try:
                info = os.stat(os.path.join(folder, name))
            except OSError:
                continue
            digest.update(f"{os.path.relpath(os.path.join(folder, name), root)}|{info.st_size}|{info.st_mtime_ns}\n".encode("utf-8"))
    return digest.hexdigest()


def cached(runner: Runner, root: Path, state: str, hits: list[str]) -> Runner:
    """包住真正的執行:同一個指令、同一份專案內容已經跑過,就直接用上次的輸出。

    大型專案的規則引擎要跑一兩分鐘;檔案完全沒變時重跑只是白等。輸出存在這套工具自己的資料夾,不寫進專案。
    檢查工具是固定的程式,同樣的輸入會得到同樣的輸出,所以沿用不會改變結果;要連網的工具不沿用。
    """
    import hashlib
    import shutil
    import zlib

    from codereview.storage.db import data_dir

    folder = data_dir() / "cache" / "tools"

    def run(cmd: list[str], cwd: Path) -> "str | None":
        if any(part in NETWORK_TOOLS or part.endswith(NETWORK_TOOLS) for part in cmd[:4]):
            return runner(cmd, cwd)
        program = shutil.which(cmd[0]) or cmd[0]
        try:
            stamp = str(Path(program).stat().st_mtime_ns)
        except OSError:
            stamp = ""
        stamp += module_stamp(cmd, program)
        key = hashlib.sha1("\x00".join([str(Path(root).resolve()), str(cwd), state, stamp, *cmd]).encode("utf-8"),
                           usedforsecurity=False).hexdigest()
        target = folder / f"{key}.z"
        try:
            output = zlib.decompress(target.read_bytes()).decode("utf-8")
            hits.append(Path(cmd[0]).name if cmd[0] != program or "-m" not in cmd else cmd[cmd.index("-m") + 1])
            return output
        except (OSError, zlib.error, ValueError):
            pass
        output = runner(cmd, cwd)
        # 空的輸出不存:工具異常結束時多半什麼都沒印,存起來的話之後每次都沿用這份錯的結果
        if output is not None and output.strip():
            try:
                folder.mkdir(parents=True, exist_ok=True)
                target.write_bytes(zlib.compress(output.encode("utf-8"), 6))
                old = sorted(folder.glob("*.z"), key=lambda p: p.stat().st_mtime)
                for stale in old[:-120]:                    # 只留最近的 120 份
                    stale.unlink(missing_ok=True)           # 幾個工具同時在清:別人先刪掉了也沒關係
            except OSError:
                pass
        return output

    return run


class Ahead:
    """先在背景把幾件互不相干的工作同時做掉,要用結果的時候再照原本的順序去拿。

    用在外部的檢查工具:每一個都是另外啟動的程式,只讀專案的檔案、彼此沒有關係,一個一個等只是白等。
    同時啟動之後,拿結果的順序和原本完全一樣,所以合併出來的問題清單、順序都不變。
    workers:最多同時跑幾個。1 表示不提前跑(要用的時候才做,和原本的做法一樣)。
    工作丟出的例外會在拿結果的那個地方重新丟出,和原本在那裡直接呼叫時一樣。
    """

    def __init__(self, workers: int):
        import threading

        self.workers = max(1, workers)
        self._gate = threading.Semaphore(self.workers)
        self._jobs: dict[str, tuple] = {}
        self._thread = threading.Thread

    def start(self, name: str, call) -> None:
        if self.workers <= 1 or name in self._jobs:
            return
        box: dict = {}

        def run() -> None:
            with self._gate:
                try:
                    box["value"] = call()
                except BaseException as exc:  # noqa: BLE001 - 帶回拿結果的地方再丟
                    box["error"] = exc

        thread = self._thread(target=run, name=f"tool-{name}", daemon=True)     # daemon:檢測被取消時不會拖住行程結束
        self._jobs[name] = (thread, box)
        thread.start()

    def result(self, name: str, call):
        """name 這件工作的結果。沒有提前啟動的話現在才做。"""
        job = self._jobs.pop(name, None)
        if job is None:
            return call()
        thread, box = job
        thread.join()
        if "error" in box:
            raise box["error"]
        return box["value"]


def tool_workers() -> int:
    """外部檢查工具最多同時跑幾個。預設是處理器核心數的一半(至少 2、最多 6);
    環境變數 CODEREVIEW_TOOL_WORKERS 可以改,設成 1 就是一個一個跑。"""
    import os

    text = os.environ.get("CODEREVIEW_TOOL_WORKERS", "").strip()
    if text.isdigit() and int(text) >= 1:
        return min(16, int(text))
    from codereview import memory

    # 每個外部工具大約要 300 MB;剩下的記憶體(扣掉保留給系統的)不夠時少跑幾個
    return memory.safe_workers(max(2, min(6, (os.cpu_count() or 2) // 2)), 300 * memory.MB)


@functools.lru_cache(maxsize=64)
def _resolved(root: str) -> Path:
    return Path(root).resolve()


def relative(root: Path, filename: str) -> str:
    """外部工具回報的檔名換成專案裡的相對路徑。
    第 30 代:原本每一次都 resolve() 兩個路徑(Windows 上每次約 0.25 毫秒);大專案的工具會回報幾萬個問題,
    光這裡就花 8 秒。專案的路徑只解析一次;檔名已經在專案底下、沒有 .. 的,直接相減。"""
    base = _resolved(str(root))
    text = str(filename).replace("\\", "/")
    if ".." not in text:                                   # 最常見的兩種:「./src/a.py」與專案底下的絕對路徑
        prefix = base.as_posix().rstrip("/") + "/"
        if text.startswith(prefix):
            return text[len(prefix):]
        if not Path(text).is_absolute() and ":" not in text and not text.startswith("/"):
            return text[2:] if text.startswith("./") else text
    path = Path(filename)
    if not path.is_absolute():
        path = base / path
    if ".." not in path.parts:
        try:
            return path.relative_to(base).as_posix()
        except ValueError:
            pass                                            # 大小寫不同、短檔名(PROGRA~1)、符號連結:照原本的方式
    return path.resolve().relative_to(base).as_posix()
