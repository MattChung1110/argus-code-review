"""基本的 CI 檢查:專案有沒有持續整合的設定,以及專案自己的測試會不會過。

規則式的檢查看不出邏輯錯誤(條件寫反、少算一筆)。能抓到這類錯誤的是專案自己的測試,
所以這裡提供「把專案複製一份,在副本上跑它的測試」:原本的專案不會被更動,也不會留下快取檔。

執行測試等於執行專案的程式,所以預設不做,要在專案設定打開。執行時有三層保護:
  1. 跑的是副本,不是原本的專案。
  2. 暫存資料夾指到副本旁邊,跑完整個刪掉。
  3. Python 的測試會先載入一段防護程式(GUARD):對外的網路連線一律拒絕(只允許連這台電腦自己),
     寫入、刪除、改名只允許在副本與暫存資料夾裡,其他位置會丟出 PermissionError。
這不是作業系統等級的隔離:測試如果啟動別的程式、或用 C 擴充套件直接呼叫系統,防護管不到。
自訂的測試指令(例如 npm test)只有第 1、2 層。
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import time
from pathlib import Path

from codereview.models import Finding, Severity

CI_FILES = (".gitlab-ci.yml", "Jenkinsfile", "azure-pipelines.yml", "bitbucket-pipelines.yml", ".travis.yml",
            ".circleci/config.yml", ".drone.yml")
TEST_TIMEOUT = 180
MAX_FAILURES = 20
_FAILED = re.compile(r"^(FAILED|ERROR) (\S+?)(?:::(\S+))?(?: - (.*))?$")
_MISSING = re.compile(r"(?:ModuleNotFoundError|ImportError): No module named '([^']+)'")

# 測試行程一啟動就會執行的防護(放在副本旁邊的資料夾,用 PYTHONPATH 讓 Python 自動載入 sitecustomize)
GUARD = r'''
import builtins, io, os, shutil, socket, threading

_ALLOWED = [os.path.realpath(p) for p in os.environ.get("CODEREVIEW_GUARD_ALLOW", "").split(os.pathsep) if p]


def _inside(path):
    try:
        real = os.path.realpath(os.fsdecode(os.fspath(path)))      # bytes 的路徑也轉成文字再比
    except (TypeError, ValueError):
        return True
    if real == os.devnull or os.fsdecode(os.fspath(path)) == os.devnull or real.lower().replace(chr(92), '/').rstrip('/').endswith(('/nul', '/dev/null')):
        return True                      # the null device: nothing is written anywhere
    return any(real == root or real.startswith(root + os.sep) for root in _ALLOWED)


def _refuse(path):
    raise PermissionError("程式碼檢測:測試只能寫入專案的副本與暫存資料夾,這個位置被擋下了:" + str(path))


_open = builtins.open


def guarded_open(file, mode="r", *args, **kwargs):
    if not isinstance(file, int) and any(flag in str(mode) for flag in "wax+") and not _inside(file):
        _refuse(file)
    return _open(file, mode, *args, **kwargs)


builtins.open = io.open = guarded_open
_os_open = os.open


_state = threading.local()


def _windows_fd_path(fd):
    import ctypes, msvcrt
    handle = msvcrt.get_osfhandle(fd)
    buffer = ctypes.create_unicode_buffer(4096)
    length = ctypes.windll.kernel32.GetFinalPathNameByHandleW(ctypes.c_void_p(handle), buffer, 4096, 0)
    if not 0 < length < 4096:
        return None
    path = buffer.value
    if path.startswith("\\\\?\\UNC\\"):
        return "\\\\" + path[8:]
    return path[4:] if path.startswith("\\\\?\\") else path


def _fd_path(fd):
    """已經開啟的檔案代號實際指到哪裡。查不出來回傳 None。"""
    if os.name == "nt":
        try:
            return _windows_fd_path(fd)
        except Exception:
            return None
    try:
        return os.readlink("/proc/self/fd/%d" % fd)                                   # Linux
    except (OSError, AttributeError, ValueError, TypeError):
        pass
    try:
        import fcntl
        return fcntl.fcntl(fd, fcntl.F_GETPATH, b"\0" * 1024).split(b"\0", 1)[0].decode()   # macOS
    except Exception:
        return None


def _check(path, dir_fd=None):
    """這個寫入的對象在不在允許的範圍裡;不在就拒絕。

    path 是檔案代號:查出它實際指到哪個檔案再判斷;查不出來就拒絕。
    不用「這個號碼是不是寫入模式開的」當依據:號碼會被重複使用,檔案物件關閉時也不會通知這裡。
    帶 dir_fd 的相對路徑:把資料夾代號換算成實際的路徑再判斷。換算不出來就拒絕;
    例外是 shutil.rmtree 內部的呼叫,它的根目錄在進去之前已經檢查過了。
    """
    if isinstance(path, int):
        real = _fd_path(path)
        if real is None or not _inside(real):
            _refuse("fd %d" % path)
        return
    if dir_fd is not None:
        if getattr(_state, "in_rmtree", 0):
            return
        base = _fd_path(dir_fd)
        if base is None:
            _refuse(str(path) + "(dir_fd)")
        path = os.path.join(base, os.fsdecode(os.fspath(path)))
    if not _inside(path):
        _refuse(path)


def guarded_os_open(path, flags, *args, **kwargs):
    writing = flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND)
    if writing:
        _check(path, kwargs.get("dir_fd"))
    return _os_open(path, flags, *args, **kwargs)


os.open = guarded_os_open
try:
    import _io
    _io.open = guarded_open
except (ImportError, AttributeError):
    pass
_FileIO = io.FileIO


class GuardedFileIO(_FileIO):
    def __init__(self, file, mode="r", *args, **kwargs):
        if not isinstance(file, int) and any(flag in str(mode) for flag in "wax+") and not _inside(file):
            _refuse(file)
        super().__init__(file, mode, *args, **kwargs)


io.FileIO = GuardedFileIO
# 每個函式的第一個路徑與第二個路徑各自對應哪一個 dir_fd 參數。
# link、symlink:在副本裡建立指向外面的連結,之後寫這個連結就會改到外面的檔案,所以兩邊都要在副本裡
_TWO_PATHS = {"rename": ("src_dir_fd", "dst_dir_fd"), "replace": ("src_dir_fd", "dst_dir_fd"),
              "link": ("src_dir_fd", "dst_dir_fd"), "symlink": (None, "dir_fd")}
for _name in ("remove", "unlink", "rmdir", "mkdir", "makedirs", "rename", "replace", "removedirs",
              "link", "symlink", "truncate", "chmod", "chown", "utime",
              # 只接受檔案代號的版本、不跟著連結走的版本、建立特殊檔案、延伸屬性:一樣要檢查
              "fchmod", "fchown", "ftruncate", "lchmod", "lchown", "mkfifo", "mknod", "setxattr", "removexattr"):
    if not hasattr(os, _name):
        continue

    def _wrap(original, first_key, second_key):
        def guarded(path, *args, **kwargs):
            _check(path, kwargs.get(first_key) if first_key else None)
            if second_key:
                other = args[0] if args else kwargs.get("dst")
                if isinstance(other, (str, bytes, os.PathLike)):
                    _check(other, kwargs.get(second_key))
            return original(path, *args, **kwargs)
        return guarded
    _keys = _TWO_PATHS.get(_name, ("dir_fd", None))
    setattr(os, _name, _wrap(getattr(os, _name), _keys[0], _keys[1]))
_rmtree = shutil.rmtree


def guarded_rmtree(path, *args, **kwargs):
    _check(path, kwargs.get("dir_fd"))
    # 根目錄檢查過了。rmtree 在 Linux 與 macOS 內部是用 os.unlink(name, dir_fd=…) 一個一個刪的,
    # 那些呼叫會回到上面包過的函式;在這段期間放行它們,不然每一次刪除都會被自己擋下
    _state.in_rmtree = getattr(_state, "in_rmtree", 0) + 1
    try:
        return _rmtree(path, *args, **kwargs)
    finally:
        _state.in_rmtree -= 1


shutil.rmtree = guarded_rmtree
_connect = socket.socket.connect


def guarded_connect(self, address):
    host = address[0] if isinstance(address, tuple) else ""
    if isinstance(address, tuple) and host not in ("127.0.0.1", "::1", "localhost"):
        raise ConnectionRefusedError("程式碼檢測:測試不能連到這台電腦以外的地方:" + str(host))
    return _connect(self, address)


socket.socket.connect = guarded_connect
# 只擋 connect 的話,用 connect_ex 或 UDP 的 sendto 一樣連得出去
_connect_ex, _sendto = socket.socket.connect_ex, socket.socket.sendto


def _check_address(address):
    host = address[0] if isinstance(address, tuple) else ""
    if isinstance(address, tuple) and host not in ("127.0.0.1", "::1", "localhost"):
        raise ConnectionRefusedError("程式碼檢測:測試不能連到這台電腦以外的地方:" + str(host))


def guarded_connect_ex(self, address):
    _check_address(address)
    return _connect_ex(self, address)


def guarded_sendto(self, data, *rest):
    _check_address(rest[-1] if rest else None)
    return _sendto(self, data, *rest)


socket.socket.connect_ex = guarded_connect_ex
socket.socket.sendto = guarded_sendto
'''


def has_pipeline(root: Path) -> bool:
    workflows = root / ".github" / "workflows"
    if workflows.is_dir() and any(p.suffix in (".yml", ".yaml") for p in workflows.iterdir()):
        return True
    return any((root / name).is_file() for name in CI_FILES)


def pipeline_findings(root: Path, code_paths: list[str]) -> list[Finding]:
    """小專案不報。找不到任何 CI 設定檔時提醒一次。"""
    if len(code_paths) < 5 or has_pipeline(root):
        return []
    return [Finding(
        rule_id="CI001", source="hygiene", category="maintainability", severity=Severity.LOW,
        title="專案沒有持續整合(CI)的設定",
        message="找不到 GitHub Actions、GitLab CI、Jenkins、Azure Pipelines 等設定檔。",
        risk="沒有 CI 時,每次修改有沒有通過測試與檢查,只能靠每個人自己記得去跑。",
        suggestion="加上一個每次推送就跑測試與檢查的流程。這套工具的 docs/ci 有可以直接用的範本。",
        file_path=sorted(code_paths)[0], line_start=1, line_end=1, snippet="(整個專案)")]


def has_tests(paths: list[str]) -> bool:
    return any(re.search(r"(?:^|/)(?:test_[^/]+|[^/]+_test)\.py$", p) for p in paths)


def _line_of(text: str, name: str) -> int:
    match = re.search(rf"(?m)^\s*(?:async\s+)?def {re.escape(name.split('[')[0])}\b", text)
    return text.count("\n", 0, match.start()) + 1 if match else 1


def _guarded_env(sandbox: Path) -> tuple[Path, dict]:
    """執行測試用的暫存資料夾與環境變數:載入防護(不能連外、不能寫到副本以外),暫存檔放在副本旁邊。"""
    scratch = sandbox.parent / "tmp"
    scratch.mkdir(exist_ok=True)
    guard = sandbox.parent / "guard"
    guard.mkdir(exist_ok=True)
    (guard / "sitecustomize.py").write_text(GUARD, encoding="utf-8")
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1",
           "TEMP": str(scratch), "TMP": str(scratch), "TMPDIR": str(scratch),
           "CODEREVIEW_GUARD_ALLOW": os.pathsep.join([str(sandbox.parent)]),
           "PYTHONPATH": os.pathsep.join([str(guard), os.environ.get("PYTHONPATH", "")]).rstrip(os.pathsep)}
    return scratch, env


def _not_run(anchor: str | None, title: str, message: str, risk: str, suggestion: str, snippet: str) -> list[Finding]:
    """測試沒有跑完或沒有啟動:記在第一個測試檔上(沒有任何檔案就不記)。"""
    if not anchor:
        return []
    return [Finding(rule_id="CI003", source="tests", category="bug", severity=Severity.MEDIUM, title=title, message=message,
                    risk=risk, suggestion=suggestion, file_path=anchor, line_start=1, line_end=1, snippet=snippet)]


def _custom_command_result(returncode: int, output: str, summary: dict, anchor: str | None) -> list[Finding]:
    """自訂的指令:只看結束代碼。失敗時把最後幾行輸出附上。"""
    summary["state"] = "passed" if returncode == 0 else "failed"
    summary["passed" if returncode == 0 else "failed"] = 1
    if returncode == 0 or not anchor:
        return []
    tail = "\n".join(line for line in output.strip().splitlines()[-12:])
    summary["failures"].append({"test": summary["command"], "message": tail[-600:]})
    return [Finding(
        rule_id="CI002", source="tests", category="bug", severity=Severity.HIGH,
        title=f"測試指令失敗:{summary['command']}"[:160], message=f"結束代碼 {returncode}。最後的輸出:\n{tail[-900:]}",
        risk="測試描述的行為現在不成立:不是程式改壞了,就是測試沒有跟著更新。",
        suggestion="在自己的環境執行同一個指令,看完整的輸出。",
        file_path=anchor, line_start=1, line_end=1, symbol=summary["command"], snippet=summary["command"][:300])]


def _pytest_failures(output: str, sources: dict[str, str], summary: dict) -> list[Finding]:
    """pytest 的 FAILED / ERROR 行:記進摘要,專案裡找得到的測試檔再記成問題。"""
    findings: list[Finding] = []
    for line in output.splitlines():
        match = _FAILED.match(line.strip())
        if not match or len(summary["failures"]) >= MAX_FAILURES:
            continue
        kind, path, test, message = match.group(1), match.group(2).replace("\\", "/"), match.group(3) or "", match.group(4) or ""
        summary["failures"].append({"test": f"{path}::{test}" if test else path, "message": message[:300]})
        if path in sources:
            findings.append(_test_finding(kind == "ERROR", path, test, message, sources[path], line))
    return findings


def _test_finding(broken: bool, path: str, test: str, message: str, source: str, line: str) -> Finding:
    number = _line_of(source, test.split("::")[-1]) if test else 1
    lacking = _MISSING.search(message)
    if lacking:
        text = f"測試需要的套件 {lacking.group(1)} 沒有安裝在執行測試的 Python 環境。可以到專案設定指定專案自己的 Python。"
    else:
        text = message[:400] or ("載入或準備這個測試時出錯。" if broken else "這個測試沒有通過。")
    if "程式碼檢測:" in message:
        risk = "這個測試想連到外部或寫到專案副本以外的地方,被防護擋下了,所以沒有真的測到。"
    elif broken:
        risk = "測試跑不起來時,它保護的功能等於沒有人檢查。"
    else:
        risk = "測試描述的行為現在不成立:不是程式改壞了,就是測試沒有跟著更新。"
    return Finding(
        rule_id="CI003" if broken else "CI002", source="tests", category="bug",
        severity=Severity.MEDIUM if broken else Severity.HIGH,
        title=("測試跑不起來:" if broken else "測試失敗:") + (test or path), message=text, risk=risk,
        suggestion="在自己的環境執行這個測試,看完整的錯誤訊息。",
        file_path=path, line_start=number, line_end=number, symbol=test, snippet=line.strip()[:300])


def run_project_tests(root: Path, sources: dict[str, str], timeout: int = TEST_TIMEOUT, command: str = "",
                      python: str = "") -> tuple[list[Finding], dict]:
    """在副本上執行測試。回傳 (問題, 摘要)。

    command:自訂的測試指令(例如 "npm test");空的話用 pytest。
    python:用哪個 Python 執行 pytest(專案自己的虛擬環境);空的話用執行這套工具的 Python。
    摘要:{"state": passed / failed / broken / none / timeout / unavailable, "passed", "failed", "errors", "seconds",
          "failures": [{test, message}], "missing": [缺少的套件], "command": 實際執行的指令, "guarded": 有沒有載入防護}
    """
    import importlib.util

    from codereview.analyzers.base import own_group, stop_tree
    from codereview.trial.runner import prepare_sandbox, remove_sandbox

    interpreter = python.strip() or sys.executable
    summary = {"state": "unavailable", "passed": 0, "failed": 0, "errors": 0, "seconds": 0.0, "failures": [],
               "missing": [], "command": command.strip() or "pytest", "guarded": not command.strip()}
    anchor = next((p for p in sorted(sources) if has_tests([p])), None) or next(iter(sorted(sources)), None)
    if not command.strip() and not python.strip() and importlib.util.find_spec("pytest") is None:
        return [], summary
    sandbox = prepare_sandbox(root)
    started = time.monotonic()
    try:
        scratch, env = _guarded_env(sandbox)
        if command.strip():
            arguments: list[str] | str = command.strip()
        else:
            arguments = [interpreter, "-m", "pytest", "-q", "--no-header", "-p", "no:cacheprovider", "--tb=no", "-rfE",
                         f"--basetemp={scratch / 'pytest'}"]
        try:
            # 用 Popen 加自己的行程群組:逾時時連 shell 開出來的 node、pytest worker 一起停掉,不會卡在收輸出
            proc = subprocess.Popen(arguments, cwd=sandbox, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env,
                                    shell=bool(command.strip()), **own_group())    # noqa: S602 # argus: ignore[B602] 使用者在專案設定裡自己寫的測試指令(npm test 這類要殼層),只在信任專案後、專案的暫存副本裡執行
            stdout, stderr = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            stop_tree(proc)
            summary.update(state="timeout", seconds=round(time.monotonic() - started, 1))
            return _not_run(anchor, "專案的測試沒有在時限內跑完", f"執行超過 {timeout} 秒,已經中止。", "不知道測試會不會過。",
                            "確認測試不需要外部服務,或在自己的環境執行。", "(整個測試)"), summary
        except OSError as exc:
            summary.update(state="unavailable", seconds=round(time.monotonic() - started, 1))
            return _not_run(anchor, "測試指令無法啟動", f"{summary['command']}:{exc}", "測試沒有執行。",
                            "到專案設定確認測試指令與 Python 的路徑。", "(測試指令)"), summary
        output = stdout.decode("utf-8", "replace") + "\n" + stderr.decode("utf-8", "replace")
    finally:
        remove_sandbox(sandbox)
    summary["seconds"] = round(time.monotonic() - started, 1)
    summary["missing"] = sorted(set(_MISSING.findall(output)))[:10]
    if command.strip():
        return _custom_command_result(proc.returncode, output, summary, anchor), summary
    for key, pattern in (("passed", r"(\d+) passed"), ("failed", r"(\d+) failed"), ("errors", r"(\d+) errors?")):
        found = re.findall(pattern, output)
        summary[key] = int(found[-1]) if found else 0
    findings = _pytest_failures(output, sources, summary)
    return findings + _pytest_state(proc.returncode, output, summary, anchor), summary


def _pytest_state(returncode: int, output: str, summary: dict, anchor: str | None) -> list[Finding]:
    """依結束代碼與數字定出整體的結果。pytest 根本沒啟動時記一個問題(不能當成「專案沒有測試」)。"""
    counted = summary["passed"] or summary["failed"] or summary["errors"]
    if returncode == 5 or (not counted and returncode == 0):
        summary["state"] = "none"
        return []
    if not counted:
        # 一個測試都沒算到、結束代碼又不是 0 或 5:pytest 沒有安裝、參數不認得、或內部出錯
        tail = "\n".join(output.strip().splitlines()[-8:])[-600:]
        summary["state"] = "unavailable"
        summary["failures"].append({"test": summary["command"], "message": tail})
        return _not_run(anchor, "測試沒有執行:pytest 無法啟動", f"結束代碼 {returncode},沒有任何測試被執行。最後的輸出:\n{tail}",
                        "測試沒有執行,不知道會不會過;不能當成「專案沒有測試」。",
                        "到專案設定指定專案自己的 Python(要裝有 pytest),或確認 pytest 的版本。", "(測試指令)")
    # 結束代碼 2(中斷)、3(內部錯誤)、4(參數錯誤):就算有「N passed」也不是全部跑完、通過
    aborted = returncode not in (0, 1, 5)
    summary["state"] = "failed" if summary["failed"] else "broken" if summary["errors"] or aborted else "passed"
    return []
