"""逐檔的檢查分給幾個子行程同時做(大型專案用)。

為什麼:規則引擎裡逐檔的檢查(複雜度、危險寫法、邏輯、深入檢查、權限、資料量……)都是純 Python,
一個行程裡只能一次跑一個(GIL)。5,600 個檔案時要 280 秒,而且這段時間外部工具(Bandit)也在跑,
主程式卻只是排隊等。這裡在啟動外部工具的同時,把這些檢查分給幾個子行程先算好;
規則引擎照原本的順序一個一個「拿」結果,所以問題清單的內容與順序和一個一個算完全一樣。

每一個檢查都是「給一個檔案的路徑與內容,回傳問題」的函式,不讀寫其他東西,所以可以放到別的行程算。
出錯的檢查把錯誤帶回來,在原本呼叫它的地方重新丟出(由 scan.guarded 記錄,和原本一樣)。
環境變數 CODEREVIEW_FILE_WORKERS=1 可以關掉(全部在原本的行程裡算)。
"""
from __future__ import annotations

import importlib
import os
import threading
from concurrent.futures import TimeoutError as FutureTimeout
import traceback

TEXT = "\0text"                    # 參數裡的這個記號在子行程裡換成檔案內容(內容只送一次)
CONTEXT = "\0context"              # 換成這一批共用的資料(例如整個專案的函式摘要;每個子行程只送一次)
MIN_FILES = 150                    # 檔案少的時候開子行程的時間比省下來的多:不分
PER_WORKER = 150 * 1024 * 1024     # 每個子行程大約要的記憶體(5,600 個檔案的專案實測最多 85 MB)


class RemoteCheckError(Exception):
    """子行程裡的檢查丟出的錯誤:記住原本的錯誤類別名稱,紀錄裡看起來和在原本的行程裡出錯一樣。"""

    def __init__(self, type_name: str, message: str, trace: str = ""):
        super().__init__(message)
        self.type_name, self.trace = type_name, trace


def key_of(run, path: str) -> tuple[str, str, str]:
    return (getattr(run, "__module__", ""), getattr(run, "__qualname__", ""), path)


def _resolve(target: str):
    module, _, name = target.partition(":")
    value = importlib.import_module(module)
    for part in name.split("."):
        value = getattr(value, part)
    return value


_CONTEXT = None


def _set_context(value) -> None:
    global _CONTEXT
    _CONTEXT = value


def _run_file(job):
    """子行程:一個檔案的所有檢查。job = (路徑, 內容, [(函式, 參數)])。"""
    path, text, calls = job
    out = []
    for target, args in calls:
        module, _, name = target.partition(":")
        key = (module, name, path)
        args = tuple(text if a == TEXT else _CONTEXT if a == CONTEXT else a for a in args)
        try:
            out.append((key, "ok", _resolve(target)(*args)))
        except MemoryError as exc:
            out.append((key, "memory", str(exc)))
        except Exception as exc:  # noqa: BLE001 - 帶回原本的行程,在那裡記錄
            out.append((key, "error", (type(exc).__name__, str(exc)[:500],
                                       "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-4000:])))
    return out


def workers_for(files: int) -> int:
    text = os.environ.get("CODEREVIEW_FILE_WORKERS", "").strip()
    if text.isdigit():
        return max(1, int(text))
    if files < MIN_FILES:
        return 1
    from codereview import memory

    return memory.safe_workers(max(1, min(6, (os.cpu_count() or 2) - 1)), PER_WORKER)


_OPEN_LOCK = threading.Lock()   # _OPEN 的增刪與走訪都在這把鎖裡:好幾個執行緒各自檢測時不會漏關
_OPEN: list = []          # 還開著的子行程池(檢測中途取消或出錯時,由 close_opened 一起關掉)


def opened() -> list:
    """現在開著的池(複本)。run_scan 開始時記下,結束時(不管怎麼結束)關掉之後才開的。
    記的是池本身不是個數:中間有別的池被關掉時,用位置切會漏關或關錯。"""
    return list(_OPEN)


def close_opened(before: list | None = None) -> None:
    """關掉 before 之後、由這個執行緒開的池。同一個行程裡另一個檢測(別的執行緒)開的池不動。"""
    import threading

    me = threading.get_ident()
    with _OPEN_LOCK:
        mine = [p for p in list(_OPEN) if p not in (before or []) and getattr(p, "_owner", me) == me]
    for pool in mine:                                # 關的時候不拿著鎖:close() 自己也要拿鎖
        pool.close()


class Precomputed:
    """先在子行程裡算好的結果。take() 拿一個結果(沒有的話回傳 None,表示照原本的方式在這裡算)。"""

    def __init__(self):
        self._done: dict[tuple, tuple] = {}
        self._pool = None
        self._owner = 0
        self._futures: list = []

    def start(self, jobs: list[tuple], workers: int, context=None) -> None:
        """jobs:[(路徑, 內容, [(函式, 參數)])]。workers <= 1 時什麼都不做(全部在原本的行程裡算)。
        context:參數裡寫 CONTEXT 的地方要換成的共用資料。"""
        if workers <= 1 or not jobs:
            return
        import multiprocessing
        import threading
        from concurrent.futures import ProcessPoolExecutor

        try:
            self._pool = ProcessPoolExecutor(max_workers=workers, mp_context=multiprocessing.get_context("spawn"),
                                             initializer=_set_context, initargs=(context,))
            self._owner = threading.get_ident()               # 哪個執行緒(哪一次檢測)開的
            with _OPEN_LOCK:
                _OPEN.append(self)
            size = max(1, len(jobs) // (workers * 8))
            for start in range(0, len(jobs), size):
                batch = jobs[start:start + size]
                self._futures.append(self._pool.submit(_run_batch, batch))
        except Exception:  # noqa: BLE001 - 開不了子行程(任何原因):全部在原本的行程裡算,檢測不能因此失敗
            self.close()

    def _collect(self, until_key=None) -> None:
        """收已經算好的結果;until_key 不是 None 時,一直等到那一個結果回來。"""
        from codereview.cancel import check as check_cancel

        while self._futures:
            if until_key is not None and until_key in self._done:
                return
            future = self._futures[0]
            try:
                batch = future.result(timeout=0.2)
            except (TimeoutError, FutureTimeout):         # 3.11 起兩者相同;明寫出來,舊版本也接得到
                check_cancel()                            # 等的時候也要能取消
                continue
            except Exception:  # noqa: BLE001 - 子行程整個壞掉(例如被系統結束):剩下的在原本的行程裡算
                self.close()
                return
            self._futures.pop(0)
            for key, state, value in batch:
                self._done[key] = (state, value)

    def take(self, run, path: str):
        key = key_of(run, path)
        if key not in self._done and self._futures:
            self._collect(key)
        hit = self._done.pop(key, None)
        if hit is None:
            return None
        state, value = hit
        if state == "ok":
            return ("ok", value)
        if state == "memory":
            raise MemoryError(value)
        type_name, message, trace = value
        raise RemoteCheckError(type_name, message, trace)

    def close(self) -> None:
        if self._pool is not None:
            self._pool.shutdown(wait=False, cancel_futures=True)
            self._pool = None
        self._futures = []
        with _OPEN_LOCK:
            if self in _OPEN:
                _OPEN.remove(self)


def _run_batch(batch):
    out = []
    for job in batch:
        out += _run_file(job)
    return out


def target(run) -> str:
    return f"{run.__module__}:{run.__qualname__}"
