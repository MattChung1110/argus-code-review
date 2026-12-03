"""記憶體的安全值。

檢測要留一部分記憶體給系統與其他程式,不能把它用完。做法分三層:

1. 硬上限:檢測行程一開始就把自己(以及之後開出來的所有子行程:外部工具、在副本上執行的程式、專案測試)
   放進一個 Windows 的工作物件,整組的記憶體加起來不能超過上限。超過時配置記憶體會失敗(Python 丟出
   MemoryError),而不是讓整台電腦開始換頁、當住。
   Linux 沒有「整組」的上限,改用 setrlimit(RLIMIT_DATA):每個行程各自不能超過上限(子行程繼承同一個值)。
   用 RLIMIT_DATA 而不是 RLIMIT_AS:RLIMIT_AS 算的是保留的位址空間,glibc 每個執行緒的配置區、Node/V8、
   WebAssembly、JVM 都會先保留好幾 GB 但不用,用 RLIMIT_AS 會讓正常的外部工具一啟動就失敗;
   RLIMIT_DATA(Linux 4.7 起)只算可寫的私有記憶體,比較接近「真的用掉的」。
   macOS 不執行這兩種限制(設了也不會擋),所以不設,只靠下面兩層(特別是第 3 層的 check())。
2. 並行數跟著可用記憶體調整:同時跑幾個外部工具、幾個子行程、同時送幾個檔案給 AI,都先看還剩多少。
3. 檢查點:檢測途中(每個檔案之間)看系統剩下的記憶體。低於保留值時先整理一次記憶體、減少同時執行的數量;
   低於保留值的一半時乾淨地停下來,並把原因記下來(MemoryLow),而不是等到真的配置失敗。

保留值:系統總記憶體的 20%,至少 1.5 GB,但不超過總量的一半。
"""
from __future__ import annotations

import gc
import os
import sys
import time

GB = 1024 ** 3
MB = 1024 ** 2
RESERVE_FRACTION = 0.20
RESERVE_MIN = int(1.5 * GB)
BUDGET_FRACTION = 0.60            # 檢測行程整組最多用系統總記憶體的幾成
BUDGET_MIN = 3 * GB                # 再少的話,大型專案會被上限擋掉而失敗:至少給這麼多


class MemoryLow(Exception):
    """系統剩下的記憶體低於保留值,檢測停下來。"""

    def __init__(self, available: int, reserve: int, used: int = 0):
        super().__init__(f"available={available} reserve={reserve} used={used}")
        self.available, self.reserve, self.used = available, reserve, used


def _psutil():
    try:
        import psutil
        return psutil
    except ImportError:                       # 沒有 psutil:這幾層保護都不做,檢測照常
        return None


def status() -> dict:
    """{total, available, used(這個行程與它的子行程的實體記憶體), reserve};查不到的是 0。"""
    psutil = _psutil()
    if psutil is None:
        return {"total": 0, "available": 0, "used": 0, "reserve": 0}
    memory = psutil.virtual_memory()
    used = 0
    try:
        me = psutil.Process()
        used = me.memory_info().rss
        for child in me.children(recursive=True):
            try:
                used += child.memory_info().rss
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
    except (psutil.NoSuchProcess, psutil.AccessDenied):
        pass
    return {"total": memory.total, "available": memory.available, "used": used, "reserve": reserve_bytes(memory.total)}


def reserve_bytes(total: int) -> int:
    """要留給系統與其他程式的記憶體。環境變數 CODEREVIEW_MEMORY_RESERVE_MB 可以指定(MB,0 表示不保留):
    記憶體很小、或確定沒有其他程式要用時改小;自動測試用它讓「另開行程檢測」不受測試機當下的記憶體影響。"""
    override = os.environ.get("CODEREVIEW_MEMORY_RESERVE_MB", "").strip()
    if override.isdigit():
        return int(override) * MB
    if total <= 0:
        return 0
    return min(total // 2, max(RESERVE_MIN, int(total * RESERVE_FRACTION)))


def scan_budget() -> int:
    """檢測行程整組的硬上限:系統總記憶體的六成(至少 3 GB)。查不到時是 0(不設限)。

    這是防止「檢測失控、把整台電腦拖垮」的最後一道保險,不是平常控制記憶體的方法:撞到上限時檢測一定會失敗。
    以前用「現在可用的扣掉保留值」,電腦剛好忙的時候上限只剩 1.5 GB,大型專案(5,600 個檔案的快速檢測要 2.3 GB)
    還沒做完就被擋下。平常的控制靠 check() 與 low():記憶體偏低時降級、真的不夠時乾淨地停下來並說明原因。
    """
    now = status()
    if not now["total"]:
        return 0
    return max(BUDGET_MIN, int(now["total"] * BUDGET_FRACTION))


_job = None                                   # 工作物件的代號要一直留著,關掉的話限制就消失了


_gui_job = None                               # 主程式的工作物件(只有「關掉時一起結束」,沒有記憶體上限)


def end_children_with_me() -> bool:
    """主程式:把自己放進一個「工作物件關掉時,裡面所有的行程一起結束」的工作物件。
    之後開的檢測行程、它的子行程(逐檔檢查、外部工具、副本上執行的程式)都在裡面;主程式不管怎麼結束
    (正常關掉、工作管理員結束、當掉),它們都會跟著結束,不會留在背景一直吃 CPU 與記憶體。
    只有 Windows 有工作物件;macOS 與 Linux 由每個子行程自己呼叫 end_with_parent() 做到同樣的事。"""
    if sys.platform != "win32":
        return False
    return _make_job(0x00002000, 0, keep="gui")             # 工作物件存在 _gui_job(在 _make_job 裡)


def limit_process_tree(limit: int) -> bool:
    """把這個行程(與之後開出來的子行程)的記憶體設上限;成功回傳 True。
    Windows:有記憶體上限的工作物件(整組加起來)。Linux:RLIMIT_DATA(每個行程各自,見檔案開頭)。
    macOS:不執行記憶體的 rlimit,回傳 False,靠 check()。"""
    if limit <= 0:
        return False
    if sys.platform == "win32":
        # JOB_OBJECT_LIMIT_JOB_MEMORY(0x200):整組加起來的上限;
        # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE(0x2000):檢測行程結束(取消、程式關掉、當掉)時,它開的子行程一起結束,不會留下來
        return _make_job(0x00000200 | 0x00002000, limit, keep="scan")
    if sys.platform.startswith("linux"):
        return _cap_linux(limit)
    return False


def _resource():
    """標準程式庫的 resource(只有 POSIX 有);測試可以換掉。"""
    try:
        import resource
        return resource
    except ImportError:
        return None


def _cap_linux(limit: int) -> bool:
    """Linux:把這個行程的 RLIMIT_DATA 軟上限降到 limit(不超過硬上限;原本就比較小時不動)。"""
    resource = _resource()
    kind = getattr(resource, "RLIMIT_DATA", None) if resource is not None else None
    if kind is None:
        return False
    try:
        soft, hard = resource.getrlimit(kind)
        infinity = resource.RLIM_INFINITY
        wanted = int(limit) if hard == infinity else min(int(limit), hard)
        if soft != infinity and soft <= wanted:
            return True                       # 原本就比較嚴:保留原本的
        resource.setrlimit(kind, (wanted, hard))
        return True
    except (OSError, ValueError):
        return False


def _libc():
    """Linux 的 C 程式庫(呼叫 prctl);拿不到時是 None。測試可以換掉。"""
    try:
        import ctypes
        import ctypes.util

        return ctypes.CDLL(ctypes.util.find_library("c") or "libc.so.6", use_errno=True)
    except (OSError, AttributeError):
        return None


PR_SET_PDEATHSIG = 1
WATCH_INTERVAL = 1.0              # macOS(或 prctl 失敗時):每隔幾秒看一次主程式還在不在


def end_with_parent(parent_pid: int) -> str:
    """macOS 與 Linux 的子行程(檢測行程、建圖行程)呼叫:主程式不管怎麼結束,這個行程連同它開的子行程一起結束。
    Windows 由主程式的工作物件負責(end_children_with_me),這裡什麼都不做,回傳 ""。

    1. SIGTERM 時先結束自己所有的子孫行程(外部工具、逐檔檢查的工作行程),再照預設的方式結束。
       主程式正常關掉(multiprocessing 收掉 daemon 行程)與取消後強制停止(terminate)都是送 SIGTERM。
    2. Linux:prctl(PR_SET_PDEATHSIG, SIGTERM),主程式被直接殺掉、當掉時,系統送 SIGTERM 過來。
       注意這個訊號跟著「開出這個行程的執行緒」:開檢測行程的執行緒會一直等到行程結束,所以沒問題。
    3. macOS 沒有 PDEATHSIG(或 prctl 失敗時):背景執行緒每秒看一次父行程編號,變了(主程式不在了)就同樣收掉。
    回傳用了哪一種:"pdeathsig"、"watch",做不到是 ""。只能在主執行緒呼叫(要裝訊號處理)。"""
    if sys.platform == "win32":
        return ""
    import signal

    try:
        signal.signal(signal.SIGTERM, _end_tree_and_exit)
    except (ValueError, OSError, AttributeError):  # 不是主執行緒:裝不了
        return ""
    if sys.platform.startswith("linux"):
        libc = _libc()
        try:
            ok = libc is not None and libc.prctl(PR_SET_PDEATHSIG, int(signal.SIGTERM), 0, 0, 0) == 0
        except (AttributeError, OSError):
            ok = False
        if ok:
            if os.getppid() != parent_pid:     # 設好之前主程式就已經不在了:訊號不會再來,自己收掉
                _end_tree_and_exit(signal.SIGTERM, None)
            return "pdeathsig"
    _watch_parent(parent_pid)
    return "watch"


def _watch_parent(parent_pid: int) -> None:
    import threading

    def watch() -> None:
        while True:
            time.sleep(WATCH_INTERVAL)
            if os.getppid() != parent_pid:     # 父行程結束後,這個行程會被系統(launchd / init)收養,編號就變了
                import signal

                _end_tree_and_exit(signal.SIGTERM, None)
                return

    threading.Thread(target=watch, name="parent-watch", daemon=True).start()


def _end_tree_and_exit(signum, _frame) -> None:
    """結束這個行程所有的子孫行程,然後用原本的訊號結束自己(結束代碼和沒有處理時一樣是 -SIGTERM)。"""
    import signal

    psutil = _psutil()
    if psutil is not None:
        try:
            children = psutil.Process().children(recursive=True)
        except Exception:  # noqa: BLE001 - 查不到就只結束自己
            children = []
        for child in children:
            try:
                child.kill()
            except Exception:  # noqa: BLE001 - 已經結束的就算了
                continue
    try:
        signal.signal(signum, signal.SIG_DFL)
        os.kill(os.getpid(), signum)
    except (OSError, ValueError):
        pass
    os._exit(128 + int(signum))


def _make_job(flags: int, limit: int, keep: str) -> bool:
    global _job, _gui_job
    import ctypes
    from ctypes import wintypes

    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64),
                    ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

    class IO(ctypes.Structure):
        _fields_ = [(name, ctypes.c_uint64) for name in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                         "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t),
                    ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t),
                    ("PeakJobMemoryUsed", ctypes.c_size_t)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    job = kernel32.CreateJobObjectW(None, None)
    if not job:
        return False
    info = EXTENDED()
    info.BasicLimitInformation.LimitFlags = flags
    info.JobMemoryLimit = int(limit)
    ok = kernel32.SetInformationJobObject(wintypes.HANDLE(job), 9, ctypes.byref(info), ctypes.sizeof(info)) and \
        kernel32.AssignProcessToJobObject(wintypes.HANDLE(job), kernel32.GetCurrentProcess())
    if not ok:
        kernel32.CloseHandle(wintypes.HANDLE(job))
        return False
    if keep == "gui":
        _gui_job = job                        # 代號要一直留著:關掉就等於要結束裡面所有的行程
    else:
        _job = job
    return True


def safe_workers(wanted: int, per_worker: int) -> int:
    """想同時跑 wanted 個、每個大約要 per_worker 位元組時,現在的記憶體容得下幾個(至少 1)。"""
    now = status()
    if not now["total"]:
        return max(1, wanted)
    room = now["available"] - now["reserve"]
    return max(1, min(wanted, room // max(1, per_worker)))


_last = {"at": 0.0, "low": False}


def low(max_age: float = 0.5) -> bool:
    """系統剩下的記憶體是不是低於保留值。半秒內重複問時用上一次的答案(查一次要幾十微秒)。"""
    now = time.monotonic()
    if now - _last["at"] < max_age:
        return _last["low"]
    current = status()
    # 保留值可以調小(甚至 0),但「系統只剩不到 512 MB」的底線不能跟著消失:兩個取大的
    _last.update(at=now, low=bool(current["total"]) and current["available"] < max(current["reserve"], FLOOR))
    return _last["low"]


STOP_FRACTION = 0.5               # 剩下的記憶體低於保留值的一半才考慮停下來
OURS_MIN = 1 * GB                 # 而且是 Argus 自己用掉至少這麼多(不是別的程式吃掉的)
FLOOR = 512 * MB                  # 系統只剩這麼多時,不管是誰吃掉的都停:再跑下去整台電腦會開始當住
GC_INTERVAL = 3.0                 # 記憶體偏低時,最多每幾秒整理一次記憶體
GC_GROWTH = 256 * MB              # 或 Argus 用的記憶體比上次整理後多了這麼多,就馬上再整理
_gc = {"at": float("-inf"), "used": 0, "collects": 0}


def _must_stop(current: dict) -> bool:
    """要不要停:系統只剩不到 512 MB;或低於保留值的一半,而且是 Argus 自己用掉超過 1 GB。"""
    critical = current["available"] < FLOOR
    ours = current["available"] < current["reserve"] * STOP_FRACTION and current["used"] >= OURS_MIN
    return critical or ours


def check() -> None:
    """檢測途中的檢查點。

    低於保留值:先整理一次記憶體,改成省記憶體的方式繼續(同時執行的數量降到一個、行為比對與壓力測試
    不再開新的子行程、AI 一次只送一個檔案;見 low()),檢測繼續。
    只有兩種情況會停(丟出 MemoryLow,乾淨地停下來並記錄原因):
      系統只剩不到 512 MB;
      低於保留值的一半,而且 Argus 自己(連同它開的程式)用掉超過 1 GB。
    記憶體常常是被其他程式用掉的(瀏覽器、IDE),這時停下 Argus 也空不出多少,所以照樣繼續。

    整理記憶體(gc.collect)有限速(R8-1):距離上次整理超過 GC_INTERVAL 秒、或 Argus 用的記憶體比上次整理後
    多了 GC_GROWTH 才整理。以前記憶體偏低時每個檢查點都整理一次,483 個檔案的快速檢測整理了 8,565 次、花掉 167 秒。
    要停下來之前一定先整理一次再看:停的門檻和以前一樣,不會因為限速而提早停。
    """
    if not low():
        return
    current = status()
    if not current["total"]:
        return
    now = time.monotonic()
    if (now - _gc["at"] >= GC_INTERVAL or current["used"] - _gc["used"] >= GC_GROWTH
            or _must_stop(current)):
        gc.collect()
        _gc["collects"] += 1
        current = status()
        _gc.update(at=time.monotonic(), used=current["used"])
    _last.update(at=time.monotonic(), low=current["available"] < max(current["reserve"], FLOOR))
    if _must_stop(current):
        critical = current["available"] < FLOOR
        # 因為低於底線而停時,說明裡的保留值是底線(不然會寫成「可用 400 MB、保留 100 MB」卻停了)
        raise MemoryLow(current["available"], max(current["reserve"], FLOOR) if critical else current["reserve"],
                        current["used"])


def explain(exc: BaseException) -> str:
    """給使用者看的說明:為什麼停下來、可以怎麼做。"""
    current = status()
    total_gb = current["total"] / GB if current["total"] else 0
    reserve_gb = current["reserve"] / GB if current["reserve"] else 0
    if isinstance(exc, MemoryLow):
        head = (f"記憶體不足,檢測停下來了:系統只剩 {exc.available / GB:.1f} GB,"
                f"低於要保留給其他程式的 {exc.reserve / GB:.1f} GB(這次檢測用了 {exc.used / GB:.1f} GB)。")
    else:
        head = ("記憶體不足,檢測停下來了:這次檢測(連同它執行的工具與程式)用到了上限"
                + (f",上限是開始時算出來的,會保留 {reserve_gb:.1f} GB 給系統(總共 {total_gb:.1f} GB)" if total_gb else "")
                + "。")
    return head + "沒有存下這次的結果。可以改用「按模組」只檢測一部分,或勾選略過已經沒問題的檔案,或先關掉其他吃記憶體的程式。"


def describe() -> str:
    """一行的說明:總共多少、可用多少、保留多少。給檢測紀錄用。"""
    current = status()
    if not current["total"]:
        return "查不到系統的記憶體資訊,這次不做記憶體保護。"
    return (f"記憶體:總共 {current['total'] / GB:.1f} GB,可用 {current['available'] / GB:.1f} GB,"
            f"保留 {current['reserve'] / GB:.1f} GB 給系統與其他程式。")
