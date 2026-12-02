"""介紹影片:Argus 的 2D 與 3D 圖(3D 網狀圖轉一圈、拉近到函式、選一個檔案、依嚴重度與功能著色、
資料流 2D/3D、六種架構圖、資料庫 2D/3D),配簡短的英文字幕,不配音。資料是 Argus 自己的原始碼(公開版),
和 tools/make_showcase.py 用同一份(不碰使用者的資料與其他專案)。

用法:python tools/make_video.py --home C:\\ArgusData\\video
輸出:docs/showcase/argus-tour.mp4(1920×1080、30 fps、H.264、約 1.1 Mbps:GitHub 免費帳號網頁上傳影片的上限是 10 MB)與 docs/showcase/argus-tour.gif(README 的預覽)
需要 ffmpeg(找不到時用 imageio-ffmpeg 附的;都沒有就只存畫格,告訴你怎麼裝)。
"""
from __future__ import annotations

import argparse
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
OUT = ROOT / "docs" / "showcase"
FPS = 30
SIZE = (1600, 900)                     # 主視窗有最小尺寸(比 1280×720 大),所以用 1600×900 再放大 1.2 倍
SCALE = "1.2"                           # 實際像素 1920 × 1080


def ffmpeg() -> str | None:
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001 - 沒裝就回傳 None
        return None


def ease(t: float) -> float:
    return 0.5 - 0.5 * math.cos(math.pi * min(1.0, max(0.0, t)))


def child(home: Path, frames: Path) -> None:
    sys.path.insert(0, str(ROOT / "src"))
    from PySide6.QtCore import QCoreApplication, QRectF, Qt
    from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter
    from PySide6.QtQuick import QQuickItem, QQuickWindow
    from PySide6.QtWidgets import QApplication

    _app = QApplication([])
    QQuickWindow.setTextRenderType(QQuickWindow.TextRenderType.NativeTextRendering)
    from codereview.desktop import app as desktop_app
    from codereview.desktop import fonts
    from codereview.desktop.backend import Backend
    from codereview.desktop.settings import Settings
    from codereview.storage.db import Store, data_dir

    backend = Backend(Store(), settings=Settings(data_dir() / "settings.json"), isolate=True)
    engine = desktop_app.create_engine(backend, on_warnings=lambda w: None)
    window = engine.rootObjects()[0]
    window.setWidth(SIZE[0])
    window.setHeight(SIZE[1])
    window.show()
    constants = engine.singletonInstance("CodeReview", "Constants")
    frames.mkdir(parents=True, exist_ok=True)
    count = [0]

    def pump(seconds: float) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            QCoreApplication.processEvents()
            time.sleep(0.004)

    def find(name: str, by_class: bool = False):
        for item in window.findChildren(QQuickItem):
            if not item.isVisible():
                continue
            if (by_class and item.metaObject().className().startswith(name)) or (not by_class and item.objectName() == name):
                return item
        return None

    def caption(image: QImage, title: str, sub: str = "") -> QImage:
        if not title:
            return image
        image = image.convertToFormat(QImage.Format.Format_RGB32)
        image.setDevicePixelRatio(1.0)          # 截圖的 DPR 是 1.5:不設成 1 的話字會畫到圖外面
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = image.width(), image.height()
        shade = QLinearGradient(0, h * 0.72, 0, h)
        shade.setColorAt(0, QColor(0, 0, 0, 0))
        shade.setColorAt(1, QColor(0, 0, 0, 215))
        painter.fillRect(QRectF(0, h * 0.72, w, h * 0.28), shade)
        painter.setPen(QColor("#F3F4F6"))
        painter.setFont(QFont(fonts.family("number"), 30, QFont.Weight.DemiBold))
        painter.drawText(QRectF(80, h - 190, w - 160, 60), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        if sub:
            painter.setPen(QColor("#5BE3F5"))
            painter.setFont(QFont(fonts.family("number"), 17))
            painter.drawText(QRectF(82, h - 128, w - 160, 40), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, sub)
        painter.end()
        return image

    def fit(image: QImage) -> QImage:
        """視窗的實際大小不一定剛好 16:9(主視窗有最小高度):縮到 1920 寬,從上面裁成 1920×1080。"""
        image.setDevicePixelRatio(1.0)
        image = image.scaledToWidth(1920, Qt.TransformationMode.SmoothTransformation)
        return image.copy(0, 0, 1920, 1080)

    def frame(title: str = "", sub: str = "", wait: float = 0.03) -> None:
        pump(wait)
        image = caption(fit(window.grabWindow()), title, sub)
        image.save(str(frames / f"{count[0]:05d}.png"), "PNG")
        count[0] += 1

    def hold(seconds: float, title: str = "", sub: str = "") -> None:
        for _ in range(int(seconds * FPS)):
            frame(title, sub)

    def card(seconds: float, title: str, sub: str) -> None:
        """全黑的字幕卡。"""
        width, height = 1920, 1080
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(QColor("#000000"))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor("#F3F4F6"))
        painter.setFont(QFont(fonts.family("number"), 54, QFont.Weight.DemiBold))
        painter.drawText(QRectF(0, height * 0.36, width, 110), Qt.AlignmentFlag.AlignCenter, title)
        painter.setPen(QColor("#5BE3F5"))
        painter.setFont(QFont(fonts.family("number"), 22))
        painter.drawText(QRectF(0, height * 0.36 + 120, width, 60), Qt.AlignmentFlag.AlignCenter, sub)
        painter.end()
        for _ in range(int(seconds * FPS)):
            image.save(str(frames / f"{count[0]:05d}.png"), "PNG")
            count[0] += 1

    pump(3)
    backend.setSidebarCollapsed(True)
    backend.openProject(str((home / "argus").resolve()))
    pump(8)

    card(3, "Argus", "See your code as a living map — in 2D and 3D")

    # ---- 3D 網狀圖 ----
    backend.setPage("architecture")
    pump(1)
    arch = find("ArchitecturePage", by_class=True)
    arch.setProperty("viewMode", "3d")
    pump(6)
    graph = find("neuroGraph")
    graph.setProperty("legendOpen", False)
    graph.setProperty("mode", "structure")
    title, sub = "Every file. Every import. Every issue.", "Argus scanning its own source code — 3D network view"
    for i in range(8 * FPS):
        graph.setProperty("spinAngle", 360.0 * i / (8 * FPS))
        frame(title, sub)
    graph.setProperty("mode", "severity")
    pump(2)
    for i in range(3 * FPS):
        graph.setProperty("spinAngle", 120.0 * i / (3 * FPS))
        frame("Grouped by severity", "See at a glance where the risky files are")
    graph.setProperty("mode", "category")
    pump(2)
    for i in range(3 * FPS):
        graph.setProperty("spinAngle", 120.0 + 120.0 * i / (3 * FPS))
        frame("Grouped by issue type", "Security, bugs, performance — each in its own cluster")
    graph.setProperty("mode", "structure")
    most = graph.property("mostUsed")
    if isinstance(most, int) and most >= 0:
        graph.setProperty("picked", most)
    pump(1.5)
    for i in range(3 * FPS):
        graph.setProperty("zoom", 1.0 - 0.38 * ease(i / (3 * FPS)))
        frame("Click a file", "See what it depends on, and what depends on it")
    constants.setProperty("graphCells", True)
    pump(2)
    for i in range(4 * FPS):
        graph.setProperty("zoom", 0.62 - 0.22 * ease(i / (4 * FPS)))
        frame("Down to the functions", "Zoom in until every function is its own node")
    constants.setProperty("graphCells", False)
    graph.setProperty("picked", -1)
    graph.setProperty("zoom", 1.0)

    # ---- 資料流 ----
    backend.setPage("dataflow")
    pump(1)
    flow = find("DataflowPage", by_class=True)
    flow.setProperty("viewMode", "2d")
    pump(3)
    hold(3.5, "Data flow", "Where external input goes, function by function")
    flow.setProperty("onlyTainted", True)
    pump(2)
    hold(2.5, "Unvalidated input", "Paths that reach a dangerous call without a check")
    flow.setProperty("onlyTainted", False)
    flow.setProperty("viewMode", "3d")
    pump(5)
    hold(4, "Data flow in 3D", "Sources, functions and outputs as layers")

    # ---- 六種架構圖 ----
    backend.setPage("architecture")
    pump(1)
    arch = find("ArchitecturePage", by_class=True)
    for mode, name, line in (("2d", "Layers", "Entry points on the left, foundations on the right"),
                             ("matrix", "Risk matrix", "Complexity against issues, file by file"),
                             ("treemap", "Treemap", "Size and risk of every folder at a glance"),
                             ("dsm", "Dependency matrix", "Who imports whom, and the cycles"),
                             ("calls", "Call chain", "Follow one function through the code")):
        arch.setProperty("viewMode", mode)
        if mode == "calls":
            pump(1.5)
            hits = backend.searchFunctions("run_scan") or backend.searchFunctions("scan")
            if hits:
                backend.selectCallChain(hits[0]["path"], hits[0]["index"])
        pump(3)
        hold(2.6, f"Architecture · {name}", line)

    # ---- 資料庫 ----
    backend.setPage("database")
    pump(1)
    db = find("DatabasePage", by_class=True)
    pump(3)
    hold(3, "Database schema", "Tables and relations, read straight from the code")
    db.setProperty("mode", "3d")
    pump(5)
    hold(3.5, "Database in 3D", "Which code touches which table")

    card(4, "Free and open source", "github.com/MattChung1110/argus-code-review")
    print("frames", count[0], flush=True)


def encode(frames: Path) -> int:
    tool = ffmpeg()
    if tool is None:
        print(f"沒有 ffmpeg:畫格在 {frames}。安裝 imageio-ffmpeg(pip install imageio-ffmpeg)或 ffmpeg 之後再跑一次。")
        return 1
    mp4 = OUT / "argus-tour.mp4"
    subprocess.run([tool, "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames / "%05d.png"),
                    "-c:v", "libx264", "-preset", "slow", "-b:v", "1100k", "-maxrate", "1500k", "-bufsize", "3000k", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                    str(mp4)], check=True)
    # README 的預覽:3D 網狀圖轉一圈那一段(第 3 到 11 秒),960 寬、12 fps
    gif = OUT / "argus-tour.gif"
    palette = frames / "palette.png"
    clip = ["-ss", "3", "-t", "7", "-i", str(mp4)]
    scale = "fps=10,scale=840:-1:flags=lanczos"
    subprocess.run([tool, "-y", "-loglevel", "error", *clip, "-vf", f"{scale},palettegen=max_colors=128", str(palette)], check=True)
    subprocess.run([tool, "-y", "-loglevel", "error", *clip, "-i", str(palette), "-lavfi",
                    f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=4", str(gif)], check=True)
    print(f"{mp4.name} {mp4.stat().st_size / 1e6:.1f} MB · {gif.name} {gif.stat().st_size / 1e6:.1f} MB", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--home", required=True, help="a folder for the exported copy and its scan data (not your real data)")
    parser.add_argument("--child", action="store_true")
    args = parser.parse_args()
    home = Path(args.home)
    frames = home / "frames"
    if args.child:
        child(home, frames)
        return 0
    import make_showcase

    make_showcase.prepare(home)
    shutil.rmtree(frames, ignore_errors=True)
    env = {**os.environ, "CODEREVIEW_HOME": str(home / "data"), "CODEREVIEW_OFFLINE": "1", "CODEREVIEW_NO_TOUR": "1",
           "CODEREVIEW_LANG": "en", "QT_SCALE_FACTOR": SCALE, "PYTHONIOENCODING": "utf-8", "CODEREVIEW_MEMORY_RESERVE_MB": "300"}
    subprocess.run([sys.executable, __file__, "--child", "--home", str(home)], env=env, check=True)
    return encode(frames)


if __name__ == "__main__":
    raise SystemExit(main())
