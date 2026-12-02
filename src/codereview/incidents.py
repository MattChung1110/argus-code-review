"""異常紀錄:程式當機、Qt 的嚴重錯誤、沒有被接住的例外、背景行程異常結束、介面的警告,全部記下來。

記錄的地方是工具自己的資料夾(logs/incidents.jsonl,一行一筆),設定頁的「異常紀錄」讀這裡。
當機的時候程式已經沒辦法寫東西了,所以分三層:
  1. 平常:Qt 的訊息(含 qFatal,這是 Qt 讓程式結束前最後說的話)、Python 沒接住的例外,當下就寫。
  2. 原生的當機(存取違規之類):faulthandler 把 Python 當時在做什麼寫到 logs/fault.log。
  3. 下次啟動時:上次沒有正常結束(running 標記還在),記一筆「上次異常結束」,附上 fault.log 新增的內容,
     以及 Windows 事件記錄裡那段時間 python 的當機資料(例外代碼、出錯的模組)。
"""
from __future__ import annotations

import faulthandler
import json
import weakref
import os
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

MAX_BYTES = 2 * 1024 * 1024          # 超過就只留後面一半
KINDS = {"crash": "當機", "fatal": "嚴重錯誤", "error": "錯誤", "warning": "警告"}

_lock = threading.Lock()
_recent: dict[str, float] = {}       # 同樣的訊息一分鐘內只記一次(介面的警告常常一直重複)
_fault_file = None
_listeners: list = []          # 弱參照:登記的物件(畫面的 Backend)不見了,就從這裡拿掉


def folder() -> Path:
    from codereview.storage.db import data_dir

    path = data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_path() -> Path:
    return folder() / "incidents.jsonl"


def record(kind: str, title: str, detail: str = "", source: str = "") -> None:
    """記一筆。kind:crash、fatal、error、warning。不會丟出例外(記錄失敗不能讓程式更糟)。"""
    try:
        key = f"{kind}|{title}|{detail[:200]}"
        now = time.time()
        with _lock:
            if now - _recent.get(key, 0) < 60:
                return
            _recent[key] = now
            if len(_recent) > 500:
                for old in sorted(_recent, key=_recent.get)[:250]:
                    _recent.pop(old, None)
            from codereview import __version__

            row = {"time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "kind": kind if kind in KINDS else "error",
                   "title": title.strip()[:300], "detail": detail.strip()[:6000], "source": source, "version": __version__,
                   "pid": os.getpid()}
            path = log_path()
            with path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")
            if path.stat().st_size > MAX_BYTES:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                path.write_text("\n".join(lines[len(lines) // 2:]) + "\n", encoding="utf-8")
        _listeners[:] = [ref for ref in _listeners if ref() is not None]      # 已經不在的登記者拿掉
        for ref in list(_listeners):
            listener = ref()
            try:
                if listener is not None:
                    listener()
            except Exception:  # noqa: BLE001
                pass
    except Exception:  # noqa: BLE001 - 記錄本身出錯:忽略
        pass


def read(limit: int = 500) -> list[dict]:
    """最新的在前面。"""
    try:
        lines = log_path().read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    rows = []
    for line in reversed(lines):
        try:
            row = json.loads(line)
        except ValueError:
            continue
        row["kindLabel"] = KINDS.get(row.get("kind", ""), row.get("kind", ""))
        rows.append(row)
        if len(rows) >= limit:
            break
    return rows


def clear() -> None:
    with _lock:
        try:
            log_path().unlink(missing_ok=True)
        except OSError:
            pass
        _recent.clear()


def on_change(callback) -> None:
    """有新的紀錄時呼叫 callback。物件的方法用弱參照記:物件被回收後自動移除,不會越積越多;
    同一個不重複加(重新整理畫面時不會越加越多)。"""
    ref = weakref.WeakMethod(callback) if hasattr(callback, "__self__") else (lambda: callback)
    if not any(existing() == callback for existing in _listeners):
        _listeners.append(ref)


def off_change(callback) -> None:
    """不再通知 callback。"""
    _listeners[:] = [ref for ref in _listeners if ref() is not None and ref() != callback]


# ---------- 接上各種來源 ----------
_NOISE = ("Retrying to obtain clipboard",)          # Qt 自己會處理的暫時狀況,不記


def _qt_handler(mode, context, message) -> None:
    from PySide6.QtCore import QtMsgType

    where = ""
    try:
        if context.file:
            where = f"{context.file}:{context.line}"
    except Exception:  # noqa: BLE001
        pass
    if mode == QtMsgType.QtFatalMsg:
        record("fatal", message.splitlines()[0] if message else "Qt 嚴重錯誤", message + ("\n" + where if where else "")
               + "\n\nPython 當時在做:\n" + "".join(traceback.format_stack(limit=12)), "Qt")
    elif mode == QtMsgType.QtCriticalMsg:
        record("error", message.splitlines()[0] if message else "Qt 錯誤", message + ("\n" + where if where else ""), "Qt")
    elif mode == QtMsgType.QtWarningMsg and not any(noise in (message or "") for noise in _NOISE):
        record("warning", message.splitlines()[0][:200] if message else "Qt 警告", message + ("\n" + where if where else ""), "Qt")
    if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
        try:
            sys.stderr.write(message + "\n")
        except Exception:  # noqa: BLE001
            pass


def _python_hook(kind, value, tb) -> None:
    record("error", f"{kind.__name__}: {value}", "".join(traceback.format_exception(kind, value, tb)), "Python")
    sys.__excepthook__(kind, value, tb)


def _thread_hook(args) -> None:
    if args.exc_type is SystemExit:
        return
    record("error", f"背景執行緒出錯:{args.exc_type.__name__}: {args.exc_value}",
           "".join(traceback.format_exception(args.exc_type, args.exc_value, args.exc_traceback)), "Python")


def _windows_crash_events(since: float) -> str:
    """Windows 事件記錄裡,從 since 之後 python 的當機資料。拿不到就回傳空字串。"""
    if os.name != "nt":
        return ""
    try:
        done = subprocess.run(["wevtutil", "qe", "Application", "/q:*[System[Provider[@Name='Application Error']]]",
                               "/c:6", "/rd:true", "/f:text"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    blocks, found = done.stdout.split("Event["), []
    for block in blocks:
        if "python" not in block.lower():
            continue
        stamp = next((line.split(":", 1)[1].strip() for line in block.splitlines() if line.strip().startswith("Date:")), "")
        try:
            when = datetime.fromisoformat(stamp[:19]).timestamp()
        except ValueError:
            when = since
        if when + 5 >= since:
            keep = [line.strip() for line in block.splitlines()
                    if any(key in line for key in ("Date:", "Faulting application name", "Faulting module name",
                                                   "Exception code", "Fault offset", "Faulting module path"))]
            found.append("\n".join(keep))
    return "\n\n".join(found[:2])


_TRAIL: list[str] = []          # 最後幾個動作(換頁、開始與完成檢測…),寫在 running.json 裡
_MARKER: dict = {}
_MARKER_LOCK = threading.Lock()
TRAIL_SIZE = 15


def finish(marker: Path) -> None:
    """正常結束:先清掉記下的標記位置,再刪標記檔。之後(等背景執行緒做完時)再呼叫 trail() 也不會把它寫回來,
    下次啟動才不會誤判成上次異常結束。"""
    with _MARKER_LOCK:
        _MARKER.clear()
        marker.unlink(missing_ok=True)


def trail(event: str) -> None:
    """記下一個動作。程式當掉時,下次啟動的當機紀錄會附上最後幾個動作,才知道當時在哪一頁、做什麼。
    寫進 running.json(很小,每次覆寫);寫不進去就算了,不影響程式。"""
    _TRAIL.append(f"{datetime.now():%H:%M:%S} {event}")
    del _TRAIL[:-TRAIL_SIZE]
    with _MARKER_LOCK:                   # 和 finish() 用同一把鎖:不會在刪掉之後又寫回去,也不會兩個執行緒同時覆寫
        path = _MARKER.get("path")
        if not path:
            return
        try:
            Path(path).write_text(json.dumps({**_MARKER["data"], "trail": _TRAIL}, ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass


def _check_last_run(last: dict, fault: "Path | bytes") -> None:
    """上次沒有正常結束:記一筆當機,附上 fault.log 新增的內容與 Windows 的當機資料。
    fault 是上次啟動之後 fault.log 新增的內容(bytes);給路徑時才自己讀。"""
    started = float(last.get("start", 0))
    if isinstance(fault, bytes):
        data = fault
    else:
        try:
            data = fault.read_bytes()[int(last.get("faultSize", 0)):]
        except OSError:
            data = b""
    trace = data.decode("utf-8", errors="replace").strip()[-4000:]
    windows = _windows_crash_events(started)
    if not trace and not windows:
        detail = "上次 Argus 沒有正常結束(可能是當機、被工作管理員結束、或電腦關機),但沒有留下更多資料。"
    else:
        detail = ""
        if windows:
            detail += "Windows 的當機紀錄:\n" + windows + "\n\n"
        if trace:
            detail += "當時 Python 在做的事(faulthandler):\n" + trace
    steps = [str(s) for s in last.get("trail", []) if isinstance(s, str)][-TRAIL_SIZE:]
    if steps:
        detail = (detail + "\n\n" if detail else "") + "當掉之前最後幾個動作:\n" + "\n".join(steps)
    record("crash", f"上次 Argus 異常結束(開始於 {datetime.fromtimestamp(started).strftime('%m-%d %H:%M') if started else '不明'})",
           detail, "啟動時檢查")


def install(app=None) -> None:
    """主程式啟動時呼叫一次。"""
    global _fault_file
    logs = folder()
    marker, fault = logs / "running.json", logs / "fault.log"
    if marker.is_file():
        try:
            last = json.loads(marker.read_text(encoding="utf-8"))
            # 先在這裡讀:下面可能會清空 fault.log、寫入這次的標頭,背景執行緒再讀就會拿錯內容
            try:
                earlier = fault.read_bytes()[int(last.get("faultSize", 0)):]
            except OSError:
                earlier = b""
            threading.Thread(target=_check_last_run, args=(last, earlier), daemon=True).start()
        except (OSError, ValueError):
            pass
    try:
        if fault.is_file() and fault.stat().st_size > MAX_BYTES:
            fault.write_text("", encoding="utf-8")
        _fault_file = fault.open("a", encoding="utf-8")
        _fault_file.write(f"\n==== {datetime.now():%Y-%m-%d %H:%M:%S} pid {os.getpid()} ====\n")
        _fault_file.flush()
        faulthandler.enable(file=_fault_file, all_threads=True)
    except OSError:
        pass
    try:
        size = fault.stat().st_size if fault.is_file() else 0
        data = {"pid": os.getpid(), "start": time.time(), "faultSize": size}
        marker.write_text(json.dumps(data), encoding="utf-8")
        _MARKER.update(path=str(marker), data=data)
    except OSError:
        pass
    sys.excepthook = _python_hook
    threading.excepthook = _thread_hook
    try:
        from PySide6.QtCore import qInstallMessageHandler

        qInstallMessageHandler(_qt_handler)
    except Exception:  # noqa: BLE001
        pass
    if app is not None:
        app.aboutToQuit.connect(lambda: finish(marker))                   # 正常結束:拿掉標記
