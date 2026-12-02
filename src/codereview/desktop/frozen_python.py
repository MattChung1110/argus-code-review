"""打包成執行檔(PyInstaller)之後,Argus.exe 也要能當「python」用。

檢測會用 sys.executable 執行 python -m ruff、python -m bandit、python -m pip_audit、python -m mypy,
實測會用 python -I -X utf8 -B harness.py 執行專案的函式。打包之後 sys.executable 是 Argus.exe,
所以 Argus.exe 收到這些參數時,要照 python 的方式處理,而不是打開介面。

只有打包後(sys.frozen)才會走到這裡;一般用 python 執行時不會。"""
from __future__ import annotations

import runpy
import subprocess
import sys
from pathlib import Path

_FLAGS_WITH_VALUE = {"-X", "-W"}
_PLAIN_FLAGS = {"-I", "-B", "-u", "-E", "-s", "-S", "-O", "-OO", "-q"}


def looks_like_python(argv: list[str]) -> bool:
    """參數看起來是 python 的用法:-m 模組、-c 程式、或 [旗標] 腳本.py。"""
    args = argv[1:]
    if not args:
        return False
    i = 0
    while i < len(args) and (args[i] in _PLAIN_FLAGS or args[i] in _FLAGS_WITH_VALUE):
        i += 2 if args[i] in _FLAGS_WITH_VALUE else 1
    if i >= len(args):
        return False
    return args[i] in ("-m", "-c") or (i > 0 and args[i].endswith(".py")) or args[i].endswith(".py")


def _bundled_ruff() -> str | None:
    base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    name = "ruff.exe" if sys.platform == "win32" else "ruff"
    for candidate in (base / name, base / "bin" / name, Path(sys.executable).parent / name):
        if candidate.is_file():
            return str(candidate)
    return None


def _exit_code(exc: SystemExit) -> int:
    """和 python 一樣:sys.exit("原因") 把原因印到 stderr、結束碼 1;None 是 0;數字照用。"""
    if exc.code is None or isinstance(exc.code, int):
        return exc.code or 0
    print(exc.code, file=sys.stderr)
    return 1


def _apply_flags(flags: list[str]) -> None:
    """照 python 的意思套用旗標:-B 不寫 .pyc(不在使用者的專案裡留 __pycache__)、-X utf8 輸出用 UTF-8。
    -I 在執行腳本時處理(不把腳本的資料夾放進 sys.path)。"""
    if "-B" in flags:
        sys.dont_write_bytecode = True
    if any(flags[k] == "-X" and flags[k + 1:k + 2] == ["utf8"] for k in range(len(flags))):
        for stream in (sys.stdout, sys.stderr):
            if stream is not None and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8")


def run(argv: list[str]) -> int:
    args = argv[1:]
    i = 0
    while i < len(args) and (args[i] in _PLAIN_FLAGS or args[i] in _FLAGS_WITH_VALUE):
        i += 2 if args[i] in _FLAGS_WITH_VALUE else 1
    flags, rest = args[:i], args[i:]
    _apply_flags(flags)
    if not rest:                                              # 只有旗標(Argus.exe -B):沒有要執行的東西
        print("Argument expected: a script, -m module or -c command", file=sys.stderr)
        return 2
    if rest[0] in ("-m", "-c") and len(rest) < 2:     # 和 python 一樣:少了參數就說明用法,結束碼 2
        print(f"Argument expected for the {rest[0]} option", file=sys.stderr)
        return 2
    if rest[0] == "-m":
        module, module_args = rest[1], rest[2:]
        if module == "ruff":                              # Ruff 是另外的執行檔,包在安裝包裡
            ruff = _bundled_ruff()
            if ruff is None:
                print("ruff.exe 沒有包進安裝包", file=sys.stderr)
                return 2
            # Argus.exe 是視窗程式:直接繼承輸出會接不到 ruff 的結果,所以收下來再轉寫出去;也不要跳出主控台視窗
            done = subprocess.run([ruff, *module_args], capture_output=True, check=False,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            for stream, data in ((sys.stdout, done.stdout), (sys.stderr, done.stderr)):
                if stream is not None and data:
                    stream.buffer.write(data) if hasattr(stream, "buffer") else stream.write(data.decode("utf-8", "replace"))
                    stream.flush()
            return done.returncode
        sys.argv = [module, *module_args]
        try:
            runpy.run_module(module, run_name="__main__", alter_sys=True)
        except SystemExit as exc:
            return _exit_code(exc)
        return 0
    if rest[0] == "-c":
        sys.argv = ["-c", *rest[2:]]
        code = compile(rest[1], "<string>", "exec")           # 和 python -c 一樣:執行的是 Argus 自己組出來的程式
        exec(code, {"__name__": "__main__"})  # noqa: S102 # argus: ignore[B102] 代替 python -c,不是外部輸入
        return 0
    script, script_args = rest[0], rest[1:]
    sys.argv = [script, *script_args]
    if "-I" not in flags:                # 隔離模式的 python 不會把腳本所在的資料夾放進 sys.path
        sys.path.insert(0, str(Path(script).resolve().parent))
    try:
        runpy.run_path(script, run_name="__main__")
    except SystemExit as exc:
        return _exit_code(exc)
    return 0
