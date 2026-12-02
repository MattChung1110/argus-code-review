"""把專案的一個 QML 畫面真的畫出來,並找出畫面上每個按鈕的位置。

專案永遠只讀不寫:先把 QML 專案資料夾複製到暫存資料夾,在複本裡替每個按鈕加一個記號屬性
(property int argusLine: 行號),再在另一個行程裡載入、畫成圖片,最後依記號找出按鈕在圖上的位置。
另一個行程有時間上限;專案的 QML 寫錯、缺模組、要連後端時,畫面可能不完整或畫不出來,這時回報原因。

注意:載入 QML 會執行畫面裡的 JavaScript(綁定、Component.onCompleted)。在複本上、另一個行程裡執行,
但不是安全沙箱:這跟在 Qt Design Studio 裡打開那個畫面是一樣的事。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TIMEOUT = 45                      # 秒:另一個行程最多跑多久
SIZE = (1440, 900)                # 頁面沒有自己的大小時,用這個大小畫
COPY_LIMIT = 300 * 1024 * 1024    # QML 專案資料夾太大就不複製
FILE_LIMIT = 40 * 1024 * 1024     # 單一檔案太大(影片之類)不複製,畫面上會少那張圖
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "build", "dist", "release", ".qtds", ".idea",
             "_internal", "site-packages", "tests", "test", ".pytest_cache", ".mypy_cache", "logs", "backup", "backups"}
# 畫介面用不到的檔案(程式碼、執行檔、資料庫、文件、壓縮檔、影片):不複製,QML 專案和 Python 專案放在同一個資料夾時才不會整個專案都複製
SKIP_SUFFIXES = {".py", ".pyc", ".pyd", ".pyi", ".dll", ".exe", ".so", ".lib", ".obj", ".pdb", ".db", ".sqlite", ".sqlite3",
                 ".log", ".zip", ".7z", ".rar", ".tar", ".gz", ".pdf", ".docx", ".xlsx", ".pptx", ".mp4", ".mov", ".avi",
                 ".md", ".spec", ".csv", ".parquet", ".pkl", ".pickle", ".npy", ".bin", ".onnx", ".pt"}


def copy_ignore(folder: str, names: list[str]) -> set[str]:
    """複製 QML 專案資料夾時略過的東西。"""
    skipped = set()
    for name in names:
        full = os.path.join(folder, name)
        if os.path.isdir(full):
            from codereview.discovery import is_backup_dir

            if name in SKIP_DIRS or name.startswith(("PySide", "PyQt", "shiboken", ".")) or is_backup_dir(name) \
                    or name.lower() in ("downloads", "docs"):
                skipped.add(name)
            continue
        if os.path.splitext(name)[1].lower() in SKIP_SUFFIXES:
            skipped.add(name)
            continue
        try:
            if os.path.getsize(full) > FILE_LIMIT:
                skipped.add(name)
        except OSError:
            skipped.add(name)
    return skipped
MARK = "argusLine"


def ui_root_of(root: Path, qml_rel: str) -> Path:
    """畫面所在的 QML 專案資料夾:往上找有 .qmlproject 的資料夾;找不到就用檔案所在資料夾的上一層。"""
    start = (root / qml_rel).parent
    path = start
    while True:
        if any(path.glob("*.qmlproject")):
            return path
        if path == root or path.parent == path:
            break
        path = path.parent
    return start.parent if start != root else start


def import_paths(ui_root: Path) -> list[Path]:
    """QML 匯入路徑:專案資料夾本身,加上 .qmlproject 的 importPaths(常常包含預覽用的假後端 mock)。"""
    paths = [ui_root]
    for project in ui_root.glob("*.qmlproject"):
        text = project.read_text(encoding="utf-8", errors="replace")
        found = re.search(r"importPaths\s*:\s*\[([^\]]*)\]", text)
        if found:
            paths += [ui_root / item for item in re.findall(r"\"([^\"]+)\"", found.group(1))]
    unique = []
    for path in paths:
        if path.is_dir() and path.resolve() not in [p.resolve() for p in unique]:
            unique.append(path)
    return unique


def _folder_size(folder: Path) -> int:
    total = 0
    for base, dirs, files in os.walk(folder):
        dropped = copy_ignore(base, dirs + files)
        dirs[:] = [d for d in dirs if d not in dropped]
        files = [f for f in files if f not in dropped]
        for name in files:
            try:
                size = os.path.getsize(os.path.join(base, name))
            except OSError:
                continue
            if size <= FILE_LIMIT:
                total += size
    return total


def mark_controls(text: str, lines: list[int]) -> str:
    """在每個按鈕開頭那一行的「{」後面加上 property int argusLine: 行號;。行號是原始檔案的行號(從 1 開始)。"""
    rows = text.split("\n")
    for line in sorted(set(lines)):
        if 1 <= line <= len(rows):
            row = rows[line - 1]
            brace = row.find("{")
            if brace >= 0:
                rows[line - 1] = row[:brace + 1] + f" property int {MARK}: {line};" + row[brace + 1:]
    return "\n".join(rows)


def cache_key(root: Path, qml_rel: str) -> str:
    """畫面圖的快取鍵:那個 QML 專案資料夾裡所有 .qml 的修改時間與大小(任何一個元件改了,畫面就可能不同)。"""
    ui_root = ui_root_of(root, qml_rel)
    digest = hashlib.sha1(f"{ui_root}|{qml_rel}".encode("utf-8"), usedforsecurity=False)
    for path in sorted(ui_root.rglob("*.qml")):
        if any(part in SKIP_DIRS for part in path.relative_to(ui_root).parts):
            continue
        try:
            stat = path.stat()
        except OSError:
            continue
        digest.update(f"{path.relative_to(ui_root).as_posix()}|{stat.st_mtime_ns}|{stat.st_size}".encode("utf-8"))
    return digest.hexdigest()[:20]


def render(root: Path | str, qml_rel: str, lines: list[int], context_names: list[str], out_png: Path | str,
           timeout: int = TIMEOUT) -> dict:
    """畫出 root/qml_rel。回傳 {ok, width, height, hotspots: [{line, x, y, w, h, text}], reason, warnings}。
    hotspots 的位置是 0 到 1 的比例(相對於整張圖)。"""
    root, out_png = Path(root), Path(out_png)
    ui_root = ui_root_of(root, qml_rel)
    if _folder_size(ui_root) > COPY_LIMIT:
        return {"ok": False, "reason": "介面資料夾太大,沒有複製出來畫。", "hotspots": []}
    work = Path(tempfile.mkdtemp(prefix="argus-ui-"))
    try:
        copy = work / "ui"

        try:
            shutil.copytree(ui_root, copy, ignore=copy_ignore)
            target = copy / (root / qml_rel).relative_to(ui_root)
            if not target.is_file():
                return {"ok": False, "reason": "這個畫面所在的資料夾不會被複製出來畫(例如 tests、build、備份資料夾)。",
                        "hotspots": []}
            target.write_text(mark_controls(target.read_text(encoding="utf-8", errors="replace"), lines), encoding="utf-8")
        except (OSError, shutil.Error, ValueError) as exc:
            # copytree 會把每個檔案的錯誤收起來包成 shutil.Error(errno 是 None):磁碟滿也要從訊息裡認出來
            full = getattr(exc, "errno", None) == 28 or "Errno 28" in str(exc) or "No space left" in str(exc)
            hint = "請確認磁碟還有空間" if full else "檔案可能被別的程式鎖住、沒有讀取權限,或路徑太長"
            return {"ok": False, "reason": f"複製介面資料夾失敗({type(exc).__name__}),{hint}:{str(exc)[:200]}"[:300],
                    "hotspots": []}
        # importPaths 在介面資料夾裡的換成複本裡的;指到外面的(絕對路徑、../mock)照原本的位置唯讀匯入
        paths = [str(copy / p.resolve().relative_to(ui_root.resolve())) if p.resolve().is_relative_to(ui_root.resolve())
                 else str(p.resolve()) for p in import_paths(ui_root)]
        job = {"file": str(target), "imports": paths, "context": context_names, "out": str(out_png),
               "conf": str(copy / "qtquickcontrols2.conf") if (copy / "qtquickcontrols2.conf").is_file() else ""}
        (work / "job.json").write_text(json.dumps(job, ensure_ascii=False), encoding="utf-8")
        if getattr(sys, "frozen", False):
            command = [sys.executable, "--argus-uishot", str(work / "job.json")]
        else:
            command = [sys.executable, "-m", "codereview.desktop.uishot", str(work / "job.json")]
        env = dict(os.environ)
        source = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = source + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env["PYTHONIOENCODING"] = "utf-8"
        out_png.parent.mkdir(parents=True, exist_ok=True)
        try:
            done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env,
                                  timeout=timeout, cwd=str(work), creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), check=False)
        except subprocess.TimeoutExpired:
            return {"ok": False, "reason": f"畫這個畫面超過 {timeout} 秒,停下來了。", "hotspots": []}
        result = None
        for line in reversed(done.stdout.splitlines()):
            if line.startswith("ARGUS-UI "):
                result = json.loads(line[len("ARGUS-UI "):])
                break
        if result is None:
            tail = (done.stderr or done.stdout).strip().splitlines()[-3:]
            return {"ok": False, "reason": "畫面載入失敗(可以改用清單查):" + (" ".join(tail)[:300] or "沒有輸出"), "hotspots": []}
        return result
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _host_window(obj):
    """要畫的東西放進哪個視窗:本來就是視窗就用它;Item 放進新的黑底視窗;對話框打開在新視窗裡。都不是回傳 None。"""
    from PySide6.QtCore import QMetaObject
    from PySide6.QtGui import QColor
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    width, height = SIZE
    if isinstance(obj, QQuickWindow):
        if obj.width() < 200 or obj.height() < 200:
            obj.resize(width, height)
        return obj
    if not isinstance(obj, QQuickItem) and not obj.inherits("QQuickPopup"):
        return None
    window = QQuickWindow()
    window.setColor(QColor("#000000"))
    if isinstance(obj, QQuickItem):
        if 200 <= obj.width() <= 2400 and 200 <= obj.height() <= 1600:
            width, height = int(obj.width()), int(obj.height())
        window.resize(width, height)
        obj.setParentItem(window.contentItem())
        if obj.width() < 1 or obj.height() < 1 or (obj.width(), obj.height()) != (width, height):
            obj.setWidth(width)
            obj.setHeight(height)
    else:                                                        # 對話框、彈出視窗:打開來畫
        window.resize(width, height)
        obj.setProperty("parent", window.contentItem())
        QMetaObject.invokeMethod(obj, "open")
    return window


def _shown(item) -> bool:
    """這個元件真的看得到:自己與每一層上層都是顯示的,而且不是全透明。"""
    node = item
    while node is not None:
        if not node.isVisible() or node.opacity() <= 0.01:
            return False
        node = node.parentItem()
    return True


def _child(job_path: str) -> int:
    """另一個行程:載入畫面、等它排好、存成圖片,印出按鈕的位置。"""
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    if job.get("conf"):
        os.environ["QT_QUICK_CONTROLS_CONF"] = job["conf"]
    import time

    from PySide6.QtCore import QCoreApplication, QRectF, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine
    from PySide6.QtQuick import QQuickItem, QQuickWindow

    _app = QGuiApplication([sys.argv[0]])                    # 要留著:沒有參照的話會被回收
    QQuickWindow.setTextRenderType(QQuickWindow.TextRenderType.NativeTextRendering)
    warnings: list[str] = []
    engine = QQmlEngine()
    engine.warnings.connect(lambda items: warnings.extend(w.toString() for w in items))
    for path in job["imports"]:
        engine.addImportPath(path)
    for item in job["context"]:                                  # [名稱, 預設值](舊的格式只有名稱)
        name, value = (item, None) if isinstance(item, str) else item
        engine.rootContext().setContextProperty(name, value)       # 專案由 Python 塞進來的名稱:先給空的,畫面才不會整片出錯

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.005)

    def report(data: dict) -> int:
        print("ARGUS-UI " + json.dumps(data, ensure_ascii=False), flush=True)
        return 0

    component = QQmlComponent(engine, QUrl.fromLocalFile(job["file"]))
    while component.isLoading():
        pump(0.02)
    if component.isError():
        return report({"ok": False, "reason": "畫面載入失敗(可以改用清單查):" + "; ".join(e.toString() for e in component.errors()[:3]),
                       "hotspots": []})
    obj = component.create()
    if obj is None:
        return report({"ok": False, "reason": "畫面建立失敗(可以改用清單查):" + "; ".join(e.toString() for e in component.errors()[:3]),
                       "hotspots": []})
    window = _host_window(obj)
    if window is None:
        return report({"ok": False, "reason": "這個檔案不是畫面(不是 Item、視窗或對話框)。", "hotspots": []})
    # 視窗要真的顯示,動畫才會跑(進場、狀態切換);放在螢幕外、完全透明、不出現在工作列,也不接受滑鼠鍵盤
    from PySide6.QtCore import Qt

    window.setFlags(window.flags() | Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                    | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
    window.setOpacity(0.0)
    window.setPosition(-30000, -30000)
    window.show()
    pump(2.2)                                                     # 讓綁定、排版、進場動畫跑完
    image = window.grabWindow()
    if image.isNull():
        return report({"ok": False, "reason": "畫面畫不出來(取得的圖是空的)。", "hotspots": []})
    if not image.save(job["out"]):                  # 存不了(資料夾不能寫、副檔名不支援):不能回報成功
        return report({"ok": False, "reason": "畫面畫好了,但存不了截圖檔(資料夾可能不能寫入或磁碟滿了)。請確認磁碟還有空間,再重新打開這個畫面。", "hotspots": []})
    W, H = image.width() / max(1e-6, image.devicePixelRatio()), image.height() / max(1e-6, image.devicePixelRatio())

    hotspots = []

    def walk(item: QQuickItem) -> None:
        line = item.property(MARK)
        if isinstance(line, int) and line > 0 and item.width() > 2 and item.height() > 2 and _shown(item):
            rect = item.mapRectToScene(QRectF(0, 0, item.width(), item.height()))
            x0, y0 = max(0.0, rect.x()), max(0.0, rect.y())
            x1, y1 = min(W, rect.x() + rect.width()), min(H, rect.y() + rect.height())
            if x1 - x0 > 2 and y1 - y0 > 2:
                text = item.property("text")
                hotspots.append({"line": line, "x": round(x0 / W, 4), "y": round(y0 / H, 4),
                                 "w": round((x1 - x0) / W, 4), "h": round((y1 - y0) / H, 4),
                                 "text": text if isinstance(text, str) else ""})
        for child in item.childItems():
            walk(child)

    walk(window.contentItem())
    return report({"ok": True, "width": int(W), "height": int(H), "hotspots": hotspots, "reason": "",
                   "warnings": warnings[:8]})


if __name__ == "__main__":
    raise SystemExit(_child(sys.argv[1]))
