"""在另一個行程裡執行檢測。

檢測是很吃 CPU 的 Python 程式。如果和畫面放在同一個行程(即使是不同的執行緒),兩邊會搶 Python 的全域鎖,
畫面的動畫就會一頓一頓。放到另一個行程之後,畫面只需要從管道讀事件,不會被拖住。

子行程把過程中的事件大約每 80 毫秒累積成一批送回來:
  ("batch", [("stage", 階段名稱) 或 ("detail", 事件), ...])
最後送一個結果:("done", 檢測編號)、("cancelled", None) 或 ("failed", 錯誤訊息)。
"""
from __future__ import annotations

import pickle
import time
from pathlib import Path

from codereview.cancel import ScanCancelled, install as install_cancel   # noqa: F401 - ScanCancelled 給 backend 匯入


def _flush_or_drop(flush, pending: list) -> None:
    """結束前把還沒送的事件送出去;送不出去(例如裡面有不能傳的東西)就丟掉。

    重點是後面那一則結束訊息一定要送得到主行程,不然畫面會一直停在檢測中。
    """
    try:
        flush()
    except Exception:  # noqa: BLE001 - 這裡再失敗也不能擋住結束訊息
        pending.clear()


def failure_detail(exc: BaseException, stage: str, item: str) -> dict:
    """檢測失敗時送回主行程、存進紀錄的細節:一行的說明、發生在哪一步哪個檔案、完整的呼叫堆疊。"""
    import traceback

    from codereview import memory

    if isinstance(exc, (MemoryError, memory.MemoryLow)):
        message = memory.explain(exc)
    else:
        message = f"{type(exc).__name__}: {exc}"
    return {"message": message, "type": type(exc).__name__, "stage": stage, "item": item,
            "traceback": "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))[-60_000:]}


def stderr_path(pid: int) -> Path:
    """檢測行程的錯誤輸出存在哪裡(主行程用行程編號找回來)。"""
    from codereview.storage.db import data_dir

    return data_dir() / "logs" / f"scan_child_{pid}.log"


def _capture_stderr() -> None:
    """把這個行程的錯誤輸出,以及當掉時(包括原生程式庫當掉)的呼叫堆疊,寫進檔案。
    行程如果沒有送出錯誤就結束,主行程至少還讀得到最後發生了什麼。"""
    import faulthandler
    import multiprocessing
    import os
    import sys

    if multiprocessing.parent_process() is None:
        return                                    # 直接在主程式(或測試)裡呼叫 child:不動它的錯誤輸出
    try:
        path = stderr_path(os.getpid())
        path.parent.mkdir(parents=True, exist_ok=True)
        cutoff = time.time() - 7 * 86400          # 一週前的舊紀錄清掉
        for old in path.parent.glob("scan_child_*.log"):
            try:
                if old.stat().st_mtime < cutoff:
                    old.unlink()
            except OSError:
                pass
        handle = open(path, "w", encoding="utf-8", errors="replace", buffering=1)   # noqa: SIM115 - 行程結束前一直開著
    except OSError:
        return
    sys.stderr = handle
    faulthandler.enable(file=handle, all_threads=True)


def _lower_priority() -> None:
    """檢測行程用「低於一般」的優先順序跑;它開的子行程(逐檔檢查、外部工具)也會跟著是低優先。
    檢測把 CPU 吃滿時,畫面(主程式與它的繪圖執行緒)仍然先拿到 CPU,3D 圖不會因為搶不到而閃一下、停一下。
    只是讓出 CPU,不會變慢多少:沒有別的程式要用 CPU 時,低優先的行程照樣用滿。"""
    import multiprocessing

    if multiprocessing.parent_process() is None:
        return                                    # 直接在主程式(或測試)裡呼叫 child:不改主程式的優先順序
    try:
        import psutil

        me = psutil.Process()
        me.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if hasattr(psutil, "BELOW_NORMAL_PRIORITY_CLASS") else 5)
    except Exception:  # noqa: BLE001 - 改不了就照原本的優先順序
        pass


def _send_one_by_one(conn, batch: list) -> None:
    """一批裡有不能傳的事件:一筆一筆送,送不出去的那筆丟掉(進度訊息少一筆,檢測照常進行)。"""
    for item in batch:
        try:
            conn.send(("batch", [item]))
        except (pickle.PicklingError, TypeError, AttributeError):
            continue


def child(conn, root: str, mode: str, database_url: str, settings_path: str | None, options: dict, cancel) -> None:
    """子行程的進入點。cancel 是 multiprocessing.Event:主行程設定它,這裡在每個階段開始前檢查。"""
    _capture_stderr()
    _lower_priority()
    import multiprocessing

    # 這個行程是 daemon(主程式關掉時跟著結束),而 daemon 行程預設不能再開子行程。逐檔檢查要分給子行程算,
    # 所以把這個限制拿掉;它開的子行程由工作物件管(memory.limit_process_tree),這個行程一結束就一起結束
    if multiprocessing.parent_process() is not None:
        multiprocessing.current_process()._config["daemon"] = False
    pending: list = []
    flushed = [time.monotonic()]
    where = {"stage": "", "item": ""}         # 最後做到哪裡:出錯時寫進紀錄

    def flush() -> None:
        if pending:
            batch = pending[:]
            pending.clear()                            # 先清掉:送不出去的一批不能留下來讓下一次又失敗
            try:
                conn.send(("batch", batch))
            except (pickle.PicklingError, TypeError, AttributeError):
                _send_one_by_one(conn, batch)         # 有一筆不能傳:其他的照送,只丟掉那一筆
        flushed[0] = time.monotonic()

    def queue(kind: str, payload) -> None:
        if kind == "stage":
            where["stage"], where["item"] = payload, ""
        elif isinstance(payload, dict) and payload.get("type") == "item":
            where["item"] = payload.get("path") or payload.get("text", "")
        pending.append((kind, payload))
        if time.monotonic() - flushed[0] >= 0.08 or len(pending) >= 400:
            flush()

    def progress(stage: str) -> None:
        if cancel.is_set():
            raise ScanCancelled
        queue("stage", stage)

    from codereview import cancel as checkpoints
    from codereview import memory

    import multiprocessing

    # 準備的步驟也在 try 裡:任何一步出錯(讀不到記憶體資訊、送不出訊息),主行程都要收到 failed,
    # finally 也要清掉這裡裝上的取消與記憶體檢查,不然畫面會一直停在「檢測中」
    try:
        install_cancel(cancel.is_set)            # 檢測裡每個檔案之間、等外部工具時,都看這個
        # 記憶體的安全值:這個行程與它開出來的所有子行程加起來有上限;每個檢查點也看系統還剩多少
        budget = memory.scan_budget()
        # 硬上限只能放在真正的檢測子行程:工作物件一旦加入就拿不掉,直接在主程式(或測試)裡呼叫 child 時不能把它關進去
        parent = multiprocessing.parent_process()
        limited = parent is not None and memory.limit_process_tree(budget)
        if parent is not None:
            memory.end_with_parent(parent.pid)   # macOS、Linux:主程式結束時這個行程連同子孫一起結束(Windows 靠工作物件)
        checkpoints.add_guard(memory.check)
        import sys

        cap = (f"這次檢測(連同它執行的工具與程式)最多用 {budget / memory.GB:.1f} GB。" if sys.platform == "win32"
               else f"這次檢測與它執行的每個工具、程式,各自最多用 {budget / memory.GB:.1f} GB。")
        queue("detail", {"type": "note", "level": "info", "path": "", "text": memory.describe() + (cap if limited else "")})

        from pathlib import Path

        from codereview.desktop.settings import Settings
        from codereview.scan import ScanOptions, run_scan
        from codereview.storage.db import Store

        store = Store(database_url)
        provider = None
        if mode in ("standard", "deep", "full"):
            provider = Settings(Path(settings_path) if settings_path else None).make_provider()
        result = run_scan(root, store, mode=mode, provider=provider, progress=progress,
                          options=ScanOptions(**options), detail=lambda event: queue("detail", event))
        _flush_or_drop(flush, pending)          # 結果已經寫進資料庫:最後一批事件送不出去,也不能把成功說成失敗
        conn.send(("done", result.scan_id))
    except ScanCancelled:
        _flush_or_drop(flush, pending)
        conn.send(("cancelled", None))
    except Exception as exc:  # noqa: BLE001 - 錯誤要送回主行程顯示在介面上,並存進紀錄
        if isinstance(exc, (MemoryError, memory.MemoryLow)):
            pending.clear()                    # 記憶體不夠:還沒送的事件直接丟掉,結束訊息才送得出去
        else:
            _flush_or_drop(flush, pending)
        conn.send(("failed", failure_detail(exc, where["stage"], where["item"])))
    finally:
        checkpoints.add_guard(None)
        install_cancel(None)
        conn.close()
