"""在另一個行程裡建功能地圖,結果存到工具自己的資料夾。

為什麼:大型專案(幾千個 Python 檔)建圖要讀每一個檔案的原始碼,是純 Python 的計算。
放在主程式的執行緒裡算,會和畫面搶同一把鎖(GIL),畫面就卡;記憶體也算在主程式頭上。
改在另一個行程算,主程式只是等;算好存成檔案,下次打開同一個檢測結果、程式也沒改,就直接讀檔,不用重算。
另一個行程有時間上限,超過或失敗時回報原因,主程式不受影響。
"""
from __future__ import annotations

import hashlib
import json
import multiprocessing
import os
from codereview import safe_pickle
import tempfile
import time
from pathlib import Path

VERSION = "7"                     # 建圖的方法改了就換,舊的存檔不再使用
TIMEOUT = 600                     # 秒


def signature(root: Path, files: list[dict], scan_id) -> str:
    """存檔的鍵:建圖方法的版本、檢測結果、所有 Python 與 QML 檔的修改時間和大小。"""
    digest = hashlib.sha1(f"{VERSION}|{root}|{scan_id}".encode("utf-8"), usedforsecurity=False)
    for item in sorted(files, key=lambda f: f["path"]):
        if item.get("language") not in ("python", "qml"):
            continue
        try:
            stat = (root / item["path"]).stat()
        except OSError:
            continue
        digest.update(f"{item['path']}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8"))
    return digest.hexdigest()[:24]


def _workers(file_count: int) -> int:
    if file_count < 300:
        return 1
    try:
        from codereview import memory

        return max(1, memory.safe_workers(min(4, max(1, (os.cpu_count() or 2) - 1)), 120 * 1024 * 1024))
    except Exception:  # noqa: BLE001
        return 2


def _child(job_file: str, out_file: str) -> None:
    """另一個行程:讀參數、建圖、存起來。"""
    import multiprocessing as mp

    mp.current_process()._config["daemon"] = False             # 這個行程自己也要開子行程(同時讀很多檔案)
    parent = mp.parent_process()
    if parent is not None:                                      # macOS、Linux:主程式結束時一起結束(Windows 靠工作物件)
        from codereview import memory

        memory.end_with_parent(parent.pid)
    from codereview.desktop import featuremap

    job = safe_pickle.loads(Path(job_file).read_bytes())
    files = job["files"]
    progress_file = Path(out_file + ".progress")

    def report(fraction: float, text: str) -> None:
        tmp = progress_file.with_suffix(".tmp")
        try:                                                    # Argus 正在讀這個檔案時換不過去(Windows):這一次就跳過
            tmp.write_text(json.dumps({"fraction": round(fraction, 3), "text": text}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, progress_file)
        except OSError:
            pass

    featuremap.progress = report
    report(0.0, "開始整理")
    graph = featuremap.build(Path(job["root"]), files, job["symbols"], job["calls"], job["tables"], job["flows"],
                             workers=_workers(sum(1 for f in files if f.get("language") == "python")))
    report(0.97, "存起來,下次直接讀")
    tmp = Path(out_file + ".part")
    tmp.write_bytes(safe_pickle.dumps(graph))
    os.replace(tmp, out_file)
    try:
        progress_file.unlink(missing_ok=True)
    except OSError:
        pass


def read_progress(cache_file: Path) -> dict:
    """建圖的行程寫的進度:{fraction, text};還沒開始或已經做完是空的。"""
    try:
        return json.loads(Path(str(cache_file) + ".progress").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _kill_tree(pid: int) -> None:
    """停掉建圖行程開出來的子孫行程(多行程算功能地圖的工作行程)。"""
    try:
        import psutil

        children = psutil.Process(pid).children(recursive=True)
    except Exception:  # noqa: BLE001 - 沒有 psutil 或行程已經結束:只能停掉最外層(呼叫端會 kill)
        return
    for child in children:
        try:
            child.kill()
        except Exception:  # noqa: BLE001 - 已經結束的就算了
            continue


def build(root: Path, files: list[dict], symbols, calls, tables, flows, cache_file: Path,
          timeout: int = TIMEOUT, in_process: bool = False) -> dict:
    """建圖(或讀存檔)。cache_file 已經有就直接讀。in_process=True 時在這個行程裡算(測試用)。"""
    cache_file = Path(cache_file)
    if cache_file.is_file():
        try:
            return safe_pickle.loads(cache_file.read_bytes())
        except Exception:  # noqa: BLE001 - 存檔壞了:重算
            cache_file.unlink(missing_ok=True)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    if in_process:
        from codereview.desktop import featuremap

        graph = featuremap.build(Path(root), files, symbols, calls, tables, flows)
        cache_file.write_bytes(safe_pickle.dumps(graph))
        return graph
    work = Path(tempfile.mkdtemp(prefix="argus-map-"))
    try:
        job = work / "job.pickle"
        job.write_bytes(safe_pickle.dumps({"root": str(root), "files": files, "symbols": symbols, "calls": calls,
                                           "tables": tables, "flows": flows}))
        process = multiprocessing.get_context("spawn").Process(target=_child, args=(str(job), str(cache_file)), daemon=True)
        process.start()
        try:                                                     # 跑得比主程式低一級,畫面優先
            import psutil

            psutil.Process(process.pid).nice(psutil.BELOW_NORMAL_PRIORITY_CLASS if os.name == "nt" else 10)
        except Exception:  # noqa: BLE001
            pass
        end = time.monotonic() + timeout
        while process.is_alive() and time.monotonic() < end:
            process.join(0.2)
        if process.is_alive():
            _kill_tree(process.pid)                      # 連同它開出來的工作行程一起停掉,不留孤兒
            process.kill()
            process.join(5)
            raise TimeoutError(f"整理程式之間的關係超過 {timeout // 60} 分鐘,停下來了。")
        if process.exitcode != 0 or not cache_file.is_file():
            raise RuntimeError(f"整理程式之間的關係失敗(結束代碼 {process.exitcode})。請到「設定 → 異常紀錄」看原因,或重新打開功能地圖再試一次。")
        return safe_pickle.loads(cache_file.read_bytes())
    finally:
        for item in work.glob("*"):
            item.unlink(missing_ok=True)
        for leftover in (".part", ".progress", ".progress.tmp"):     # 子行程寫在快取旁邊的暫存檔:失敗或逾時會留下來
            Path(str(cache_file) + leftover).unlink(missing_ok=True)
        try:
            work.rmdir()
        except OSError:
            pass
